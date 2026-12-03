"""Service « dossiers » : ingestion, recherche et questions, indépendant du transport HTTP.

Chaque dossier a son répertoire (`data/dossiers/<id>/pieces`), son manifeste JSON et sa
collection Qdrant (`dossier_<id>`). Les modèles sont chargés à la première utilisation
et partagés entre dossiers.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from loguru import logger

from rfp_engine.analysis import methodology
from rfp_engine.analysis.digest import digest
from rfp_engine.analysis.presales import run_analysis
from rfp_engine.config import Settings
from rfp_engine.ingestion.dossier import load_dossier, slugify
from rfp_engine.ingestion.study_ingestor import N7PastStudyIngestor
from rfp_engine.retrieval.vector_store import HybridSearchEngine, SearchMode
from rfp_engine.synthesis import assistant
from rfp_engine.synthesis.answering import LLM, Answer, answer_question, to_sources

DOSSIER_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,59}$")
OVERRIDE_TYPES = ("qa", "amendment")
KNOWLEDGE_COLLECTION = "n7_knowledge"
PROVIDER_KEYS = {
    "groq": "GROQ_API_KEY",
    "mistral": "MISTRAL_API_KEY",
    "cerebras": "CEREBRAS_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "gemini": "GEMINI_API_KEY",
}


class DossierNotFoundError(KeyError):
    pass


PROVIDER_NAMES = {"openrouter": "OpenRouter", "openai": "OpenAI", "groq": "Groq", "mistral": "Mistral"}


def model_label(provider: str, name: str) -> str:
    """« openrouter », « nvidia/nemotron-3-ultra-550b-a55b:free » → « OpenRouter · nemotron-3-ultra-550b-a55b (gratuit) »."""
    short = name.rsplit("/", 1)[-1]
    if short.endswith(":free"):
        short = short.removesuffix(":free") + " (gratuit)"
    return f"{PROVIDER_NAMES.get(provider, provider.capitalize())} · {short}"


class DossierService:
    def __init__(
        self,
        settings: Settings,
        *,
        encoder: Any | None = None,
        reranker: Any | None = None,
        llm: LLM | None = None,
        client: Any | None = None,
    ) -> None:
        self.settings = settings
        self.root = settings.dossiers_dir
        self.root.mkdir(parents=True, exist_ok=True)
        self._encoder, self._reranker, self._llm, self._client = encoder, reranker, llm, client
        self._engines: dict[str, HybridSearchEngine] = {}
        self._llms: dict[tuple[str, bool], LLM] = {}
        self._jobs: dict[str, dict[str, Any]] = {}
        self._jobs_lock = threading.Lock()
        self._kb_lock = threading.Lock()
        self._engines_lock = threading.Lock()
        self._edit_lock = threading.Lock()

    # ---------------------------------------------------------------- internes

    def _engine(self, dossier_id: str) -> HybridSearchEngine:
        return self._collection(f"dossier_{dossier_id}", dossier_id)

    def _collection(self, collection: str, key: str) -> HybridSearchEngine:
        with self._engines_lock:
            return self._collection_locked(collection, key)

    def _collection_locked(self, collection: str, key: str) -> HybridSearchEngine:
        if key not in self._engines:
            self._engines[key] = HybridSearchEngine(
                collection_name=collection,
                embedding_model=self.settings.embedding_model,
                reranker_model=self.settings.reranker_model,
                use_reranker=self.settings.use_reranker,
                db_path=self.settings.qdrant_path,
                encoder=self._encoder,
                reranker=self._reranker,
                client=self._client,
            )
        return self._engines[key]

    def knowledge(self) -> HybridSearchEngine:
        """Base de connaissances N7 (catalogue des filières, règles CNJE, études passées),
        indexée à la première utilisation depuis data/past_studies et data/private."""
        with self._kb_lock:
            return self._knowledge_locked()

    def _knowledge_locked(self) -> HybridSearchEngine:
        engine = self._collection(KNOWLEDGE_COLLECTION, f"_{KNOWLEDGE_COLLECTION}")
        if engine.count() == 0:
            folders = [str(self.settings.data_dir / "past_studies"), str(self.settings.data_dir / "private")]
            docs = N7PastStudyIngestor.collect_documents(folders)
            for doc in docs:
                meta = doc.setdefault("metadata", {})
                meta.setdefault("type_label", "Base de connaissances N7")
                meta.setdefault("doc_type", "n7")
                meta.setdefault("source_file", doc.get("section", "Base N7"))
            engine.index_documents(docs)
        return engine

    def warm_up(self) -> None:
        """Charge les modèles et indexe la base N7 au démarrage, pour que la première
        question ne paie pas ce coût (appelé dans un fil d'exécution séparé)."""
        try:
            self.knowledge()
        except Exception as exc:  # noqa: BLE001 - le service reste utilisable sans base N7
            logger.warning(f"Préchargement incomplet : {exc}")

    def history(self) -> dict[str, Any] | None:
        """Repères chiffrés des études passées (fichier privé, jamais versionné)."""
        path = self.settings.data_dir / "private" / "n7_history.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def available_models(self) -> list[dict[str, Any]]:
        """Modèle local, puis modèle par API s'il est configuré (disponible si sa clé est présente)."""
        s = self.settings
        local = s.llm_model.split("/", 1)[-1]
        models = [{"id": s.llm_model, "label": f"Local · {local}", "local": True, "available": True}]
        for api_model in [m.strip() for m in (s.api_llm_model or "").split(",") if m.strip()]:
            provider, _, name = api_model.partition("/")
            key = PROVIDER_KEYS.get(provider)
            models.append(
                {
                    "id": api_model,
                    "label": model_label(provider, name),
                    "local": False,
                    "available": bool(key and os.environ.get(key)),
                }
            )
        return models

    def resolve_model(self, model: str | None) -> str:
        if model is None:
            return self.settings.llm_model
        if model not in {m["id"] for m in self.available_models() if m["available"]}:
            raise ValueError(f"Modèle indisponible : {model}")
        return model

    def _llm_client(self, model: str | None = None, *, json_mode: bool = False) -> LLM:
        if self._llm is not None:  # modèle injecté (tests)
            return self._llm
        model = self.resolve_model(model)
        if (model, json_mode) not in self._llms:
            from rfp_engine.synthesis.llm import litellm_chat

            self._llms[(model, json_mode)] = litellm_chat(
                model,
                api_base=self.settings.ollama_base_url,
                timeout_s=self.settings.llm_timeout_s,
                json_mode=json_mode,
            )
        return self._llms[(model, json_mode)]

    def _dir(self, dossier_id: str) -> Path:
        if not DOSSIER_ID.match(dossier_id):
            raise DossierNotFoundError(dossier_id)
        return self.root / dossier_id

    def _new_id(self, name: str) -> str:
        base = slugify(name, max_len=40)
        candidate, n = base, 2
        while (self.root / candidate).exists():
            candidate, n = f"{base}-{n}", n + 1
        return candidate

    # ----------------------------------------------------------------- dossiers

    def ingest(self, name: str, files: list[tuple[str, bytes]]) -> dict[str, Any]:
        """Crée un dossier à partir de fichiers (pièces isolées et/ou archives zip)."""
        if not files:
            raise ValueError("Aucun fichier reçu.")
        dossier_id = self._new_id(name)
        pieces = self.root / dossier_id / "pieces"
        pieces.mkdir(parents=True)
        for filename, content in files:
            safe = Path(filename).name  # jamais de chemin fourni par le client
            if not safe or safe.startswith("."):
                continue
            (pieces / safe).write_bytes(content)

        try:
            dossier = load_dossier(
                pieces, name=name, dossier_id=dossier_id, ocr=self.settings.ocr_enabled
            )
            engine = self._engine(dossier_id)
            engine.reset_collection()
            engine.index_documents(dossier.index_records())
        except Exception:  # pas de dossier à moitié créé
            self._engines.pop(dossier_id, None)
            shutil.rmtree(self.root / dossier_id, ignore_errors=True)
            raise

        manifest = {**dossier.manifest(), "created_at": datetime.now(UTC).isoformat()}
        (self.root / dossier_id / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        logger.info(f"Dossier '{dossier_id}' : {manifest['n_documents']} pièces indexées.")
        return manifest

    def list(self) -> list[dict[str, Any]]:
        """Dossiers avec, s'il existe, le résumé de leur dernière analyse (pour les cartes)."""
        summaries = []
        for path in sorted(self.root.glob("*/manifest.json")):
            m = json.loads(path.read_text(encoding="utf-8"))
            item = {k: m.get(k) for k in ("dossier_id", "name", "n_documents", "n_chunks", "by_status", "created_at")}
            item.update(self._analysis_summary(path.parent / "analysis.json"))
            summaries.append(item)
        return summaries

    @staticmethod
    def _analysis_summary(path: Path) -> dict[str, Any]:
        if not path.exists():
            return {"verdict": None, "score": None, "deadline": None, "days_left": None}
        report = json.loads(path.read_text(encoding="utf-8"))
        facts = {f["key"]: f for f in report.get("facts", [])}
        deadline_iso = (facts.get("date_limite_iso") or {}).get("value")
        try:
            days_left = (datetime.fromisoformat(deadline_iso).date() - datetime.now(UTC).date()).days
        except (TypeError, ValueError):
            days_left = None
        return {
            "verdict": report["decision"]["verdict"],
            "score": report["decision"].get("overall"),
            "deadline": (facts.get("date_limite") or {}).get("value"),
            "days_left": days_left,
            "objet": (facts.get("objet") or {}).get("value"),
        }

    def get(self, dossier_id: str) -> dict[str, Any]:
        path = self._dir(dossier_id) / "manifest.json"
        if not path.exists():
            raise DossierNotFoundError(dossier_id)
        return json.loads(path.read_text(encoding="utf-8"))

    def delete(self, dossier_id: str) -> None:
        self.get(dossier_id)
        self._engine(dossier_id).drop_collection()
        self._engines.pop(dossier_id, None)
        shutil.rmtree(self._dir(dossier_id))

    # --------------------------------------------------------------- recherche

    def search(
        self,
        dossier_id: str,
        query: str,
        *,
        top_k: int | None = None,
        doc_types: list[str] | None = None,
        mode: SearchMode = "hybrid_rerank",
    ) -> list[dict[str, Any]]:
        self.get(dossier_id)
        return self._engine(dossier_id).search(
            query, top_k=top_k or self.settings.retrieve_k, mode=mode, doc_types=doc_types
        )

    def retrieve_for_question(self, dossier_id: str, question: str, top_k: int | None = None):
        """Extraits pertinents + meilleurs extraits des Q&R et avenants, qui peuvent
        corriger le règlement : une réponse ne doit pas citer une règle déjà modifiée."""
        hits = self.search(dossier_id, question, top_k=top_k)
        if self.settings.override_k:
            seen = {h["id"] for h in hits}
            overrides = self.search(
                dossier_id, question, top_k=self.settings.override_k, doc_types=list(OVERRIDE_TYPES)
            )
            hits += [h for h in overrides if h["id"] not in seen]
        return hits

    def ask(
        self, dossier_id: str, question: str, top_k: int | None = None, model: str | None = None
    ) -> Answer:
        llm = self._llm_client(model)
        hits = self.retrieve_for_question(dossier_id, question, top_k)
        return answer_question(question, hits, llm)

    def chat(
        self,
        question: str,
        history: list[dict[str, str]] | None = None,
        *,
        dossier_id: str | None = None,
        model: str | None = None,
    ) -> Answer:
        """Assistant : résumé de l'analyse et extraits du dossier choisi, base N7, mémoire de la
        conversation."""
        history = history or []
        llm = self._llm_client(model)
        query = assistant.retrieval_query(question, history)
        hits: list[dict[str, Any]] = []
        if dossier_id:
            self.get(dossier_id)
            path = self._dir(dossier_id) / "analysis.json"
            if path.exists():
                hits += digest(json.loads(path.read_text(encoding="utf-8")))
            hits += self.retrieve_for_question(dossier_id, query, top_k=5)
        try:
            hits += self.knowledge().search(query, top_k=3)
        except Exception as exc:  # noqa: BLE001 - la base N7 est un plus, pas une condition
            logger.warning(f"Base de connaissances N7 indisponible : {exc}")
        return assistant.chat(question, history, hits, llm)

    # ------------------------------------------------------- analyse avant-vente

    def start_analysis(self, dossier_id: str, model: str | None = None) -> dict[str, Any]:
        """Lance l'analyse en arrière-plan (plusieurs minutes avec un LLM local)."""
        self.get(dossier_id)
        model_id = self.resolve_model(model) if self._llm is None else (model or "injecté")
        with self._jobs_lock:
            job = self._jobs.get(dossier_id)
            if job and job["status"] == "running":
                return dict(job)
            now = time.monotonic()
            job = {"status": "running", "step": "Démarrage", "progress": 0.0, "model": model_id, "error": None,
                   "started": now, "updated": now}
            self._jobs[dossier_id] = job
        threading.Thread(target=self._run_analysis, args=(dossier_id, model_id), daemon=True).start()
        return dict(job)

    def _run_analysis(self, dossier_id: str, model: str) -> None:
        job = self._jobs[dossier_id]

        def progress(label: str, value: float) -> None:
            job.update(step=label, progress=round(value, 2), updated=time.monotonic())

        try:
            report = run_analysis(
                dossier_id,
                chunks=self._engine(dossier_id).documents,
                manifest=self.get(dossier_id),
                retrieve=lambda q: self.retrieve_for_question(dossier_id, q, self.settings.analysis_k),
                llm_json=self._llm_client(model if self._llm is None else None, json_mode=True),
                llm_text=self._llm_client(model if self._llm is None else None),
                model=model,
                progress=progress,
                history=self.history(),
            )
            (self._dir(dossier_id) / "analysis.json").write_text(
                json.dumps(report.to_dict(), ensure_ascii=False, indent=2, default=str), encoding="utf-8"
            )
            job.update(status="done", step="Terminé", progress=1.0)
        except Exception as exc:  # noqa: BLE001 - l'erreur est rendue à l'interface
            logger.exception(f"Analyse de '{dossier_id}' en échec")
            job.update(status="error", error=str(exc))

    def analysis(self, dossier_id: str) -> dict[str, Any]:
        """État de l'analyse et, si elle existe, le dernier rapport."""
        self.get(dossier_id)
        path = self._dir(dossier_id) / "analysis.json"
        report = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        if report:  # versions précédentes de la méthodologie : seul leur nombre sert à l'interface
            report["methodology_undo"] = len(report.pop("methodology_versions", []))
        job = dict(self._jobs.get(dossier_id) or {})
        status = job.get("status") or ("done" if report else "absent")
        now = time.monotonic()
        return {
            "elapsed_s": round(now - job["started"]) if status == "running" else None,
            "idle_s": round(now - job["updated"]) if status == "running" else None,
            "status": status,
            "step": job.get("step"),
            "progress": job.get("progress", 1.0 if report else 0.0),
            "model": job.get("model") or (report or {}).get("model"),
            "error": job.get("error"),
            "report": report,
        }

    # ------------------------------------------------------------- méthodologie

    def _report_with_methodology(self, dossier_id: str) -> tuple[Path, dict[str, Any], dict[str, Any]]:
        self.get(dossier_id)
        with self._jobs_lock:
            if (self._jobs.get(dossier_id) or {}).get("status") == "running":
                raise ValueError("Analyse en cours : attendez la fin pour modifier la méthodologie.")
        path = self._dir(dossier_id) / "analysis.json"
        report = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        current = report.get("methodology") or report.pop("quote", None)  # première version : « quote »
        if not current:
            raise ValueError("Pas encore de méthodologie : lancez d'abord l'analyse du dossier.")
        return path, report, current

    @staticmethod
    def _save_report(path: Path, report: dict[str, Any]) -> None:
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    def edit_methodology(self, dossier_id: str, instruction: str, model: str | None = None) -> dict[str, Any]:
        """Modifie la méthodologie selon une demande en français ; la version précédente est gardée."""
        instruction = instruction.strip()
        if not instruction:
            raise ValueError("Demande vide.")
        with self._edit_lock:
            path, report, current = self._report_with_methodology(dossier_id)
            sources = to_sources(self.retrieve_for_question(dossier_id, instruction, top_k=4))
            llm = self._llm_client(model, json_mode=True)
            method, message = methodology.edit_methodology(current, instruction, sources, llm)
            updated = method.to_dict()
            initial = (report.get("pricing") or {}).get("total_jeh")
            if initial and updated["jeh"] != initial:
                updated["warnings"].append(
                    f"Charge de {updated['jeh']} JEH, contre {initial} JEH au chiffrage initial : "
                    "le prix et l'équipe de la section Chiffrage ne tiennent pas compte de cette modification."
                )
            versions = report.setdefault("methodology_versions", [])
            versions.append(current)
            del versions[: -methodology.MAX_VERSIONS]
            report["methodology"] = updated
            now = datetime.now(UTC).isoformat()
            report.setdefault("methodology_chat", []).extend([
                {"role": "user", "text": instruction, "at": now},
                {"role": "assistant", "text": message, "at": now, "model": model or self.settings.llm_model},
            ])
            self._save_report(path, report)
        return {"methodology": updated, "message": message}

    def undo_methodology(self, dossier_id: str) -> dict[str, Any]:
        """Revient à la version précédente de la méthodologie."""
        with self._edit_lock:
            path, report, _current = self._report_with_methodology(dossier_id)
            versions = report.get("methodology_versions") or []
            if not versions:
                raise ValueError("Aucune modification à annuler.")
            report["methodology"] = versions.pop()
            report.setdefault("methodology_chat", []).append(
                {"role": "assistant", "text": "Dernière modification annulée.", "at": datetime.now(UTC).isoformat()}
            )
            self._save_report(path, report)
        return {"methodology": report["methodology"], "message": "Dernière modification annulée."}

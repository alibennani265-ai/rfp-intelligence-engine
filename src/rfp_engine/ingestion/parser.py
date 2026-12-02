"""Interface historique « un PDF → liste d'exigences », conservée pour l'évaluation.

La lecture et le découpage sont délégués à `loaders` et `chunking`, partagés avec
l'ingestion de dossiers complets.
"""

from pathlib import Path
from typing import Any

from loguru import logger
from pydantic import BaseModel, Field

from rfp_engine.ingestion.chunking import chunk_pages
from rfp_engine.ingestion.loaders import load_pdf


class RFPRequirement(BaseModel):
    requirement_id: str
    section: str
    text: str
    metadata: dict[str, Any] = Field(default_factory=dict)


def _page_tag(start: int, end: int) -> str:
    return f"Page {start}" if start == end else f"Pages {start}-{end}"


class RFPParser:
    """Découpe un PDF d'appel d'offres (CCTP, CCAP, RC, AE) en blocs paginés."""

    def __init__(
        self,
        file_path: str,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
    ) -> None:
        self.file_path = Path(file_path)
        self.custom_chunk_size = chunk_size
        self.custom_chunk_overlap = chunk_overlap
        if not self.file_path.exists():
            raise FileNotFoundError(f"Fichier non trouvé : {file_path}")

    def parse(self) -> list[RFPRequirement]:
        document = load_pdf(self.file_path, ocr=False)
        if not document.pages:
            logger.warning(f"Aucun texte extractible dans {self.file_path.name} (PDF scanné ?).")
            return []
        chunks = chunk_pages(
            document.pages,
            id_prefix="RFP",
            chunk_size=self.custom_chunk_size,
            chunk_overlap=self.custom_chunk_overlap,
        )
        requirements = [
            RFPRequirement(
                requirement_id=f"RFP-{idx:03d}",
                section=f"{_page_tag(c.page_start, c.page_end)} | {c.section}",
                text=c.text,
                metadata={
                    "source_file": self.file_path.name,
                    "page_start": c.page_start,
                    "page_end": c.page_end,
                },
            )
            for idx, c in enumerate(chunks, start=1)
        ]
        logger.info(f"Parsing terminé : {len(requirements)} blocs.")
        return requirements

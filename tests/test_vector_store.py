import pytest
from qdrant_client import QdrantClient

from rfp_engine.retrieval.vector_store import HybridSearchEngine
from tests.fakes import FakeEncoder, FakeReranker

DOCS = [
    {"id": "mmi/rc#001", "text": "Valeur technique 80 %, prix 20 % pour le lot scénographie.",
     "metadata": {"doc_type": "rc"}},
    {"id": "mmi/qr#001", "text": "Réponse : pour le lot 2, valeur technique 60 % et prix 40 %.",
     "metadata": {"doc_type": "qa"}},
    {"id": "mmi/ccp#001", "text": "Le titulaire peut sous-traiter une partie de l'exécution.",
     "metadata": {"doc_type": "ccp"}},
    {"id": "mmi/ccp#002", "text": "Les pénalités de retard sont fixées à 1/1000 par jour.",
     "metadata": {"doc_type": "ccp"}},
]

# Avec 4 blocs, un mot présent dans la moitié d'entre eux a un IDF BM25 nul : des blocs
# neutres donnent au corpus de test une taille réaliste.
FILLER = [
    {"id": f"annexe#{i:03d}", "text": f"Plan du bâtiment, salle {i}, surface et accès PMR.",
     "metadata": {"doc_type": "annex"}}
    for i in range(12)
]


def make_engine(name: str = "test", client: QdrantClient | None = None) -> HybridSearchEngine:
    return HybridSearchEngine(
        collection_name=name,
        db_path=":memory:",
        encoder=FakeEncoder(),
        reranker=FakeReranker(),
        client=client,
    )


@pytest.mark.parametrize("mode", ["dense", "bm25", "hybrid", "hybrid_rerank"])
def test_every_mode_finds_the_relevant_block(mode):
    engine = make_engine()
    engine.index_documents(DOCS + FILLER)
    hits = engine.search("pénalités de retard par jour", top_k=2, mode=mode)
    assert hits[0]["id"] == "mmi/ccp#002"


def test_reindexing_replaces_instead_of_duplicating():
    engine = make_engine()
    engine.index_documents(DOCS + FILLER)
    engine.index_documents([{**DOCS[0], "text": "Valeur technique 70 %, prix 30 %."}])
    assert engine.count() == len(DOCS + FILLER)
    assert engine.client.count(engine.collection_name).count == len(DOCS + FILLER)
    assert engine.search("valeur technique prix", top_k=5, mode="bm25")[0]["text"].startswith(
        "Valeur technique 70"
    )


def test_same_local_number_in_two_pieces_does_not_collide():
    engine = make_engine()
    engine.index_documents(
        [{"id": "rc#001", "text": "Date limite de remise : 15 décembre."},
         {"id": "ccap#001", "text": "Délai global de paiement : 30 jours."}]
    )
    assert engine.count() == 2


def test_doc_type_filter_applies_to_every_mode():
    engine = make_engine()
    engine.index_documents(DOCS + FILLER)
    for mode in ("dense", "bm25", "hybrid", "hybrid_rerank"):
        hits = engine.search("valeur technique prix", top_k=5, mode=mode, doc_types=["qa"])
        assert hits and {h["metadata"]["doc_type"] for h in hits} == {"qa"}


def test_contextual_text_is_indexed_but_raw_text_is_returned():
    engine = make_engine()
    engine.index_documents(
        [{"id": "a", "text": "Fixé à soixante jours.", "embed_text": "[RC — validité des offres]\nFixé à soixante jours."},
         {"id": "b", "text": "Le marché comporte une tranche ferme."}, *FILLER]
    )
    hit = engine.search("validité des offres", top_k=1, mode="bm25")[0]
    assert hit["id"] == "a" and hit["text"] == "Fixé à soixante jours."


def test_reopening_a_collection_reloads_every_block():
    client = QdrantClient(":memory:")
    first = make_engine("big", client)
    first.index_documents([{"id": f"d#{i:03d}", "text": f"Bloc numéro {i} du dossier."} for i in range(600)])
    reopened = make_engine("big", client)
    assert reopened.count() == 600  # au-delà d'une page de scroll


def test_drop_collection():
    engine = make_engine()
    engine.index_documents(DOCS + FILLER)
    engine.drop_collection()
    assert engine.count() == 0 and not engine.client.collection_exists("test")
    assert engine.search("prix") == []


def test_concurrent_engines_share_one_local_client(tmp_path):
    import threading

    path = str(tmp_path / "qdrant")
    clients = []

    def open_engine():
        engine = HybridSearchEngine(collection_name="c", db_path=path, encoder=FakeEncoder(), use_reranker=False)
        clients.append(engine.client)

    threads = [threading.Thread(target=open_engine) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(clients) == 4 and len({id(c) for c in clients}) == 1

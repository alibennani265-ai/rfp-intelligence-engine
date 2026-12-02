from rfp_engine.ingestion.chunking import chunk_pages
from rfp_engine.ingestion.loaders import Page


def test_chunks_track_pages_and_sections():
    pages = [
        Page(1, "ARTICLE 1 - OBJET\n" + "Le marché porte sur une étude hydraulique. " * 12),
        Page(2, "ARTICLE 2 - DÉLAIS\n" + "La tranche ferme dure huit semaines au maximum. " * 12),
    ]
    chunks = chunk_pages(pages, id_prefix="dampierre/rc")
    assert chunks[0].chunk_id == "dampierre/rc#001"
    assert len({c.chunk_id for c in chunks}) == len(chunks)
    assert chunks[0].page_start == 1 and chunks[-1].page_end == 2
    assert any(c.section.startswith("ARTICLE 2") for c in chunks)


def test_sheet_label_is_used_as_section():
    chunks = chunk_pages([Page(1, "Total HT | 12500\nTVA | 2500", label="Prix")], id_prefix="x")
    assert chunks[0].section == "Prix"
    assert chunks[0].page_label == "p. 1"


def test_empty_input_gives_no_chunk():
    assert chunk_pages([Page(1, "   ")], id_prefix="x") == []

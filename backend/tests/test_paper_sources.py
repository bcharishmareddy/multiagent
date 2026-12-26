"""Phase 2 tests: paper API parsers, retry/cache, deduplication, ranking, partial failures."""

from __future__ import annotations

import httpx
import pytest

from app.db import init_db
from app.models.state import PaperRecord
from app.tools.arxiv_tool import parse_arxiv_feed
from app.tools.dedup import (
    deduplicate_papers,
    normalize_doi,
    normalize_title,
    rank_and_trim_papers,
    search_all_sources,
)
from app.tools.http_client import cached_get
from app.tools.openalex_tool import parse_openalex_response, reconstruct_abstract
from app.tools.pubmed_tool import parse_pubmed_xml
from app.tools.semantic_scholar_tool import parse_semantic_scholar_response


SAMPLE_ARXIV_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2301.12345v1</id>
    <published>2023-01-28T10:00:00Z</published>
    <title>Deep Learning for Plant Leaf Disease Detection</title>
    <summary>We propose a CNN model achieving high accuracy on plant leaf images.</summary>
    <author><name>Alice Smith</name></author>
    <author><name>Bob Lee</name></author>
    <arxiv:doi>10.1000/plant.2023.01</arxiv:doi>
    <link title="pdf" href="http://arxiv.org/pdf/2301.12345v1" type="application/pdf"/>
  </entry>
</feed>
"""

SAMPLE_PUBMED_XML = """<?xml version="1.0" ?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <PMID>38123456</PMID>
      <Article>
        <Journal>
          <Title>Computers and Electronics in Agriculture</Title>
          <JournalIssue><PubDate><Year>2024</Year></PubDate></JournalIssue>
        </Journal>
        <ArticleTitle>Automated Tomato Leaf Disease Classification via Vision Transformers</ArticleTitle>
        <Abstract>
          <AbstractText>Vision transformers improve robustness in field leaf disease imaging.</AbstractText>
        </Abstract>
        <AuthorList>
          <Author><ForeName>Priya</ForeName><LastName>Nair</LastName></Author>
        </AuthorList>
      </Article>
    </MedlineCitation>
    <PubmedData>
      <ArticleIdList>
        <ArticleId IdType="doi">10.1016/j.compag.2024.01</ArticleId>
        <ArticleId IdType="pmc">PMC10999999</ArticleId>
      </ArticleIdList>
    </PubmedData>
  </PubmedArticle>
</PubmedArticleSet>
"""


def test_parsers_extract_expected_metadata():
    arxiv_papers = parse_arxiv_feed(SAMPLE_ARXIV_XML)
    assert len(arxiv_papers) == 1
    assert arxiv_papers[0].doi == "10.1000/plant.2023.01"
    assert arxiv_papers[0].authors == ["Alice Smith", "Bob Lee"]
    assert arxiv_papers[0].is_open_access is True
    assert arxiv_papers[0].pdf_url == "http://arxiv.org/pdf/2301.12345v1"

    pubmed_papers = parse_pubmed_xml(SAMPLE_PUBMED_XML)
    assert len(pubmed_papers) == 1
    assert pubmed_papers[0].year == 2024
    assert pubmed_papers[0].authors == ["Priya Nair"]
    assert pubmed_papers[0].pdf_url == "https://pmc.ncbi.nlm.nih.gov/articles/PMC10999999/pdf/"
    assert pubmed_papers[0].is_open_access is True

    abstract = reconstruct_abstract({"Plant": [0], "disease": [1], "detection": [2], "works": [3]})
    assert abstract == "Plant disease detection works"

    oa_papers = parse_openalex_response(
        {
            "results": [
                {
                    "display_name": "LeafNet Study",
                    "publication_year": 2022,
                    "doi": "https://doi.org/10.5555/leafnet",
                    "open_access": {"is_oa": True},
                    "best_oa_location": {"pdf_url": "https://example.org/leafnet.pdf"},
                    "primary_location": {"source": {"display_name": "Plant Methods"}},
                    "authorships": [{"author": {"display_name": "Carlos Ruiz"}}],
                    "abstract_inverted_index": {"Leaf": [0], "study.": [1]},
                }
            ]
        }
    )
    assert len(oa_papers) == 1
    assert oa_papers[0].doi == "10.5555/leafnet"
    assert oa_papers[0].venue == "Plant Methods"
    assert oa_papers[0].abstract == "Leaf study."

    s2_papers = parse_semantic_scholar_response(
        {
            "data": [
                {
                    "title": "Closed Access Paper",
                    "year": 2021,
                    "venue": "Journal X",
                    "externalIds": {"DOI": "10.9999/closed"},
                    "url": "https://www.semanticscholar.org/paper/xyz",
                    "abstract": "Abstract text",
                    "isOpenAccess": False,
                    "openAccessPdf": {"url": "https://example.org/should-not-use.pdf"},
                    "authors": [{"name": "Dan Kim"}],
                }
            ]
        }
    )
    assert len(s2_papers) == 1
    assert s2_papers[0].is_open_access is False
    assert s2_papers[0].pdf_url is None


def test_deduplication_merges_by_doi_and_normalized_title():
    assert normalize_doi("https://doi.org/10.1000/ABC ") == "10.1000/abc"
    assert normalize_title("Deep Learning: Plant-Leaf Disease!") == "deep learning plant leaf disease"

    p1 = PaperRecord(
        title="Deep Learning for Plant Disease Detection",
        doi="https://doi.org/10.1000/Plant.1",
        abstract="",
        source="semantic_scholar",
    )
    p2 = PaperRecord(
        title="Deep Learning for Plant Disease Detection.",
        doi="10.1000/plant.1",
        abstract="Detailed abstract about CNN classifiers on leaf images.",
        pdf_url="https://arxiv.org/pdf/2401.00001",
        is_open_access=True,
        venue="arXiv",
        source="arxiv",
    )
    p3 = PaperRecord(
        title="deep learning for plant disease detection",
        doi=None,
        venue="Plant AI Journal",
        year=2024,
        source="openalex",
    )
    p4 = PaperRecord(
        title="Completely Unrelated Quantum Gravity Paper",
        doi="10.2000/quantum",
        abstract="Black holes and quantum fields.",
        source="arxiv",
    )

    unique = deduplicate_papers([p1, p2, p3, p4])
    assert len(unique) == 2
    plant = next(p for p in unique if "Plant" in p.title)
    assert "Detailed abstract" in plant.abstract
    assert plant.pdf_url == "https://arxiv.org/pdf/2401.00001"
    assert plant.year == 2024

    ranked = rank_and_trim_papers(unique, topic="deep learning plant disease leaf images", max_papers=10)
    assert ranked[0].paper_id == "P1"
    assert "Plant" in ranked[0].title
    assert ranked[0].relevance_score > ranked[1].relevance_score


@pytest.mark.asyncio
async def test_http_client_retries_429_and_uses_cache(tmp_path):
    db_file = tmp_path / "cache.db"
    init_db(db_file)

    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(200, json={"ok": True, "url": str(request.url)})

    transport = httpx.MockTransport(handler)
    first = await cached_get(
        source="openalex",
        url="https://api.openalex.org/works",
        params={"search": "plant disease"},
        min_interval=0.0,
        db_path=db_file,
        transport=transport,
    )
    assert first["ok"] is True
    assert calls["count"] == 2  # 1 failed with 429 + 1 succeeded

    # Second identical call must hit SQLite cache and NOT make a new HTTP request.
    second = await cached_get(
        source="openalex",
        url="https://api.openalex.org/works",
        params={"search": "plant disease"},
        min_interval=0.0,
        db_path=db_file,
        transport=transport,
    )
    assert second == first
    assert calls["count"] == 2


@pytest.mark.asyncio
async def test_search_all_sources_handles_partial_failure_and_few_papers_warning(tmp_path):
    db_file = tmp_path / "partial.db"
    init_db(db_file)

    async def ok_source(query, max_results=10, **_kw):
        return [
            PaperRecord(
                title=f"Leaf Disease CNN Study ({query})",
                doi="10.1111/cnn.1",
                abstract="Convolutional neural networks detect plant leaf diseases.",
                source="arxiv",
                year=2024,
            )
        ]

    async def failing_source(query, max_results=10, **_kw):
        raise RuntimeError("Upstream 503 Service Unavailable")

    papers, counts, warnings = await search_all_sources(
        topic="plant disease leaf images",
        queries=["plant leaf disease cnn"],
        db_path=db_file,
        source_runners={"arxiv": ok_source, "semantic_scholar": failing_source},
    )

    assert len(papers) == 1
    assert papers[0].paper_id == "P1"
    assert counts["arxiv"] == 1
    assert counts["semantic_scholar"] == 0
    assert any("semantic_scholar failed" in w for w in warnings)
    assert any("Only 1 unique real papers" in w for w in warnings)

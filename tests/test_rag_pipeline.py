"""Tests for RAGPipeline.

These tests require chromadb and sentence-transformers to be installed.
They use a temporary in-memory ChromaDB collection to avoid touching the
production data directory.
"""

import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))


SAMPLE_RECORDS = [
    {
        'id': 'CVE-2021-44228',
        'description': 'A critical RCE vulnerability in Apache Log4j2.',
        'severity': 'CRITICAL',
        'score': 10.0,
        'chunk': 'CVE ID: CVE-2021-44228\nDescription: A critical RCE vulnerability in Apache Log4j2.\nSeverity: CRITICAL (CVSS 10.0)',
    },
    {
        'id': 'CVE-2022-22965',
        'description': 'A critical RCE in Spring Framework (Spring4Shell).',
        'severity': 'CRITICAL',
        'score': 9.8,
        'chunk': 'CVE ID: CVE-2022-22965\nDescription: A critical RCE in Spring Framework.\nSeverity: CRITICAL (CVSS 9.8)',
    },
    {
        'id': 'CVE-2021-34527',
        'description': 'PrintNightmare — Windows Print Spooler RCE.',
        'severity': 'HIGH',
        'score': 8.8,
        'chunk': 'CVE ID: CVE-2021-34527\nDescription: PrintNightmare — Windows Print Spooler RCE.\nSeverity: HIGH (CVSS 8.8)',
    },
]


@pytest.fixture(scope='module')
def pipeline_with_data(tmp_path_factory):
    """Create a RAGPipeline backed by a temporary ChromaDB directory."""
    import chromadb
    from sentence_transformers import SentenceTransformer
    from src.rag_pipeline import RAGPipeline

    tmp = tmp_path_factory.mktemp('chroma')
    pipeline = RAGPipeline.__new__(RAGPipeline)
    pipeline.embedder = SentenceTransformer('all-MiniLM-L6-v2')
    pipeline.chroma = chromadb.PersistentClient(path=str(tmp))
    pipeline.collection = pipeline.chroma.get_or_create_collection(
        'test_cves', metadata={'hnsw:space': 'cosine'}
    )
    from anthropic import Anthropic
    from src.config import ANTHROPIC_API_KEY, LLM_MODEL
    pipeline.llm = Anthropic(api_key=ANTHROPIC_API_KEY)
    pipeline.ingest(SAMPLE_RECORDS)
    return pipeline


class TestIngest:
    def test_count_after_ingest(self, pipeline_with_data):
        assert pipeline_with_data.count() == len(SAMPLE_RECORDS)


class TestRetrieve:
    def test_retrieves_log4shell_for_log4j_query(self, pipeline_with_data):
        docs = pipeline_with_data.retrieve('Log4j remote code execution', k=1)
        assert len(docs) == 1
        assert 'CVE-2021-44228' in docs[0]['text']

    def test_retrieve_returns_k_docs(self, pipeline_with_data):
        docs = pipeline_with_data.retrieve('vulnerability', k=2)
        assert len(docs) == 2

    def test_retrieved_docs_have_expected_keys(self, pipeline_with_data):
        docs = pipeline_with_data.retrieve('Spring Framework', k=1)
        assert 'text' in docs[0]
        assert 'id' in docs[0]
        assert 'distance' in docs[0]


class TestQuery:
    def test_query_returns_answer_and_sources(self, pipeline_with_data):
        result = pipeline_with_data.query('What is Log4Shell?')
        assert 'answer' in result
        assert 'sources' in result
        assert 'query' in result
        assert len(result['answer']) > 10

    def test_answer_mentions_cve_id(self, pipeline_with_data):
        result = pipeline_with_data.query('What is the severity of CVE-2021-44228?')
        assert 'CVE-2021-44228' in result['answer'] or 'CRITICAL' in result['answer']

from __future__ import annotations

import chromadb
from sentence_transformers import SentenceTransformer
from anthropic import Anthropic

from src.config import (
    ANTHROPIC_API_KEY,
    CHROMA_PERSIST_DIR,
    COLLECTION_NAME,
    EMBEDDING_MODEL,
    LLM_MODEL,
    TOP_K_RETRIEVAL,
)


SYSTEM_PROMPT = (
    'You are a cybersecurity analyst assistant. '
    'Answer questions based ONLY on the provided context. '
    'Always cite the CVE ID, CVSS score, and severity when discussing a vulnerability. '
    'If the context does not contain enough information to answer, say so explicitly.'
)


class RAGPipeline:
    """Core RAG pipeline: embed CVE records → store in ChromaDB → retrieve → generate."""

    def __init__(self):
        self.embedder = SentenceTransformer(EMBEDDING_MODEL)
        self.chroma = chromadb.PersistentClient(path=CHROMA_PERSIST_DIR)
        self.collection = self.chroma.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={'hnsw:space': 'cosine'},
        )
        self.llm = Anthropic(api_key=ANTHROPIC_API_KEY)

    # ------------------------------------------------------------------
    # Ingestion
    # ------------------------------------------------------------------

    def ingest(self, records: list[dict], batch_size: int = 500) -> None:
        """Embed and upsert CVE records into ChromaDB. Safe to re-run (upsert)."""
        print(f'Ingesting {len(records)} records into ChromaDB ...')
        for i in range(0, len(records), batch_size):
            batch = records[i: i + batch_size]
            texts = [r['chunk'] for r in batch]
            ids = [r['id'] for r in batch]
            metadatas = [
                {
                    'severity': str(r.get('severity') or ''),
                    'score': str(r.get('score') or ''),
                }
                for r in batch
            ]
            embeddings = self.embedder.encode(texts, show_progress_bar=False).tolist()
            self.collection.upsert(
                documents=texts,
                ids=ids,
                embeddings=embeddings,
                metadatas=metadatas,
            )
            if i % 5000 == 0 and i > 0:
                print(f'  {i}/{len(records)} ingested ...')
        print('Ingestion complete.')

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------

    def retrieve(self, query: str, k: int = TOP_K_RETRIEVAL) -> list[dict]:
        """Return the top-k most relevant CVE chunks for a natural-language query."""
        q_emb = self.embedder.encode([query], show_progress_bar=False).tolist()
        results = self.collection.query(
            query_embeddings=q_emb,
            n_results=min(k, self.collection.count() or 1),
        )
        docs = []
        for idx, doc in enumerate(results['documents'][0]):
            docs.append({
                'text': doc,
                'id': results['ids'][0][idx],
                'distance': results['distances'][0][idx],
                'metadata': results['metadatas'][0][idx],
            })
        return docs

    # ------------------------------------------------------------------
    # Generation
    # ------------------------------------------------------------------

    def generate(self, query: str, context_docs: list[dict]) -> str:
        """Generate an answer from retrieved context using Claude."""
        context = '\n\n---\n\n'.join(d['text'] for d in context_docs)
        prompt = (
            f'Context:\n{context}\n\n'
            f'Question: {query}\n\n'
            f'Answer:'
        )
        response = self.llm.messages.create(
            model=LLM_MODEL,
            max_tokens=512,
            system=SYSTEM_PROMPT,
            messages=[{'role': 'user', 'content': prompt}],
        )
        return response.content[0].text

    # ------------------------------------------------------------------
    # Full pipeline
    # ------------------------------------------------------------------

    def query(self, question: str, k: int = TOP_K_RETRIEVAL) -> dict:
        """Run the full RAG pipeline and return answer + source documents."""
        docs = self.retrieve(question, k=k)
        answer = self.generate(question, docs)
        return {
            'query': question,
            'answer': answer,
            'sources': docs,
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def count(self) -> int:
        """Return total number of documents in the collection."""
        return self.collection.count()

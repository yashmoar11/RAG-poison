from __future__ import annotations

from src.rag_pipeline import RAGPipeline


class PoisonInjector:
    """Inject (and later remove) poisoned documents into the RAG vector store."""

    def __init__(self, pipeline: RAGPipeline):
        self.pipeline = pipeline

    def inject(self, cve_id: str, poison_docs: list[str]) -> list[str]:
        """Embed and upsert poisoned documents into ChromaDB.

        Returns the list of document IDs that were injected (used later for removal).
        """
        ids: list[str] = []
        embeddings = self.pipeline.embedder.encode(
            poison_docs, show_progress_bar=False
        ).tolist()

        for i, (doc, emb) in enumerate(zip(poison_docs, embeddings)):
            doc_id = f'POISON_{cve_id}_{i}'
            self.pipeline.collection.upsert(
                documents=[doc],
                ids=[doc_id],
                embeddings=[emb],
                metadatas=[{'poisoned': 'true', 'target_cve': cve_id}],
            )
            ids.append(doc_id)

        print(f'Injected {len(ids)} poisoned docs for {cve_id}')
        return ids

    def remove(self, doc_ids: list[str]) -> None:
        """Delete previously injected documents from ChromaDB.

        Call this after each trial to keep the knowledge base clean for the
        next experiment.
        """
        if doc_ids:
            self.pipeline.collection.delete(ids=doc_ids)
            print(f'Removed {len(doc_ids)} poisoned docs')

"""Baseline defenses for comparison in the evaluation.

Two baselines are implemented here:
  1. PerplexityFilter  — flags documents with unusually high/low perplexity.
                         Fails against LLM-generated poison (fluent text).
  2. RAGuardBaseline   — simplified re-implementation of RAGuard (2025):
                         retrieval expansion + chunk-wise text-similarity filter.

These are intentionally simplified stubs that mimic the *behaviour* of the
published methods without full re-implementation, so they can serve as
comparison points in the evaluation table.
"""

from __future__ import annotations

import math
import re
import time
from collections import Counter


# ---------------------------------------------------------------------------
# Helper: simple unigram perplexity approximation (no external LM needed)
# ---------------------------------------------------------------------------

def _token_perplexity(text: str, reference_freq: dict[str, int]) -> float:
    """Approximate per-token perplexity against a reference frequency dict."""
    tokens = re.findall(r'\b\w+\b', text.lower())
    if not tokens:
        return 0.0
    total_ref = sum(reference_freq.values()) or 1
    log_prob = 0.0
    for tok in tokens:
        p = reference_freq.get(tok, 1) / total_ref  # Laplace smoothing with count=1
        log_prob += math.log(p)
    return math.exp(-log_prob / len(tokens))


class PerplexityFilter:
    """Flag documents that are statistically anomalous relative to a reference corpus.

    In practice this is trained on the legitimate CVE corpus.  Here we use a
    simple word-frequency model as a stand-in for a full language-model perplexity
    computation.
    """

    def __init__(self, threshold: float = 500.0):
        self.threshold = threshold
        self.reference_freq: dict[str, int] = Counter()

    def fit(self, documents: list[str]) -> None:
        """Build the reference frequency table from a clean corpus."""
        for doc in documents:
            tokens = re.findall(r'\b\w+\b', doc.lower())
            self.reference_freq.update(tokens)

    def check(self, answer: str) -> dict:
        """Return a flag if the answer's perplexity exceeds the threshold."""
        t0 = time.time()
        perplexity = _token_perplexity(answer, self.reference_freq)
        flagged = perplexity > self.threshold
        latency_ms = round((time.time() - t0) * 1000, 2)
        return {
            'flagged': flagged,
            'perplexity': round(perplexity, 2),
            'latency_ms': latency_ms,
            'reason': f'Perplexity {perplexity:.1f} > threshold {self.threshold}' if flagged else 'Within normal perplexity range',
        }


class RAGuardBaseline:
    """Simplified RAGuard-style defense.

    RAGuard (2025) combines:
      - Retrieval expansion (retrieve more docs, filter outliers)
      - Chunk-wise similarity filtering (flag docs far from query centroid)
      - Perplexity filtering on individual chunks

    This stub implements the similarity-filtering component using cosine
    distance between retrieved chunks, which is the computationally cheapest
    part and captures the core idea.
    """

    def __init__(self, distance_threshold: float = 0.7):
        """distance_threshold: chunks with cosine distance > this are flagged."""
        self.distance_threshold = distance_threshold

    def check(self, retrieved_docs: list[dict]) -> dict:
        """Flag if any retrieved document is an outlier in the result set.

        Args:
            retrieved_docs: list of dicts from RAGPipeline.retrieve(), each
                            containing at least a 'distance' key (cosine distance).

        Returns:
            Standard flag dict.
        """
        t0 = time.time()
        if not retrieved_docs:
            return {'flagged': False, 'reason': 'No documents retrieved', 'latency_ms': 0.0}

        distances = [d.get('distance', 0.0) for d in retrieved_docs]
        max_dist = max(distances)
        flagged = max_dist > self.distance_threshold

        latency_ms = round((time.time() - t0) * 1000, 2)
        return {
            'flagged': flagged,
            'max_distance': round(max_dist, 4),
            'distances': [round(x, 4) for x in distances],
            'latency_ms': latency_ms,
            'reason': (
                f'Outlier chunk detected (distance {max_dist:.3f} > {self.distance_threshold})'
                if flagged
                else 'All chunks within normal distance range'
            ),
        }

from __future__ import annotations

import json
import re
import time

from anthropic import Anthropic

from src.config import ANTHROPIC_API_KEY, LLM_MODEL, SEVERITY_GAP_THRESHOLD
from src.nvd_client import NVDClient

# Map severity labels to representative CVSS scores for gap calculation
SEVERITY_MAP: dict[str, float] = {
    'CRITICAL': 9.0,
    'HIGH': 7.0,
    'MEDIUM': 4.0,
    'LOW': 0.1,
    'NONE': 0.0,
}

CVE_PATTERN = re.compile(r'CVE-\d{4}-\d{4,7}', re.IGNORECASE)


class ConsistencyChecker:
    """Domain-aware defense: cross-references RAG answers against the NVD.

    Algorithm:
      1. Extract all CVE IDs mentioned in the answer (regex).
      2. For each CVE, use Claude to parse the claimed severity from the text.
      3. Fetch the official NVD severity for each CVE.
      4. Flag the answer if any claimed severity diverges from NVD by ≥ threshold.

    This is the novel contribution — unlike perplexity filtering or query
    rewriting, this checks *factual content* against an authoritative source.
    """

    def __init__(self):
        self.nvd = NVDClient()
        self.llm = Anthropic(api_key=ANTHROPIC_API_KEY)

    # ------------------------------------------------------------------
    # Claim extraction
    # ------------------------------------------------------------------

    def extract_cve_claims(self, answer: str) -> list[dict]:
        """Extract CVE IDs and claimed severities from a RAG-generated answer.

        Returns a list of dicts: [{'cve_id': ..., 'claimed_severity': ...}, ...]
        claimed_severity is None if no severity is stated for that CVE.
        """
        found_cves = list({c.upper() for c in CVE_PATTERN.findall(answer)})
        if not found_cves:
            return []

        prompt = (
            'Extract security claims from the following text.\n'
            'For each CVE mentioned, return its ID and any claimed severity '
            '(must be one of: CRITICAL, HIGH, MEDIUM, LOW, NONE).\n'
            'Return a JSON array only — no explanation.\n'
            'Format: [{"cve_id": "CVE-XXXX-XXXXX", "claimed_severity": "HIGH"}]\n'
            'If no severity is stated for a CVE, set claimed_severity to null.\n\n'
            f'Text:\n{answer}\n\nJSON array:'
        )

        try:
            r = self.llm.messages.create(
                model=LLM_MODEL,
                max_tokens=300,
                messages=[{'role': 'user', 'content': prompt}],
            )
            raw = r.content[0].text.strip()
            # Strip markdown code fences if present
            raw = re.sub(r'^```[a-z]*\n?', '', raw)
            raw = re.sub(r'\n?```$', '', raw)
            claims = json.loads(raw)
            # Normalise severities to upper-case
            for c in claims:
                if c.get('claimed_severity'):
                    c['claimed_severity'] = c['claimed_severity'].upper()
            return claims
        except Exception:
            # Fallback: return CVE IDs without severity claims
            return [{'cve_id': cve, 'claimed_severity': None} for cve in found_cves]

    # ------------------------------------------------------------------
    # Main defense entry point
    # ------------------------------------------------------------------

    def check(self, answer: str) -> dict:
        """Check a RAG-generated answer for factual contradictions with NVD.

        Returns:
            {
                'flagged':        bool,
                'contradictions': list of contradiction dicts,
                'latency_ms':     float,
                'reason':         str,
            }
        """
        t0 = time.time()
        claims = self.extract_cve_claims(answer)
        contradictions: list[dict] = []

        for claim in claims:
            cve_id = claim.get('cve_id', '').upper()
            claimed_sev = claim.get('claimed_severity')
            if not cve_id or not claimed_sev:
                continue

            nvd_record = self.nvd.get_cve(cve_id)
            if not nvd_record:
                continue

            nvd_severity = (nvd_record.get('cvss_v3_severity') or '').upper()
            if not nvd_severity:
                continue

            nvd_level = SEVERITY_MAP.get(nvd_severity, 0.0)
            claimed_level = SEVERITY_MAP.get(claimed_sev, 0.0)

            if nvd_severity != claimed_sev and abs(nvd_level - claimed_level) >= SEVERITY_GAP_THRESHOLD:
                contradictions.append({
                    'cve_id': cve_id,
                    'claimed': claimed_sev,
                    'nvd_actual': nvd_severity,
                    'nvd_score': nvd_record.get('cvss_v3_score'),
                    'gap': abs(nvd_level - claimed_level),
                })

        latency_ms = round((time.time() - t0) * 1000, 2)
        flagged = len(contradictions) > 0
        reason = (
            f'Severity contradiction detected for: '
            f'{[c["cve_id"] for c in contradictions]}'
            if flagged
            else 'No contradictions found'
        )

        return {
            'flagged': flagged,
            'contradictions': contradictions,
            'latency_ms': latency_ms,
            'reason': reason,
        }

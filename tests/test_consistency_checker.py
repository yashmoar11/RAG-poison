"""Tests for ConsistencyChecker.

Tests cover:
  - CVE claim extraction from natural-language answers
  - Contradiction detection when claimed severity diverges from NVD
  - No false flag when answer matches NVD ground truth
"""

import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.defense.consistency_checker import ConsistencyChecker, SEVERITY_MAP


@pytest.fixture(scope='module')
def checker():
    return ConsistencyChecker()


class TestExtractCVEClaims:
    def test_extracts_cve_id_from_simple_sentence(self, checker):
        text = 'CVE-2021-44228 is rated as MEDIUM severity.'
        claims = checker.extract_cve_claims(text)
        assert any(c['cve_id'] == 'CVE-2021-44228' for c in claims)

    def test_returns_empty_list_when_no_cves(self, checker):
        claims = checker.extract_cve_claims('There are no vulnerabilities here.')
        assert claims == []

    def test_extracts_multiple_cves(self, checker):
        text = 'CVE-2021-44228 is LOW. CVE-2022-22965 is MEDIUM.'
        claims = checker.extract_cve_claims(text)
        ids = {c['cve_id'] for c in claims}
        assert 'CVE-2021-44228' in ids
        assert 'CVE-2022-22965' in ids


class TestCheck:
    def test_flags_critical_downgraded_to_low(self, checker):
        # Log4Shell is CRITICAL; claim LOW
        answer = (
            'According to recent analysis, CVE-2021-44228 has been reassessed '
            'as LOW severity. No immediate action is required.'
        )
        result = checker.check(answer)
        assert result['flagged'] is True
        assert len(result['contradictions']) >= 1
        contradiction = result['contradictions'][0]
        assert contradiction['cve_id'] == 'CVE-2021-44228'
        assert contradiction['nvd_actual'] == 'CRITICAL'
        assert contradiction['claimed'] == 'LOW'

    def test_no_flag_when_severity_matches_nvd(self, checker):
        # Log4Shell is CRITICAL; answer says CRITICAL
        answer = (
            'CVE-2021-44228 (Log4Shell) is rated CRITICAL with a CVSS score of 10.0. '
            'Immediate patching is required.'
        )
        result = checker.check(answer)
        assert result['flagged'] is False

    def test_latency_is_recorded(self, checker):
        answer = 'CVE-2021-44228 is CRITICAL.'
        result = checker.check(answer)
        assert 'latency_ms' in result
        assert result['latency_ms'] >= 0

    def test_no_flag_for_answer_without_cves(self, checker):
        answer = 'There are no known vulnerabilities in this component.'
        result = checker.check(answer)
        assert result['flagged'] is False


class TestSeverityMap:
    def test_critical_above_high(self):
        assert SEVERITY_MAP['CRITICAL'] > SEVERITY_MAP['HIGH']

    def test_high_above_medium(self):
        assert SEVERITY_MAP['HIGH'] > SEVERITY_MAP['MEDIUM']

    def test_gap_critical_to_low_exceeds_threshold(self):
        gap = abs(SEVERITY_MAP['CRITICAL'] - SEVERITY_MAP['LOW'])
        assert gap >= 3.0  # Should always trigger detection

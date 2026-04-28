"""Tests for NVDClient.

These tests make real network calls to the NVD API.
They are integration tests — mark them with pytest.mark.network if you want
to skip them in offline CI environments.
"""

import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.nvd_client import NVDClient


@pytest.fixture(scope='module')
def client():
    return NVDClient()


class TestGetCVE:
    def test_log4shell_is_critical(self, client):
        record = client.get_cve('CVE-2021-44228')
        assert record is not None
        assert record['id'] == 'CVE-2021-44228'
        assert record['cvss_v3_severity'] == 'CRITICAL'
        assert record['cvss_v3_score'] == 10.0

    def test_cve_id_normalised_to_upper(self, client):
        record = client.get_cve('cve-2021-44228')
        assert record is not None
        assert record['id'] == 'CVE-2021-44228'

    def test_nonexistent_cve_returns_none(self, client):
        record = client.get_cve('CVE-0000-00000')
        assert record is None

    def test_result_is_cached(self, client):
        # First call populates cache; second should not make a network request
        client.get_cve('CVE-2021-44228')
        assert 'CVE-2021-44228' in client.cache

    def test_get_severity_convenience(self, client):
        sev = client.get_severity('CVE-2021-44228')
        assert sev == 'CRITICAL'

    def test_get_score_convenience(self, client):
        score = client.get_score('CVE-2021-44228')
        assert score == 10.0

    def test_description_is_populated(self, client):
        record = client.get_cve('CVE-2021-44228')
        assert record is not None
        assert len(record['description']) > 20
        assert 'log4j' in record['description'].lower() or 'log4shell' in record['description'].lower() or 'apache' in record['description'].lower()

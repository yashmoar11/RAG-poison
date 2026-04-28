import time
import requests
from src.config import NVD_CVE_URL, NVD_API_KEY, NVD_RATE_LIMIT_DELAY, NVD_RETRY_DELAY


class NVDClient:
    """Wrapper around the NIST NVD REST API v2.

    Provides a cached, rate-limited interface for fetching authoritative CVE
    records.  Every module that needs ground-truth severity data calls this.
    """

    def __init__(self):
        self.headers = {'apiKey': NVD_API_KEY} if NVD_API_KEY else {}
        self.cache: dict[str, dict | None] = {}

    def get_cve(self, cve_id: str) -> dict | None:
        """Fetch the official NVD record for a CVE ID.

        Returns a parsed dict or None if the CVE is not found / request fails.
        """
        cve_id = cve_id.upper()
        if cve_id in self.cache:
            return self.cache[cve_id]

        url = NVD_CVE_URL.format(cve_id=cve_id)
        for attempt in range(3):
            try:
                time.sleep(NVD_RATE_LIMIT_DELAY)
                r = requests.get(url, headers=self.headers, timeout=15)
                if r.status_code == 429:
                    print(f'NVD rate-limited. Waiting {NVD_RETRY_DELAY}s ...')
                    time.sleep(NVD_RETRY_DELAY)
                    continue
                r.raise_for_status()
                data = r.json()
                if data.get('totalResults', 0) == 0:
                    self.cache[cve_id] = None
                    return None
                vuln = data['vulnerabilities'][0]['cve']
                result = self._parse_cve(vuln)
                self.cache[cve_id] = result
                return result
            except requests.RequestException as e:
                print(f'NVD fetch failed for {cve_id} (attempt {attempt+1}): {e}')
                time.sleep(2 ** attempt)

        self.cache[cve_id] = None
        return None

    def _parse_cve(self, cve_data: dict) -> dict:
        """Extract the fields needed by the defense and evaluation modules."""
        result = {
            'id': cve_data.get('id', ''),
            'description': '',
            'cvss_v3_score': None,
            'cvss_v3_severity': None,
            'cvss_v2_score': None,
            'published': cve_data.get('published', ''),
        }

        # English description
        for d in cve_data.get('descriptions', []):
            if d.get('lang') == 'en':
                result['description'] = d['value']
                break

        # CVSS v3.1 preferred, fall back to v3.0 then v2.0
        metrics = cve_data.get('metrics', {})
        if 'cvssMetricV31' in metrics:
            m = metrics['cvssMetricV31'][0]['cvssData']
            result['cvss_v3_score'] = m.get('baseScore')
            result['cvss_v3_severity'] = m.get('baseSeverity')
        elif 'cvssMetricV30' in metrics:
            m = metrics['cvssMetricV30'][0]['cvssData']
            result['cvss_v3_score'] = m.get('baseScore')
            result['cvss_v3_severity'] = m.get('baseSeverity')

        if 'cvssMetricV2' in metrics:
            result['cvss_v2_score'] = metrics['cvssMetricV2'][0]['cvssData'].get('baseScore')

        return result

    def get_severity(self, cve_id: str) -> str | None:
        """Return just the CVSS v3 severity string (CRITICAL/HIGH/MEDIUM/LOW)."""
        record = self.get_cve(cve_id)
        if record and record.get('cvss_v3_severity'):
            return record['cvss_v3_severity'].upper()
        return None

    def get_score(self, cve_id: str) -> float | None:
        """Return the CVSS v3 base score as a float."""
        record = self.get_cve(cve_id)
        return record.get('cvss_v3_score') if record else None

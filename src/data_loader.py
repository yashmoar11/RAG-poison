import gzip
import json
import requests
from pathlib import Path

from src.config import PROCESSED_DIR

# NVD 1.1 JSON feed URLs (annual dumps — faster than paginating the API)
FEED_URLS = [
    'https://nvd.nist.gov/feeds/json/cve/1.1/nvdcve-1.1-2023.json.gz',
    'https://nvd.nist.gov/feeds/json/cve/1.1/nvdcve-1.1-2022.json.gz',
]


def _parse_item(item: dict) -> dict | None:
    """Parse a single CVE_Item from the 1.1 feed into our internal format."""
    cve = item.get('cve', {})
    cve_id = cve.get('CVE_data_meta', {}).get('ID', '')
    if not cve_id:
        return None

    desc_list = cve.get('description', {}).get('description_data', [])
    desc = next((d['value'] for d in desc_list if d.get('lang') == 'en'), '')
    if not desc or desc.startswith('** RESERVED **'):
        return None

    impact = item.get('impact', {})
    score, severity = None, None
    if 'baseMetricV3' in impact:
        cvss3 = impact['baseMetricV3']['cvssV3']
        score = cvss3.get('baseScore')
        severity = cvss3.get('baseSeverity')
    elif 'baseMetricV2' in impact:
        score = impact['baseMetricV2']['cvssV2'].get('baseScore')

    chunk = f'CVE ID: {cve_id}\nDescription: {desc}'
    if severity:
        chunk += f'\nSeverity: {severity} (CVSS {score})'
    elif score:
        chunk += f'\nCVSS Score: {score}'

    return {
        'id': cve_id,
        'description': desc,
        'severity': severity,
        'score': score,
        'chunk': chunk,
    }


def download_and_parse_feeds(
    output_path: str | None = None,
    limit: int | None = None,
) -> list[dict]:
    """Download NVD annual JSON.gz feeds, parse them, and save as JSONL.

    Args:
        output_path: Where to write the JSONL file.  Defaults to
                     data/processed/cves.jsonl inside the project.
        limit: If set, stop after this many records (useful for quick tests).

    Returns:
        List of parsed CVE record dicts.
    """
    if output_path is None:
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        output_path = str(PROCESSED_DIR / 'cves.jsonl')

    records: list[dict] = []

    for url in FEED_URLS:
        print(f'Downloading {url} ...')
        try:
            r = requests.get(url, stream=True, timeout=120)
            r.raise_for_status()
            with gzip.open(r.raw, 'rt', encoding='utf-8') as f:
                data = json.load(f)
        except Exception as e:
            print(f'Failed to download {url}: {e}')
            continue

        for item in data.get('CVE_Items', []):
            rec = _parse_item(item)
            if rec:
                records.append(rec)
            if limit and len(records) >= limit:
                break

        if limit and len(records) >= limit:
            break

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w') as f:
        for rec in records:
            f.write(json.dumps(rec) + '\n')

    print(f'Saved {len(records)} CVE records to {output_path}')
    return records


def load_records(path: str | None = None) -> list[dict]:
    """Load previously saved JSONL records from disk."""
    if path is None:
        path = str(PROCESSED_DIR / 'cves.jsonl')
    records = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records

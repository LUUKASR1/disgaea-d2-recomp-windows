"""Ask VirusTotal about the files of a release before it is published.

    python tools/virustotal_check.py FILE [FILE...]

The key comes from VT_API_KEY (free account: virustotal.com, API key). The files are public release files. Every engine
that flags one is listed; the exit code is 1 if a large engine does, or more than ALLOWED small ones."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request
import uuid

API = 'https://www.virustotal.com/api/v3/'
KEY = os.environ.get('VT_API_KEY', '').strip()
ALLOWED = 1
FRESH = 6 * 3600   # seconds
LARGE = {'Microsoft', 'Kaspersky', 'BitDefender', 'ESET-NOD32', 'Avast', 'AVG', 'Symantec', 'McAfee', 'McAfeeD', 'Sophos',
         'TrendMicro', 'TrendMicro-HouseCall', 'Malwarebytes', 'Avira', 'F-Secure', 'GData', 'Emsisoft', 'CrowdStrike', 'SentinelOne'}


def ask(path, data=None, kind=None):
    for wait in (20, 40, 60, 60, 60, None):   # the free key allows 4 requests a minute
        request = urllib.request.Request(path if path.startswith('https://') else API + path, data=data,
                                         headers={'x-apikey': KEY, 'accept': 'application/json', **({'content-type': kind} if kind else {})})
        try:
            with urllib.request.urlopen(request, timeout=600) as answer:
                return json.load(answer)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            if error.code not in (429, 500, 502, 503, 504) or wait is None:
                raise
            time.sleep(wait)


def refresh(known):
    """The verdict of a file changes as the engines are corrected: ask for a new analysis when the last one is old."""
    attributes = known['data']['attributes']
    if time.time() - attributes.get('last_analysis_date', 0) < FRESH:
        return known
    identity = 'files/' + attributes['sha256']
    analysis = ask(identity + '/analyse', b'')['data']['id']
    for _ in range(60):
        time.sleep(30)
        if ask('analyses/' + analysis)['data']['attributes']['status'] == 'completed':
            return ask(identity)
    return known


def scan(file):
    data = Path(file).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    known = ask('files/' + digest)
    if known is None:
        boundary = uuid.uuid4().hex
        body = (('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\nContent-Type: application/octet-stream\r\n\r\n'
                 % (boundary, Path(file).name)).encode() + data + ('\r\n--%s--\r\n' % boundary).encode())
        ask(ask('files/upload_url')['data'], body, 'multipart/form-data; boundary=' + boundary)
    else:
        known = refresh(known)
    for _ in range(60):
        known = known or ask('files/' + digest)
        attributes = known['data']['attributes'] if known else {}
        if attributes.get('last_analysis_results'):
            return digest, attributes['last_analysis_results']
        known = None
        time.sleep(30)
    raise RuntimeError('VirusTotal did not finish ' + str(file))


def main():
    if not KEY:
        raise SystemExit('VT_API_KEY is not set')
    failed, report = False, []
    for file in sys.argv[1:]:
        digest, results = scan(file)
        hits = {name: item.get('result') or item['category'] for name, item in results.items() if item['category'] in ('malicious', 'suspicious')}
        failed |= len(hits) > ALLOWED or bool(LARGE & set(hits))
        report.append('- **%s**: %d/%d — https://www.virustotal.com/gui/file/%s%s' % (
            Path(file).name, len(hits), len(results), digest, ''.join('\n  - %s: %s' % item for item in sorted(hits.items()))))
    text = '\n'.join(report)
    print(text)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as summary:
            summary.write('### VirusTotal\n' + text + '\n')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())

"""Read-only stable release checks. Never download or execute an installer."""
import json
import os
from pathlib import Path
import re
import tempfile
import urllib.request

API_URL = 'https://api.github.com/repos/LUUKASR1/disgaea-d2-recomp-windows/releases/latest'
RELEASE_ROOT = 'https://github.com/LUUKASR1/disgaea-d2-recomp-windows/releases/tag/'
MAX_RESPONSE = 262144
MAX_NOTES = 40000


def version_tuple(value):
    if not isinstance(value, str) or not re.fullmatch(r'v?\d{1,6}\.\d{1,6}\.\d{1,6}', value):
        raise ValueError('Invalid stable version')
    return tuple(map(int, value.removeprefix('v').split('.')))


def parse_release(data, current):
    installed = version_tuple(current)
    if not isinstance(data, dict) or data.get('draft') is not False or data.get('prerelease') is not False:
        raise ValueError('Not a public stable release')
    tag = data.get('tag_name')
    remote = version_tuple(tag)
    # Ignore upstream-supplied URLs; only open the expected project's tag page.
    body = data.get('body')
    return {'available': remote > installed, 'version': '.'.join(map(str, remote)),
            'url': RELEASE_ROOT + tag, 'notes': body[:MAX_NOTES] if isinstance(body, str) else ''}


def check_latest(current):
    version_tuple(current)
    request = urllib.request.Request(API_URL, headers={
        'Accept': 'application/vnd.github+json', 'User-Agent': 'DisgaeaD2Launcher/' + current})
    with urllib.request.urlopen(request, timeout=8) as response:
        raw = response.read(MAX_RESPONSE + 1)
    if len(raw) > MAX_RESPONSE:
        raise ValueError('Release response too large')
    return parse_release(json.loads(raw.decode('utf-8')), current)


def auto_check_enabled(home):
    try:
        data = json.loads((Path(home) / 'launcher-updates.json').read_text(encoding='utf-8'))
        value = data.get('check_on_start') if isinstance(data, dict) else None
        return value if type(value) is bool else True
    except (OSError, ValueError):
        return True


def _preferences(home):
    try:
        data = json.loads((Path(home) / 'launcher-updates.json').read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_preferences(home, **changes):
    data = dict(_preferences(home), **changes)
    home = Path(home); home.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=home,
                                         prefix='launcher-updates-', suffix='.tmp', delete=False) as f:
            temporary = Path(f.name)
            json.dump(data, f)
        os.replace(temporary, home / 'launcher-updates.json')
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def save_auto_check(home, enabled):
    if type(enabled) is not bool:
        raise ValueError('Invalid update preference')
    _save_preferences(home, check_on_start=enabled)


def seen_version(home):
    """Last launcher version whose news the player opened; None if never recorded."""
    value = _preferences(home).get('seen_version')
    try:
        version_tuple(value)
        return value
    except ValueError:
        return None


def save_seen_version(home, version):
    version_tuple(version)
    _save_preferences(home, seen_version=version)


def news_sections(markdown, language, newer_than=None):
    """The "what's new" sections of a release note, in the player's language.

    Release notes hold a Portuguese part and an English part, each starting with a top-level '# ' title; Spanish and
    English players read the English part. Returns [(heading, [lines])] for the headings 'Novidades da X' /
    "What's new in X", newest first; with newer_than, only versions above it."""
    return [(title, _plain(lines)) for title, lines in _raw_sections(markdown, language, newer_than)]


def news_items(markdown, language, system='Windows'):
    """(heading, [(subject, details)]) of the newest version, only what concerns `system` when the note separates them."""
    for title, lines in _raw_sections(markdown, language):
        own = [i for i, line in enumerate(lines) if line.strip() == '### ' + system]
        if own:
            end = next((i for i in range(own[0] + 1, len(lines)) if lines[i].startswith('### ')), len(lines))
            lines = lines[own[0] + 1:end]
        items = []
        for line in lines:
            subject = re.match(r'\s*(?:[-*] )?\*\*(.+?)\*\*\s*(.*)', line)
            text = ' '.join(_plain([subject[2] if subject else line])).removeprefix('•').strip()
            if subject or (text and not line.startswith('#')):
                items.append((_plain([subject[1]])[0].rstrip(':') if subject else '', text[:1].upper() + text[1:]))
        return title, items
    return None


def _raw_sections(markdown, language, newer_than=None):
    parts, current = [], None
    for line in (markdown or '').replace('\r\n', '\n').split('\n'):
        if line.startswith('# '):
            current = []
            parts.append(current)
        elif current is not None:
            current.append(line)
    if not parts:
        parts = [(markdown or '').split('\n')]
    part = parts[0] if language == 'pt-BR' or len(parts) == 1 else parts[1]
    sections, heading, body = [], None, []
    for line in part + ['## ']:
        if line.startswith('## '):
            if heading is not None:
                sections.append((heading, body))
            title = line[3:].strip()
            match = re.search(r'(\d+\.\d+\.\d+)', title)
            news = re.match(r"(Novidades d[aoe]|What's new in)", title)
            keep = bool(news and match) and (newer_than is None or version_tuple(match[1]) > version_tuple(newer_than))
            heading, body = (title, []) if keep else (None, [])
        elif heading is not None:
            body.append(line)
    return sections


def _plain(lines):
    """Markdown lines as display lines: images dropped, links and emphasis reduced to their text, bullets as '•'."""
    out = []
    for line in lines:
        if re.match(r'\s*!\[', line):
            continue
        line = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', line)
        line = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', line)
        line = re.sub(r'(\*\*|__|`)', '', line)
        line = re.sub(r'^\s*[-*] ', '•  ', line)
        line = re.sub(r'^\s*> ?', '', line)
        if line.startswith('### '):
            line = line[4:]
        out.append(line.rstrip())
    while out and not out[0]: out.pop(0)
    while out and not out[-1]: out.pop()
    return out

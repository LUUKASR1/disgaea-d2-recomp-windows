"""Trophy list and progress for the launcher. Names and icons come from the player's own TROPHY.TRP (game folder or ISO);
what was earned comes from the file the game writes. A reset moves the files to a backup folder, never deletes them."""
from pathlib import Path
import json
import shutil

from companion import TrophyInfo, extract_trp_from_iso, find_trp

POINTS = {'P': 0, 'G': 90, 'S': 30, 'B': 15}   # weight of each grade in the progress, as on the console


def locate_trp(home, config):
    """The TROPHY.TRP of the active profile, copied out of the ISO the first time. None when there is none."""
    config = config if isinstance(config, dict) else {}
    iso = config.get('iso_path')
    if iso:
        copy = Path(home) / ('TROPHY-%s.TRP' % (config.get('profile') or 'us140'))
        if copy.is_file() or (Path(iso).is_file() and extract_trp_from_iso(iso, copy)):
            return copy
    found = find_trp(config.get('game_root')) if config.get('game_root') else None
    if found:
        return Path(found)
    chosen = Path(home) / 'TROPHY.TRP'
    return chosen if chosen.is_file() else None


def progress_files(config):
    workspace = config.get('workspace') if isinstance(config, dict) else None
    return sorted((Path(workspace) / 'gamedata/trophies').glob('*.json')) if workspace else []


def earned_trophies(config):
    """{trophy id: unix time (0 when unknown)}"""
    earned = {}
    for path in progress_files(config):
        try:
            entries = json.loads(path.read_text(encoding='utf-8')).get('trophies', [])
        except (OSError, ValueError, AttributeError):
            continue   # the game may be writing it right now
        for entry in entries:
            if isinstance(entry, dict) and isinstance(entry.get('id'), int):
                earned[entry['id']] = int(entry.get('timestamp') or 0)
    return earned


def load_info(home, config, language):
    info = TrophyInfo(language)
    trp = locate_trp(home, config)
    info.load(None, str(trp) if trp else None)
    return info


def percent(info, earned, among=None):
    """0..100 of the trophies in `among` (all of them by default), each weighted by its grade."""
    points = {ident: POINTS.get(info.get(ident).grade, POINTS['B']) for ident in (range(info.count()) if among is None else among)}
    total = sum(points.values())
    return sum(points.get(ident, 0) for ident in earned) * 100 // total if total else 0


def trophy_files(home):
    """Trophy progress files of every prepared build (the game writes gamedata/trophies/<commId>.json in its workspace)."""
    return sorted(p for p in (Path(home) / 'builds').glob('*/gamedata/trophies/*.json') if p.is_file())


def reset_trophies(home, stamp):
    """Moves every trophy file into trophy-backups/<stamp>/<build>/ and returns (moved count, backup folder).
    Call only while the game is closed: a running game keeps its trophies in memory and would write them back."""
    home = Path(home)
    files = trophy_files(home)
    backup = home / 'trophy-backups' / stamp
    for source in files:
        target = backup / source.parents[2].name / source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(target))
    return len(files), backup

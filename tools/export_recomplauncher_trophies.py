#!/usr/bin/env python3
"""Export a RecompLauncher PS3 native achievement list (and optional icons) from your own TROPHY.TRP or ISO.

Nothing copyrighted from the game is stored in this repository: this script reads your local TROPHY.TRP (or
extracts it from your own Disgaea D2 ISO/game folder) and outputs a JSON list matching RecompLauncher's
Recomp Achievements specification (console="ps3", source="native", without platinum id 0)."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'windows'))

from companion import TrophyInfo, extract_trp_from_iso, find_trp  # noqa: E402

GRADE_POINTS = {'B': 10, 'S': 25, 'G': 50}
GAME_ID = 'disgaea-d2-recomp-windows'


def resolve_trp(source: Path, scratch_dir: Path) -> Path:
    if source.is_dir():
        found = find_trp(source)
        if not found:
            raise FileNotFoundError(f'TROPHY.TRP not found inside folder: {source}')
        return Path(found)
    if source.is_file():
        if source.suffix.lower() == '.iso':
            extracted = scratch_dir / 'TROPHY.TRP'
            if not extract_trp_from_iso(source, extracted):
                raise RuntimeError(f'Could not extract TROPHY.TRP from ISO: {source}')
            return extracted
        return source
    raise FileNotFoundError(f'Input path does not exist: {source}')


def build_achievement_list(info: TrophyInfo, include_dlc: bool = True, mark_dlc_bonus: bool = True) -> dict:
    achievements = []
    for trophy_id in sorted(info.entries):
        entry = info.entries[trophy_id]
        # RecompAchievements PS3 spec: omit platinum (id 0); finishing the list earns Mastered.
        if trophy_id == 0 or entry.grade == 'P' or not (entry.name or '').strip():
            continue
        is_dlc = entry.group > 0
        if is_dlc and not include_dlc:
            continue
        title = ' '.join((entry.name or f'Trophy #{trophy_id}').split())[:80]
        description = ' '.join((entry.detail or f'Earn trophy #{trophy_id}.').split())[:240]
        item = {
            'id': trophy_id,
            'title': title,
            'description': description,
            'points': GRADE_POINTS.get(entry.grade, 10),
        }
        if is_dlc and mark_dlc_bonus:
            item['bonus'] = True
        achievements.append(item)
    return {
        'format': 1,
        'game': GAME_ID,
        'source': 'native',
        'console': 'ps3',
        'achievements': achievements,
    }


def export_trophies(source: Path, out_json: Path, icons_dir: Path = None,
                    include_dlc: bool = True, mark_dlc_bonus: bool = True) -> dict:
    out_json = Path(out_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    trp = resolve_trp(Path(source), out_json.parent)
    info = TrophyInfo('en')
    info.load(None, str(trp))
    if info.count() == 0:
        raise RuntimeError(f'No trophies parsed from {trp}')
    payload = build_achievement_list(info, include_dlc=include_dlc, mark_dlc_bonus=mark_dlc_bonus)
    out_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    if icons_dir is not None:
        icons_dir = Path(icons_dir)
        icons_dir.mkdir(parents=True, exist_ok=True)
        for item in payload['achievements']:
            entry = info.get(item['id'])
            if entry.icon:
                (icons_dir / f"{item['id']}.png").write_bytes(entry.icon)
    return payload


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True, type=Path,
                        help='Path to TROPHY.TRP, Disgaea D2 game folder, or decrypted .iso')
    parser.add_argument('--out', default=Path('disgaea-d2-recomp-windows.json'), type=Path,
                        help='Output JSON path (default: disgaea-d2-recomp-windows.json)')
    parser.add_argument('--icons-dir', type=Path, default=None,
                        help='Optional directory to save <id>.png trophy icons for RecompLauncher List Builder')
    parser.add_argument('--base-only', action='store_true',
                        help='Exclude DLC/add-on trophies (by default DLC trophies are exported with bonus=true)')
    args = parser.parse_args(argv)
    payload = export_trophies(args.input, args.out, icons_dir=args.icons_dir, include_dlc=not args.base_only)
    print(f"Exported {len(payload['achievements'])} trophies to {args.out}")
    if args.icons_dir:
        print(f"Saved trophy PNG icons to {args.icons_dir}")


if __name__ == '__main__':
    main()

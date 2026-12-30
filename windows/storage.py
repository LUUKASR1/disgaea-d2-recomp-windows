"""Disk housekeeping for the launcher's local folder.

Each preparation creates a new workspace under builds/<id> (SDK, generated code, build output), and
each launcher update compiles a new runtime under graphics-builds/<key> or iso-builds/<key>. Nothing
removed the old ones, so the folder grew by gigabytes with every new preparation or update.

The game writes its trophy progress inside the workspace it runs from (gamedata/trophies/<commId>.json),
so a new preparation also started with no trophies. carry_trophies() copies the progress forward, and
free_space() never deletes a trophy file: progress is first merged into the active workspaces and
anything left over is moved to trophy-backups/.
"""
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import stat
import sys

RUNTIME_FOLDERS = ('graphics-builds', 'iso-builds')
GAME_COPIES = ('iso-descriptografada', 'jogo-pkg')


def folder_size(path):
    """Total size in bytes of the files under path (links are not followed)."""
    total = 0
    for root, dirs, files in os.walk(path, onerror=lambda error: None):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total


def human_size(size):
    value = float(size)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if value < 1024 or unit == 'GB':
            return (f'{value:.0f} {unit}' if unit in ('B', 'KB') else f'{value:.1f} {unit}').replace('.', ',')
        value /= 1024


def _same(a, b):
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return False


def referenced_workspaces(home):
    """Workspaces still used by a saved profile or by an interrupted preparation."""
    home = Path(home)
    found = []
    for record in [home / 'build-atual.json', home / 'build-pendente.json', *sorted(home.glob('build-atual-*.json'))]:
        try:
            workspace = json.loads(record.read_text(encoding='utf-8')).get('workspace')
        except (OSError, ValueError, AttributeError):
            continue
        if workspace and not any(_same(workspace, known) for known in found):
            found.append(Path(workspace))
    return found


def trophy_files(workspace):
    return sorted(p for p in (Path(workspace) / 'gamedata/trophies').glob('*.json') if p.is_file())


def carry_trophies(home, target, sources=None):
    """Copy the newest progress of each trophy file that target does not have yet. Returns the count copied.

    Existing files in target are never overwritten. sources defaults to every workspace under builds/."""
    home, target = Path(home), Path(target)
    if sources is None:
        sources = [p for p in (home / 'builds').glob('*') if p.is_dir()]
    newest = {}
    for workspace in sources:
        if _same(workspace, target):
            continue
        for file in trophy_files(workspace):
            stamp = file.stat().st_mtime
            if file.name not in newest or stamp > newest[file.name][0]:
                newest[file.name] = (stamp, file)
    copied = 0
    destination = target / 'gamedata/trophies'
    for name, (_, file) in sorted(newest.items()):
        if (destination / name).exists():
            continue
        destination.mkdir(parents=True, exist_ok=True)
        temporary = destination / (name + '.tmp')
        shutil.copy2(file, temporary)
        os.replace(temporary, destination / name)
        copied += 1
    return copied


def last_played_runtime(home):
    """The runtime folder whose DisgaeaD2.ini was written last: a desktop shortcut to its exe keeps working."""
    newest = None
    for folder in RUNTIME_FOLDERS:
        for ini in Path(home).glob(folder + '/*/build/DisgaeaD2.ini'):
            stamp = ini.stat().st_mtime
            if newest is None or stamp > newest[0]:
                newest = (stamp, ini.parents[1])
    return newest[1] if newest else None


def stale_game_copies(home):
    """Copies the launcher made of the player's game (decrypted image, extracted PKG) that no saved profile opens.
    The player's own files are outside these folders and are never listed."""
    home, used = Path(home), []
    for record in [home / 'build-atual.json', home / 'preparacao-inputs.json', *sorted(home.glob('build-atual-*.json'))]:
        try:
            config = json.loads(record.read_text(encoding='utf-8'))
            used += [config[key] for key in ('iso_path', 'game_root') if config.get(key)]
        except (OSError, ValueError, AttributeError, TypeError):
            continue
    items = []
    for folder in GAME_COPIES:
        parent = home / folder
        for child in sorted(parent.iterdir()) if parent.is_dir() else ():
            if not child.is_symlink() and not any(_same(child, known) for known in used):
                items.append((child, child.stat().st_size if child.is_file() else folder_size(child)))
    return items


def stale_items(home, keep_runtimes=()):
    """Old workspaces, runtimes and game copies that no saved profile uses: [(path, size in bytes)]."""
    home = Path(home)
    keep = referenced_workspaces(home) + [Path(p) for p in keep_runtimes]
    if last_played_runtime(home):
        keep.append(last_played_runtime(home))
    items = []
    for folder in ('builds', *RUNTIME_FOLDERS):
        parent = home / folder
        if not parent.is_dir():
            continue
        for child in sorted(parent.iterdir()):
            linked = child.is_symlink() or (hasattr(child, 'is_junction') and child.is_junction())
            if child.is_dir() and not linked and not any(_same(child, known) for known in keep):
                items.append((child, folder_size(child)))
    return items + stale_game_copies(home)


def _remove_tree(path):
    """rmtree that also removes read-only files (git objects of the SDK clone are read-only on Windows)."""
    def retry(function, name, *unused):
        os.chmod(name, stat.S_IWRITE)
        function(name)
    if Path(path).is_file():
        Path(path).unlink()
        return
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=retry)
    else:
        shutil.rmtree(path, onerror=retry)


def free_space(home, keep_runtimes=(), stamp=None, progress=lambda done, total: None):
    """Delete stale workspaces/runtimes, keeping every trophy file.

    Returns (bytes freed, trophy backup folder or None, [(path, error)] for folders that could not be removed)."""
    home = Path(home)
    items = stale_items(home, keep_runtimes)
    stale_workspaces = [path for path, _ in items if path.parent.name == 'builds']
    for active in referenced_workspaces(home):
        if active.is_dir():
            carry_trophies(home, active, stale_workspaces)
    backup = None
    stamp = stamp or datetime.now().strftime('%Y%m%d-%H%M%S')
    freed, failures = 0, []
    for number, (path, size) in enumerate(items):
        progress(number, len(items))
        try:
            leftovers = trophy_files(path) if path.parent.name == 'builds' else []
            if leftovers:
                backup = home / 'trophy-backups' / ('limpeza-' + stamp)
                (backup / path.name).mkdir(parents=True, exist_ok=True)
                for file in leftovers:
                    shutil.move(str(file), str(backup / path.name / file.name))
            _remove_tree(path)
            freed += size
        except OSError as error:
            failures.append((path, error))
    return freed, backup, failures

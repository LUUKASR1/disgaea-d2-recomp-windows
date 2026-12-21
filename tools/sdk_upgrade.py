#!/usr/bin/env python3
"""Bring a prepared workspace's SDK up to this launcher's SDK-WINDOWS.lock without preparing the game again.

Allowed only when the new patch changes runtime code (runtime/ and libs/): those files are compiled together with the
generated game code but never change it, so the existing lift stays valid. Every step is verified:
  1. same repository and base commit as the workspace lock;
  2. the workspace SDK still matches its own lock exactly (nothing edited by hand);
  3. the new patch applied to the base gives exactly the new lock tree;
  4. the generated code is intact for the old tree.
Only then the changed runtime files are written, the generation receipt is moved to the new tree and the workspace
lock and patch are replaced. Anything else raises and leaves the workspace untouched.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_windows import PROFILES, verify_generation

RUNTIME_PREFIXES = ('runtime/', 'libs/')


def _git(sdk, *args, env=None, input_bytes=None):
    # Same isolation as build_windows: the player's git settings never change the tree, and a git interrupted by
    # its console (0xC000013A) is retried once.
    env = dict(os.environ if env is None else env, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
    command = ['git', '-C', str(sdk), '-c', 'core.fsmonitor=false', '-c', 'core.autocrlf=false', *map(str, args)]
    for attempt in (1, 2):
        result = subprocess.run(command, env=env, input=input_bytes,
                                stdin=None if input_bytes is not None else subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if result.returncode != 0xC000013A or attempt == 2: break
    if result.returncode:
        raise subprocess.CalledProcessError(result.returncode, command, result.stdout, result.stderr)
    return result.stdout.decode().strip()


def _tree_of_worktree(sdk, base, env):
    with tempfile.TemporaryDirectory() as temporary:
        local = dict(env, GIT_INDEX_FILE=str(Path(temporary) / 'verify.index'))
        _git(sdk, 'read-tree', base, env=local)
        _git(sdk, 'add', '-A', env=local)
        return _git(sdk, 'write-tree', env=local)


def _tree_from_patch(sdk, base, patch, env):
    with tempfile.TemporaryDirectory() as temporary:
        local = dict(env, GIT_INDEX_FILE=str(Path(temporary) / 'patched.index'))
        _git(sdk, 'read-tree', base, env=local)
        _git(sdk, 'apply', '--cached', patch, env=local)
        return _git(sdk, 'write-tree', env=local)


def upgrade(source, workspace, profile_name, env=None):
    """Returns 'current' (already up to date) or 'upgraded'. Raises RuntimeError when an upgrade is not safe."""
    env = dict(os.environ if env is None else env)
    source, workspace = Path(source).resolve(), Path(workspace).resolve()
    profile = PROFILES[profile_name]
    new_lock_path, old_lock_path = source / 'patches/SDK-WINDOWS.lock', workspace / 'patches/SDK-WINDOWS.lock'
    new_lock = json.loads(new_lock_path.read_text())
    old_lock = json.loads(old_lock_path.read_text())
    if new_lock == old_lock:
        return 'current'
    redo = ('Esta preparação usa um SDK que não pode ser atualizado automaticamente. Prepare o jogo novamente com esta '
            'versão do launcher (a europeia por "Preparar versão europeia").')
    if (new_lock['repository'], new_lock['base']) != (old_lock['repository'], old_lock['base']):
        raise RuntimeError(redo)
    sdk = workspace / 'ps3recomp'
    if _tree_of_worktree(sdk, old_lock['base'], env) != old_lock['tree']:
        raise RuntimeError('O SDK desta preparação foi modificado; nada foi alterado. ' + redo)
    new_patch = source / 'patches' / new_lock['patch']
    new_tree = _tree_from_patch(sdk, new_lock['base'], new_patch, env)
    if new_tree != new_lock['tree']:
        raise RuntimeError('O patch do SDK deste launcher não confere com a trava; nada foi alterado.')
    changed = [line for line in _git(sdk, 'diff-tree', '-r', '--name-only', old_lock['tree'], new_tree, env=env).splitlines() if line]
    if not changed or any(not path.startswith(RUNTIME_PREFIXES) for path in changed):
        raise RuntimeError(redo)
    generated = workspace / profile['generated']
    verify_generation(generated, old_lock['tree'], profile['sha'])
    for path in changed:
        target = sdk / path
        try:
            data = subprocess.run(['git', '-C', str(sdk), 'cat-file', 'blob', '%s:%s' % (new_tree, path)], env=env,
                                  check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout
        except subprocess.CalledProcessError:
            target.unlink(missing_ok=True)   # removed by the new patch
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    if _tree_of_worktree(sdk, new_lock['base'], env) != new_lock['tree']:
        raise RuntimeError('A atualização do SDK não conferiu; prepare o jogo novamente.')
    receipt_path = generated / 'windows-generation.json'
    receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
    receipt['sdk_tree'] = new_lock['tree']
    receipt_path.write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    (workspace / 'patches' / new_lock['patch']).write_bytes(new_patch.read_bytes())
    old_lock_path.write_bytes(new_lock_path.read_bytes())
    print('SDK atualizado no lugar (%d arquivo(s) de execução): %s' % (len(changed), ', '.join(changed)), flush=True)
    return 'upgraded'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--workspace', required=True, type=Path)
    parser.add_argument('--profile', choices=sorted(PROFILES), required=True)
    args = parser.parse_args()
    print('SDK:', upgrade(args.source, args.workspace, args.profile))


if __name__ == '__main__':
    main()

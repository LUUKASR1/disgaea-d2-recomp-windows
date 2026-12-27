#!/usr/bin/env python3
"""Compile the Android renderer's shaders on this computer with the pinned SDK (port/vulkan/shader/check).

An SDK update changes the shader text; when the renderer does not accept it the Android game runs without a picture and
no build step fails. --programs takes a folder with .vp/.fp programs from your own copy of the game (never commit them).
"""
import argparse
import subprocess
from pathlib import Path

from build_android_core import ROOT, fetch_glslang


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', type=Path, required=True, help='project-patched ps3recomp checkout')
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--programs', type=Path)
    args = parser.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    build = work / 'shader-check'
    subprocess.run(['cmake', '-G', 'Ninja', '-S', ROOT / 'port/vulkan/shader/check', '-B', build, '-DCMAKE_BUILD_TYPE=Release',
                    '-DGLSLANG_DIR=' + fetch_glslang(work).as_posix(), '-DPS3RECOMP_DIR=' + args.sdk.resolve().as_posix()], check=True)
    subprocess.run(['cmake', '--build', build], check=True)
    subprocess.run([build / 'shader_check', *([args.programs] if args.programs else [])], check=True)


if __name__ == '__main__':
    main()

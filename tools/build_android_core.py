#!/usr/bin/env python3
"""Build the recompiled game core (libd2core.so) for Android ARM64 from the user's own generated lift.

Runs on the PC (the Windows launcher's tools, or Linux CI). Nothing from the game is distributed: the input is
the C/C++ the lifter generated locally from the user's ISO/ELF, the output stays on the user's computer.
Needs cmake and ninja on PATH and git (for SDL2). The Android NDK is downloaded once (pinned, SHA-1 checked)."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import android_sdk_tweaks

NDK_VERSION = '28.2.13676358'
NDK_FOLDER = 'android-ndk-r28c'
NDK_WINDOWS = ('https://dl.google.com/android/repository/android-ndk-r28c-windows.zip',
               '086bba43ff2f5eb0e387b15c8278bb4e0d89ba1d')
NDK_REQUIRED = ('build/cmake/android.toolchain.cmake', 'toolchains/llvm/prebuilt/windows-x86_64/bin/clang.exe',
                'toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe')
SDL_TAG = 'release-2.30.9'
GLSLANG_COMMIT = 'a830a79179a724072e0c5a8c61758ed0b98ba6cc'   # HLSL front end replaces DXC on Android
ROOT = Path(__file__).resolve().parents[1]


def run(command, cwd=None, env=None):
    print('+', ' '.join(map(str, command)), flush=True)
    # stdout/stderr are passed explicitly: the windowed launcher has no usable standard handles to inherit.
    subprocess.run(list(map(str, command)), cwd=cwd, env=env, check=True, stdout=sys.stdout, stderr=sys.stderr)


def report(done, total, shown):
    """One line for each percent; the launcher's bar reads it (windows/stage_progress.py)."""
    percent = done * 100 // total if total else shown
    if percent != shown:
        print(f'progresso={done}/{total} MB', flush=True)
    return percent


def sha1_of(path):
    digest = hashlib.sha1()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def long_path(path):
    """Extended-length form on Windows, so a long user name does not cross the 260-character limit."""
    path = os.path.abspath(path)
    return path if os.name != 'nt' or path.startswith('\\\\') else '\\\\?\\' + path


def extract_ndk(archive, destination):
    """Everything but sources/third_party (shaderc, googletest): the core does not use it, and it holds the
    one path that crosses the Windows limit under almost any user name."""
    with zipfile.ZipFile(archive) as package:
        wanted = []
        for entry in package.infolist():
            name = entry.filename.replace('\\', '/')
            if name.startswith('/') or '..' in name.split('/'):
                raise SystemExit('Caminho inseguro no NDK: ' + name)
            if not name.startswith(NDK_FOLDER + '/sources/third_party/'):
                wanted.append(entry)
        total, done, shown = sum(entry.file_size for entry in wanted), 0, -1
        for entry in wanted:
            package.extract(entry, long_path(destination))
            done += entry.file_size
            shown = report(done, total, shown)


def ensure_ndk(work, given):
    if given:
        ndk = Path(given)
        if not (ndk / 'build/cmake/android.toolchain.cmake').is_file():
            raise SystemExit('NDK invalido: ' + str(ndk))
        return ndk
    ndk = work / 'ndk' / NDK_FOLDER
    archive = work / 'ndk' / 'ndk.zip'
    # The archive is only deleted after a full extraction: while it is there, the folder may be incomplete.
    if not archive.is_file() and all((ndk / name).is_file() for name in NDK_REQUIRED):
        return ndk
    if sys.platform != 'win32':
        raise SystemExit('Passe --ndk com um NDK ' + NDK_VERSION + ' neste sistema.')
    url, sha1 = NDK_WINDOWS
    archive.parent.mkdir(parents=True, exist_ok=True)
    if not archive.is_file() or sha1_of(archive) != sha1:
        print('Baixando o Android NDK r28c (cerca de 750 MB, somente uma vez)...', flush=True)
        part = archive.with_suffix('.part')
        with urllib.request.urlopen(url, timeout=120) as response, part.open('wb') as out:
            total, done, shown = int(response.headers.get('Content-Length') or 0), 0, -1
            while data := response.read(1 << 20):
                out.write(data)
                done += len(data)
                shown = report(done, total, shown)
        if sha1_of(part) != sha1:
            part.unlink(missing_ok=True)
            raise SystemExit('O NDK baixado falhou na verificacao SHA-1.')
        part.replace(archive)
    print('Extraindo o NDK...', flush=True)
    extract_ndk(archive, archive.parent)
    if not all((ndk / name).is_file() for name in NDK_REQUIRED):
        raise SystemExit('O NDK foi extraido incompleto.')
    archive.unlink(missing_ok=True)
    return ndk


def read_text(path):
    with open(path, encoding='utf-8', newline='') as handle:
        return handle.read()


def write_text(path, text):
    with open(path, 'w', encoding='utf-8', newline='') as handle:
        handle.write(text)


def prepare_sdk(source, destination):
    """Copy the (already project-patched) ps3recomp checkout and make it buildable for ARM64 Android."""
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns('.git', 'build*', '_probe'))
    cmake = destination / 'CMakeLists.txt'
    text = read_text(cmake)
    # SSE4.1 is an x86 flag; keep it for x86-64 only.
    text, count = re.subn(r'(?m)^( *)-msse4\.1(\r?)$',
                          r'\1$<$<STREQUAL:${CMAKE_SYSTEM_PROCESSOR},x86_64>:-msse4.1>\2', text)
    if not count and 'PS3RECOMP_HAS_MSSE41' not in text:
        raise SystemExit('SDK mudou: opcao -msse4.1 nao encontrada.')   # the project patch already tests for it
    text += ('\nif(ANDROID)\n'
             '    target_sources(ps3recomp_runtime PRIVATE libs/spurs/d2_android_ucontext.c libs/input/d2_android_pad.c)\n'
             '    target_link_libraries(ps3recomp_runtime PUBLIC aaudio mediandk)\n'
             '    target_compile_options(ps3recomp_runtime PRIVATE -include ${CMAKE_CURRENT_SOURCE_DIR}/libs/spurs/d2_android_ucontext.h)\n'
             'endif()\n')
    write_text(cmake, text)
    # bionic has no thread affinity call: leave placement to the Android scheduler.
    affinity = destination / 'runtime/platform/win32_compat.c'
    body = read_text(affinity)
    if 'pthread_setaffinity_np(pt, sizeof set, &set);' not in body:
        raise SystemExit('SDK mudou: pthread_setaffinity_np nao encontrado.')
    write_text(affinity, body.replace('pthread_setaffinity_np(pt, sizeof set, &set);', '(void)pt; (void)set;'))
    for name in ('d2_android_ucontext.c', 'd2_android_ucontext.h'):
        shutil.copyfile(ROOT / 'port/android' / name, destination / 'libs/spurs' / name)
    # Controller: SDL's gamepad driver needs its Java side, so cellPad reads the state the app forwards.
    shutil.copyfile(ROOT / 'port/android/d2_android_pad.c', destination / 'libs/input/d2_android_pad.c')
    # Audio: SDL's audio driver needs its Java side, so cellAudio writes to AAudio instead.
    shutil.copyfile(ROOT / 'port/android/d2_android_audio.inc', destination / 'libs/audio/d2_android_audio.inc')
    # Video: AMediaCodec H.264 decoder for Android.
    shutil.copyfile(ROOT / 'port/android/d2_android_avc.inc', destination / 'libs/codec/d2_android_avc.inc')
    audio = destination / 'libs/audio/cellAudio.c'
    audio_text = read_text(audio)
    sel = '#if defined(PS3RECOMP_AUDIO_USE_SDL2)\n  #define AUDIO_BACKEND_SDL2    1'
    end = '#endif /* AUDIO_BACKEND_WASAPI */'
    if sel not in audio_text or end not in audio_text:
        raise SystemExit('SDK mudou: seletor do backend de audio nao encontrado.')
    audio_text = audio_text.replace(sel, '#if defined(__ANDROID__)\n  #define AUDIO_BACKEND_SDL2    0\n  #define AUDIO_BACKEND_WASAPI  0\n'
                                    '#elif defined(PS3RECOMP_AUDIO_USE_SDL2)\n  #define AUDIO_BACKEND_SDL2    1', 1)
    audio_text = audio_text.replace(end, end + '\n\n#ifdef __ANDROID__\n#include "d2_android_audio.inc"\n#endif', 1)
    write_text(audio, audio_text)
    pad = destination / 'libs/input/cellPad.c'
    pad_text = read_text(pad)
    marker = 'static void pad_poll_sdl2(void)\n{'
    if marker not in pad_text:
        raise SystemExit('SDK mudou: pad_poll_sdl2 nao encontrado.')
    hook = (marker + '\n#ifdef __ANDROID__\n'
            '    {\n'
            '        extern void d2_android_pad_get(unsigned*, unsigned char*);\n'
            '        unsigned b; unsigned char a[4];\n'
            '        d2_android_pad_get(&b, a);\n'
            '        PadHostState* st = &s_host_state[0];\n'
            '        st->connected = 1; st->buttons = (u16)b;\n'
            '        st->analog_lx = a[0]; st->analog_ly = a[1]; st->analog_rx = a[2]; st->analog_ry = a[3];\n'
            '        st->trigger_l2 = (b & CELL_PAD_CTRL_L2) ? 255 : 0; st->trigger_r2 = (b & CELL_PAD_CTRL_R2) ? 255 : 0;\n'
            '        st->press_up = (b & CELL_PAD_CTRL_UP) ? 255 : 0; st->press_down = (b & CELL_PAD_CTRL_DOWN) ? 255 : 0;\n'
            '        st->press_left = (b & CELL_PAD_CTRL_LEFT) ? 255 : 0; st->press_right = (b & CELL_PAD_CTRL_RIGHT) ? 255 : 0;\n'
            '        st->press_triangle = (b & CELL_PAD_CTRL_TRIANGLE) ? 255 : 0; st->press_circle = (b & CELL_PAD_CTRL_CIRCLE) ? 255 : 0;\n'
            '        st->press_cross = (b & CELL_PAD_CTRL_CROSS) ? 255 : 0; st->press_square = (b & CELL_PAD_CTRL_SQUARE) ? 255 : 0;\n'
            '        st->press_l1 = (b & CELL_PAD_CTRL_L1) ? 255 : 0; st->press_r1 = (b & CELL_PAD_CTRL_R1) ? 255 : 0;\n'
            '        return;\n'
            '    }\n#endif')
    write_text(pad, pad_text.replace(marker, hook, 1))
    android_sdk_tweaks.apply(destination)   # runtime speed-ups kept out of the pinned SDK (see that file)


def toolchain_args(ndk):
    return ['-G', 'Ninja', '-DCMAKE_TOOLCHAIN_FILE=' + str(ndk / 'build/cmake/android.toolchain.cmake'),
            '-DANDROID_ABI=arm64-v8a', '-DANDROID_PLATFORM=android-29', '-DCMAKE_BUILD_TYPE=Release']


def build_sdl(work, ndk):
    install = work / 'sdl-install'
    if (install / 'lib/cmake/SDL2').is_dir():
        return install
    source = work / 'SDL'
    if not source.is_dir():
        run(['git', 'clone', '-q', '--depth', '1', '--branch', SDL_TAG, 'https://github.com/libsdl-org/SDL.git', source])
    shutil.rmtree(work / 'sdl-build', ignore_errors=True)   # an attempt that failed leaves a cache without a compiler
    run(['cmake', '-S', source, '-B', work / 'sdl-build', *toolchain_args(ndk), '-DSDL_SHARED=OFF', '-DSDL_STATIC=ON',
         '-DSDL_TEST=OFF', '-DCMAKE_INSTALL_PREFIX=' + str(install)])
    run(['cmake', '--build', work / 'sdl-build'])
    run(['cmake', '--install', work / 'sdl-build'])
    return install


def fetch_glslang(work):
    """glslang source at a pinned commit (the Android shader compiler: RSX HLSL -> SPIR-V)."""
    source = work / 'glslang-src'
    if (source / 'CMakeLists.txt').is_file():
        head = subprocess.run(['git', '-C', str(source), 'rev-parse', 'HEAD'], capture_output=True, text=True)
        if head.returncode == 0 and head.stdout.strip() == GLSLANG_COMMIT:
            return source
        shutil.rmtree(source)
    source.mkdir(parents=True)
    run(['git', '-C', source, 'init', '-q'])
    run(['git', '-C', source, 'fetch', '-q', '--depth', '1', 'https://github.com/KhronosGroup/glslang.git', GLSLANG_COMMIT])
    run(['git', '-C', source, 'checkout', '-q', 'FETCH_HEAD'])
    return source


def vulkan_probe(work, ndk, sdk):
    """Compile glslang and the Android Vulkan backend with the NDK, without the lifted game (so CI can check it)."""
    glslang = fetch_glslang(work)
    probe = work / 'vulkan-probe'
    probe.mkdir(exist_ok=True)
    port = (ROOT / 'port').as_posix()
    sdk_dirs = ' '.join('"%s/%s"' % (sdk.as_posix(), d) for d in
                        ('include', 'libs/video', 'libs/system', 'runtime/memory', 'runtime/platform', 'runtime/ppu'))
    write_text(probe / 'CMakeLists.txt', f'''cmake_minimum_required(VERSION 3.22)
project(d2_vulkan_probe C CXX)
set(CMAKE_CXX_STANDARD 20)
foreach(opt ENABLE_OPT ENABLE_GLSLANG_BINARIES ENABLE_SPVREMAPPER ENABLE_CTEST GLSLANG_TESTS BUILD_TESTING
            BUILD_EXTERNAL ALLOW_EXTERNAL_SPIRV_TOOLS GLSLANG_ENABLE_INSTALL)
    set(${{opt}} OFF CACHE BOOL "" FORCE)
endforeach()
set(ENABLE_HLSL ON CACHE BOOL "" FORCE)
add_subdirectory("{glslang.as_posix()}" glslang EXCLUDE_FROM_ALL)
add_library(d2_vk OBJECT "{port}/vulkan/vulkan_renderer.cpp" "{port}/vulkan/rsx_vulkan_android.cpp"
    "{port}/vulkan/shader/compiler.cpp" "{port}/vulkan/shader/fixtures.cpp")
target_compile_definitions(d2_vk PRIVATE VK_NO_PROTOTYPES D2_VULKAN_GAME_BACKEND D2_SHADER_GLSLANG)
target_include_directories(d2_vk PRIVATE "{port}" "{port}/vulkan" "{port}/vulkan/shader" {sdk_dirs})
target_link_libraries(d2_vk PRIVATE glslang SPIRV glslang-default-resource-limits)
add_library(d2_vk_probe SHARED $<TARGET_OBJECTS:d2_vk>)
target_link_libraries(d2_vk_probe PRIVATE glslang SPIRV glslang-default-resource-limits android log)
target_link_options(d2_vk_probe PRIVATE -Wl,--unresolved-symbols=ignore-all)
''')
    build = work / 'vulkan-probe-build'
    run(['cmake', '-S', probe, '-B', build, *toolchain_args(ndk)])
    run(['cmake', '--build', build, '--', '-k', '0'])
    print('Backend Vulkan Android compilado:', build / 'libd2_vk_probe.so')


LARGE_FUNCTION = 200_000   # characters of lifted code


def static_initializers(recomp_dir):
    """The very large lifted functions that construct the game's globals; they run once, at start.

    The NDK r28c compiler (clang 19) crashes optimising the one of the US version ("Register Coalescer", access
    violation), so these are built without optimisation. They are known by what GCC writes first in each of them,
    if (initialize == 1 && priority == 0xFFFF), because the address is different in every version of the game.
    """
    names = []
    for source in sorted(Path(recomp_dir).glob('*.cpp')):
        # The lifter writes in the system's encoding (on Windows, not UTF-8) and only comments have anything but ASCII.
        text = source.read_text(encoding='latin-1')
        for match in re.finditer(r'(?m)^void func_([0-9A-F]{8})\(ppu_context\* ctx\) \{', text):
            end = text.find('\n}', match.end())
            if end - match.end() < LARGE_FUNCTION:
                continue
            start = text[match.end():match.end() + 6000]
            first = start.find('(int32_t)ctx->gpr[3]; int64_t b = (int64_t)1;')
            second = start.find('(int32_t)ctx->gpr[4]; int64_t b = (int32_t)ctx->gpr[')
            if 0 <= first < second and '| 0xFFFF;' in start[:second]:
                names.append(match.group(1))
    return names


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', type=Path, required=True, help='project-patched ps3recomp checkout')
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--ndk', type=Path)
    parser.add_argument('--vulkan-probe', action='store_true',
                        help='CI: build glslang and compile the Android Vulkan backend sources for ARM64')
    parser.add_argument('--runtime-only', action='store_true', help='CI: build only the ps3recomp runtime library')
    parser.add_argument('--runtime-so', action='store_true', help='Build version-agnostic libd2runtime.so for the Android APK')
    parser.add_argument('--recomp-dir', type=Path)
    parser.add_argument('--out-dir', type=Path, help='loader metadata (out-140 / out-eu)')
    parser.add_argument('--spu-dir', type=Path)
    parser.add_argument('--game-version', default='140')
    parser.add_argument('--json-include', type=Path)
    parser.add_argument('--output', type=Path, help='where libd2core.so is copied')
    parser.add_argument('--ppu-opt', choices=['1', '2'], default='2',
                        help='optimisation level of the lifted PPU code (2 = faster game thread, slower to build; 1 = old behaviour)')
    args = parser.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    ndk = ensure_ndk(work, args.ndk)
    sdk = work / 'sdk-android'
    prepare_sdk(args.sdk.resolve(), sdk)
    if args.vulkan_probe:
        vulkan_probe(work, ndk, sdk)
        return
    sdl = build_sdl(work, ndk)
    prefix = ['-DCMAKE_PREFIX_PATH=' + str(sdl), '-DSDL2_DIR=' + str(sdl / 'lib/cmake/SDL2')]
    if args.runtime_only:
        build = work / 'runtime-build'
        run(['cmake', '-S', sdk, '-B', build, *toolchain_args(ndk), '-DBUILD_TESTING=OFF', *prefix])
        run(['cmake', '--build', build, '--target', 'ps3recomp_runtime'])
        print('Runtime ARM64 pronto:', build / 'libps3recomp_runtime.a')
        return
    if args.runtime_so:
        glslang = fetch_glslang(work)
        build = work / 'runtime-so-build'
        run(['cmake', '-S', ROOT / 'port', '-B', build, *toolchain_args(ndk), *prefix,
             '-DD2_ANDROID_RUNTIME_ONLY=ON', '-DPS3RECOMP_DIR=' + str(sdk),
             '-DD2_GLSLANG_DIR=' + str(glslang), '-DD2_ENABLE_ISO_VFS=OFF', '-DPORT_ENABLE_SPU=OFF', '-DBUILD_TESTING=OFF',
             '-DCMAKE_CXX_FLAGS_RELEASE=-O3 -DNDEBUG -fno-semantic-interposition', '-DCMAKE_C_FLAGS_RELEASE=-O3 -DNDEBUG -fno-semantic-interposition',
             '-DPython3_EXECUTABLE=' + sys.executable])
        run(['cmake', '--build', build])
        library = next(build.glob('libd2runtime.so'), None)
        if not library:
            raise SystemExit('A compilacao terminou sem libd2runtime.so.')
        out_dir = (args.output or (ROOT / 'android/app/src/main/jniLibs/arm64-v8a')).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        strip = next(ndk.glob('toolchains/llvm/prebuilt/*/bin/llvm-strip*'), None)
        target = out_dir / 'libd2runtime.so'
        if strip:
            run([strip, '--strip-unneeded', '-o', target, library])
        else:
            shutil.copyfile(library, target)
        print('libd2runtime.so pronto:', target, f'({target.stat().st_size / 1e6:.1f} MB)')
        return
    for name in ('recomp_dir', 'out_dir', 'spu_dir', 'json_include', 'output'):
        if getattr(args, name) is None:
            parser.error('--' + name.replace('_', '-') + ' e obrigatorio sem --runtime-only')
    glslang = fetch_glslang(work)
    build = work / 'core-build'
    # The launcher unpacks its sources into a new temporary folder on every run; CMake refuses a build
    # directory configured from another source path, so start clean when the path changed.
    cache = build / 'CMakeCache.txt'
    if cache.is_file():
        home = re.search(r'(?m)^CMAKE_HOME_DIRECTORY:INTERNAL=(.*)$', cache.read_text(encoding='utf-8', errors='replace'))
        if not home or Path(home.group(1)).resolve() != (ROOT / 'port').resolve():
            shutil.rmtree(build)
    command = ['cmake', '-S', ROOT / 'port', '-B', build, *toolchain_args(ndk), *prefix,
               '-DD2_GAME_VERSION=' + args.game_version, '-DPS3RECOMP_DIR=' + str(sdk),
               '-DRECOMP_DIR=' + str(args.recomp_dir.resolve()), '-DD2_OUT_DIR=' + str(args.out_dir.resolve()),
               '-DSPU_DIR=' + str(args.spu_dir.resolve()), '-DD2_JSON_INCLUDE_DIR=' + str(args.json_include.resolve()),
               '-DD2_GLSLANG_DIR=' + str(glslang), '-DD2_ENABLE_ISO_VFS=OFF', '-DD2_SPU_SIMD_SSE41=OFF', '-DBUILD_TESTING=OFF',
               '-DCMAKE_CXX_FLAGS_RELEASE=-O' + args.ppu_opt + ' -DNDEBUG', '-DCMAKE_C_FLAGS_RELEASE=-O2 -DNDEBUG',   # the lifted PPU files are huge
               '-DD2_UNOPTIMIZED_FUNCTIONS=' + ';'.join(static_initializers(args.recomp_dir)),
               '-DPython3_EXECUTABLE=' + sys.executable]
    run(command)
    # -k 0: keep going after a failure so a single run reports every error, not just the first.
    try:
        run(['cmake', '--build', build, '--', '-k', '0'])
    except subprocess.CalledProcessError:
        raise SystemExit('A compilacao falhou; veja as linhas "error:" acima.')
    library = next(build.glob('libd2core.so'), None)
    if not library:
        raise SystemExit('A compilacao terminou sem libd2core.so.')
    args.output.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(library, args.output / 'libd2core.so')
    print('Biblioteca Android pronta:', args.output / 'libd2core.so')


if __name__ == '__main__':
    main()

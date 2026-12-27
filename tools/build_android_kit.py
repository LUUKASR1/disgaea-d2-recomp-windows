#!/usr/bin/env python3
"""Empacota o compilador de aparelho (libd2python.so, libd2clang.so, libd2lld.so), headers do NDK,
ferramentas ps3recomp, ganchos D2, traducao pt-BR e montar.py para compilar libd2game.so no Android."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
KIT_DEFAULT = Path(r"C:\Android\disgaea3-kit")
JSON_URL = "https://raw.githubusercontent.com/nlohmann/json/v3.11.3/single_include/nlohmann/json.hpp"
JSON_SHA256 = "9bea4c8066ef4a1c206b2be5a36302f8926f7fdc6087af5d20b417d0cf103ea6"

SKIP_PY_DIRS = {
    "__pycache__", "test", "tests", "idlelib", "tkinter", "turtledemo",
    "ensurepip", "venv", "pydoc_data", "distutils", "unittest", "SelfTest",
}
SKIP_PY_PREFIXES = ("config-",)

HOOK_SOURCES = [
    "port/android/split/ppu_recomp.h",
    "port/android/d2_split_bridge.h",
    "port/android/d2_game_entry.cpp",
    "port/android/d2_android_ucontext.h",
    "port/d2_cheats.v1.json",
    "patches/LIFTS.json",
    "port/src/d2_cheats.h",
    "port/src/d2_cheats.cpp",
    "port/src/d2_native_options.h",
    "port/src/d2_native_options.cpp",
    "port/src/d2_ui_map.h",
    "port/src/d2_ui_find.py",
    "port/src/d2_tile_pick.h",
    "port/src/d2_movie.cpp",
    "port/src/d2_shader.cpp",
    "port/src/d2_fill.cpp",
    "port/src/d2_text.cpp",
    "port/src/d2_audio.cpp",
    "port/src/d2_debug_warp.cpp",
]

SDK_HEADER_DIRS = [
    "include/ps3emu",
    "runtime/ppu",
    "runtime/spu",
    "runtime/memory",
    "runtime/syscalls",
    "runtime/platform",
    "libs/codec",
    "libs/system",
]


def find_ndk(explicit: Path | None) -> Path:
    if explicit and explicit.is_dir():
        return explicit
    for candidate in (
        os.environ.get("ANDROID_NDK_HOME"),
        os.environ.get("ANDROID_NDK_ROOT"),
        str(KIT_DEFAULT / "ndk" / "android-ndk-r28c"),
    ):
        if candidate and Path(candidate).is_dir():
            return Path(candidate)
    ndk_base = KIT_DEFAULT / "ndk"
    if ndk_base.is_dir():
        for child in sorted(ndk_base.iterdir(), reverse=True):
            if (child / "toolchains").is_dir():
                return child
    raise SystemExit("NDK nao encontrado; passe --ndk ou defina ANDROID_NDK_HOME.")


def ensure_json_hpp(cache_dir: Path) -> Path:
    candidates = [
        cache_dir / "json.hpp",
        ROOT / "windows" / "vendor" / "include" / "nlohmann" / "json.hpp",
    ]
    for cand in candidates:
        if cand.is_file() and hashlib.sha256(cand.read_bytes()).hexdigest() == JSON_SHA256:
            return cand
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / "json.hpp"
    print(f"+ downloading nlohmann/json.hpp v3.11.3 -> {target}")
    req = urllib.request.Request(JSON_URL, headers={"User-Agent": "DisgaeaD2Recomp-Kit/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        blob = resp.read()
    digest = hashlib.sha256(blob).hexdigest()
    if digest != JSON_SHA256:
        raise RuntimeError(f"nlohmann/json.hpp SHA-256 inesperado: {digest}")
    target.write_bytes(blob)
    return target


def add_bytes(zf: zipfile.ZipFile, arcname: str, data: bytes, h: hashlib._Hash) -> None:
    zi = zipfile.ZipInfo(arcname)
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.external_attr = 0o100644 << 16
    zf.writestr(zi, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    h.update(arcname.encode("utf-8"))
    h.update(data)


def add_file(zf: zipfile.ZipFile, arcname: str, path: Path, h: hashlib._Hash, mode: int = 0o644) -> None:
    data = path.read_bytes()
    zi = zipfile.ZipInfo(arcname)
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.external_attr = (0o100000 | mode) << 16
    zf.writestr(zi, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    h.update(arcname.encode("utf-8"))
    h.update(data)


def add_tree(zf: zipfile.ZipFile, src: Path, dst_prefix: str, h: hashlib._Hash, pred=None) -> int:
    count = 0
    for root, dirs, files in os.walk(src):
        root_p = Path(root)
        rel_dir = root_p.relative_to(src)
        dirs[:] = sorted(d for d in dirs if not (pred and not pred(rel_dir / d, True)))
        for name in sorted(files):
            rel = rel_dir / name
            if pred and not pred(rel, False):
                continue
            full = root_p / name
            if full.is_symlink():
                full = full.resolve()
            if not full.is_file():
                continue
            arc = f"{dst_prefix}/{rel.as_posix()}"
            add_file(zf, arc, full, h)
            count += 1
    return count


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sdk", type=Path, default=ROOT / "ps3recomp")
    ap.add_argument("--kit", type=Path, default=KIT_DEFAULT)
    ap.add_argument("--ndk", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=ROOT / "android" / "app" / "src" / "main")
    args = ap.parse_args()

    sdk = args.sdk.resolve()
    kit = args.kit.resolve()
    ndk = find_ndk(args.ndk).resolve()
    out = args.out.resolve()
    aparelho = kit / "aparelho"

    for req in (
        aparelho / "ferr" / "bin" / "python",
        aparelho / "ferr" / "bin" / "clang",
        aparelho / "ferr" / "bin" / "ld.lld",
        aparelho / "ferr" / "lib",
        aparelho / "python" / "prefix" / "lib" / "python3.14",
        aparelho / "pacotes" / "python-pycryptodomex" / "lib" / "python3.14" / "site-packages" / "Cryptodome",
        aparelho / "pacotes" / "clang" / "lib" / "clang" / "21" / "include",
    ):
        if not req.exists():
            raise SystemExit(f"Kit incompleto: faltando {req}")

    prebuilt = next((ndk / "toolchains" / "llvm" / "prebuilt").iterdir())
    sysroot = prebuilt / "sysroot"
    if not (sysroot / "usr" / "include").is_dir():
        raise SystemExit(f"Sysroot NDK invalido: {sysroot}")

    json_hpp = ensure_json_hpp(kit / "dl")

    jnilibs = out / "jniLibs" / "arm64-v8a"
    assets = out / "assets"
    jnilibs.mkdir(parents=True, exist_ok=True)
    assets.mkdir(parents=True, exist_ok=True)

    bins = {
        "libd2python.so": aparelho / "ferr" / "bin" / "python",
        "libd2clang.so": aparelho / "ferr" / "bin" / "clang",
        "libd2lld.so": aparelho / "ferr" / "bin" / "ld.lld",
    }
    hasher = hashlib.sha256()
    for dst_name, src in bins.items():
        dst = jnilibs / dst_name
        shutil.copy2(src, dst)
        hasher.update(dst_name.encode("utf-8"))
        hasher.update(dst.read_bytes())
        print(f"  + {dst.name} ({dst.stat().st_size / (1024 * 1024):.1f} MB)")

    zip_tmp = assets / "ferramentas.zip.tmp"
    zip_out = assets / "ferramentas.zip"
    n_files = 0
    with zipfile.ZipFile(zip_tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        # 1. Shared libs do Termux + Python (inclui libandroid-support, libssl_python, libz.so)
        added_libs: set[str] = set()
        for lib_dir in (
            aparelho / "ferr" / "lib",
            aparelho / "python" / "prefix" / "lib",
            kit / "work" / "ferramentas" / "lib",
        ):
            if not lib_dir.is_dir():
                continue
            for f in sorted(lib_dir.iterdir()):
                if f.is_file() and ".so" in f.name and f.name not in added_libs:
                    add_file(zf, f"lib/{f.name}", f, hasher, mode=0o755)
                    added_libs.add(f.name)
                    n_files += 1
        libz1 = aparelho / "ferr" / "lib" / "libz.so.1"
        if libz1.is_file() and "libz.so" not in added_libs:
            add_file(zf, "lib/libz.so", libz1, hasher, mode=0o755)
            added_libs.add("libz.so")
            n_files += 1

        # 2. Clang 21 builtin headers
        clang_inc = aparelho / "pacotes" / "clang" / "lib" / "clang" / "21" / "include"
        n_files += add_tree(zf, clang_inc, "clang/21/include", hasher)

        # 3. NDK sysroot headers (comuns + c++/v1 + aarch64-linux-android)
        skip_arch_headers = {
            "arm-linux-androideabi", "i686-linux-android", "x86_64-linux-android", "riscv64-linux-android"
        }
        inc_root = sysroot / "usr" / "include"
        n_files += add_tree(
            zf,
            inc_root,
            "sysroot/usr/include",
            hasher,
            pred=lambda rel, is_dir: not (is_dir and rel.parts[0] in skip_arch_headers),
        )

        # 4. NDK + compiler-rt libs (API 29)
        arch_lib = sysroot / "usr" / "lib" / "aarch64-linux-android"
        api_lib = arch_lib / "29"
        for name in ("crtbegin_so.o", "crtend_so.o", "libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so"):
            add_file(zf, f"sysroot/lib/{name}", api_lib / name, hasher)
            n_files += 1
        for name in ("libc++_static.a", "libc++abi.a"):
            add_file(zf, f"sysroot/lib/{name}", arch_lib / name, hasher)
            n_files += 1
        ndk_clang_ver = next((prebuilt / "lib" / "clang").iterdir())
        builtins = aparelho / "pacotes" / "libcompiler-rt" / "lib" / "clang" / "21" / "lib" / "linux" / "libclang_rt.builtins-aarch64-android.a"
        if not builtins.is_file():
            builtins = ndk_clang_ver / "lib" / "linux" / "aarch64" / "libclang_rt.builtins.a"
        add_file(zf, "sysroot/lib/libclang_rt.builtins-aarch64-android.a", builtins, hasher)
        n_files += 1
        unwind_a = ndk_clang_ver / "lib" / "linux" / "aarch64" / "libunwind.a"
        add_file(zf, "sysroot/lib/libunwind.a", unwind_a, hasher)
        n_files += 1

        # 5. Python 3.14 stdlib + lib-dynload + Cryptodome
        py_std = aparelho / "python" / "prefix" / "lib" / "python3.14"

        def py_pred(rel: Path, is_dir: bool) -> bool:
            parts = rel.parts
            if any(p in SKIP_PY_DIRS for p in parts):
                return False
            if is_dir and parts[0].startswith(SKIP_PY_PREFIXES):
                return False
            if parts[0] == "site-packages" and len(parts) > 1:
                return parts[1] == "Cryptodome"
            if not is_dir and rel.suffix in (".pyc", ".a", ".whl"):
                return False
            return True

        n_files += add_tree(zf, py_std, "python/lib/python3.14", hasher, pred=py_pred)
        crypto_src = aparelho / "pacotes" / "python-pycryptodomex" / "lib" / "python3.14" / "site-packages" / "Cryptodome"
        n_files += add_tree(
            zf,
            crypto_src,
            "python/lib/python3.14/site-packages/Cryptodome",
            hasher,
            pred=lambda rel, is_dir: "SelfTest" not in rel.parts and "__pycache__" not in rel.parts,
        )

        # 6. nlohmann/json.hpp
        add_file(zf, "vendor/nlohmann/json.hpp", json_hpp, hasher)
        n_files += 1

        # 7. ps3recomp SDK headers, spu_dispatch_mt.c, and pure-Python tools
        for hdir in SDK_HEADER_DIRS:
            n_files += add_tree(
                zf,
                sdk / hdir,
                f"sdk/{hdir}",
                hasher,
                pred=lambda rel, is_dir: is_dir or rel.suffix in (".h", ".hpp", ".inc") or (hdir == "runtime/spu" and rel.name == "spu_dispatch_mt.c"),
            )
        n_files += add_tree(
            zf,
            sdk / "tools",
            "sdk/tools",
            hasher,
            pred=lambda rel, is_dir: is_dir and rel.name != "__pycache__" or (not is_dir and rel.suffix == ".py" and not rel.name.startswith("test_")),
        )

        # 8. Port D2 game-side sources and metadata
        for rel in HOOK_SOURCES:
            src = ROOT / rel
            if not src.is_file():
                raise SystemExit(f"Arquivo D2 ausente: {src}")
            add_file(zf, rel, src, hasher)
            n_files += 1

        cheats_raw = (ROOT / "port" / "d2_cheats.v1.json").read_text(encoding="utf-8")
        import json as _json
        _ch = _json.loads(cheats_raw)["versions"]
        _h100, _h140, _h130 = _ch[0]["hooks"], _ch[1]["hooks"], _ch[2]["hooks"]
        cheats_hdr = (
            f'static const char d2_cheats_data[] = R"d2json({cheats_raw})d2json";\n'
            '#if D2_CHEATS_VERSION == 100\n'
            f'#define D2_CHEAT_EXP_FUNCTION func_{_h100["exp"]}\n'
            f'#define D2_CHEAT_SP_FUNCTION func_{_h100["sp"]}\n'
            f'#define D2_CHEAT_SHOP_FUNCTION func_{_h100["shop"]}\n'
            '#elif D2_CHEATS_VERSION == 130\n'
            f'#define D2_CHEAT_EXP_FUNCTION func_{_h130["exp"]}\n'
            f'#define D2_CHEAT_SP_FUNCTION func_{_h130["sp"]}\n'
            f'#define D2_CHEAT_SHOP_FUNCTION func_{_h130["shop"]}\n'
            '#else\n'
            f'#define D2_CHEAT_EXP_FUNCTION func_{_h140["exp"]}\n'
            f'#define D2_CHEAT_SP_FUNCTION func_{_h140["sp"]}\n'
            f'#define D2_CHEAT_SHOP_FUNCTION func_{_h140["shop"]}\n'
            '#endif\n'
        ).encode("utf-8")
        add_bytes(zf, "port/src/d2_cheats_data.h", cheats_hdr, hasher)
        n_files += 1

        # 9. Tools + PT-BR translation + montar.py
        add_file(zf, "tools/import_owned_pkg.py", ROOT / "tools" / "import_owned_pkg.py", hasher)
        add_file(zf, "tools/prepare_owned_self.py", ROOT / "tools" / "prepare_owned_self.py", hasher)
        add_file(zf, "traducao/translation.py", ROOT / "windows" / "translation.py", hasher)
        n_files += 3
        n_files += add_tree(zf, ROOT / "windows" / "translations" / "pt-BR", "traducao/pt-BR", hasher)

        montar = ROOT / "android" / "aparelho" / "montar.py"
        if not montar.is_file():
            raise SystemExit(f"Faltando {montar}")
        add_file(zf, "montar.py", montar, hasher, mode=0o755)
        n_files += 1

    zip_tmp.replace(zip_out)
    chave = hasher.hexdigest()
    (assets / "dados.txt").write_text(f"{chave}\n", encoding="utf-8")
    print(f"ferramentas.zip pronto: {zip_out} ({zip_out.stat().st_size / (1024 * 1024):.1f} MB, {n_files} arquivos)")
    print(f"dados.txt chave: {chave}")


if __name__ == "__main__":
    main()

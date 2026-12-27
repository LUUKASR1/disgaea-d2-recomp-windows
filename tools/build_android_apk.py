#!/usr/bin/env python3
"""Compila a ponte JNI (libd2android.so), empacota e assina o APK Android de Disgaea D2 sem depender de Gradle."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
KIT_DEFAULT = Path(r"C:\Android\disgaea3-kit")


def find_exe(folder: Path, names: tuple[str, ...]) -> Path:
    for n in names:
        p = folder / n
        if p.is_file():
            return p
    raise SystemExit(f"Ferramenta ausente em {folder}: {names}")


def run(cmd: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> None:
    print("+", " ".join(str(x) for x in cmd), flush=True)
    subprocess.run(list(map(str, cmd)), cwd=cwd, env=env, check=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--kit", type=Path, default=KIT_DEFAULT)
    ap.add_argument("--ndk", type=Path, default=None)
    ap.add_argument("--work", type=Path, default=KIT_DEFAULT / "work-d2")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--skip-core", action="store_true", help="Nao recompilar libd2runtime.so / ferramentas.zip se ja existem")
    args = ap.parse_args()

    kit = args.kit.resolve()
    ndk = (args.ndk or (kit / "ndk" / "android-ndk-r28c")).resolve()
    work = args.work.resolve()
    bt_dir = next((kit / "build-tools").iterdir())
    plat_jar = next((kit / "platform").iterdir()) / "android.jar"
    jdk_home = next((kit / "jdk").iterdir())

    aapt2 = find_exe(bt_dir, ("aapt2.exe", "aapt2"))
    d8 = find_exe(bt_dir, ("d8.bat", "d8.exe", "d8"))
    zipalign = find_exe(bt_dir, ("zipalign.exe", "zipalign"))
    apksigner = find_exe(bt_dir, ("apksigner.bat", "apksigner"))
    javac = find_exe(jdk_home / "bin", ("javac.exe", "javac"))
    tool_env = os.environ.copy()
    tool_env["JAVA_HOME"] = str(jdk_home)
    tool_env["PATH"] = f"{jdk_home / 'bin'}{os.pathsep}{tool_env.get('PATH', '')}"

    app_main = ROOT / "android" / "app" / "src" / "main"
    jnilibs = app_main / "jniLibs" / "arm64-v8a"
    assets = app_main / "assets"
    keystore = ROOT / "android" / "d2-debug.keystore"
    out_apk = args.out or (work / "DisgaeaD2-Android-arm64.apk")

    if not args.skip_core or not (jnilibs / "libd2runtime.so").is_file():
        run([sys.executable, str(ROOT / "tools" / "build_android_core.py"),
             "--sdk", str(ROOT / "ps3recomp"), "--work", str(work), "--ndk", str(ndk), "--runtime-so"])
    if not args.skip_core or not (assets / "ferramentas.zip").is_file() or not (jnilibs / "libd2python.so").is_file():
        run([sys.executable, str(ROOT / "tools" / "build_android_kit.py"),
             "--sdk", str(ROOT / "ps3recomp"), "--kit", str(kit), "--ndk", str(ndk)])

    # 1. Compilar libd2android.so via CMake + NDK
    jni_build = work / "jni-build"
    run([
        "cmake", "-S", str(app_main / "cpp"), "-B", str(jni_build), "-G", "Ninja",
        f"-DCMAKE_TOOLCHAIN_FILE={ndk / 'build/cmake/android.toolchain.cmake'}",
        "-DANDROID_ABI=arm64-v8a", "-DANDROID_PLATFORM=android-29",
        "-DANDROID_STL=c++_static", "-DCMAKE_BUILD_TYPE=Release",
    ])
    run(["cmake", "--build", str(jni_build)])
    strip_bin = next((ndk / "toolchains" / "llvm" / "prebuilt").iterdir()) / "bin" / "llvm-strip.exe"
    if not strip_bin.is_file():
        strip_bin = strip_bin.with_name("llvm-strip")
    run([str(strip_bin), "--strip-unneeded", "-o", str(jnilibs / "libd2android.so"), str(jni_build / "libd2android.so")])
    for hook_so in sorted((jni_build / "adrenotools" / "src" / "hook").glob("*.so")):
        run([str(strip_bin), "--strip-unneeded", "-o", str(jnilibs / hook_so.name), str(hook_so)])

    # 2. Compilar recursos & AndroidManifest com aapt2 -> base.apk (staging sem acentos para o aapt2 do Windows)
    apk_work = work / "apk-build"
    if apk_work.exists():
        shutil.rmtree(apk_work)
    (apk_work / "gen").mkdir(parents=True)
    (apk_work / "cls").mkdir(parents=True)
    (apk_work / "dex").mkdir(parents=True)
    shutil.copytree(app_main / "res", apk_work / "res")
    manifest_text = (app_main / "AndroidManifest.xml").read_text(encoding="utf-8")
    if "package=" not in manifest_text:
        manifest_text = manifest_text.replace("<manifest ", '<manifest package="org.disgaead2.port" ', 1)
    (apk_work / "AndroidManifest.xml").write_text(manifest_text, encoding="utf-8")
    flat_zip = apk_work / "res.flata"

    run([str(aapt2), "compile", "--dir", str(apk_work / "res"), "-o", str(flat_zip)])
    base_apk = apk_work / "base.apk"
    gradle_text = (ROOT / "android" / "app" / "build.gradle").read_text(encoding="utf-8")
    vc_match = re.search(r"\bversionCode\s+(\d+)", gradle_text)
    vn_match = re.search(r"\bversionName\s+['\"]([^'\"]+)['\"]", gradle_text)
    version_code = vc_match.group(1) if vc_match else "29"
    version_name = vn_match.group(1) if vn_match else "1.0.1"
    run([
        str(aapt2), "link", "-I", str(plat_jar),
        "--manifest", str(apk_work / "AndroidManifest.xml"),
        "--min-sdk-version", "29", "--target-sdk-version", "35",
        "--version-code", version_code, "--version-name", version_name,
        "--rename-manifest-package", "org.disgaead2.port",
        "--java", str(apk_work / "gen"),
        "-o", str(base_apk), str(flat_zip),
    ])

    # 3. Compilar Java + D8
    shutil.copytree(app_main / "java", apk_work / "java")
    java_files = sorted(str(p) for p in (apk_work / "java").rglob("*.java"))
    java_files += sorted(str(p) for p in (apk_work / "gen").rglob("*.java"))
    run([
        str(javac), "--release", "17", "-encoding", "UTF-8",
        "-classpath", str(plat_jar), "-d", str(apk_work / "cls"), *java_files,
    ])
    class_files = sorted(str(p) for p in (apk_work / "cls").rglob("*.class"))
    run([str(d8), "--min-api", "29", "--lib", str(plat_jar), "--output", str(apk_work / "dex"), *class_files], env=tool_env)

    # 4. Montar APK unaligned (libs page-aligned / uncompressed para dlopen direto; assets compactados)
    unaligned = apk_work / "unaligned.apk"
    with zipfile.ZipFile(base_apk, "r") as src, zipfile.ZipFile(unaligned, "w", compression=zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            dst.writestr(item, src.read(item.filename))
        for dex in sorted((apk_work / "dex").glob("*.dex")):
            dst.write(dex, dex.name, compress_type=zipfile.ZIP_DEFLATED)
        for asset in sorted(assets.rglob("*")):
            if asset.is_file():
                rel = asset.relative_to(assets).as_posix()
                # ferramentas.zip ja vem compactada; armazenar evita dupla compressao
                comp = zipfile.ZIP_STORED if asset.suffix == ".zip" else zipfile.ZIP_DEFLATED
                dst.write(asset, f"assets/{rel}", compress_type=comp)
        for so in sorted(jnilibs.glob("*.so")):
            dst.write(so, f"lib/arm64-v8a/{so.name}", compress_type=zipfile.ZIP_STORED)

    # 5. Zipalign (alinhamento de 16 KB para libs nativas) + assinar
    aligned = apk_work / "aligned.apk"
    run([str(zipalign), "-f", "-P", "16", "4", str(unaligned), str(aligned)])
    out_apk.parent.mkdir(parents=True, exist_ok=True)
    run([
        str(apksigner), "sign",
        "--ks", str(keystore), "--ks-key-alias", "d2debug",
        "--ks-pass", "pass:android", "--key-pass", "pass:android",
        "--out", str(out_apk), str(aligned),
    ], env=tool_env)
    run([str(apksigner), "verify", str(out_apk)], env=tool_env)
    print(f"APK pronto e verificado: {out_apk} ({out_apk.stat().st_size / (1024 * 1024):.1f} MB)")


if __name__ == "__main__":
    main()

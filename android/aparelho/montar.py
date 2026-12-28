#!/usr/bin/env python3
"""Compila libd2game.so e a traducao PT-BR no aparelho Android a partir da copia do jogador."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import types

# Hashes SHA-256 exatos das versoes suportadas (patches/LIFTS.json e import_owned_pkg.py).
VERSIONS = {
    "0257bc3ab6a63f55b0a8722fa54f7d5278a568941bdff7817934a891fcb0cbb": {
        "ver": "100", "region": "eu", "title": "BLES01939",
        "movie": ["0015FD14", "0015F9F4", "0015F680"],
        "native": [],
        "text": ["000968A0"],
    },
    "0ba5683248b00a5cdb75d52a640f8b8bc30fd16a16181549cd605f7b09645447": {
        "ver": "100", "region": "us100", "title": "BLUS31313",
        "movie": ["0015FD14", "0015F9F4", "0015F680"],
        "native": [],
        "text": ["000968A0"],
    },
    "0ec183e580a270b0bb1b3a554794a9e4ec2d57a2be251ebdcf81fe21b78d225c": {
        "ver": "140", "region": "us140", "title": "BLUS31313",
        "movie": ["001686AC", "00168304", "00167FC8"],
        "native": ["002FE4AC", "0033D91C"],
        "text": ["00098B20"],
    },
    "e30b3c7f83486a491f175be88642b778c0bcc3b2615272e7b44c072120026850": {
        "ver": "130", "region": "jp130", "title": "BLJS10206",
        "movie": ["00166B9C", "001667F4", "001664B8"],
        "native": ["002F7C88", "003370F8"],
        "text": [],
    },
}

UI_NAMES_140 = [
    "00049A70", "0004ABC8", "0005E798", "00081E2C", "000F1B34", "0017D84C",
    "0018FCF0", "0018FD64", "00192C60", "00192D54", "0019AE90", "0019BF58",
    "0019C044", "0019CBC4", "0019CF7C", "0019D904", "0019DC84", "0019DF10",
    "0023F1C8", "0024CFDC",
]

FUNC_SIG_RE = re.compile(r"^(void func_([0-9A-F]{8})\(ppu_context\* ctx\) \{)", re.MULTILINE)


class MontarError(Exception):
    def __init__(self, key: str, detail: str = ""):
        super().__init__(f"{key}: {detail}" if detail else key)
        self.key = key
        self.detail = detail


def progress(permille: int, phase: str) -> None:
    p = max(0, min(1000, int(permille)))
    print(f"P {p} {phase}", flush=True)


def detail(msg: str) -> None:
    print(f"D {msg}", flush=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def alias_crypto() -> None:
    """Expoe Cryptodome como Crypto para import_owned_pkg.py e prepare_owned_self.py."""
    if "Crypto" in sys.modules:
        return
    try:
        import Cryptodome
        import Cryptodome.Cipher
        import Cryptodome.Cipher.AES
        import Cryptodome.Util
        import Cryptodome.Util.strxor
    except ImportError:
        return
    crypto = types.ModuleType("Crypto")
    crypto.Cipher = Cryptodome.Cipher
    crypto.Util = Cryptodome.Util
    sys.modules["Crypto"] = crypto
    sys.modules["Crypto.Cipher"] = Cryptodome.Cipher
    sys.modules["Crypto.Cipher.AES"] = Cryptodome.Cipher.AES
    sys.modules["Crypto.Util"] = Cryptodome.Util
    sys.modules["Crypto.Util.strxor"] = Cryptodome.Util.strxor


def mem_available_mb() -> int:
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii", errors="ignore").splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    except OSError:
        pass
    return 4096


def install_packages(ferr: Path, hdd: Path, up_dir: Path, pkg_args: list[Path]) -> bool:
    """Instala cada .pkg em dev_hdd0 e avisa o app com uma linha por pacote: "K estado titulo arquivo detalhe".
    O que foi instalado sai da pasta updates (era so uma copia feita pelo app). Devolve False se algum falhou."""
    staged = sorted(up_dir.glob("*.pkg")) if up_dir.is_dir() else []
    pkgs = [p for p in [*pkg_args, *staged] if p.is_file()]
    if not pkgs:
        return True
    alias_crypto()
    sys.path.insert(0, str(ferr / "tools"))
    import import_owned_pkg as pkg_mod

    def report(state: str, title: str, path: Path, extra: str = "") -> None:
        print("K " + "\t".join((state, title, path.name, " ".join(str(extra).split()))), flush=True)

    def done(path: Path) -> None:
        if path in staged:
            try:
                path.unlink(missing_ok=True)
            except OSError:   # copiado pelo USB: o app le, mas nao apaga; na proxima vez aparece como ja instalado
                pass

    fine = True
    us_jp: dict[str, Path] = {}
    for i, p in enumerate(pkgs):
        progress(20 + 60 * i // len(pkgs), "pacotes")
        title = "-"
        try:
            pack = pkg_mod.Package(p)
            title, version = pack.title, pack.app_ver
            pack.close()
            if title == "BLJS10206":
                us_jp[version] = p
                continue
            report(pkg_mod.install(p, hdd, replace=True), title, p)
            done(p)
        except (OSError, ValueError) as e:
            fine = False
            report("error", title, p, e)
            done(p)   # um arquivo recusado nao atrapalha a proxima montagem; o original continua com o jogador
    if us_jp:
        missing = [v for v in pkg_mod.JP_UPDATES if v not in us_jp]
        if missing:
            for p in us_jp.values():
                report("waiting", "BLJS10206", p, ", ".join(missing))
        else:
            try:
                pkg_mod.install_jp(list(us_jp.values()), hdd)
                for p in us_jp.values():
                    report("installed", "BLJS10206", p)
                    done(p)
            except (OSError, ValueError) as e:
                fine = False
                for p in us_jp.values():
                    report("error", "BLJS10206", p, e)
    return fine


def find_ps3_game(dados: Path) -> Path | None:
    for cand in (dados / "PS3_GAME", dados / "game-app" / "PS3_GAME", dados / "game" / "PS3_GAME"):
        if cand.is_dir():
            return cand
    return None


def find_eboot(ferr: Path, dados: Path, hdd: Path, work: Path) -> tuple[Path, dict]:
    """Localiza o executavel (JP 1.30 -> US 1.40 -> disco EBOOT.elf/BIN) e valida o SHA-256."""
    candidates = [
        hdd / "game" / "BLJS10206" / "USRDIR" / "EBOOT.BIN",
        hdd / "game" / "BLUS31313" / "USRDIR" / "EBOOT.BIN",
    ]
    ps3_game = find_ps3_game(dados)
    if ps3_game:
        candidates.extend([
            ps3_game / "USRDIR" / "EBOOT.elf",
            ps3_game / "USRDIR" / "EBOOT.BIN",
        ])
    decoded_out = work / "EBOOT.elf"
    saw_encrypted = False

    for cand in candidates:
        if not cand.is_file():
            continue
        with cand.open("rb") as f:
            magic = f.read(64)
        if magic.startswith(b"\x7fELF"):
            digest = sha256_file(cand)
            if digest in VERSIONS:
                return cand, VERSIONS[digest]
            # Nota: LIFTS.json upstream traz um hash EU de 63 chars; para BLES01939, valida PARAM.SFO + e_entry 0x3E0EE8.
            sfo = ps3_game / "PARAM.SFO" if ps3_game else None
            if len(magic) >= 32 and magic[:7] == b"\x7fELF\x02\x02\x01" and sfo and sfo.is_file() and b"BLES01939" in sfo.read_bytes():
                entry = int.from_bytes(magic[24:32], "big")
                if entry == 0x3E0EE8:
                    return cand, VERSIONS["0257bc3ab6a63f55b0a8722fa54f7d5278a568941bdff7817934a891fcb0cbb"]
            raise MontarError("e_exe_versao", f"{cand.name} ({digest[:12]})")
        if magic[:4] == b"SCE\x00":
            saw_encrypted = True
            alias_crypto()
            sys.path.insert(0, str(ferr / "tools"))
            import prepare_owned_self as self_mod
            try:
                blob = self_mod.decode(cand.read_bytes())
            except ValueError:
                continue
            digest = hashlib.sha256(blob).hexdigest()
            if digest in VERSIONS:
                tmp = decoded_out.with_suffix(".elf.tmp")
                tmp.write_bytes(blob)
                tmp.replace(decoded_out)
                return decoded_out, VERSIONS[digest]

    if saw_encrypted:
        raise MontarError(
            "e_cripto",
            "O EBOOT.BIN do disco esta criptografado. Use EBOOT.elf descriptografado ou atualizacao US 1.40 / JP 1.10-1.30 (.pkg).",
        )
    raise MontarError("e_sem_exe", "EBOOT.elf ou atualizacao .pkg nao encontrados.")


def build_translation(ferr: Path, dados: Path, hdd: Path, traducao_dir: Path, eboot: Path, info: dict) -> None:
    if info["region"] == "jp130":
        return
    overlay = traducao_dir / "overlay"
    menu_out = traducao_dir / "menu.bin"
    stamp = traducao_dir / ".ok"
    want_tag = f"{info['region']}:{eboot.stat().st_size}"
    if stamp.is_file() and stamp.read_text(encoding="utf-8").strip() == want_tag and overlay.is_dir() and menu_out.is_file():
        return

    sys.path.insert(0, str(ferr / "traducao"))
    import translation as tr

    ps3_game = find_ps3_game(dados)
    if not ps3_game:
        return
    texts_dir = ferr / "traducao" / "pt-BR"
    read = tr.folder_reader(ps3_game)
    upd_dir = hdd / "game" / "BLUS31313"
    if info["ver"] == "140" and upd_dir.is_dir():
        read = tr.with_update(read, upd_dir)

    last_pct = [100]

    def on_tr(done: int, total: int) -> None:
        if total > 0:
            pct = 80 + int(done * 70 / total)
            if pct != last_pct[0]:
                last_pct[0] = pct
                progress(pct, "traducao")

    detail("Aplicando traducao PT-BR em START*.dat...")
    tr.build(read, tr.load(texts_dir), overlay, progress=on_tr, tables=tr.load(texts_dir, "table-*.json"))
    (overlay / "cache").mkdir(parents=True, exist_ok=True)
    detail("Gerando traducoes de menu...")
    if menu_out.is_dir():
        shutil.rmtree(menu_out)
    old_dir = traducao_dir / "menu_pt.bin"
    if old_dir.is_dir():
        shutil.rmtree(old_dir)
    tr.build_menu(eboot, tr.load(texts_dir, "menu-*.json"), traducao_dir)
    stamp.write_text(want_tag, encoding="utf-8")


def load_ui_overrides(ferr: Path, eboot: Path, funcs_json: Path, work: Path, ver: str) -> list[str]:
    if ver == "140":
        return list(UI_NAMES_140)
    if ver == "100":
        txt = (ferr / "port" / "src" / "d2_ui_map.h").read_text(encoding="utf-8")
        out = []
        for name in UI_NAMES_140:
            m = re.search(rf"#define\s+d2_original_{name}\s+d2_original_([0-9A-F]+)", txt)
            if not m:
                raise MontarError("e_geral", f"d2_ui_map.h sem mapeamento para {name}")
            out.append(m.group(1))
        return out
    # JP 1.30: resolver pelo corpo das funcoes em d2_ui_find.py
    out_hdr = work / "d2_ui_map_130.h"
    cmd = [
        sys.executable, "-u", str(ferr / "port" / "src" / "d2_ui_find.py"),
        "--elf", str(eboot), "--functions", str(funcs_json), "--out", str(out_hdr),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    places = res.stdout.strip()
    out = []
    for name in UI_NAMES_140:
        m = re.search(rf"{name}=([0-9A-F]+)", places)
        if not m:
            raise MontarError("e_geral", f"d2_ui_find.py nao encontrou {name}")
        out.append(m.group(1))
    return out


def patch_ppu_sources(ferr: Path, lift_dir: Path, patched_dir: Path, info: dict, ui_addrs: list[str]) -> list[Path]:
    """Aplica overrides D2, cheats e noinline/optnone nos fontes PPU gerados."""
    cheats_cfg = json.loads((ferr / "port" / "d2_cheats.v1.json").read_text(encoding="utf-8"))
    ver = info["ver"]
    profile_idx = 0 if ver == "100" else 2 if ver == "130" else 1
    hooks = cheats_cfg["versions"][profile_idx]["hooks"]
    cheat_addrs = {hooks["exp"]: "exp", hooks["sp"]: "sp", hooks["shop"]: "shop"}

    override_addrs = set(info["movie"] + info["native"] + info["text"] + ui_addrs)

    if ver == "100":
        dmg_site = "        ctx->gpr[0] = ctx->gpr[0] - ctx->gpr[31];\n        vm_write64(ctx->gpr[9] + 0x1070, ctx->gpr[0]);\nloc_000E8958:"
        dmg_entity = 26
    elif ver == "130":
        dmg_site = "        ctx->gpr[0] = ctx->gpr[0] - ctx->gpr[30];\n        vm_write64(ctx->gpr[9] + 0x1070, ctx->gpr[0]);\n        goto loc_000ED268;"
        dmg_entity = 25
    else:
        dmg_site = "        ctx->gpr[0] = ctx->gpr[0] - ctx->gpr[30];\n        vm_write64(ctx->gpr[9] + 0x1070, ctx->gpr[0]);\n        goto loc_000EEA40;"
        dmg_entity = 25

    patched_dir.mkdir(parents=True, exist_ok=True)
    out_sources: list[Path] = []
    sources = sorted(lift_dir.glob("*.cpp"))
    if not sources:
        sources = sorted(lift_dir.glob("*.c"))

    for src in sources:
        text = src.read_text(encoding="utf-8")
        # Funcoes muito grandes (> 6000 linhas) recebem optnone para nao estourar a RAM no Clang do celular.
        matches = list(FUNC_SIG_RE.finditer(text))
        large_addrs: set[str] = set()
        for idx, m in enumerate(matches):
            end_pos = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
            if text.count("\n", m.start(), end_pos) >= 6000:
                large_addrs.add(m.group(2))

        def repl_sig(m: re.Match[str]) -> str:
            sig, addr = m.group(1), m.group(2)
            if addr in cheat_addrs:
                return f"void d2_cheat_original_{cheat_addrs[addr]}(ppu_context* ctx) {{"
            if addr in override_addrs:
                return f"void d2_original_{addr}(ppu_context* ctx) {{"
            if addr in large_addrs:
                return f"__attribute__((noinline, optnone)) {sig}"
            return sig

        new_text = FUNC_SIG_RE.sub(repl_sig, text)
        if dmg_site in new_text:
            repl_dmg = dmg_site.replace(
                "        vm_write64(ctx->gpr[9] + 0x1070, ctx->gpr[0]);",
                f"        ctx->gpr[0] = d2_cheats_damage(ctx->gpr[{dmg_entity}], ctx->gpr[9], ctx->gpr[0]);\n        vm_write64(ctx->gpr[9] + 0x1070, ctx->gpr[0]);",
            )
            new_text = 'extern "C" unsigned long long d2_cheats_damage(unsigned long long, unsigned long long, unsigned long long);\n' + new_text.replace(dmg_site, repl_dmg, 1)

        dst = patched_dir / src.name
        if not dst.is_file() or dst.read_text(encoding="utf-8") != new_text:
            dst.write_text(new_text, encoding="utf-8")
        out_sources.append(dst)
    return out_sources


def lift_program(ferr: Path, eboot: Path, work: Path, info: dict) -> tuple[list[Path], list[Path]]:
    """Executa ppu_loader, ppu_lifter (--jobs 1 --chunk-lines 15000) e build_spu_workloads."""
    out_meta = work / "meta"
    lift_dir = work / "lift"
    spu_dir = work / "spu"
    patched_dir = work / "patched"
    done_marker = work / ".lift_done"
    elf_hash = sha256_file(eboot)

    if done_marker.is_file() and done_marker.read_text(encoding="utf-8").strip() == elf_hash:
        detail("Codigo ja convertido; retomando compilacao...")
        ui_addrs = load_ui_overrides(ferr, eboot, out_meta / "EBOOT.functions.json", work, info["ver"])
        ppu_srcs = patch_ppu_sources(ferr, lift_dir, patched_dir, info, ui_addrs)
        spu_srcs = sorted(spu_dir.glob("*/spu_recomp.c"))
        if spu_srcs:
            for gen in ("spu_workloads.c", "jobmods_register.c", "taskset_policy_bytes.c"):
                g = spu_dir / gen
                if g.is_file():
                    spu_srcs.append(g)
            spu_srcs.append(ferr / "sdk" / "runtime" / "spu" / "spu_dispatch_mt.c")
        return ppu_srcs, spu_srcs

    out_meta.mkdir(parents=True, exist_ok=True)
    lift_dir.mkdir(parents=True, exist_ok=True)
    tools = ferr / "sdk" / "tools"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(tools) + os.pathsep + env.get("PYTHONPATH", "")

    progress(180, "conversao")
    detail("Analisando funcoes do EBOOT...")
    subprocess.run([sys.executable, "-u", str(tools / "ppu_loader.py"), str(eboot), "--output", str(out_meta)], env=env, check=True)

    progress(240, "conversao")
    detail("Convertendo codigo PPU para C++ (com HLE stubs)...")
    subprocess.run(
        [
            sys.executable, "-u", str(tools / "ppu_lifter.py"),
            str(eboot), "--functions", str(out_meta / "EBOOT.functions.json"),
            "--hle-stubs", str(out_meta / "EBOOT.imports.json"),
            "--output", str(lift_dir), "--jobs", "1", "--chunk-lines", "15000",
        ],
        env=env, check=True,
    )

    progress(340, "conversao")
    detail("Extraindo e convertendo imagens SPU...")
    if spu_dir.exists():
        shutil.rmtree(spu_dir)
    spu_images = spu_dir / "images"
    subprocess.run(
        [sys.executable, "-u", str(tools / "extract_spu_images.py"), str(eboot), "--output", str(spu_images)],
        env=env, check=True,
    )
    if any(spu_images.glob("*.elf")):
        subprocess.run(
            [
                sys.executable, "-u", str(tools / "build_spu_workloads.py"),
                "--images", str(spu_images), "--lifted", str(spu_dir),
                "--out", str(spu_dir / "spu_workloads.c"),
                "--register-fn", "d2_spu_register_all", "--constructor",
                "--title", f"Disgaea D2 {info['title']}", "--relift",
            ],
            env=env, check=True,
        )

    ui_addrs = load_ui_overrides(ferr, eboot, out_meta / "EBOOT.functions.json", work, info["ver"])
    ppu_srcs = patch_ppu_sources(ferr, lift_dir, patched_dir, info, ui_addrs)
    spu_srcs = sorted(spu_dir.glob("*/spu_recomp.c"))
    if spu_srcs:
        for gen in ("spu_workloads.c", "jobmods_register.c", "taskset_policy_bytes.c"):
            g = spu_dir / gen
            if g.is_file():
                spu_srcs.append(g)
        spu_srcs.append(ferr / "sdk" / "runtime" / "spu" / "spu_dispatch_mt.c")
    done_marker.write_text(elf_hash, encoding="utf-8")
    return ppu_srcs, spu_srcs


def compile_and_link(
    ferr: Path, work: Path, runtime_so: Path, out_so: Path,
    ppu_srcs: list[Path], spu_srcs: list[Path], info: dict, jobs_override: int | None,
) -> None:
    clang_bin = Path(os.environ.get("D2_CLANG_BIN", "") or (ferr / "bin" / "clang"))
    lld_bin = Path(os.environ.get("D2_LLD_BIN", "") or (ferr / "bin" / "ld.lld"))
    ver = info["ver"]

    inc_common = [
        f"-I{work / 'lift'}",
        f"-I{work}",
        f"-I{ferr / 'port'}",
        f"-I{ferr / 'port' / 'android'}",
        f"-I{ferr / 'port' / 'src'}",
        f"-I{ferr / 'vendor'}",
        f"-I{ferr / 'sdk' / 'include'}",
        f"-I{ferr / 'sdk' / 'runtime' / 'ppu'}",
        f"-I{ferr / 'sdk' / 'runtime' / 'spu'}",
        f"-I{ferr / 'sdk' / 'runtime' / 'memory'}",
        f"-I{ferr / 'sdk' / 'runtime' / 'syscalls'}",
        f"-I{ferr / 'sdk' / 'runtime' / 'platform'}",
        f"-I{ferr / 'sdk' / 'libs' / 'codec'}",
        f"-I{ferr / 'sdk' / 'libs' / 'system'}",
        "-isystem", str(ferr / "sysroot" / "usr" / "include" / "c++" / "v1"),
        "-isystem", str(ferr / "clang" / "21" / "include"),
        "-isystem", str(ferr / "sysroot" / "usr" / "include" / "aarch64-linux-android"),
        "-isystem", str(ferr / "sysroot" / "usr" / "include"),
    ]
    res_flags = [] if os.environ.get("D2_CLANG_BIN") else ["-resource-dir", str(ferr / "clang" / "21")]
    base_flags = [
        "--target=aarch64-none-linux-android29",
        *res_flags,
        "-nostdinc", "-nostdinc++",
        "-fPIC", "-DANDROID", f"-DD2_GAME_VERSION={ver}",
        f"-DD2_CHEATS_VERSION={ver}", "-DD2_NATIVE_UI=1", "-DD2_ANDROID_SPLIT=1",
        "-fno-strict-aliasing", "-DNDEBUG",
        "-include", str(ferr / "port" / "android" / "d2_android_ucontext.h"),
    ] + inc_common

    hook_files = [
        ferr / "port" / "android" / "d2_game_entry.cpp",
        ferr / "port" / "src" / "d2_cheats.cpp",
        ferr / "port" / "src" / "d2_native_options.cpp",
        ferr / "port" / "src" / "d2_movie.cpp",
        ferr / "port" / "src" / "d2_audio.cpp",
        ferr / "port" / "src" / "d2_debug_warp.cpp",
    ]
    if info["native"]:
        hook_files.extend([ferr / "port" / "src" / "d2_shader.cpp", ferr / "port" / "src" / "d2_fill.cpp"])
    if info["text"]:
        hook_files.append(ferr / "port" / "src" / "d2_text.cpp")

    obj_dir = work / "obj"
    obj_dir.mkdir(parents=True, exist_ok=True)

    kit_tag = (ferr / ".chave").read_bytes() if (ferr / ".chave").is_file() else b""
    tasks: list[tuple[str, Path, Path, list[str]]] = []
    for src in hook_files:
        tag = hashlib.sha256((src.read_bytes() + ver.encode() + kit_tag)).hexdigest()[:16]
        obj = obj_dir / f"hook_{src.stem}_{tag}.o"
        flags = [
            "-x", "c++", "-std=gnu++20", "-O3", "-Wall", "-Wno-unused-parameter",
        ]
        tasks.append((src.name, src, obj, flags))

    def has_huge_static_init(path: Path) -> bool:
        text = path.read_text(encoding="latin-1", errors="ignore")
        for m in re.finditer(r"(?m)^void func_([0-9A-F]{8})\(ppu_context\* ctx\) \{", text):
            end = text.find("\n}", m.end())
            if end - m.end() < 200_000:
                continue
            start = text[m.end():m.end() + 6000]
            first = start.find("(int32_t)ctx->gpr[3]; int64_t b = (int64_t)1;")
            second = start.find("(int32_t)ctx->gpr[4]; int64_t b = (int32_t)ctx->gpr[")
            if 0 <= first < second and "| 0xFFFF;" in start[:second]:
                return True
        return False

    avail = mem_available_mb()
    ppu_opt_default = "-O2" if avail >= 1800 else "-O1"
    for src in ppu_srcs:
        opt = "-O1" if (ppu_opt_default == "-O1" or has_huge_static_init(src)) else "-O2"
        tag = hashlib.sha256((src.read_bytes() + ver.encode() + opt.encode())).hexdigest()[:16]
        obj = obj_dir / f"ppu_{src.stem}_{tag}.o"
        flags = ["-x", "c++", "-std=gnu++20", opt, "-w", "-ffp-contract=off"]
        tasks.append((src.name, src, obj, flags))

    for src in spu_srcs:
        tag = hashlib.sha256((src.read_bytes() + ver.encode() + kit_tag)).hexdigest()[:16]
        prefix = src.parent.name if src.name == "spu_recomp.c" else "rt"
        obj = obj_dir / f"spu_{prefix}_{src.stem}_{tag}.o"
        flags = ["-x", "c", "-std=gnu17", "-O3", "-w", "-DSPU_USE_DISPATCH_MT", f"-I{src.parent}"]
        tasks.append((f"{prefix}/{src.name}", src, obj, flags))

    pending = [t for t in tasks if not t[2].is_file()]
    already = len(tasks) - len(pending)
    total = len(tasks)

    cpus = os.cpu_count() or 4
    if jobs_override is not None:
        jobs = max(1, jobs_override)
    else:
        per_job_mb = 1200 if ppu_opt_default == "-O2" else 900
        max_by_ram = max(1, avail // per_job_mb)
        jobs = min(cpus, max_by_ram, 3 if ppu_opt_default == "-O2" else 4)

    detail(f"Compilando {len(pending)}/{total} unidades ({ppu_opt_default}) com {jobs} thread(s) ({avail} MB livres)...")

    def run_cc(item: tuple[str, Path, Path, list[str]]) -> str:
        label, src, obj, extra = item
        tmp = obj.with_suffix(".o.tmp")
        cmd = [str(clang_bin)] + base_flags + extra + ["-c", str(src), "-o", str(tmp)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise MontarError("e_compilacao", f"{label}:\n{r.stderr[-1500:]}")
        tmp.replace(obj)
        return label

    done = already
    if pending:
        with ThreadPoolExecutor(max_workers=jobs) as ex:
            futs = [ex.submit(run_cc, item) for item in pending]
            for fut in as_completed(futs):
                label = fut.result()
                done += 1
                progress(400 + int(done * 520 / max(1, total)), "compilacao")
                detail(f"[{done}/{total}] {label}")
    else:
        progress(920, "compilacao")

    progress(940, "ligacao")
    detail("Ligando libd2game.so...")
    syslib = ferr / "sysroot" / "lib"
    all_objs = [str(t[2]) for t in tasks]
    out_tmp = out_so.with_suffix(".so.tmp")
    out_so.parent.mkdir(parents=True, exist_ok=True)
    link_cmd = [
        "ld.lld",
        "-shared", "-soname", "libd2game.so", "--export-dynamic", "-z", "now", "-z", "defs",
        "--eh-frame-hdr", "-EL", "-m", "aarch64linux", "--fix-cortex-a53-843419",
        str(syslib / "crtbegin_so.o"),
        *all_objs,
        str(runtime_so),
        str(syslib / "libc++_static.a"),
        str(syslib / "libc++abi.a"),
        str(syslib / "libunwind.a"),
        str(syslib / "libclang_rt.builtins-aarch64-android.a"),
        str(syslib / "libandroid.so"),
        str(syslib / "liblog.so"),
        str(syslib / "libm.so"),
        str(syslib / "libdl.so"),
        str(syslib / "libc.so"),
        str(syslib / "crtend_so.o"),
        "-o", str(out_tmp),
    ]
    r = subprocess.run(link_cmd, executable=str(lld_bin), capture_output=True, text=True)
    if r.returncode != 0:
        raise MontarError("e_ligacao", r.stderr[-2000:])
    out_tmp.replace(out_so)
    progress(1000, "pronto")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ferr", required=True, type=Path)
    ap.add_argument("--dados", required=True, type=Path)
    ap.add_argument("--hdd", type=Path, default=None)
    ap.add_argument("--updates", type=Path, default=None)
    ap.add_argument("--work", required=True, type=Path)
    ap.add_argument("--runtime", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--traducao", type=Path, default=None)
    ap.add_argument("--pkg", type=Path, action="append", default=[])
    ap.add_argument("--jobs", type=int, default=None)
    ap.add_argument("--only-packages", action="store_true", help="so instala os .pkg (DLC / atualizacao), sem montar o jogo")
    args = ap.parse_args()

    try:
        args.work.mkdir(parents=True, exist_ok=True)
        hdd = args.hdd if args.hdd is not None else (args.dados / "dev_hdd0")
        up_dir = args.updates if args.updates is not None else (args.dados / "updates")
        progress(20, "firmware")
        fine = install_packages(args.ferr, hdd, up_dir, args.pkg)
        if args.only_packages:
            progress(1000, "pronto")
            return 0 if fine else 1
        eboot, info = find_eboot(args.ferr, args.dados, hdd, args.work)
        detail(f"Versao detectada: {info['title']} ({info['region']})")

        if args.traducao is not None:
            progress(80, "traducao")
            build_translation(args.ferr, args.dados, hdd, args.traducao, eboot, info)

        ppu_srcs, spu_srcs = lift_program(args.ferr, eboot, args.work, info)
        compile_and_link(args.ferr, args.work, args.runtime, args.out, ppu_srcs, spu_srcs, info, args.jobs)
        return 0
    except MontarError as e:
        print(f"E {e.key} {e.detail}", flush=True)
        return 1
    except Exception as e:
        print(f"E e_geral {e}", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

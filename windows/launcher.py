"""Windows first-run assistant. All game-derived output stays on this PC."""
import hashlib
from datetime import datetime
import io
import json
import os
from pathlib import Path
import queue
import re
import runpy
import shutil
import struct
import subprocess
import sys
import sysconfig  # Required by CMake's interpreter probes inside the frozen worker.
import threading
import urllib.request
import uuid
import zipfile

from profile_home import GRAPHICS, is_standalone, profile_kind

ROOT = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1]))
OFFICIAL_RELEASE = (ROOT / 'vendor/official-release.json').is_file()
# The release number lives in VERSION at the repository root (copied into the package payload).
RELEASE_VERSION = next((p.read_text(encoding='utf-8').strip() for p in (ROOT / 'VERSION', ROOT / 'payload/VERSION')
                        if p.is_file()), '0.0.0')
VERSION = RELEASE_VERSION if OFFICIAL_RELEASE else '0.1.51-vulkan-mixed-sequence-preview'
_standalone = '--standalone-test' in sys.argv or (ROOT / 'vendor/standalone.json').is_file()
_clean_iso = '--iso-clean-test' in sys.argv or (getattr(sys, 'frozen', False) and 'ISO-Clean' in Path(sys.executable).stem)
# Test channel (package_launcher.py --test-channel): everything lives in 'dados-teste' next to the executable,
# so testing a new SDK never touches the player's real profile, saves or trophies in LOCALAPPDATA.
TEST_CHANNEL = getattr(sys, 'frozen', False) and (ROOT / 'vendor/test-channel.json').is_file()
HOME = (Path(os.environ['RECOMPLAUNCHER_DATA']) if os.environ.get('RECOMPLAUNCHER_DATA')
        else (Path(sys.executable).resolve().parent / 'dados-teste' if TEST_CHANNEL else Path(os.environ.get('LOCALAPPDATA', Path.home()))) / (
            'DisgaeaD2Recomp-Graphics-Preview' if (ROOT / 'vendor/graphics.json').is_file() else 'DisgaeaD2Recomp-Standalone' if _standalone else 'DisgaeaD2Recomp-ISO-Clean' if _clean_iso else 'DisgaeaD2Recomp'))
ELF_SHA = '0ec183e580a270b0bb1b3a554794a9e4ec2d57a2be251ebdcf81fe21b78d225c'
# European disc/update executable (BLES01939). Same code layout as the US 1.00 build; preview support.
EU_ELF_SHA = '0257bc3ab36a63f55b0a8722fa54f7d5278a568941bdff7817934a891fcb0cbb'
# Japanese disc/update executable (BLJS10206 1.30); experimental preview, contributed by DesertDoggy.
JP_ELF_SHA = 'e30b3c7f83486a491f175be88642b778c0bcc3b2615272e7b44c072120026850'
PROFILE_FILES = {'us140': ('port/build-windows-140/DisgaeaD2Recomp.exe', 'work/v140/EBOOT.elf'),
                 'eu100': ('port/build-windows-eu/DisgaeaD2Recomp.exe', 'work/eu/EBOOT.elf'),
                 'jp130': ('port/build-windows-130/DisgaeaD2Recomp.exe', 'work/v130/EBOOT.elf')}
# Generated-code layout and executable version used to build the Android core for each profile.
PROFILE_LAYOUT = {'us140': ('port-140-windows-generated', 'recomp-140', 'out-140', 'spu-140', '140'),
                  'eu100': ('port-eu-windows-generated', 'recomp-eu', 'out-eu', 'spu-eu', '100'),
                  'jp130': ('port-130-windows-generated', 'recomp-130', 'out-130', 'spu-130', '130')}


def profile_name(config):
    return config.get('profile') if config.get('profile') in PROFILE_FILES else 'us140'


def profile_files(config, repo):
    exe, elf = PROFILE_FILES[profile_name(config)]
    return Path(repo) / exe, Path(repo) / elf
RPCS3_URL = 'https://github.com/RPCS3/rpcs3-binaries-win/releases/download/build-2ba2f75bcea7ef6bdd687046c7fcfb790faf9853/rpcs3-v0.0.43-20284-2ba2f75b_win64_msvc.7z'
RPCS3_SHA = '8914810c74508b0e53c6b6cb39d4ed334ecee99639973062d259b1481bfa1720'
FIRMWARE_URL = 'http://dus01.ps3.update.playstation.net/update/ps3/image/us/2026_0318_a2b60b6ac1d2e49e230144345616927c/PS3UPDAT.PUP'
FIRMWARE_SHA = '158471fd834f8ea8036136b6aab43cd86c7ba73d79ca30e0af3c0fe0001cf365'


class StageFailure(RuntimeError):
    def __init__(self, label, returncode, log):
        self.returncode = returncode
        super().__init__(label + ' falhou (codigo ' + str(returncode) + '). Consulte ' + str(log))


def completed_firmware_install(directory, previous_log_sha, returncode):
    """Recover only the observed native abort after an explicitly completed install."""
    log = Path(directory) / 'log/RPCS3.log'
    if returncode != 3221226505 or not firmware_present(directory) or not log.is_file():
        return False
    if digest(log) == previous_log_sha:
        return False
    text = log.read_text(encoding='utf-8', errors='replace')
    return '--installfw' in text and 'GUI: Successfully installed PS3 firmware version ' in text


def completed_update_install(directory, package, previous_log_sha, returncode):
    """Recover only the observed US 1.40 package completion, not arbitrary DLC failures.

    The caller subsequently decrypts a fresh copy and checks the supported ELF hash.
    """
    directory, package = Path(directory), Path(package)
    log = directory / 'log/RPCS3.log'
    update = directory / 'dev_hdd0/game/BLUS31313'
    if returncode != 3221226505 or not log.is_file():
        return False
    if digest(log) == previous_log_sha:
        return False
    if not all((update / name).is_file() for name in
               ('PARAM.SFO', 'USRDIR/EBOOT.BIN', 'USRDIR/Data/START_7.dat')):
        return False
    text = log.read_text(encoding='utf-8', errors='replace').replace('\\', '/')
    expected = 'GUI: Successfully installed ' + str(package).replace('\\', '/')
    return '--installpkg' in text and bool(re.search(
        re.escape(expected) + r' \(title_id=BLUS31313, title=[^\r\n]*, version=01\.40\)\.', text))


def completed_dlc_install(directory, package, previous_log_sha, returncode):
    """Verify the observed NPUB31321 flag package after the helper's native abort.

    Installation completion is distinct from in-game recognition. Never accept
    arbitrary package payloads or skip the subsequent supported ELF check.
    """
    directory, package = Path(directory), Path(package)
    log = directory / 'log/RPCS3.log'
    if returncode != 3221226505 or not log.is_file() or digest(log) == previous_log_sha:
        return False
    text = log.read_text(encoding='utf-8', errors='replace').replace('\\', '/')
    expected = 'GUI: Successfully installed ' + str(package).replace('\\', '/')
    if '--installpkg' not in text or not re.search(
            re.escape(expected) + r' \(title_id=NPUB31321, title=[^\r\n]*, version=01\.00\)\.', text):
        return False
    entries = re.findall(r"PKG: Entry: type=(0x[0-9A-Fa-f]+), name='([^'\r\n]+)'", text)
    directories = {'USRDIR', 'USRDIR/Data', 'USRDIR/Data/flag'}
    if any((int(kind, 16) & 0xff) not in (3, 4) or
           ((int(kind, 16) & 0xff) == 4 and name not in directories)
           for kind, name in entries):
        return False
    files = {name for kind, name in entries if int(kind, 16) & 0xff == 3}
    flags = {name for name in files if re.fullmatch(r'USRDIR/Data/flag/flag\d{8}\.edat', name)}
    metadata = {'PS3LOGO.DAT', 'PARAM.SFO', 'ICON0.PNG', 'PIC1.PNG'}
    if not flags or 'PARAM.SFO' not in files or files - flags - metadata:
        return False
    target = (directory / 'dev_hdd0/game/NPUB31321').resolve()
    for name in files:
        output = target / name
        if not output.resolve().is_relative_to(target) or not output.is_file() or output.stat().st_size == 0:
            return False
    return True


ANDROID_REGIONS = {'us140': ('BLUS', 'NPUB'), 'eu100': ('BLES', 'NPEB'), 'jp130': ('BLJS', 'NPJB')}


def android_package(output, elf, hdd0, profile):
    """One file for the Android app: the core, the EBOOT.elf it was made from and the game's installed update.

    Everything comes from the player's own copy and stays on this PC. Saves (dev_hdd0/home) are not included.
    """
    output, elf = Path(output), Path(elf)
    package = output / f'DisgaeaD2-Android-{profile}.zip'
    partial = package.with_suffix('.part')
    games = Path(hdd0) / 'game' if hdd0 else None
    with zipfile.ZipFile(partial, 'w', zipfile.ZIP_DEFLATED, compresslevel=1, strict_timestamps=False) as archive:
        archive.write(elf, 'EBOOT.elf')
        archive.write(output / 'libd2core.so', 'libd2core.so')
        if games and games.is_dir():
            for title in sorted(games.iterdir()):
                if title.is_dir() and title.name.startswith(ANDROID_REGIONS[profile]):
                    for file in sorted(title.rglob('*')):
                        if file.is_file() and not file.is_symlink():
                            archive.write(file, 'dev_hdd0/game/' + file.relative_to(games).as_posix(), compress_type=zipfile.ZIP_STORED)
    partial.replace(package)
    return package


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


# Startup files observed in the supported US game. This is a presence/size
# check, not an integrity check for every asset in the campaign.
GAME_STARTUP_FILES = (
    'PS3_GAME/PARAM.SFO', 'PS3_GAME/USRDIR/EBOOT.BIN',
    *(f'PS3_GAME/USRDIR/Data/START{suffix}.dat' for suffix in ('', '_1', '_2', '_3', '_4', '_5', '_6')),
    *(f'PS3_GAME/USRDIR/Data/ANM_HI{suffix}.dat' for suffix in ('', '_1', '_2', '_3', '_4', '_5', '_6')),
    'PS3_GAME/USRDIR/Data/NisAnmShadow.txf',
    'PS3_GAME/USRDIR/Data/SOUND/SndPakBgm/SndPakBgm_0.pak',
)


def game_root(path):
    from game_files import images_in, locate_game
    chosen, path = Path(path), locate_game(path)
    if path is None:
        images = images_in(chosen)
        if images:
            raise ValueError('Esta pasta tem uma ISO ({name}), não o jogo extraído. Escolha o arquivo .iso.'.format(name=images[0]))
        raise ValueError('Selecione a pasta do jogo ou PS3_GAME contendo USRDIR/EBOOT.BIN.')
    missing = [name for name in GAME_STARTUP_FILES
               if not (path / name).is_file() or (path / name).stat().st_size == 0]
    if missing:
        raise ValueError('A pasta do jogo esta incompleta. Arquivos ausentes ou vazios:\n' +
                         '\n'.join(missing) + '\nRestaure esses arquivos da sua copia extraida antes de continuar.')
    return path


def firmware_present(directory):
    """Check the modules used by RPCS3's boot/firmware preflight."""
    flash = Path(directory) / 'dev_flash'
    return all((flash / name).is_file() for name in
               ('sys/external/liblv2.sprx', 'vsh/module/vsh.self'))


def build_source_signature(workspace):
    """Compare shipped runtime/lifter sources, excluding generated game files."""
    source = ROOT / 'payload'
    names = [p.relative_to(source) for directory in ('port', 'patches')
             for p in (source / directory).rglob('*') if p.is_file()]
    checksum = hashlib.sha256()
    for name in sorted(names):
        checksum.update(name.as_posix().encode('utf-8') + b'\0')
        checksum.update(bytes.fromhex(digest(Path(workspace) / name)))
    return checksum.hexdigest()


def download(url, target, sha, progress=None):
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(target.suffix + '.part')
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'DisgaeaD2Launcher/' + VERSION}), timeout=90) as response, part.open('wb') as f:
            total, done, shown = int(response.headers.get('Content-Length') or 0), 0, None
            while data := response.read(1 << 18):
                f.write(data)
                done += len(data)
                step = done * 100 // total if total else done >> 20
                if progress and step != shown:
                    shown = step
                    progress(done, total, 'MB')
        if digest(part) != sha:
            raise RuntimeError('O arquivo baixado falhou na verificacao SHA-256.')
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)


def hide_child_consoles():
    """The windowed executable has no console, so each compiler, cmake and git started by a worker script would open its
    own black window; closing one stopped the preparation. Every child gets a hidden console instead."""
    if os.name != 'nt' or not getattr(sys, 'frozen', False):
        return
    start = subprocess.Popen.__init__

    def hidden(self, *args, **kwargs):
        flags = kwargs.get('creationflags', 0)
        if not flags & (subprocess.CREATE_NEW_CONSOLE | subprocess.DETACHED_PROCESS):
            kwargs['creationflags'] = flags | subprocess.CREATE_NO_WINDOW
            # A child with its own console does not get this process's output by itself; the log needs it.
            for name in ('stdout', 'stderr') if len(args) < 5 else ():
                stream = getattr(sys, name)
                if kwargs.get(name) is None and stream is not None:
                    stream.flush()
                    kwargs[name] = stream.fileno()
        start(self, *args, **kwargs)

    subprocess.Popen.__init__ = hidden


def worker_mode():
    """The frozen executable also acts as the bundled Python interpreter."""
    if len(sys.argv) < 2:
        return False
    arg = sys.argv[1]
    if arg not in ('-c', '--version', '-V') and not arg.endswith('.py'):
        return False
    hide_child_consoles()
    for name, fd in [('stdout', 1), ('stderr', 2)]:
        if getattr(sys, name) is None:
            try:
                setattr(sys, name, io.TextIOWrapper(os.fdopen(os.dup(fd), 'wb'), encoding='utf-8', errors='replace', write_through=True))
            except OSError:
                setattr(sys, name, open(os.devnull, 'w'))
    if arg in ('--version', '-V'):
        print('Python ' + sys.version.split()[0])
    elif arg == '-c':
        sys.argv = ['-c'] + sys.argv[3:]
    else:
        script = Path(arg).resolve()
        sys.argv = sys.argv[1:]
        sys.path.insert(0, str(script.parent))
        if script.name == 'ppu_lifter.py':
            run_parallel_lifter(script)
        else:
            runpy.run_path(str(script), run_name='__main__')
    return True


def lift_jobs(requested):
    """Lifter worker count: the manifest's value, capped by the CPU count. D2_LIFT_JOBS overrides it."""
    override = os.environ.get('D2_LIFT_JOBS', '')
    if override.isdigit() and int(override) > 0:
        return int(override)
    return max(1, min(requested, os.cpu_count() or 1))


def run_parallel_lifter(script):
    """Run ppu_lifter.py with its process pool, also inside the frozen launcher.

    Under runpy the lifter's functions belong to a temporary __main__, and a Windows child process of the
    frozen executable cannot find them (it has no path to the script), so the pool could not start and the
    lift ran on one core. Importing the script as the real module 'ppu_lifter' gives its functions an
    importable name; the child finds the module through the same path (D2_WORKER_PATH is a fallback).
    If the pool fails for any reason, the lift is repeated on one core so preparation still completes."""
    import importlib.util
    os.environ['D2_WORKER_PATH'] = str(script.parent)
    spec = importlib.util.spec_from_file_location('ppu_lifter', script)
    module = importlib.util.module_from_spec(spec)
    sys.modules['ppu_lifter'] = module
    spec.loader.exec_module(module)
    arguments = list(sys.argv)
    if '--jobs' in arguments:
        index = arguments.index('--jobs') + 1
        arguments[index] = str(lift_jobs(int(arguments[index])))
    sys.argv = arguments
    try:
        module.main()
    except (SystemExit, KeyboardInterrupt):
        raise
    except Exception as error:
        if '--jobs' not in arguments or arguments[arguments.index('--jobs') + 1] == '1':
            raise
        print('[launcher] parallel lift failed (' + type(error).__name__ + ': ' + str(error) +
              '); repeating it on one core.', flush=True)
        arguments[arguments.index('--jobs') + 1] = '1'
        sys.argv = arguments
        module.main()


def build_jobs():
    """Parallel compile jobs from CPU count and RAM (about 2.5 GB per clang-cl job on the large generated
    files). Previously fixed at 4: slow on big CPUs, too much for 8 GB PCs. D2_BUILD_JOBS overrides it."""
    override = os.environ.get('D2_BUILD_JOBS', '')
    if override.isdigit() and int(override) > 0:
        return int(override)
    cpus = os.cpu_count() or 4
    memory = total_memory()
    by_memory = int(memory / (2.5 * 1024 ** 3)) if memory else 4
    return max(1, min(cpus, by_memory, 32))


def total_memory():
    """Installed physical memory in bytes, or 0 when it cannot be read."""
    try:
        if os.name == 'nt':
            import ctypes
            class MemoryStatus(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong),
                            ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                            ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                            ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong),
                            ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
            status = MemoryStatus()
            status.dwLength = ctypes.sizeof(MemoryStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.ullTotalPhys)
            return 0
        return os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES')
    except (OSError, ValueError, AttributeError):
        return 0


def build_environment():
    original = dict(os.environ)
    vswhere = Path(os.environ.get('ProgramFiles(x86)', 'C:/Program Files (x86)')) / 'Microsoft Visual Studio/Installer/vswhere.exe'
    if not vswhere.is_file():
        raise RuntimeError('Instale as ferramentas pelo botao "Instalar ferramentas" e reinicie o aplicativo.')
    output = subprocess.check_output([str(vswhere), '-sort', '-products', '*', '-requires',
        'Microsoft.VisualStudio.Component.VC.Tools.x86.x64', '-property', 'installationPath', '-utf8'],
        encoding='utf-8-sig', timeout=30, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    installs = [Path(line.strip()) for line in output.splitlines() if line.strip()]
    if not installs:
        raise RuntimeError('As ferramentas C++ do Visual Studio ainda nao estao instaladas.')
    program_files = Path(os.environ.get('ProgramFiles', 'C:/Program Files'))
    failures = []
    for install in installs:
        vcvars = install / 'VC/Auxiliary/Build/vcvarsall.bat'
        if not vcvars.is_file():
            failures.append(str(install) + ': vcvarsall.bat ausente')
            continue
        extra = [ROOT / 'vendor/bin', ROOT / 'vendor/cmake/bin',
                 install / 'VC/Tools/Llvm/x64/bin', install / 'VC/Tools/Llvm/bin',
                 program_files / 'LLVM/bin', program_files / 'Git/cmd']
        initial_path = original.get('Path', original.get('PATH', ''))
        probe_path = os.pathsep.join(map(str, extra)) + os.pathsep + initial_path
        if not shutil.which('clang-cl', path=probe_path):
            failures.append(str(install) + ': clang-cl ausente')
            continue
        # CMD requires its own nested quote syntax around vcvarsall.
        command = 'cmd.exe /d /s /c ""' + str(vcvars) + '" x64 >nul && set"'
        try:
            output = subprocess.check_output(command, text=True, errors='replace', timeout=90,
                                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as error:
            failures.append(str(install) + ': ambiente C++ falhou: ' + str(error))
            continue
        env = dict(original)
        for line in output.splitlines():
            name, sep, value = line.partition('=')
            if sep and name:
                env[name] = value
        env['PATH'] = os.pathsep.join(map(str, extra)) + os.pathsep + env.get('Path', env.get('PATH', ''))
        env.pop('Path', None)
        for tool in ('git', 'cmake', 'ninja', 'clang-cl'):
            if not shutil.which(tool, path=env['PATH']):
                raise RuntimeError('Ferramenta ausente: ' + tool + '. Use "Instalar ferramentas".')
        env['D2_SELECTED_VS'] = str(install)
        return env
    raise RuntimeError('Nenhuma instalacao C++ com clang-cl utilizavel foi encontrada. ' +
                       'Confira o componente LLVM no Visual Studio Installer.\n' + '\n'.join(failures))


class Backend:
    def __init__(self, notify, home=HOME):
        self.home = Path(home)
        self.notify = notify
        self.progress = lambda done, total=0, unit='': None   # see stage_progress; the window replaces it
        self.capture_enabled = False
        self.capture_goal = "scenery"
        self.capture_session = None
        self.last_capture_report = None

    def request_frame_capture(self):
        if self.capture_session is None:
            raise RuntimeError('Habilite a captura antes de abrir o jogo.')
        self.capture_session.request()

    def frame_capture_status(self):
        return self.capture_session.status() if self.capture_session else 'Nenhuma sessão de captura ativa.'

    @property
    def standalone(self):
        return is_standalone(self.home)

    def fetch(self, url, target, sha):
        download(url, target, sha, self.progress)

    def run(self, args, env=None, timeout=None, cwd=None, label=None, log_path=None, on_started=None):
        self.home.mkdir(parents=True, exist_ok=True)
        log = Path(log_path) if log_path else self.home / 'preparacao.log'
        log.parent.mkdir(parents=True, exist_ok=True)
        args = list(map(str, args))
        label = label or Path(args[0]).name
        self.notify('Executando: ' + label)
        with log.open('ab') as f:
            def record(message):
                f.write((datetime.now().isoformat(timespec='seconds') + ' ' + message + '\n').encode('utf-8'))
                f.flush()
            record('launcher=' + VERSION + ' etapa=' + label)
            record('comando=' + subprocess.list2cmdline(args))
            record('pasta=' + str(cwd or Path.cwd()))
            from stage_progress import followed
            stop_following = followed(log, f.tell(), self.notify, self.progress) if on_started is None else lambda: None
            try:
                if on_started is None:
                    result = subprocess.run(args, env=env, cwd=cwd, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, timeout=timeout, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                else:
                    with subprocess.Popen(args, env=env, cwd=cwd, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as result:
                        on_started(result)
                        result.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                record('resultado=timeout limite=' + str(timeout) + ' segundos')
                raise RuntimeError(label + ' excedeu o tempo limite. Consulte ' + str(log)) from None
            except OSError as error:
                record('resultado=erro ao iniciar: ' + str(error))
                raise RuntimeError('Nao foi possivel iniciar ' + label + ': ' + str(error)) from error
            finally:
                stop_following()
            record('codigo_saida=' + str(result.returncode))
        if result.returncode:
            raise StageFailure(label, result.returncode, log)

    def ensure_firmware(self, helper, firmware):
        directory = helper.parent
        if not firmware and not firmware_present(directory):
            source = self.home / 'downloads/PS3UPDAT-4.93.PUP'
            if not source.is_file() or digest(source) != FIRMWARE_SHA:
                self.notify('Baixando firmware PS3 4.93 da Sony. Somente na primeira preparação.')
                self.fetch(FIRMWARE_URL, source, FIRMWARE_SHA)
            firmware = str(source)
        if firmware:
            source = Path(firmware).resolve()
            if source.is_file() and source.suffix.lower() == '.pup':
                rpc_log = directory / 'log/RPCS3.log'
                previous_sha = digest(rpc_log) if rpc_log.is_file() else None
                try:
                    self.run([helper, '--headless', '--installfw', source], timeout=1800,
                             cwd=directory, label='Instalar firmware PS3')
                except StageFailure as error:
                    if not completed_firmware_install(directory, previous_sha, error.returncode):
                        raise
                    message = 'Firmware instalado e modulos presentes; auxiliar encerrou com erro apos confirmar a instalacao.'
                    with (self.home / 'preparacao.log').open('a', encoding='utf-8') as log:
                        log.write(message + '\n')
                    self.notify(message)
            elif source.is_dir():
                flash = source if source.name.lower() == 'dev_flash' else source / 'dev_flash'
                if not firmware_present(flash.parent):
                    raise RuntimeError('A pasta selecionada nao contem um dev_flash reconhecido.')
                target = directory / 'dev_flash'
                if flash.resolve() != target.resolve():
                    staging = directory / ('firmware-' + uuid.uuid4().hex)
                    self.notify('Copiando seu firmware instalado para o auxiliar local.')
                    shutil.copytree(flash, staging / 'dev_flash')
                    if not firmware_present(staging):
                        raise RuntimeError('A copia do firmware ficou incompleta; a instalacao anterior foi preservada.')
                    if target.exists():
                        target.rename(directory / ('dev_flash-anterior-' + uuid.uuid4().hex))
                    (staging / 'dev_flash').rename(target)
                    staging.rmdir()
            else:
                raise ValueError('Selecione um PS3UPDAT.PUP ou a pasta do seu RPCS3 com firmware instalado.')
        if not firmware_present(directory):
            raise RuntimeError('Firmware ausente. Selecione PS3UPDAT.PUP ou importe a pasta do seu RPCS3 antes de preparar.')

    def cached_build(self):
        cache = self.home / 'build-atual.json'
        if not cache.is_file():
            return None
        try:
            previous = json.loads(cache.read_text(encoding='utf-8'))
            repo = Path(previous['workspace'])
            if not (repo / 'port/build-windows-140/DisgaeaD2Recomp.exe').is_file():
                return None
            if digest(repo / 'work/v140/EBOOT.elf') != ELF_SHA:
                return None
            update = Path(previous['hdd0_root']) / 'game/BLUS31313/USRDIR'
            if not (update / 'Data/START_7.dat').is_file() or not (update / 'EBOOT.BIN').is_file():
                return None
            if build_source_signature(repo) != build_source_signature(ROOT / 'payload'):
                return None
            return previous
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def helper(self, decrypt_only=False):
        """The official RPCS3, as a preparation tool. The standalone profile uses it only to decrypt a disc EBOOT.BIN."""
        if self.standalone and not decrypt_only: raise RuntimeError('O perfil standalone não utiliza RPCS3.')
        directory = self.home / 'auxiliar-rpcs3'
        exe = directory / 'rpcs3.exe'
        if exe.is_file():
            # Headless RPCS3 opens log files before it creates its data folders.
            (directory / 'log').mkdir(parents=True, exist_ok=True)
            self.helper_support(directory)
            return exe
        self.notify('Baixando auxiliar RPCS3 oficial; usado somente na preparacao.')
        archive = self.home / 'rpcs3.7z'
        self.fetch(RPCS3_URL, archive, RPCS3_SHA)
        import py7zr
        staging = self.home / ('auxiliar-' + uuid.uuid4().hex)
        staging.mkdir()
        with py7zr.SevenZipFile(archive) as z:
            for name in z.getnames():
                relative = Path(name.replace('\\', '/'))
                if relative.is_absolute() or '..' in relative.parts or ':' in name:
                    raise RuntimeError('Caminho invalido no auxiliar baixado.')
        # Official RPCS3 builds use BCJ2, which py7zr cannot decompress.
        extractor = self.home / '7zr.exe'
        if not extractor.is_file():
            self.fetch('https://github.com/ip7z/7zip/releases/download/26.04/7zr.exe', extractor,
                       '256feca8e274e5da655e2a284fabafd9f554365eb164862089dacd4e8276d282')
        self.run([extractor, 'x', archive, '-o' + str(staging), '-y'], timeout=180)
        if not (staging / 'rpcs3.exe').is_file():
            raise RuntimeError('Layout do auxiliar RPCS3 nao reconhecido.')
        staging.rename(directory)
        (directory / 'log').mkdir(parents=True, exist_ok=True)
        archive.unlink()
        self.helper_support(directory)
        return exe

    def helper_support(self, directory):
        from runtime_dependencies import ensure_runtimes, VC_FILES
        # Keep user data and firmware in place; preserve misplaced old DLLs.
        names = set(VC_FILES) | {'vulkan-1.dll', 'concrt140.dll', 'vccorlib140.dll',
                                 'msvcp140_atomic_wait.dll', 'msvcp140_codecvt_ids.dll', 'vcruntime140_threads.dll'}
        misplaced = [directory / name for name in names if (directory / name).is_file()]
        if misplaced:
            backup = directory / ('runtimes-anteriores-' + uuid.uuid4().hex)
            backup.mkdir()
            for file in misplaced:
                file.rename(backup / file.name)
            self.notify('Bibliotecas locais anteriores preservadas; usando a instalação oficial do Windows.')
        ensure_runtimes(self.home, self.fetch, self.notify)

    def prepare(self, folder, packages, firmware=None, iso_path=None):
        if self.standalone and firmware:
            raise ValueError('Este perfil usa a ISO ou a pasta do jogo e os PKGs; firmware não é necessário.')
        game = self.prepare_iso_source(iso_path) if iso_path else self.check_game_files(folder)
        packages = [Path(package).resolve() for package in packages]
        for package in packages:
            if package.suffix.lower() != '.pkg' or not package.is_file() or not package.stat().st_size:
                raise ValueError('Pacote PKG inexistente ou vazio: ' + str(package))
        previous = self.cached_build()
        if iso_path and previous and not previous.get("native_iso"):
            previous = None
        if previous and not packages and not firmware:
            previous.update(game_root=str(game), iso_path=str(iso_path) if iso_path else None)
            self.save(previous)
            (self.home / 'preparacao-inputs.json').unlink(missing_ok=True)
            self.notify('Build local existente pronta para jogar; nenhuma recompilacao necessaria.')
            return
        self.home.mkdir(parents=True, exist_ok=True)
        inputs_record = self.home / 'preparacao-inputs.json'
        temporary = inputs_record.with_suffix('.tmp')
        temporary.write_text(json.dumps(dict(game_root=str(game), packages=list(map(str, packages)),
                                            firmware=str(firmware) if firmware else '', iso_path=str(iso_path) if iso_path else None), ensure_ascii=False), encoding='utf-8')
        temporary.replace(inputs_record)
        if self.standalone:
            hdd = self.home / 'hdd0'
            for package in packages:
                self.run([sys.executable, ROOT / 'payload/tools/import_owned_pkg.py',
                          '--pkg', package, '--hdd', hdd], label='Importar PKG sem auxiliar: ' + package.name)
        else:
            helper = self.helper()
            self.ensure_firmware(helper, firmware)
            hdd = helper.parent / 'dev_hdd0'
            for package in packages:
                package = Path(package).resolve()
                if package.suffix.lower() != '.pkg' or not package.is_file():
                    raise ValueError('Pacote PKG inexistente: ' + str(package))
                self.notify('Instalando pacote local: ' + package.name)
                rpc_log = helper.parent / 'log/RPCS3.log'
                previous_sha = digest(rpc_log) if rpc_log.is_file() else None
                try:
                    self.run([helper, '--headless', '--installpkg', package], timeout=1800, cwd=helper.parent,
                             label='Instalar PKG ' + package.name)
                except StageFailure as error:
                    if completed_update_install(helper.parent, package, previous_sha, error.returncode):
                        message = 'Atualizacao US 1.40 instalada; auxiliar encerrou com erro apos confirmar. O ELF sera verificado antes do uso.'
                    elif completed_dlc_install(helper.parent, package, previous_sha, error.returncode):
                        message = 'Pacote DLC NPUB31321 instalado e arquivos conferidos; auxiliar encerrou com erro apos confirmar. Confira o conteudo no jogo.'
                    else:
                        raise
                    with (self.home / 'preparacao.log').open('a', encoding='utf-8') as log:
                        log.write(message + '\n')
                    self.notify(message)
        update = hdd / 'game/BLUS31313/USRDIR'
        if not (update / 'Data/START_7.dat').is_file() or not (update / 'EBOOT.BIN').is_file():
            raise RuntimeError('A atualizacao US 1.40 (BLUS31313) nao foi encontrada. Selecione o PKG correto.')
        # Work on a copy; never write an ELF alongside the user's original EBOOT.
        inputs = self.home / 'entrada-local'
        inputs.mkdir(exist_ok=True)
        binary = inputs / 'EBOOT.BIN'
        shutil.copy2(update / 'EBOOT.BIN', binary)
        elf = binary.with_suffix('.elf')
        self.notify('Preparando o executavel da sua copia do jogo.')
        if self.standalone:
            self.run([sys.executable, ROOT / 'payload/tools/prepare_owned_self.py', '--self', binary,
                      '--elf', elf], timeout=180, label='Preparar ELF 1.40 sem firmware ou auxiliar')
        else:
            elf.unlink(missing_ok=True)
            self.run([helper, '--decrypt', binary], timeout=180, cwd=helper.parent, label='Preparar ELF US 1.40')
        if not elf.is_file() or digest(elf) != ELF_SHA:
            raise RuntimeError('Executavel diferente da versao US 1.40 suportada. Nenhuma build foi criada.')
        if previous:
            previous.update(game_root=str(game), hdd0_root=str(hdd), iso_path=str(iso_path) if iso_path else None)
            self.save(previous)
            inputs_record.unlink(missing_ok=True)
            self.notify('Conteudo importado. Build local existente pronta para jogar.')
            return
        repo = self.build_workspace('us140', elf, iso_vfs=bool(iso_path), label='Gerar e compilar jogo Windows',
                                    message='Preparando fontes e compilando. A primeira vez pode demorar bastante.')
        self.save(dict(workspace=str(repo), game_root=str(game), hdd0_root=str(hdd),
                       iso_path=str(iso_path) if iso_path else None, native_iso=bool(iso_path), standalone=self.standalone))
        self.finish_workspace()
        inputs_record.unlink(missing_ok=True)
        self.notify('Preparação concluída.')

    def resumable_workspace(self, profile, env):
        """The interrupted preparation of this profile, when it can be resumed with these sources and tools."""
        pending = self.home / 'build-pendente.json'
        try:
            record = json.loads(pending.read_text(encoding='utf-8'))
            candidate = Path(record['workspace'])
            receipt = candidate / PROFILE_LAYOUT[profile][0] / 'windows-generation.json'
            if (record.get('profile', 'us140') == profile and record.get('toolchain') == env.get('D2_TOOLCHAIN_ID') and
                    receipt.is_file() and build_source_signature(candidate) == build_source_signature(ROOT / 'payload')):
                return candidate
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return None

    def build_workspace(self, profile, elf, iso_vfs, label, message):
        """Copy the sources, prepare the SDK and generate/compile one profile; resumes an interrupted run.

        Returns the workspace. The caller saves the profile and then calls finish_workspace()."""
        env = self.compiler_environment()
        repo = self.resumable_workspace(profile, env)
        resume = repo is not None
        if resume:
            self.notify('Retomando a compilação interrompida; os arquivos gerados serão verificados.')
        else:
            prefix = '' if profile == 'us140' else profile[:2] + '-'
            repo = self.home / ('builds/' + prefix + uuid.uuid4().hex)
            self.notify(message)
            shutil.copytree(ROOT / 'payload', repo)
            record = self.home / 'build-pendente.json'
            temporary = record.with_suffix('.tmp')
            temporary.write_text(json.dumps(dict(workspace=str(repo), toolchain=env.get('D2_TOOLCHAIN_ID'), profile=profile)),
                                 encoding='utf-8')
            temporary.replace(record)
            self.run([sys.executable, repo / 'tools/bootstrap_windows.py'], env, label='Preparar SDK Windows')
        command = [sys.executable, repo / 'tools/build_windows.py', '--profile', profile, '--elf', elf,
                   '--json-include', ROOT / 'vendor/include', '--jobs', str(build_jobs())]
        if iso_vfs:
            command.append('--iso-vfs')
        if resume:
            command.append('--resume')
        self.run(command, env, label=label)
        try:
            from storage import carry_trophies
            copied = carry_trophies(self.home, repo)
            if copied:
                self.notify('Progresso de troféus trazido da preparação anterior: {count} arquivo(s).'.format(count=copied))
        except OSError as error:
            self.log_note('Não foi possível copiar os troféus da preparação anterior: ' + str(error))
        return repo

    def finish_workspace(self):
        """Forget the finished preparation and report how much space older ones still use."""
        (self.home / 'build-pendente.json').unlink(missing_ok=True)
        try:
            stale = self.storage_report()
        except OSError:
            return
        if stale:
            from storage import human_size
            self.notify('Preparações antigas ocupam {size}. Use "Liberar espaço" em Arquivos e suporte para apagá-las.'.format(
                size=human_size(sum(size for _, size in stale))))

    def log_note(self, message):
        self.home.mkdir(parents=True, exist_ok=True)
        with (self.home / 'preparacao.log').open('a', encoding='utf-8') as log:
            log.write(datetime.now().isoformat(timespec='seconds') + ' ' + message + '\n')

    def readable_image(self, image, key=None):
        """The image itself, or a decrypted copy in the launcher folder when it is an encrypted disc dump."""
        from game_files import decrypt_image, disc_key_beside, image_is_encrypted
        image = Path(image).resolve()
        if image.suffix.lower() != '.iso' or not image.is_file() or not image_is_encrypted(image):
            return image   # the native reader reports anything else that is wrong with it
        key = key or disc_key_beside(image)
        if not key:
            raise ValueError('ISO criptografada: escolha junto a chave do seu disco (.dkey).')
        stat = image.stat()
        name = hashlib.sha256((str(image) + str(stat.st_size) + str(stat.st_mtime_ns)).encode() + key).hexdigest()[:24]
        target = self.home / 'iso-descriptografada' / (name + '.iso')
        if not target.is_file() or target.stat().st_size != stat.st_size:
            self.log_note('etapa=Descriptografar ISO origem=' + str(image))   # the key itself is never logged
            self.notify('Descriptografando a sua ISO.')
            decrypt_image(image, key, target, lambda done: self.progress(done, stat.st_size, 'MB'))
        return target

    def european_executable(self, source, chosen=None):
        """The decrypted European executable: the chosen file, or EBOOT.BIN from the player's own folder or image."""
        from game_files import SELF_MAGIC, extract_executable
        inputs = self.home / 'entrada-local-eu'
        inputs.mkdir(parents=True, exist_ok=True)
        binary, elf = inputs / 'EBOOT.BIN', inputs / 'EBOOT.elf'
        if chosen:
            if digest(chosen) == EU_ELF_SHA:
                return Path(chosen)
            shutil.copyfile(chosen, binary)
        else:
            extract_executable(source, binary)
        if digest(binary) == EU_ELF_SHA:
            shutil.copyfile(binary, elf)
            return elf
        with binary.open('rb') as stream:
            encrypted = stream.read(4) == SELF_MAGIC
        if encrypted:
            helper = self.helper(decrypt_only=True)
            self.notify('Descriptografando o EBOOT.BIN da sua cópia.')
            elf.unlink(missing_ok=True)
            self.run([helper, '--decrypt', binary], timeout=300, cwd=helper.parent, label='Preparar ELF europeu')
        if not encrypted or not elf.is_file() or digest(elf) != EU_ELF_SHA:
            raise ValueError('O executável não é o europeu suportado (BLES01939 1.00). Se você já tem o EBOOT.elf, escolha-o junto com o jogo na Instalação rápida.')
        return elf

    def extract_game_package(self, package):
        """The digital game (NPUB31321) from its PKG, laid out like the extracted disc."""
        self.home.mkdir(parents=True, exist_ok=True)
        result = self.home / ('jogo-pkg-' + uuid.uuid4().hex + '.txt')
        self.notify('Extraindo o jogo do PKG. Pode demorar alguns minutos.')
        try:
            self.run([sys.executable, self.tool('import_owned_pkg.py'), '--pkg', package,
                      '--game-folder', self.home / 'jogo-pkg', '--result', result], label='Extrair jogo do PKG')
            return Path(result.read_text(encoding='utf-8'))
        finally:
            result.unlink(missing_ok=True)

    def tool(self, name):
        return ROOT / 'payload/tools' / name

    def update_installed(self):
        hdd = self.home / ('hdd0' if self.standalone else 'auxiliar-rpcs3/dev_hdd0')
        return (hdd / 'game/BLUS31313/USRDIR/Data/START_7.dat').is_file()

    def download_updates(self, edition, versions):
        from game_files import download_updates
        self.log_note('etapa=Baixar atualização oficial edicao=' + edition + ' versoes=' + ','.join(versions))
        return download_updates(edition, versions, self.home / 'downloads', self.notify, progress=self.progress)

    def install_plan(self, plan, download=False):
        """Quick install: prepare the game from the files game_files.make_plan() recognized. Returns True when the
        US game is ready to open, False when only the active profile changed or only packages were imported."""
        packages = [source.path for source in plan.updates]
        if download and plan.missing_updates:
            packages += self.download_updates(plan.edition, plan.missing_updates)
        packages += [source.path for source in plan.dlc]
        if plan.game is None:
            self.install_packages(packages)
            return False
        game = plan.game.path
        if plan.game.kind == 'iso':
            game = self.readable_image(game, plan.key)
        elif plan.game.kind == 'game_pkg':
            game = self.extract_game_package(game)
        if plan.edition == 'eu100':
            self.prepare_eu(game, plan.eboot)
        elif plan.edition == 'jp130':
            self.prepare_jp(game, packages)
        else:
            image = game if plan.game.kind == 'iso' else None
            self.prepare(None if image else game, packages, iso_path=image)
        return plan.edition == 'us140'

    def install_packages(self, packages):
        """Add updates or DLC to the US game that is already prepared, without choosing the game again."""
        config = self.saved_build('us140')
        if not config:
            raise RuntimeError('Escolha também o jogo (ISO, pasta ou PKG) na primeira vez.')
        for package in packages:
            self.run([sys.executable, self.tool('import_owned_pkg.py'), '--pkg', package, '--hdd', config['hdd0_root']],
                     label='Importar PKG sem auxiliar: ' + Path(package).name)
        self.notify('Pacotes instalados: {count}.'.format(count=len(packages)))

    def prepare_eu(self, source, elf=None):
        """Preview: build the European (BLES01939) game from the user's game folder or ISO. The executable comes from
        there too, encrypted or not; elf is an optional EBOOT.elf / EBOOT.BIN chosen by hand."""
        source = Path(source).resolve()
        folder_mode = source.is_dir()
        if not folder_mode and (source.suffix.lower() != '.iso' or not source.is_file()):
            raise ValueError('Selecione a pasta do jogo europeu (BLES01939) ou uma ISO existente.')
        if folder_mode:
            game = self.check_game_files(source)
            sfo = (game / 'PS3_GAME/PARAM.SFO').read_bytes()
            if b'BLES01939' not in sfo:
                raise ValueError('A pasta selecionada não é Disgaea D2 europeu (BLES01939).')
        else:
            source = self.readable_image(source)
        elf = self.european_executable(game if folder_mode else source, elf)
        if not folder_mode:
            game = self.prepare_iso_source(source)
        repo = self.build_workspace('eu100', elf, iso_vfs=not folder_mode, label='Gerar e compilar jogo europeu (prévia)',
                                    message='Prévia europeia: preparando fontes e compilando. Pode demorar bastante.')
        hdd = self.home / 'hdd0'
        hdd.mkdir(parents=True, exist_ok=True)
        self.save(dict(workspace=str(repo), game_root=str(game), hdd0_root=str(hdd),
                       iso_path=None if folder_mode else str(source), native_iso=not folder_mode,
                       standalone=self.standalone, profile='eu100'))
        self.finish_workspace()
        self.notify('Prévia europeia pronta.')

    def prepare_jp(self, folder, packages):
        """Experimental: build the Japanese (BLJS10206 1.30) game from the user's disc folder and the three disc updates."""
        game = self.check_game_files(Path(folder).resolve())
        sfo = (game / 'PS3_GAME/PARAM.SFO').read_bytes()
        if b'BLJS10206' not in sfo:
            raise ValueError('A pasta selecionada não é Disgaea D2 japonês (BLJS10206).')
        packages = [Path(package).resolve() for package in packages]
        if len(packages) != 3 or any(p.suffix.lower() != '.pkg' or not p.is_file() or not p.stat().st_size for p in packages):
            raise ValueError('Selecione as três atualizações japonesas (1.10, 1.20 e 1.30), todas obrigatórias.')
        hdd = self.home / 'hdd0'
        hdd.mkdir(parents=True, exist_ok=True)
        command = [sys.executable, ROOT / 'payload/tools/import_owned_pkg.py', '--hdd', hdd]
        for package in packages:
            command += ['--pkg', package]
        self.run(command, label='Importar as atualizações japonesas')
        update = hdd / 'game/BLJS10206/USRDIR'
        if not (update / 'EBOOT.BIN').is_file() or not (hdd / 'game/NPJB00300').is_dir():
            raise RuntimeError('As atualizações japonesas não foram instaladas por completo. Confira se são 1.10, 1.20 e 1.30.')
        inputs = self.home / 'entrada-local-jp'
        inputs.mkdir(exist_ok=True)
        binary = inputs / 'EBOOT.BIN'
        shutil.copy2(update / 'EBOOT.BIN', binary)
        elf = binary.with_suffix('.elf')
        elf.unlink(missing_ok=True)
        self.run([sys.executable, ROOT / 'payload/tools/prepare_owned_self.py', '--self', binary, '--elf', elf],
                 timeout=180, label='Preparar o executável japonês 1.30')
        if not elf.is_file() or digest(elf) != JP_ELF_SHA:
            raise RuntimeError('Executável diferente da versão japonesa 1.30 suportada. Nenhuma build foi criada.')
        repo = self.build_workspace('jp130', elf, iso_vfs=False, label='Gerar e compilar jogo japonês (prévia)',
                                    message='Prévia japonesa: preparando fontes e compilando. Pode demorar bastante.')
        self.save(dict(workspace=str(repo), game_root=str(game), hdd0_root=str(hdd), iso_path=None, native_iso=False,
                       standalone=self.standalone, profile='jp130'))
        self.finish_workspace()
        self.notify('Prévia japonesa pronta.')

    def prepare_android_core(self):
        """Preview: compile the recompiled game (already generated on this PC) for Android ARM64 with the NDK."""
        try:
            config = json.loads((self.home / 'build-atual.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raise RuntimeError('Prepare o jogo no Windows primeiro; o núcleo Android reaproveita essa preparação.')
        repo = Path(config['workspace'])
        gen_dir, recomp_dir, out_dir, spu_dir, game_version = PROFILE_LAYOUT[profile_name(config)]
        generated = repo / gen_dir
        recomp, out, spu = generated / 'src' / recomp_dir, generated / out_dir, generated / spu_dir
        if not (recomp / 'ppu_recomp.h').is_file():
            raise RuntimeError('O código gerado do jogo não foi encontrado. Prepare o jogo novamente.')
        # The build workspace is a copy made when the game was prepared (it may predate the Android tools), so the
        # tool and the port sources come from this launcher; the SDK and the lift must be the ones they were made with.
        workspace_lock = repo / 'patches/SDK-WINDOWS.lock'
        env = self.compiler_environment()
        if workspace_lock.is_file() and workspace_lock.read_bytes() != (ROOT / 'payload/patches/SDK-WINDOWS.lock').read_bytes():
            # Runtime-only SDK changes are applied in place (verified); otherwise the check below asks for a new preparation.
            try:
                self.run([sys.executable, ROOT / 'payload/tools/sdk_upgrade.py', '--source', ROOT / 'payload',
                          '--workspace', repo, '--profile', profile_name(config)], env, label='Atualizar SDK da preparação')
            except Exception as error:
                # The check below explains what to do; keep the reason for the log.
                self.log_note('Atualização do SDK da preparação não aplicada: ' + type(error).__name__ + ': ' + str(error))
        if not workspace_lock.is_file() or workspace_lock.read_bytes() != (ROOT / 'payload/patches/SDK-WINDOWS.lock').read_bytes():
            raise RuntimeError('Esta preparação do jogo é de uma versão anterior do launcher. Prepare o jogo novamente '
                               'com esta versão (a europeia por "Preparar versão europeia") e tente de novo.')
        output = self.home / 'android-core' / profile_name(config)
        self.notify('Núcleo Android: baixando o NDK (uma vez, ~750 MB) e compilando para ARM64. Pode demorar bastante.')
        self.run([sys.executable, ROOT / 'payload/tools/build_android_core.py', '--sdk', repo / 'ps3recomp',
                  '--work', self.home / 'android-work' / profile_name(config), '--recomp-dir', recomp,
                  '--out-dir', out, '--spu-dir', spu, '--game-version', game_version,
                  '--json-include', ROOT / 'vendor/include', '--output', output], env,
                 label='Compilar núcleo Android (ARM64)')
        package = android_package(output, repo / PROFILE_FILES[profile_name(config)][1], config.get('hdd0_root'), profile_name(config))
        self.notify('Núcleo Android pronto: {path}'.format(path=package))
        return package

    def prepare_and_play(self, folder, packages=(), firmware=None, on_prepared=None):
        self.prepare(folder, packages, firmware)
        if on_prepared:
            on_prepared()
        self.play()

    def open_clean_iso_test(self):
        command = [sys.executable]
        if not getattr(sys, 'frozen', False): command.append(str(Path(__file__).resolve()))
        subprocess.Popen(command + ['--iso-clean-test'])

    def prepare_iso_source(self, image):
        image = Path(image).resolve()
        if image.suffix.lower() != '.iso' or not image.is_file():
            raise ValueError('Selecione uma ISO existente USA BLUS31313.')
        env = self.compiler_environment()
        result = self.home / ('iso-reader-' + uuid.uuid4().hex + '.txt')
        try:
            self.run([sys.executable, ROOT / 'payload/tools/build_iso_reader.py',
                      '--source', ROOT / 'payload/port/vfs', '--output', self.home / 'iso-readers',
                      '--result', result], env, label='Preparar leitor ISO nativo')
            reader = Path(result.read_text(encoding='utf-8'))
        finally:
            result.unlink(missing_ok=True)
        stat = image.stat()
        key = hashlib.sha256((str(image) + str(stat.st_size) + str(stat.st_mtime_ns)).encode()).hexdigest()[:24]
        root = self.home / 'iso-metadata' / key
        self.run([reader, '--metadata-root', root, image], env, label='Validar ISO e ler metadados')
        if not (root / 'PS3_GAME/PARAM.SFO').is_file():
            raise RuntimeError('Leitor terminou sem metadados do jogo.')
        return root

    def prepare_iso_and_play(self, image, packages=(), firmware=None, on_prepared=None):
        image = self.readable_image(image)
        self.prepare(None, packages, firmware, iso_path=image)
        if on_prepared: on_prepared()
        self.play()

    def check_game_files(self, folder):
        try:
            return game_root(folder)
        except (ValueError, OSError) as error:
            self.home.mkdir(parents=True, exist_ok=True)
            with (self.home / 'preparacao.log').open('a', encoding='utf-8') as log:
                log.write(datetime.now().isoformat(timespec='seconds') + ' launcher=' + VERSION + ' etapa=Verificar arquivos do jogo\n')
                log.write('pasta_escolhida=' + str(folder) + '\n')
                log.write('falha_arquivos=' + str(error) + '\n')
            raise

    def compiler_environment(self):
        self.home.mkdir(parents=True, exist_ok=True)
        log_path = self.home / 'preparacao.log'
        with log_path.open('a', encoding='utf-8') as log:
            log.write(datetime.now().isoformat(timespec='seconds') + ' launcher=' + VERSION + ' etapa=Detectar ferramentas C++\n')
            try:
                from portable_tools import portable_environment
                env = portable_environment(self.home, ROOT, self.fetch, self.notify, self.progress)
            except Exception as error:
                log.write('falha_deteccao=' + type(error).__name__ + ': ' + str(error) + '\n')
                raise
            log.write('toolchain=' + env.get('D2_TOOLCHAIN_ID', '') + '\n')
            if not OFFICIAL_RELEASE:
                # Preview builds include the experimental Vulkan backend when it can be built; the build
                # falls back to DirectX 12 only if it cannot. The stable release stays DirectX 12 only.
                env.setdefault('D2_VULKAN_GAME_BACKEND', 'auto')
            for tool in ('git', 'cmake', 'ninja'):
                log.write(tool + '=' + str(shutil.which(tool, path=env['PATH'])) + '\n')
            return env

    def save(self, config):
        self.home.mkdir(parents=True, exist_ok=True)
        target = self.home / 'build-atual.json'
        # Keep the US setup when another profile (EU preview) becomes the active one.
        if target.is_file() and profile_name(config) != 'us140':
            try:
                if profile_name(json.loads(target.read_text(encoding='utf-8'))) == 'us140':
                    shutil.copyfile(target, self.home / 'build-atual-us140.json')
            except (OSError, ValueError):
                pass
        temporary = target.with_suffix('.tmp')
        text = json.dumps(config, ensure_ascii=False, indent=2)
        temporary.write_text(text, encoding='utf-8')
        temporary.replace(target)
        (self.home / ('build-atual-' + profile_name(config) + '.json')).write_text(text, encoding='utf-8')

    def activate_profile(self, name):
        """Make the saved US 1.40 or EU preview preparation the active one (no rebuild)."""
        if name not in PROFILE_FILES:
            raise ValueError('Perfil desconhecido.')
        source = self.home / ('build-atual-' + name + '.json')
        if not source.is_file():
            raise RuntimeError('Nenhuma preparação salva para este perfil.' if name in ('eu100', 'jp130') else
                               'Nenhuma preparação americana salva. Selecione a ISO e a atualização USA 1.40.')
        config = json.loads(source.read_text(encoding='utf-8'))
        repo = Path(config['workspace'])
        if not profile_files(config, repo)[0].is_file():
            raise RuntimeError('A build deste perfil não está mais disponível. Prepare novamente.')
        self.save(config)

    def saved_build(self, name):
        """The saved preparation of an edition ('us140', 'eu100', 'jp130') whose game is still compiled, or None."""
        for record in ('build-atual.json', 'build-atual-' + name + '.json'):
            try:
                config = json.loads((self.home / record).read_text(encoding='utf-8'))
                if profile_name(config) == name and profile_files(config, config['workspace'])[0].is_file():
                    return config
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
        return None

    def play_iso(self, image, profile=None, on_prepared=None):
        """Open the game from this image. The choice is saved first: the next 'Play' uses the same image."""
        image = Path(image).resolve()
        if image.suffix.lower() != '.iso' or not image.is_file():
            raise ValueError('Selecione uma ISO existente do jogo USA BLUS31313.')
        image = self.readable_image(image)
        try:
            config = self.saved_build(profile) if profile else None
            config = config or json.loads((self.home / 'build-atual.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raise RuntimeError('Prepare o jogo USA 1.40 primeiro no launcher atual. Este teste reutiliza a preparacao existente.')
        # The graphics runtime (official releases) always reads images; the others only when prepared from one.
        if config.get('native_iso') or profile_kind(self.home) == GRAPHICS:
            metadata = self.prepare_iso_source(image)
            self.save(dict(config, iso_path=str(image), game_root=str(metadata)))
            if on_prepared: on_prepared()
            self.play()
            return
        source = ROOT / 'payload'
        preview = self.runtime_folder('iso-builds', config)
        env = self.compiler_environment()
        self.notify('Preparando o modo ISO. Na primeira vez, aguarde a compilação automática.')
        self.run([sys.executable, source / 'tools/build_iso_preview.py', '--source', source,
                  '--workspace', config['workspace'], '--preview', preview,
                  '--json-include', ROOT / 'vendor/include'], env, label='Preparar runtime ISO experimental')
        metadata = self.prepare_iso_source(image)
        self.play(iso_path=image, iso_executable=preview / 'build/DisgaeaD2Recomp.exe', iso_root=metadata)

    def adopt_standalone_for_graphics(self):
        if profile_kind(self.home) != GRAPHICS or (self.home / 'build-atual.json').exists(): return
        previous = self.home.parent / 'DisgaeaD2Recomp-Standalone/build-atual.json'
        if not previous.is_file(): return
        config = json.loads(previous.read_text(encoding='utf-8'))
        repo = Path(config['workspace'])
        if (config.get('native_iso') and config.get('standalone') and
                digest(repo / 'work/v140/EBOOT.elf') == ELF_SHA):
            self.save(config)

    def runtime_folder(self, kind, config, signature=None):
        """graphics-builds/<key> or iso-builds/<key>: the runtime this launcher version compiles for config."""
        source = ROOT / 'payload'
        identity = (signature or build_source_signature(source)) + digest(source / 'tools/build_iso_preview.py') + str(Path(config['workspace']).resolve())
        if kind == 'graphics-builds' and profile_name(config) != 'us140': identity += profile_name(config)
        return self.home / kind / hashlib.sha256(identity.encode()).hexdigest()[:24]

    def saved_configs(self):
        configs = []
        for record in [self.home / 'build-atual.json', *sorted(self.home.glob('build-atual-*.json'))]:
            try:
                config = json.loads(record.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if isinstance(config, dict) and config.get('workspace'):
                configs.append(config)
        return configs

    def active_runtimes(self):
        folders = []
        try:
            signature = build_source_signature(ROOT / 'payload')
        except OSError:
            return folders
        for config in self.saved_configs():
            for kind in ('graphics-builds', 'iso-builds'):
                try:
                    folders.append(self.runtime_folder(kind, config, signature))
                except OSError:
                    pass
        return folders

    def storage_report(self):
        """Old preparations and runtimes no saved profile uses: [(path, bytes)]."""
        from storage import stale_items
        return stale_items(self.home, self.active_runtimes())

    def free_disk_space(self):
        """Delete what storage_report() lists; trophy progress is merged forward or backed up, never deleted."""
        from storage import free_space, human_size
        freed, backup, failures = free_space(self.home, self.active_runtimes(), progress=self.progress)
        self.log_note('liberar_espaco=' + str(freed) + ' bytes falhas=' + str(len(failures)))
        for path, error in failures:
            self.log_note('falha_ao_apagar=' + str(path) + ': ' + str(error))
        return freed, backup, failures

    def sdk_base_changed(self, config):
        """True when this launcher's SDK has another upstream base than the active preparation (an in-place runtime
        update is not possible, the game code must be generated again)."""
        try:
            new = json.loads((ROOT / 'payload/patches/SDK-WINDOWS.lock').read_text(encoding='utf-8'))
            old = json.loads((Path(config['workspace']) / 'patches/SDK-WINDOWS.lock').read_text(encoding='utf-8'))
            return (new['repository'], new['base']) != (old['repository'], old['base'])
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def rebuild_workspace(self, config):
        """New SDK base: generate and compile the game again from the executable already inside the active
        preparation, so the player chooses no files again. The old preparation is kept until the new one is ready;
        saves live in hdd0 and the trophies are copied over."""
        name = profile_name(config)
        old = Path(config['workspace'])
        elf = profile_files(config, old)[1]
        expected = {'us140': ELF_SHA, 'eu100': EU_ELF_SHA, 'jp130': JP_ELF_SHA}[name]
        if not elf.is_file() or digest(elf) != expected:
            raise RuntimeError('A preparação atual não tem o executável do jogo; prepare o jogo novamente.')
        env = self.compiler_environment()
        repo = self.home / ('builds/' + {'us140': '', 'eu100': 'eu-', 'jp130': 'jp-'}[name] + uuid.uuid4().hex)
        self.notify('SDK novo: gerando e compilando o jogo de novo a partir da sua preparação (sem escolher arquivos).')
        shutil.copytree(ROOT / 'payload', repo)
        self.run([sys.executable, repo / 'tools/bootstrap_windows.py'], env, label='Preparar SDK Windows (atualização)')
        command = [sys.executable, repo / 'tools/build_windows.py', '--profile', name, '--elf', elf,
                   '--json-include', ROOT / 'vendor/include', '--jobs', str(build_jobs())]
        if config.get('native_iso'):
            command.append('--iso-vfs')
        self.run(command, env, label='Gerar e compilar jogo (atualização do SDK)')
        if (old / 'gamedata').is_dir():
            shutil.copytree(old / 'gamedata', repo / 'gamedata', dirs_exist_ok=True)
        from storage import carry_trophies
        carry_trophies(self.home, repo)
        updated = dict(config, workspace=str(repo))
        self.save(updated)
        self.notify('Jogo atualizado para o SDK novo.')
        return updated

    def graphics_runtime(self, config):
        source = ROOT / 'payload'
        output = self.runtime_folder('graphics-builds', config)
        env = self.compiler_environment()
        self.run([sys.executable, source / 'tools/build_iso_preview.py', '--source', source,
                  '--workspace', config['workspace'], '--preview', output, '--profile', profile_name(config),
                  '--json-include', ROOT / 'vendor/include'], env, label='Preparar runtime gráfico separado')
        return output / 'build/DisgaeaD2Recomp.exe'

    def translated_files(self, config, language, iso_path=None):
        """Directory with the translated archives made from the player's copy, or None for the original
        text. A translation that cannot be applied never keeps the game from starting."""
        name = profile_name(config)
        if language == 'original' or name == 'jp130':
            return None
        import translation
        try:
            read = translation.iso_reader(iso_path) if iso_path else translation.folder_reader(config['game_root'])
            if name == 'us140':
                read = translation.with_update(read, Path(config['hdd0_root']) / 'game/BLUS31313')
            self.notify('Aplicando a tradução nos arquivos da sua cópia.')
            texts = ROOT / 'windows/translations' / language
            return translation.build(read, translation.load(texts), self.home / 'traducoes' / language / name,
                                     self.progress, translation.load(texts, 'table-*.json'))
        except (OSError, ValueError, struct.error, IndexError) as error:
            message = 'Tradução não aplicada; o jogo abre no idioma original: ' + str(error)
            self.notify(message)
            with (self.home / 'preparacao.log').open('a', encoding='utf-8') as output:
                output.write(datetime.now().isoformat(timespec='seconds') + ' ' + message + '\n')
            return None

    def translated_menus(self, config, language, repo, output):
        """File with the menu texts for the player's EBOOT, or None. The dialogue stays translated without it."""
        import translation
        try:
            texts = translation.load(ROOT / 'windows/translations' / language, 'menu-*.json')
            return translation.build_menu(profile_files(config, repo)[1], texts, output)
        except (OSError, ValueError, struct.error, IndexError) as error:
            message = 'Menus não traduzidos; aparecem no idioma original: ' + str(error)
            self.notify(message)
            with (self.home / 'preparacao.log').open('a', encoding='utf-8') as log:
                log.write(datetime.now().isoformat(timespec='seconds') + ' ' + message + '\n')
            return None

    def sharper_textures(self, env, mode, config, iso_path, translated):
        """Environment of the option 'Texturas em HD'. The game opens with its own letters when theirs cannot be made."""
        import hd_textures
        import translation
        env = hd_textures.environment(env, self.home, mode)
        if mode == 'off':
            return env
        try:
            source = Path(iso_path) if iso_path else Path(config['game_root'])
            about = source.stat()
            identity = [str(source), about.st_size, about.st_mtime_ns, translated and (translated / 'traducao.json').read_text(encoding='utf-8')]
            read = translation.iso_reader(iso_path) if iso_path else translation.folder_reader(config['game_root'])
            if profile_name(config) == 'us140':
                read = translation.with_update(read, Path(config['hdd0_root']) / 'game/BLUS31313')
            reads = [read]
            if translated:
                reads.append(lambda name: (translated / 'Data' / name).read_bytes() if (translated / 'Data' / name).is_file() else None)
            self.notify('Preparando as letras em HD.')
            hd_textures.prepare_letters(self.home, reads, identity, self.progress)
            local = os.environ.get('LOCALAPPDATA')
            hd_textures.own_pictures(self.home, os.environ.get('D2_SETTINGS_DIR') or (local and Path(local) / 'DisgaeaD2Recomp'))
        except (OSError, ValueError, KeyError, struct.error, IndexError) as error:
            self.notify('Letras em HD não preparadas; o jogo usa as originais: ' + str(error))
            self.log_note('letras_hd=' + repr(error))
        return env

    def enhance_textures(self):
        """After the game closes: enlarge the textures it saved, for the next time."""
        import hd_textures
        from portable_tools import ensure_tool
        try:
            if not hd_textures.waiting(self.home):
                return
            tool = ensure_tool(self.home, 'realesrgan', self.fetch, self.notify, self.progress) / 'realesrgan-ncnn-vulkan.exe'
            self.notify('Melhorando as texturas vistas nesta partida. Elas aparecem na próxima vez que o jogo abrir.')
            made, left = hd_textures.enhance(self.home, tool, self.progress)
            self.log_note('texturas_hd=' + str(made) + ' restantes=' + str(left))
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            self.log_note('texturas_hd=' + repr(error))
            self.notify('Texturas em HD não preparadas; o jogo usa as originais: ' + str(error))

    def play(self, iso_path=None, iso_executable=None, iso_root=None):
        config = json.loads((self.home / 'build-atual.json').read_text(encoding='utf-8'))
        if self.sdk_base_changed(config):
            config = self.rebuild_workspace(config)
        repo = Path(config['workspace'])
        if iso_path is None and config.get('iso_path'):
            iso_path = Path(config['iso_path'])
            iso_executable = profile_files(config, repo)[0]
        if profile_kind(self.home) == GRAPHICS:
            iso_executable = self.graphics_runtime(config)
        if iso_path is None:
            self.check_game_files(config['game_root'])
        elif not Path(iso_path).is_file() or not iso_executable or not Path(iso_executable).is_file():
            raise RuntimeError('ISO ou executavel experimental ausente.')
        sys.path.insert(0, str(ROOT / 'windows'))
        from iniciar_build import launch_environment
        profile = json.loads((ROOT / 'windows/perfil.json').read_text())
        from display_settings import load_settings, display_environment, configure_game_window, starting_mode
        settings = load_settings(self.home)
        settings['mode'] = starting_mode(settings, os.environ)
        env = display_environment(launch_environment(profile, config, os.environ), settings, home=self.home)
        env.pop('PS3_DISC_OVERLAY', None)
        translated = self.translated_files(config, settings['game_language'], iso_path)
        if translated:
            env['PS3_DISC_OVERLAY'] = str(translated)
            # Its own disc cache: the one of the original text would hide the translated files.
            env['PS3_HDD1_ROOT'] = str(translated / 'cache')
            (translated / 'cache').mkdir(parents=True, exist_ok=True)
        from trophies import locate_trp
        try:
            trp = locate_trp(self.home, dict(config, iso_path=str(iso_path)) if iso_path else config)
        except OSError:
            trp = None
        env = self.sharper_textures(env, settings['hd_textures'], config, iso_path, translated)
        env.pop('D2_TROPHY_TRP', None)
        if trp:   # names of the trophy page inside the game
            env['D2_TROPHY_TRP'] = str(trp)
        env.pop('D2_MENU_TEXT', None)
        menus = translated and self.translated_menus(config, settings['game_language'], repo, translated)
        if menus:
            env['D2_MENU_TEXT'] = str(menus)
        from frame_capture import CaptureSession, clean_capture_environment
        env = clean_capture_environment(env)
        # Let the executable start by itself later (double-click / desktop shortcut) with these same settings.
        from player_config import write_player_config
        player_env = env.copy()
        player_env.pop('D2_GAME_ISO', None)
        if iso_root is not None:
            player_env['PS3_VFS_ROOT'] = str(iso_root)
        write_player_config(iso_executable or profile_files(config, repo)[0], profile_files(config, repo)[1],
                            repo, iso_path, player_env, os.environ, profile['clear'])
        session = None
        self.last_capture_report = None
        if not OFFICIAL_RELEASE and self.capture_enabled and profile_kind(self.home) == GRAPHICS:
            session = CaptureSession(self.home, VERSION, settings, capture_goal=self.capture_goal)
            env = session.environment(env)
        self.capture_session = session
        env.pop('D2_GAME_ISO', None)
        if iso_root is not None:
            env['PS3_VFS_ROOT'] = str(iso_root)
        self.notify('Jogo em execução.')
        self.progress(None)
        stop = threading.Event()
        workers = []
        def on_started(process):
            if session: session.started()
            def configure():
                try:
                    configure_game_window(process, settings, self.notify, stop)
                except Exception as error:
                    message = 'Não foi possível ajustar a janela: ' + str(error)
                    self.notify(message)
                    with (self.home / 'preparacao.log').open('a', encoding='utf-8') as output:
                        output.write(datetime.now().isoformat(timespec='seconds') + ' ' + message + '\n')
            thread = threading.Thread(target=configure, daemon=True)
            workers.append(thread)
            thread.start()
        log = self.home / 'logs' / (('jogo-ISO-' if iso_path else 'jogo-') + datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6] + '.log')
        try:
            command = [iso_executable or profile_files(config, repo)[0], profile_files(config, repo)[1]]
            if iso_path: command += ['--iso', Path(iso_path)]
            self.run(command, env, cwd=repo,
                     label='Executar jogo nativo', log_path=log, on_started=on_started)
        finally:
            stop.set()
            for thread in workers:
                thread.join(timeout=1)
            if session:
                try:
                    self.last_capture_report = session.finish(log)
                except Exception as error:
                    self.notify('Não foi possível gerar o ZIP. As capturas permanecem em ' + str(session.directory) + ': ' + str(error))
        if settings['hd_textures'] == 'all':
            self.enhance_textures()
        self.notify('Jogo encerrado.' + (' Capturas: ' + str(self.last_capture_report) if self.last_capture_report else ''))

    def install_tools(self):
        winget = shutil.which('winget')
        if not winget:
            raise RuntimeError('Instale o App Installer pela Microsoft Store para habilitar winget.')
        self.notify('Instalando ferramentas oficiais. O Windows pode pedir autorizacao de administrador.')
        commands = [
            [winget, 'install', '--id', 'Git.Git', '--exact', '--source', 'winget'],
            [winget, 'install', '--id', 'Microsoft.VisualStudio.2022.BuildTools', '--exact', '--source', 'winget', '--override', '--wait --passive --add Microsoft.VisualStudio.Workload.VCTools --add Microsoft.VisualStudio.Component.VC.Llvm.Clang --includeRecommended'],
        ]
        installed_git = shutil.which('git') or (Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'Git/cmd/git.exe').is_file()
        if installed_git:
            commands.pop(0)
        for command in commands:
            # Show the official installer console so terms/prompts are actionable.
            result = subprocess.run(command, creationflags=subprocess.CREATE_NEW_CONSOLE)
            if result.returncode:
                raise RuntimeError('O instalador nao concluiu. Confira a janela oficial e tente novamente.')
        self.notify('Ferramentas instaladas. Reinicie o aplicativo antes de preparar o jogo.')


def gui():
    from launcher_gui import run_gui
    Backend(lambda text: None).adopt_standalone_for_graphics()
    run_gui(Backend, HOME, VERSION, firmware_present, official=OFFICIAL_RELEASE)


def main():
    if os.name == 'nt':
        import ctypes
        # External compilers/helpers must use their own DLLs, not frozen Python's.
        ctypes.windll.kernel32.SetDllDirectoryW(None)
        ctypes.windll.kernel32.SetErrorMode(0x0001 | 0x0002 | 0x8000)
    # A pool child of the frozen lifter starts here: let it import the lifter module (see run_parallel_lifter).
    if os.environ.get('D2_WORKER_PATH') and os.environ['D2_WORKER_PATH'] not in sys.path:
        sys.path.insert(0, os.environ['D2_WORKER_PATH'])
    import multiprocessing
    multiprocessing.freeze_support()
    if len(sys.argv) > 2 and sys.argv[1] == '-c':
        code = sys.argv[2]
        # CMake probes the bundled interpreter through -c.
        worker_mode()
        exec(code, {'__name__': '__main__'})
    elif worker_mode():
        pass
    elif '--self-test' in sys.argv:
        import capstone, construct, Crypto, tabulate, tqdm, py7zr
        import argparse, dataclasses, glob, struct, tempfile
        from launcher_i18n import Localizer
        if Localizer('en')('Salvar configurações') != 'Save settings':
            raise RuntimeError('Bundled English catalog is unavailable')
        if Localizer('es')('Salvar configurações') != 'Guardar ajustes':
            raise RuntimeError('Bundled Spanish catalog is unavailable')
        if not (ROOT / 'payload/patches/SDK-WINDOWS.lock').is_file():
            raise RuntimeError('Payload ausente')
        lock = json.loads((ROOT / 'payload/patches/SDK-WINDOWS.lock').read_text())
        if digest(ROOT / 'payload/patches' / lock['patch']) != lock['patch_sha256']:
            raise RuntimeError('SDK patch bytes changed during packaging')
        for asset in ('logo-winport.png', 'launcher-icon.png', 'launcher.ico', 'glass-dark.png'):
            if not (ROOT / 'windows/assets' / asset).is_file():
                raise RuntimeError('Arte do launcher ausente: ' + asset)
        if OFFICIAL_RELEASE:
            marker = json.loads((ROOT / 'vendor/official-release.json').read_text(encoding='utf-8'))
            if VERSION != marker.get('version') or not re.fullmatch(r'\d+\.\d+\.\d+', VERSION) or not _standalone or profile_kind(HOME) != GRAPHICS:
                raise RuntimeError('Official release identity/profile mismatch')
        (HOME / 'self-test-ok.txt').parent.mkdir(parents=True, exist_ok=True)
        (HOME / 'self-test-ok.txt').write_text('OK')
    elif '--parallel-lift-test' in sys.argv:
        # The frozen executable must run the lifter's process pool (see run_parallel_lifter).
        import tempfile, textwrap
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory) / 'ppu_lifter.py'
            script.write_text(textwrap.dedent('''
                import argparse, multiprocessing, os
                def square(value):
                    return value * value, os.getpid()
                def main():
                    parser = argparse.ArgumentParser()
                    parser.add_argument('--jobs', type=int)
                    jobs = parser.parse_args().jobs
                    pool = multiprocessing.Pool(jobs)
                    results = pool.map(square, range(8))
                    pool.close(); pool.join()
                    print('jobs=%d sum=%d workers=%d' % (jobs, sum(r for r, _ in results), len({p for _, p in results})))
                if __name__ == '__main__':
                    main()
            '''), encoding='utf-8')
            result = subprocess.run([sys.executable, str(script), '--jobs', '2'], capture_output=True, text=True,
                                    timeout=180, env=dict(os.environ, D2_LIFT_JOBS='2'),
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        HOME.mkdir(parents=True, exist_ok=True)
        (HOME / 'parallel-lift-test.log').write_text(result.stdout + result.stderr, encoding='utf-8')
        if result.returncode or 'jobs=2 sum=140' not in result.stdout or 'repeating it on one core' in result.stdout:
            raise RuntimeError('Parallel lifter pool did not run in the frozen launcher')
        (HOME / 'parallel-lift-test-ok.txt').write_text('OK')
    elif '--native-preparation-test' in sys.argv:
        import unittest
        sys.path.insert(0, str(ROOT / 'payload/tools'))
        sys.path.insert(0, str(ROOT / 'payload/windows'))
        import test_native_preparation
        HOME.mkdir(parents=True, exist_ok=True)
        with (HOME / 'native-preparation-test.log').open('w', encoding='utf-8') as output:
            result = unittest.TextTestRunner(stream=output, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(test_native_preparation))
        if not result.wasSuccessful(): raise RuntimeError('Embedded PKG/SELF regressions failed')
        if not is_standalone(HOME): raise RuntimeError('Standalone profile isolation failed')
    elif '--toolchain-test' in sys.argv:
        backend = Backend(lambda text: None)
        env = backend.compiler_environment()
        smoke = HOME / 'toolchain-test'
        smoke.mkdir(parents=True, exist_ok=True)
        (smoke / 'CMakeLists.txt').write_text('cmake_minimum_required(VERSION 3.20)\nproject(LauncherSmoke LANGUAGES C CXX)\nfind_package(Python3 COMPONENTS Interpreter REQUIRED)\nadd_executable(smoke hello.cpp)\ntarget_link_libraries(smoke PRIVATE d3dcompiler xinput9_1_0 ole32)\n'
            'include("' + (ROOT / 'payload/port/app_icon.cmake').as_posix() + '")\nd2_add_icon(smoke)\n')
        # Exercise both legacy SDK TLS spelling and C++ TLS, without a GPU.
        (smoke / 'hello.cpp').write_text(r'''#include <windows.h>
#include <d3dcompiler.h>
#include <xinput.h>
#include <thread>
#include <string>
#include <cwchar>
#include <stdexcept>
#include <smmintrin.h>
__declspec(thread) int sdk_tls = 0;
thread_local int cpp_tls = 0;
int main(int argc, char** argv) {
    if (argc == 2) {
        auto length = MultiByteToWideChar(CP_UTF8, 0, argv[1], -1, nullptr, 0);
        std::wstring directory(length, L'\0');
        MultiByteToWideChar(CP_UTF8, 0, argv[1], -1, directory.data(), length);
        directory.pop_back(); SetDllDirectoryW(directory.c_str());
        const wchar_t* names[] = {L"msvcp140.dll", L"msvcp140_1.dll", L"msvcp140_2.dll",
            L"vcruntime140.dll", L"vcruntime140_1.dll", L"concrt140.dll", L"vulkan-1.dll"};
        for (auto name : names) {
            auto library = LoadLibraryW((directory + L"/" + name).c_str());
            if (!library) return 6;
            wchar_t loaded[MAX_PATH]; GetModuleFileNameW(library, loaded, MAX_PATH);
            std::wstring actual(loaded);
            if (_wcsicmp(actual.substr(0, actual.find_last_of(L"/\\\\")).c_str(), directory.c_str()) != 0) return 7;
        }
        return 0;
    }
    if (!FindResourceW(nullptr, MAKEINTRESOURCEW(1), MAKEINTRESOURCEW(14))) return 8;   // RT_GROUP_ICON: the game's icon
    sdk_tls = 7; cpp_tls = 9;
    bool ok = false;
    std::thread child([&] { ok = sdk_tls == 0 && cpp_tls == 0;
        sdk_tls = 1; cpp_tls = 2; });
    child.join();
    if (!ok || sdk_tls != 7 || cpp_tls != 9) return 1;
    ULONG_PTR low, high; GetCurrentThreadStackLimits(&low, &high);
    if (high <= low) return 2;
    if (_mm_extract_epi32(_mm_set1_epi32(42), 1) != 42) return 3;
    try { throw std::runtime_error("probe"); }
    catch (const std::exception& e) { if (std::string(e.what()) != "probe") return 4; }
    XINPUT_STATE pad{}; XInputGetState(0, &pad);
    const char shader[] = "float4 main():SV_Target{return float4(1,0,0,1);}";
    ID3DBlob *code = nullptr, *errors = nullptr;
    auto result = D3DCompile(shader, sizeof(shader)-1, nullptr, nullptr, nullptr,
        "main", "ps_5_0", 0, 0, &code, &errors);
    if (errors) errors->Release();
    if (FAILED(result) || !code) return 5;
    code->Release(); return 0;
}
''')
        backend.run(['cmake', '-S', smoke, '-B', smoke / 'build', '-G', 'Ninja',
                     '-DCMAKE_SUPPRESS_REGENERATION=ON', '-DCMAKE_C_COMPILER=' + env['D2_PORTABLE_COMPILER'],
                     '-DCMAKE_CXX_COMPILER=' + env['D2_PORTABLE_CXX'],
                     '-DCMAKE_CXX_FLAGS=-D_WIN32_WINNT=0x0A00 -fms-extensions -msse4.1',
                     '-DCMAKE_EXE_LINKER_FLAGS=-static', '-DPython3_EXECUTABLE=' + sys.executable], env, timeout=120)
        backend.run(['cmake', '--build', smoke / 'build'], env, timeout=60)
        backend.run(['cmake', '--build', smoke / 'build'], env, timeout=60)
        backend.run([smoke / 'build/smoke.exe'], timeout=15)
        sdk_probe = HOME / 'portable-sdk-test'
        if not sdk_probe.exists():
            shutil.copytree(ROOT / 'payload', sdk_probe)
        if not (sdk_probe / 'ps3recomp').exists():
            backend.run([sys.executable, sdk_probe / 'tools/bootstrap_windows.py'], env,
                        timeout=240, label='Testar SDK com Git portátil')
        backend.run(['cmake', '-S', sdk_probe / 'ps3recomp', '-B', sdk_probe / 'runtime-build', '-G', 'Ninja',
                     '-DCMAKE_BUILD_TYPE=Release', '-DBUILD_TESTING=OFF',
                     '-DCMAKE_C_COMPILER=' + env['D2_PORTABLE_COMPILER'],
                     '-DCMAKE_CXX_COMPILER=' + env['D2_PORTABLE_CXX'],
                     '-DCMAKE_RC_COMPILER=' + env['D2_PORTABLE_RC'],
                     '-DCMAKE_C_FLAGS=-D_WIN32_WINNT=0x0A00 -fms-extensions',
                     '-DCMAKE_CXX_FLAGS=-D_WIN32_WINNT=0x0A00 -fms-extensions'], env, timeout=120)
        backend.run(['cmake', '--build', sdk_probe / 'runtime-build', '--parallel', '4'], env,
                    timeout=360, label='Compilar runtime com ferramentas portáteis')
        (HOME / 'toolchain-test-ok.txt').write_text('OK')
    elif '--auxiliary-test' in sys.argv:
        backend = Backend(lambda text: None)
        helper = backend.helper()
        probe = HOME / 'toolchain-test/build/smoke.exe'
        if not probe.is_file():
            raise RuntimeError('Portable runtime loading probe missing')
        from runtime_dependencies import system_directory
        backend.run([probe, system_directory()], timeout=30, label='Verificar runtimes oficiais do Windows')
        # --help exercises the real log setup without game/firmware inputs.
        # An invalid --decrypt input triggers an upstream teardown assertion
        # on a fresh firmware-free RPCS3 profile, unrelated to log creation.
        try:
            result = subprocess.run([str(helper), '--help'],
                                    cwd=helper.parent, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
        except subprocess.TimeoutExpired as error:
            log = helper.parent / 'log/RPCS3.log'
            detail = log.read_text(encoding='utf-8', errors='replace')[-4000:] if log.is_file() else 'No RPCS3 log created.'
            raise RuntimeError('Auxiliary startup timed out: ' + (error.stdout or b'').decode('utf-8', errors='replace') + '\n' + detail) from error
        output = result.stdout.decode('utf-8', errors='replace')
        if 'Log file open failed' in output or result.returncode != 0:
            raise RuntimeError('Headless auxiliary startup failed (exit ' + str(result.returncode) + '): ' + output[-2000:])
        if not (helper.parent / 'log/RPCS3.log').is_file():
            raise RuntimeError('Auxiliary did not create its log file')
        # Exercise the reuse path as well, without downloading again.
        if backend.helper() != helper:
            raise RuntimeError('Auxiliary reuse failed')
        (HOME / 'auxiliary-test-ok.txt').write_text('OK')
    elif '--runtime-setup' in sys.argv or '--runtime-test' in sys.argv:
        from runtime_dependencies import ensure_runtimes
        backend = Backend(lambda text: None)
        ensure_runtimes(HOME, download, backend.notify, force='--runtime-test' in sys.argv)
        HOME.mkdir(parents=True, exist_ok=True)
        (HOME / 'runtime-test-ok.txt').write_text('OK')
    elif len(sys.argv) == 3 and sys.argv[1] == '--install-runtimes':
        from runtime_dependencies import install_manifest
        if not ctypes.windll.shell32.IsUserAnAdmin():
            raise RuntimeError('O Windows precisa autorizar a instalação dos runtimes.')
        install_manifest(sys.argv[2])
    elif '--firmware-test' in sys.argv:
        backend = Backend(lambda text: None)
        helper = backend.helper()
        backend.ensure_firmware(helper, None)
        if not firmware_present(helper.parent):
            raise RuntimeError('Automatic firmware installation incomplete')
        backend.ensure_firmware(helper, None)
        (HOME / 'firmware-test-ok.txt').write_text('OK')
    elif len(sys.argv) > 1:
        raise ValueError('Argumentos internos nao reconhecidos: ' + repr(sys.argv[1:]))
    else:
        gui()


if __name__ == '__main__':
    try:
        main()
    except Exception:
        # Worker failures must exit, never open a hidden PyInstaller error dialog.
        import traceback
        if len(sys.argv) > 1 and sys.stderr is not None:
            # Optional CMake probes use ERROR_QUIET; respect their stderr pipe.
            traceback.print_exc(file=sys.stderr)
        else:
            HOME.mkdir(parents=True, exist_ok=True)
            with (HOME / 'preparacao.log').open('a', encoding='utf-8') as log:
                traceback.print_exc(file=log)
        sys.exit(1)

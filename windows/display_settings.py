"""Launcher-owned presentation settings; no game or save mutations."""
import json
import tempfile
from pathlib import Path
import time
import math

RESOLUTIONS = ('1280x720', '1600x900', '1920x1080', '2560x1440', '3840x2160')
REFRESH_RATES = ('native', '60', '75', '120', '144', '165', '180')
GRAPHICS_APIS = {'d3d12': 'DirectX 12', 'vulkan': 'Vulkan'}
RENDER_RESOLUTIONS = ('native', '640x360', '960x540', *RESOLUTIONS)
# Quality presets: they only pick the internal render size and upscaler from the output size; nothing new is drawn.
# 'custom' keeps whatever render_resolution/upscaler the user chose by hand.
QUALITY_PRESETS = ('custom', 'native', 'ssaa2', 'fsr_quality', 'fsr_balanced', 'fsr_performance')
_FSR_RATIO = {'fsr_quality': 1.5, 'fsr_balanced': 1.7, 'fsr_performance': 2.0}   # AMD's published FSR scale factors
MAX_RENDER, MIN_RENDER = 4096, 320   # the game's own limits for D2_RENDER_WIDTH/HEIGHT


def _even(value):
    return max(MIN_RENDER, int(round(value / 2.0)) * 2)


def preset_render(preset, output):
    """(render 'WxH' or 'native', upscaler) for a preset at an 'WxH' output size."""
    ow, oh = map(int, output.split('x'))
    if preset in _FSR_RATIO:
        ratio = _FSR_RATIO[preset]
        return '%dx%d' % (_even(ow / ratio), _even(oh / ratio)), 'fsr1'
    if preset == 'ssaa2':
        # 2x supersampling, reduced when the game's 4096 px limit gets in the way; below 1.25x it is not worth it.
        scale = min(2.0, MAX_RENDER / ow, MAX_RENDER / oh)
        if scale < 1.25:
            return 'native', 'native'
        return '%dx%d' % (_even(ow * scale), _even(oh * scale)), 'native'
    return 'native', 'native'


def _valid_render(text):
    try:
        w, h = map(int, text.split('x'))
    except (ValueError, AttributeError):
        return False
    return text == '%dx%d' % (w, h) and MIN_RENDER <= w <= MAX_RENDER and MIN_RENDER <= h <= MAX_RENDER


DEFAULTS = {'graphics_api': 'd3d12', 'resolution': '1280x720', 'mode': 'windowed', 'vsync': False,
            'render_resolution': 'native', 'upscaler': 'native', 'fsr_sharpness': 0.2, 'frame_generation': False,
            'hud_after_upscale': False, 'quality_preset': 'custom', 'frame_log': False, 'refresh_rate': 'native', 'fps_unlimited': False, 'vrr': False,
            'intro_movie': True, 'game_language': 'original'}
GAME_LANGUAGES = ('original', 'pt-BR')


def validate_settings(value):
    if not isinstance(value, dict):
        raise ValueError('Configurações de vídeo inválidas.')
    result = {name: value.get(name, default) for name, default in DEFAULTS.items()}
    if not isinstance(result['graphics_api'], str) or result['graphics_api'] not in GRAPHICS_APIS:
        raise ValueError('API gráfica inválida. Selecione DirectX 12 ou Vulkan.')
    if result['resolution'] not in RESOLUTIONS:
        raise ValueError('Selecione uma resolução da lista.')
    if result['mode'] not in ('windowed', 'borderless'):
        raise ValueError('Modo de exibição inválido.')
    if type(result['vsync']) is not bool:
        raise ValueError('VSync deve estar ligado ou desligado.')
    if type(result['intro_movie']) is not bool:
        raise ValueError('O vídeo de abertura deve estar ligado ou desligado.')
    if result['game_language'] not in GAME_LANGUAGES:
        raise ValueError('Selecione um idioma do jogo da lista.')
    for name in ('fps_unlimited', 'vrr'):
        if type(result[name]) is not bool:
            raise ValueError('Taxa máxima e VRR devem estar ligados ou desligados.')
    # User validation showed fixed-step game acceleration when flips were uncapped.
    result['fps_unlimited'] = False
    if result['refresh_rate'] not in REFRESH_RATES:
        raise ValueError('Selecione uma taxa de atualização da lista.')
    if result['quality_preset'] not in QUALITY_PRESETS:
        raise ValueError('Preset de qualidade inválido.')
    if result['quality_preset'] != 'custom':
        result['render_resolution'], result['upscaler'] = preset_render(result['quality_preset'], result['resolution'])
    if result['render_resolution'] != 'native' and not _valid_render(result['render_resolution']):
        raise ValueError('Resolução interna inválida.')
    if result['upscaler'] not in ('native', 'fsr1'):
        raise ValueError('DLSS/FSR temporal ainda indisponível nesta versão.')
    sharp = result['fsr_sharpness']
    if type(sharp) not in (int, float) or not math.isfinite(sharp) or not 0 <= sharp <= 1:
        raise ValueError('Nitidez FSR deve estar entre 0 e 1.')
    if result['frame_generation'] is not False:
        raise ValueError('Frame generation ainda indisponível nesta versão.')
    if type(result['frame_log']) is not bool:
        raise ValueError('O registro de quadros deve estar ligado ou desligado.')
    if type(result['hud_after_upscale']) is not bool:
        raise ValueError('HUD após upscaling deve estar ligada ou desligada.')
    rw, rh = map(int, ('1280x720' if result['render_resolution'] == 'native' else result['render_resolution']).split('x'))
    ow, oh = map(int, result['resolution'].split('x'))
    if result['upscaler'] == 'fsr1' and (rw > ow or rh > oh):
        raise ValueError('FSR 1 requer resolução interna menor ou igual à saída.')
    return result


def load_settings(home):
    path = Path(home) / 'launcher-settings.json'
    if not path.exists():
        return dict(DEFAULTS)
    try:
        return validate_settings(json.loads(path.read_text(encoding='utf-8')))
    except (ValueError, TypeError) as error:
        raise ValueError('Não foi possível ler launcher-settings.json. Use Restaurar padrão na aba Vídeo.') from error


def save_settings(home, value):
    result = validate_settings(value)
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    target = home / 'launcher-settings.json'
    temporary = target.with_suffix('.tmp')
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(target)
    return result


def display_environment(inherited, settings, home=None):
    env = inherited.copy()
    value = validate_settings(settings)
    env['D2_GRAPHICS_API'] = value['graphics_api']
    if value['graphics_api'] == 'vulkan':
        # Experimental, opt-in, never silent: the game falls back to DirectX 12 with a visible
        # message if this build has no Vulkan backend or Vulkan cannot start.
        env['D2_VULKAN_EXPERIMENTAL'] = '1'
        env['D2_VULKAN_FALLBACK'] = 'd3d12'
        base = Path(home) if home else Path(env.get('LOCALAPPDATA') or tempfile.gettempdir())
        env.setdefault('D2_VULKAN_CACHE_DIR', str(base / 'vulkan-shader-cache'))
    else:
        for key in ('D2_VULKAN_EXPERIMENTAL', 'D2_VULKAN_FALLBACK'):
            env.pop(key, None)
    if value['graphics_api'] == 'd3d12':
        # Shaders/pipelines the game compiles on the fly are kept here, so only the first run stutters on them.
        base = Path(home) if home else Path(env.get('LOCALAPPDATA') or tempfile.gettempdir())
        env['D2_SHADER_CACHE_DIR'] = str(base / 'shader-cache' / 'd3d12')
    else:
        env.pop('D2_SHADER_CACHE_DIR', None)
    if value['frame_log']:
        base = Path(home) if home else Path(env.get('LOCALAPPDATA') or tempfile.gettempdir())
        env['D2_FRAME_LOG'] = str(base / 'logs' / 'frame-times.log')
    else:
        env.pop('D2_FRAME_LOG', None)
    env['D2_MOVIE_SKIP'] = '0' if value['intro_movie'] else '1'
    env['D2_PRESENT_INTERVAL'] = '1' if value['vsync'] else '0'
    rw, rh = ('1280x720' if value['render_resolution'] == 'native' else value['render_resolution']).split('x')
    ow, oh = value['resolution'].split('x')
    env.update(D2_RENDER_WIDTH=rw, D2_RENDER_HEIGHT=rh, D2_OUTPUT_WIDTH=ow, D2_OUTPUT_HEIGHT=oh,
               D2_UPSCALER=value['upscaler'], D2_FSR_SHARPNESS=str(value['fsr_sharpness']),
               D2_HUD_AFTER_UPSCALE='1' if value['hud_after_upscale'] else '0',
               D2_MAX_REFRESH='0', D2_REFRESH_RATE=value['refresh_rate'],
               D2_GCM_UNLIMITED='1' if value['fps_unlimited'] else '0', D2_VRR='1' if value['vrr'] else '0')
    return env


def window_bounds(settings, work, monitor, frame):
    """Pure physical-pixel geometry, kept inside the selected monitor."""
    settings = validate_settings(settings)
    if settings['mode'] == 'borderless':
        left, top, right, bottom = monitor
        return left, top, right - left, bottom - top
    left, top, right, bottom = work
    border_w, border_h = frame
    available_w, available_h = max(1, right - left - border_w), max(1, bottom - top - border_h)
    width, height = map(int, settings['resolution'].split('x'))
    scale = min(1.0, available_w / width, available_h / height)
    width, height = max(1, int(width * scale)), max(1, int(height * scale))
    outer_w, outer_h = width + border_w, height + border_h
    return left + (right - left - outer_w) // 2, top + (bottom - top - outer_h) // 2, outer_w, outer_h


def apply_window(hwnd, settings):
    """Resize only the HWND previously matched to the launched process."""
    import ctypes as c
    from ctypes import wintypes as w
    user = c.WinDLL('user32', use_last_error=True)
    class MonitorInfo(c.Structure):
        _fields_ = [('cbSize', w.DWORD), ('rcMonitor', w.RECT), ('rcWork', w.RECT), ('dwFlags', w.DWORD)]
    user.MonitorFromWindow.argtypes = [w.HWND, w.DWORD]
    user.MonitorFromWindow.restype = w.HANDLE
    user.GetMonitorInfoW.argtypes = [w.HANDLE, c.POINTER(MonitorInfo)]
    user.GetMonitorInfoW.restype = w.BOOL
    user.GetWindowLongW.argtypes = [w.HWND, c.c_int]
    user.GetWindowLongW.restype = w.LONG
    user.SetWindowLongW.argtypes = [w.HWND, c.c_int, w.LONG]
    user.SetWindowLongW.restype = w.LONG
    user.AdjustWindowRectEx.argtypes = [c.POINTER(w.RECT), w.DWORD, w.BOOL, w.DWORD]
    user.AdjustWindowRectEx.restype = w.BOOL
    user.SetWindowPos.argtypes = [w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT]
    user.SetWindowPos.restype = w.BOOL
    user.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.UINT, w.UINT, c.POINTER(c.c_size_t)]
    user.SendMessageTimeoutW.restype = w.LPARAM
    settings = validate_settings(settings)
    # The window exists a moment before the game puts it in full screen, and only then does it answer messages. Without this
    # wait the title bar was still there when it was read below, and the resize arrived after the game's full screen.
    user.SendMessageTimeoutW(hwnd, 0, 0, 0, 0, 15000, c.byref(c.c_size_t()))   # WM_NULL
    # Match the game's DPI context for monitor coordinates and client sizing.
    user.GetWindowDpiAwarenessContext.argtypes = [w.HWND]
    user.GetWindowDpiAwarenessContext.restype = w.HANDLE
    user.SetThreadDpiAwarenessContext.argtypes = [w.HANDLE]
    user.SetThreadDpiAwarenessContext.restype = w.HANDLE
    previous = user.SetThreadDpiAwarenessContext(user.GetWindowDpiAwarenessContext(hwnd))
    try:
        info = MonitorInfo(); info.cbSize = c.sizeof(info)
        if not user.GetMonitorInfoW(user.MonitorFromWindow(hwnd, 2), c.byref(info)):
            raise c.WinError(c.get_last_error())
        style = user.GetWindowLongW(hwnd, -16)
        exstyle = user.GetWindowLongW(hwnd, -20)
        if settings['mode'] != 'borderless' and style & 0x00C00000 != 0x00C00000:
            # No title bar: the player left the game in full screen and it is already there. Resizing it to the launcher's
            # window size left a window without borders in the middle of the screen.
            rect = w.RECT()
            user.GetWindowRect.argtypes = [w.HWND, c.POINTER(w.RECT)]
            user.GetWindowRect.restype = w.BOOL
            if not user.GetWindowRect(hwnd, c.byref(rect)):
                raise c.WinError(c.get_last_error())
            return rect.right - rect.left, rect.bottom - rect.top
        if settings['mode'] == 'borderless':
            c.set_last_error(0)
            if not user.SetWindowLongW(hwnd, -16, (style & ~0x00CF0000) | 0x80000000) and c.get_last_error():
                raise c.WinError(c.get_last_error())
            frame = (0, 0)
        else:
            rect = w.RECT(0, 0, 1280, 720)
            if not user.AdjustWindowRectEx(c.byref(rect), style, False, exstyle):
                raise c.WinError(c.get_last_error())
            frame = (rect.right - rect.left - 1280, rect.bottom - rect.top - 720)
        coords = lambda rect: (rect.left, rect.top, rect.right, rect.bottom)
        x, y, width, height = window_bounds(settings, coords(info.rcWork), coords(info.rcMonitor), frame)
        if not user.SetWindowPos(hwnd, None, x, y, width, height, 0x0020 | 0x0004 | 0x0010):
            raise c.WinError(c.get_last_error())
        return width, height
    finally:
        if previous:
            user.SetThreadDpiAwarenessContext(previous)


def configure_game_window(process, settings, notify, stop, timeout=30):
    """Wait for the game's D3D12 window, without blocking launcher or game."""
    import ctypes as c
    from ctypes import wintypes as w
    user = c.WinDLL('user32', use_last_error=True)
    callback_type = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    user.EnumWindows.argtypes = [callback_type, w.LPARAM]
    user.EnumWindows.restype = w.BOOL
    user.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
    user.GetWindowThreadProcessId.restype = w.DWORD
    user.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, c.c_int]
    user.GetClassNameW.restype = c.c_int
    deadline = time.monotonic() + timeout
    while not stop.is_set() and process.poll() is None and time.monotonic() < deadline:
        found = []
        @callback_type
        def visit(hwnd, unused):
            pid = w.DWORD()
            user.GetWindowThreadProcessId(hwnd, c.byref(pid))
            if pid.value == process.pid:
                name = c.create_unicode_buffer(128)
                user.GetClassNameW(hwnd, name, len(name))
                if name.value == 'ps3recomp_d3d12':
                    found.append(hwnd)
            return True
        if not user.EnumWindows(visit, 0):
            raise c.WinError(c.get_last_error())
        if found:
            width, height = apply_window(found[0], settings)
            notify('Exibição aplicada. A imagem usa a resolução interna original do jogo.')
            return width, height
        stop.wait(0.1)
    if not stop.is_set() and process.poll() is None:
        notify('A janela não foi encontrada a tempo. O jogo continua com a exibição padrão.')
    return None

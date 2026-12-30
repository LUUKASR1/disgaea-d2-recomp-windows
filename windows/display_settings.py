"""Launcher-owned presentation settings; no game or save mutations."""
import json
import os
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
# 'auto' draws 1.5 times smaller than the screen, never below the game's own 1280x720 nor above 1920x1080, and FSR 1 enlarges
# it: at 1080p the game draws exactly what it always drew, and a 4K screen does not ask a weak PC for nine times the pixels.
QUALITY_PRESETS = ('auto', 'custom', 'native', 'ssaa2', 'fsr_quality', 'fsr_balanced', 'fsr_performance')
_FSR_RATIO = {'fsr_quality': 1.5, 'fsr_balanced': 1.7, 'fsr_performance': 2.0}   # AMD's published FSR scale factors
MAX_RENDER, MIN_RENDER = 4096, 320   # the game's own limits for D2_RENDER_WIDTH/HEIGHT


def _even(value):
    return max(MIN_RENDER, int(round(value / 2.0)) * 2)


def preset_render(preset, output):
    """(render 'WxH' or 'native', upscaler) for a preset at an 'WxH' output size."""
    ow, oh = map(int, output.split('x'))
    if preset == 'auto':
        if ow <= 1280 or oh <= 720:
            return 'native', 'native'
        ratio = min(max(1.5, ow / 1920, oh / 1080), ow / 1280, oh / 720)
        return '%dx%d' % (_even(ow / ratio), _even(oh / ratio)), 'fsr1'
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


def desktop_size():
    """(width, height) of the main screen as chosen in Windows, in real pixels at any scaling; None where it cannot be read."""
    if os.name != 'nt':
        return None
    try:
        import ctypes as c
        from ctypes import wintypes as w
        class Mode(c.Structure):   # DEVMODEW, display fields
            _fields_ = [('name', w.WCHAR * 32), ('versions', w.WORD * 4), ('fields', w.DWORD), ('position', w.DWORD * 4),
                        ('printer', w.WORD * 5), ('form', w.WCHAR * 32), ('pixels', w.WORD), ('bits', w.DWORD),
                        ('width', w.DWORD), ('height', w.DWORD), ('flags', w.DWORD), ('frequency', w.DWORD), ('rest', w.DWORD * 8)]
        mode = Mode()
        mode.versions[2] = c.sizeof(mode)
        user = c.WinDLL('user32')
        user.EnumDisplaySettingsW.argtypes = [w.LPCWSTR, w.DWORD, c.c_void_p]
        user.EnumDisplaySettingsW.restype = w.BOOL
        if user.EnumDisplaySettingsW(None, 0xFFFFFFFF, c.byref(mode)) and mode.width and mode.height:   # ENUM_CURRENT_SETTINGS
            return mode.width, mode.height
    except (OSError, AttributeError):
        pass
    return None


def game_area(width, height):
    """The 16:9 part of a screen, with the rounding of the game's own full screen (set_fullscreen in d2_d3d12_options.inc)."""
    if width * 9 > height * 16:
        width = height * 16 // 9
    elif width * 9 < height * 16:
        height = width * 9 // 16
    if width > MAX_RENDER:
        width, height = MAX_RENDER, MAX_RENDER * 9 // 16
    return width, height


def picture(settings, desktop=None):
    """(output, render, upscaler), sizes as 'WxH': what the game is started with."""
    output = settings['resolution']
    if settings['mode'] == 'borderless' and (desktop or desktop_size()):
        output = '%dx%d' % game_area(*(desktop or desktop_size()))
    render, upscaler = settings['render_resolution'], settings['upscaler']
    if settings['quality_preset'] != 'custom':
        render, upscaler = preset_render(settings['quality_preset'], output)
        if settings['quality_preset'] == 'auto' and settings['hd_textures'] != 'off':
            # Detail beyond 1280x720 only shows when the picture is drawn at the size of the screen; FSR 1 then just sharpens it.
            render, upscaler = '%dx%d' % tuple(min(int(a), b) for a, b in zip(output.split('x'), (2560, 1440))), 'fsr1'
    render = '1280x720' if render == 'native' else render
    if upscaler == 'fsr1' and any(int(a) > int(b) for a, b in zip(render.split('x'), output.split('x'))):
        render = output   # FSR 1 only enlarges
    return output, render, upscaler


DEFAULTS = {'graphics_api': 'd3d12', 'resolution': '1280x720', 'mode': 'borderless', 'vsync': False,
            'render_resolution': 'native', 'upscaler': 'native', 'fsr_sharpness': 0.8, 'frame_generation': False,
            'hud_after_upscale': False, 'quality_preset': 'auto', 'frame_log': False, 'refresh_rate': 'native', 'fps_unlimited': False, 'vrr': False,
            'intro_movie': False, 'game_language': 'original', 'hd_textures': 'off', 'version': 3}
# Up to 1.0.72 every start saved these, chosen or not. Version 2 opens in full screen at the size of the Windows desktop.
# Version 3 starts without the opening movie, which does not play on some computers; it can be turned on again.
OLD_DEFAULTS = {'resolution': '1280x720', 'mode': 'windowed', 'quality_preset': 'custom', 'render_resolution': 'native', 'upscaler': 'native', 'fsr_sharpness': 0.2}
GAME_LANGUAGES = ('original', 'pt-BR')
HD_TEXTURES = ('off', 'letters', 'all')   # hd_textures.py


def validate_settings(value):
    if not isinstance(value, dict):
        raise ValueError('Configurações de vídeo inválidas.')
    result = {name: value.get(name, default) for name, default in DEFAULTS.items()}
    result['version'] = DEFAULTS['version']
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
    if result['hd_textures'] not in HD_TEXTURES:
        raise ValueError('Selecione uma opção de texturas em HD da lista.')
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
        result['render_resolution'] = result['upscaler'] = 'native'   # not used: picture() works them out for the screen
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
    if result['mode'] == 'windowed' and result['upscaler'] == 'fsr1' and (rw > ow or rh > oh):
        raise ValueError('FSR 1 requer resolução interna menor ou igual à saída.')
    return result


def load_settings(home):
    path = Path(home) / 'launcher-settings.json'
    if not path.exists():
        return dict(DEFAULTS)
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(value, dict) and 'version' not in value and all(value.get(k, v) == v for k, v in OLD_DEFAULTS.items()):
            value.update({name: DEFAULTS[name] for name in OLD_DEFAULTS})
        if isinstance(value, dict) and value.get('version') != DEFAULTS['version']:
            value['intro_movie'] = DEFAULTS['intro_movie']   # saved as on by every earlier version, chosen or not
        return validate_settings(value)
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


def starting_mode(settings, env):
    """Ask the game for the launcher's display mode and return the one it will start in.

    The game has its own full screen, right on every monitor shape, and remembers it in settings.ini when the player presses F11
    or Alt+Enter. The launcher only writes there when its own choice changed (launcher_mode), so the player's F11 lasts."""
    mode = settings['mode']
    folder = env.get('D2_SETTINGS_DIR') or (env.get('LOCALAPPDATA') and str(Path(env['LOCALAPPDATA']) / 'DisgaeaD2Recomp'))
    if not folder:
        return mode
    path = Path(folder) / 'settings.ini'
    try:
        lines = path.read_text(encoding='utf-8', errors='surrogateescape').splitlines() if path.is_file() else []
        saved = dict(line.split('=', 1) for line in lines if '=' in line)
        if saved.get('launcher_mode', 'windowed') != mode:
            saved.update(fullscreen='1' if mode == 'borderless' else '0', launcher_mode=mode)
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix('.tmp')
            temporary.write_text(''.join('%s=%s\n' % item for item in saved.items()), encoding='utf-8', errors='surrogateescape', newline='\n')
            temporary.replace(path)
        return 'borderless' if saved.get('fullscreen', '0').strip() not in ('', '0') else 'windowed'
    except (OSError, ValueError):
        return mode   # the launcher adjusts the window from outside, as before


def display_environment(inherited, settings, home=None, desktop=None):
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
    output, render, upscaler = picture(value, desktop)
    (rw, rh), (ow, oh) = render.split('x'), output.split('x')
    env.update(D2_RENDER_WIDTH=rw, D2_RENDER_HEIGHT=rh, D2_OUTPUT_WIDTH=ow, D2_OUTPUT_HEIGHT=oh,
               D2_UPSCALER=upscaler, D2_FSR_SHARPNESS=str(value['fsr_sharpness']),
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
        if style & 0x00C00000 != 0x00C00000:
            # No title bar: the game is already in its own full screen. Resizing it to the launcher's window size left a window
            # without borders in the middle of the screen, and covering the whole monitor would stretch a 16:10 or 21:9 picture.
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
            notify('Exibição aplicada.')
            return width, height
        stop.wait(0.1)
    if not stop.is_set() and process.poll() is None:
        notify('A janela não foi encontrada a tempo. O jogo continua com a exibição padrão.')
    return None

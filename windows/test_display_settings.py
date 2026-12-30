import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import display_settings as display
import launcher

WINDOWED = dict(display.DEFAULTS, mode='windowed', quality_preset='custom')


class DisplayTests(unittest.TestCase):
    def test_opening_movie_is_off_by_default_and_can_be_turned_on(self):
        self.assertEqual(display.display_environment({'D2_MOVIE_SKIP': '0'}, display.DEFAULTS)['D2_MOVIE_SKIP'], '1')
        self.assertEqual(display.display_environment({}, dict(display.DEFAULTS, intro_movie=True))['D2_MOVIE_SKIP'], '0')
        with self.assertRaises(ValueError):
            display.display_environment({}, dict(display.DEFAULTS, intro_movie='sim'))

    def test_opening_movie_saved_as_on_by_an_earlier_version_is_turned_off_once(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / 'launcher-settings.json'
            for earlier in ({}, {'version': 2}):
                path.write_text(json.dumps(dict({'intro_movie': True, 'vsync': True}, **earlier)))
                loaded = display.load_settings(home)
                self.assertFalse(loaded['intro_movie'])
                self.assertTrue(loaded['vsync'])
            display.save_settings(home, dict(loaded, intro_movie=True))   # turned on in this version
            self.assertTrue(display.load_settings(home)['intro_movie'])

    def test_graphics_api_migration_persistence_and_launch_gate(self):
        self.assertEqual(display.validate_settings({})['graphics_api'], 'd3d12')
        inherited = {'D2_GRAPHICS_API': 'vulkan'}
        self.assertEqual(display.display_environment(inherited, {})['D2_GRAPHICS_API'], 'd3d12')
        self.assertEqual(inherited['D2_GRAPHICS_API'], 'vulkan')
        with tempfile.TemporaryDirectory() as home:
            display.save_settings(home, {'graphics_api': 'vulkan'})
            selected = display.load_settings(home)
            self.assertEqual(selected['graphics_api'], 'vulkan')
            env = display.display_environment({'LOCALAPPDATA': home}, selected, home=home)
            self.assertEqual(env['D2_GRAPHICS_API'], 'vulkan')
            self.assertEqual(env['D2_VULKAN_EXPERIMENTAL'], '1')
            self.assertEqual(env['D2_VULKAN_FALLBACK'], 'd3d12')
            self.assertTrue(env['D2_VULKAN_CACHE_DIR'].startswith(home))
            back = display.display_environment(env, dict(selected, graphics_api='d3d12'))
            self.assertEqual(back['D2_GRAPHICS_API'], 'd3d12')
            self.assertNotIn('D2_VULKAN_EXPERIMENTAL', back)
        for invalid in ('', 'opengl', None, True, 12):
            with self.assertRaises(ValueError):
                display.validate_settings({'graphics_api': invalid})

    def test_refresh_choices_and_unlimited_environment(self):
        migrated=display.validate_settings({'maximum_refresh':True})
        self.assertEqual(migrated['refresh_rate'],'native')
        self.assertFalse(migrated['fps_unlimited'])
        for rate in display.REFRESH_RATES:
            value=dict(migrated,refresh_rate=rate)
            env=display.display_environment({'D2_MAX_REFRESH':'1','D2_REFRESH_RATE':'999','D2_GCM_UNLIMITED':'0'},value)
            self.assertEqual(env['D2_REFRESH_RATE'],rate)
            self.assertEqual(env['D2_MAX_REFRESH'],'0')
            self.assertEqual(env['D2_GCM_UNLIMITED'],'0')
        self.assertEqual(display.display_environment({},dict(migrated,fps_unlimited=False))['D2_GCM_UNLIMITED'],'0')
        self.assertFalse(display.validate_settings(dict(migrated,fps_unlimited=True))['fps_unlimited'])
        for invalid in ('240',60,True,None):
            with self.assertRaises(ValueError):display.validate_settings(dict(migrated,refresh_rate=invalid))
        for name in ('fps_unlimited','vrr'):
            for invalid in (1,'true',None):
                with self.assertRaises(ValueError):display.validate_settings(dict(migrated,**{name:invalid}))

    def test_hud_output_migrates_off_and_overrides_inherited_flag(self):
        self.assertFalse(display.validate_settings({'resolution':'1920x1080'})['hud_after_upscale'])
        self.assertEqual(display.display_environment({'D2_HUD_AFTER_UPSCALE':'1'},display.DEFAULTS)['D2_HUD_AFTER_UPSCALE'],'0')
        enabled=dict(display.DEFAULTS,hud_after_upscale=True)
        self.assertEqual(display.display_environment({},enabled)['D2_HUD_AFTER_UPSCALE'],'1')
        for value in (1,'true',None):
            with self.assertRaises(ValueError):display.validate_settings(dict(enabled,hud_after_upscale=value))
    def test_defaults_keep_existing_profile(self):
        with tempfile.TemporaryDirectory() as home:
            self.assertEqual(display.load_settings(home), display.DEFAULTS)
        env = {'D2_PRESENT_INTERVAL': '8', 'PS3_VFS_ROOT': 'owned', 'OTHER': 'keep'}
        result = display.display_environment(env, display.DEFAULTS)
        self.assertEqual(result['D2_PRESENT_INTERVAL'], '0')
        self.assertEqual(result['PS3_VFS_ROOT'], 'owned')
        self.assertEqual(result['OTHER'], 'keep')
        self.assertEqual(env['D2_PRESENT_INTERVAL'], '8')

    def test_automatic_picture_follows_the_screen(self):
        for screen, expected in (((1920, 1080), ('1920x1080', '1280x720', 'fsr1')), ((2560, 1440), ('2560x1440', '1706x960', 'fsr1')),
                                 ((3840, 2160), ('3840x2160', '1920x1080', 'fsr1')), ((1920, 1200), ('1920x1080', '1280x720', 'fsr1')),
                                 ((3440, 1440), ('2560x1440', '1706x960', 'fsr1')), ((1280, 800), ('1280x720', '1280x720', 'native'))):
            with self.subTest(screen=screen):
                self.assertEqual(display.picture(display.DEFAULTS, screen), expected)
                env = display.display_environment({}, display.DEFAULTS, desktop=screen)
                self.assertEqual('%s %s' % (env['D2_OUTPUT_WIDTH'], env['D2_RENDER_WIDTH']), ' '.join(size.split('x')[0] for size in expected[:2]))
        self.assertEqual(display.picture(dict(display.DEFAULTS, mode='windowed', resolution='1600x900'), (3840, 2160))[0], '1600x900')
        # A render size chosen for a large screen is still accepted on a small one: FSR 1 only enlarges.
        self.assertEqual(display.picture(dict(display.DEFAULTS, quality_preset='custom', render_resolution='1920x1080', upscaler='fsr1'), (1280, 720)),
                         ('1280x720', '1280x720', 'fsr1'))

    def test_untouched_old_defaults_move_to_the_new_ones_and_choices_stay(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / 'launcher-settings.json'
            path.write_text(json.dumps(dict(display.OLD_DEFAULTS, vsync=True)))
            self.assertEqual(display.load_settings(home), dict(display.DEFAULTS, vsync=True))
            path.write_text(json.dumps(dict(display.OLD_DEFAULTS, resolution='1920x1080')))
            chosen = display.load_settings(home)
            self.assertEqual((chosen['mode'], chosen['resolution'], chosen['fsr_sharpness']), ('windowed', '1920x1080', 0.2))
            display.save_settings(home, dict(display.DEFAULTS, **display.OLD_DEFAULTS))   # chosen again in the new version
            self.assertEqual(display.load_settings(home)['mode'], 'windowed')

    def test_starting_mode_only_overrides_f11_when_the_launcher_choice_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            path, env = Path(folder) / 'settings.ini', {'D2_SETTINGS_DIR': folder}
            path.write_text('volume=7\nfullscreen=0\n')
            self.assertEqual(display.starting_mode({'mode': 'borderless'}, env), 'borderless')
            self.assertEqual(path.read_text(), 'volume=7\nfullscreen=1\nlauncher_mode=borderless\n')
            path.write_text(path.read_text().replace('fullscreen=1', 'fullscreen=0'))     # the player pressed F11
            self.assertEqual(display.starting_mode({'mode': 'borderless'}, env), 'windowed')
            self.assertEqual(display.starting_mode({'mode': 'windowed'}, env), 'windowed')
            self.assertIn('launcher_mode=windowed', path.read_text())
        self.assertEqual(display.starting_mode({'mode': 'borderless'}, {}), 'borderless')

    def test_settings_roundtrip_preserves_build_and_save(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            (home / 'build-atual.json').write_bytes(b'working build')
            (home / 'save.dat').write_bytes(b'owned save')
            value = {'resolution': '2560x1440', 'mode': 'borderless', 'vsync': True}
            display.save_settings(home, value)
            self.assertEqual(display.load_settings(home), dict(display.DEFAULTS, **value))
            self.assertEqual((home / 'build-atual.json').read_bytes(), b'working build')
            self.assertEqual((home / 'save.dat').read_bytes(), b'owned save')
            self.assertFalse((home / 'launcher-settings.tmp').exists())
            self.assertEqual(display.display_environment({}, value)['D2_PRESENT_INTERVAL'], '1')

    def test_reject_invalid_settings_and_preserve_previous(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            display.save_settings(home, display.DEFAULTS)
            original = (home / 'launcher-settings.json').read_bytes()
            for invalid in ([], {'resolution': '99999x2'}, {'mode': 'exclusive'}, {'vsync': 'false'}, {'vsync': 1}):
                with self.assertRaises(ValueError):
                    display.save_settings(home, invalid)
                self.assertEqual((home / 'launcher-settings.json').read_bytes(), original)

    def test_corrupt_settings_requires_explicit_reset(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'launcher-settings.json'; path.write_text('{broken')
            with self.assertRaisesRegex(ValueError, 'Restaurar padrão'):
                display.load_settings(root)
            self.assertEqual(path.read_text(), '{broken')
            display.save_settings(root, display.DEFAULTS)
            self.assertEqual(display.load_settings(root), display.DEFAULTS)

    def test_render_size_and_output_size_are_independent(self):
        value = dict(WINDOWED, resolution='2560x1440', render_resolution='1280x720', upscaler='fsr1')
        env = display.display_environment({'D2_UPSCALER': 'dlss'}, value)
        self.assertEqual((env['D2_RENDER_WIDTH'], env['D2_OUTPUT_WIDTH']), ('1280', '2560'))
        self.assertEqual(env['D2_UPSCALER'], 'fsr1')
        for bad in ({'upscaler': 'dlss'}, {'frame_generation': True}, {'fsr_sharpness': float('nan')},
                    {'fsr_sharpness': True}, {'resolution': '1280x720', 'render_resolution': '3840x2160', 'upscaler': 'fsr1'}):
            with self.assertRaises(ValueError): display.validate_settings(dict(WINDOWED, **bad))

    def test_quality_presets_pick_render_size_and_upscaler(self):
        def at(preset, out):
            return display.preset_render(preset, out)
        self.assertEqual(at('native', '1920x1080'), ('native', 'native'))
        self.assertEqual(at('ssaa2', '1920x1080'), ('3840x2160', 'native'))
        self.assertEqual(at('ssaa2', '1280x720'), ('2560x1440', 'native'))
        self.assertEqual(at('ssaa2', '2560x1440'), ('4096x2304', 'native'))      # clamped to the 4096 px limit
        self.assertEqual(at('ssaa2', '3840x2160'), ('native', 'native'))        # <1.25x gain: not offered
        self.assertEqual(at('fsr_quality', '1920x1080'), ('1280x720', 'fsr1'))
        self.assertEqual(at('fsr_balanced', '1920x1080'), ('1130x636', 'fsr1'))
        self.assertEqual(at('fsr_performance', '1920x1080'), ('960x540', 'fsr1'))
        self.assertEqual(at('fsr_performance', '3840x2160'), ('1920x1080', 'fsr1'))
        self.assertEqual(at('fsr_quality', '1280x720'), ('854x480', 'fsr1'))
        with self.assertRaises(ValueError): display.validate_settings(dict(display.DEFAULTS, quality_preset='dlss'))

    def test_preset_environment_reaches_the_game_and_respects_its_limits(self):
        for preset in display.QUALITY_PRESETS[1:]:
            for out in display.RESOLUTIONS:
                env = display.display_environment({}, dict(WINDOWED, quality_preset=preset, resolution=out))
                self.assertTrue(320 <= int(env['D2_RENDER_WIDTH']) <= 4096 and 320 <= int(env['D2_RENDER_HEIGHT']) <= 4096)
                if env['D2_UPSCALER'] == 'fsr1':
                    self.assertLessEqual(int(env['D2_RENDER_WIDTH']), int(env['D2_OUTPUT_WIDTH']))
        custom = display.validate_settings(dict(WINDOWED, render_resolution='1500x844', upscaler='fsr1', resolution='1920x1080'))
        self.assertEqual(custom['render_resolution'], '1500x844')      # hand-typed sizes keep working
        with self.assertRaises(ValueError): display.validate_settings(dict(WINDOWED, render_resolution='100x100'))
        with self.assertRaises(ValueError): display.validate_settings(dict(WINDOWED, render_resolution='5000x3000'))

    def test_frame_log_is_opt_in_and_points_inside_the_launcher_home(self):
        self.assertNotIn('D2_FRAME_LOG', display.display_environment({'D2_FRAME_LOG': 'x'}, display.DEFAULTS, 'C:/home'))
        env = display.display_environment({}, dict(display.DEFAULTS, frame_log=True), 'C:/home')
        self.assertTrue(env['D2_FRAME_LOG'].replace('\\', '/').endswith('home/logs/frame-times.log'))
        with self.assertRaises(ValueError): display.validate_settings(dict(display.DEFAULTS, frame_log='yes'))

    def test_shader_cache_directory_is_private_to_the_launcher_home(self):
        env = display.display_environment({}, display.DEFAULTS, 'C:/home')
        self.assertTrue(env['D2_SHADER_CACHE_DIR'].replace('\\', '/').endswith('home/shader-cache/d3d12'))
        vulkan = display.display_environment({'D2_SHADER_CACHE_DIR': 'x'}, dict(display.DEFAULTS, graphics_api='vulkan'), 'C:/home')
        self.assertNotIn('D2_SHADER_CACHE_DIR', vulkan)

    def test_window_fits_monitor_and_retains_aspect(self):
        value = dict(WINDOWED, resolution='3840x2160')
        x, y, width, height = display.window_bounds(value, (0, 0, 1920, 1040), (0, 0, 1920, 1080), (16, 39))
        self.assertGreaterEqual(x, 0); self.assertGreaterEqual(y, 0)
        self.assertLessEqual(x + width, 1920); self.assertLessEqual(y + height, 1040)
        self.assertAlmostEqual((width - 16) / (height - 39), 16 / 9, places=2)
        self.assertEqual(display.window_bounds(WINDOWED, (0, 0, 1920, 1040), (0, 0, 1920, 1080), (16, 39)), (312, 140, 1296, 759))

    def test_borderless_uses_monitor_with_negative_origin(self):
        value = dict(display.DEFAULTS, mode='borderless')
        self.assertEqual(display.window_bounds(value, (-1920, 0, 0, 1040), (-1920, 0, 0, 1080), (16, 39)), (-1920, 0, 1920, 1080))

    def test_process_start_callback_and_exit_log(self):
        with tempfile.TemporaryDirectory() as root:
            backend = launcher.Backend(lambda message: None, home=root)
            observed = []
            backend.run([sys.executable, '-c', 'print("owned fixture")'], on_started=lambda process: observed.append(process.pid))
            self.assertEqual(len(observed), 1)
            self.assertIn('codigo_saida=0', (Path(root) / 'preparacao.log').read_text())


@unittest.skipUnless(os.name == 'nt', 'Win32 integration test')
class WindowsDisplayTests(unittest.TestCase):
    def test_real_game_class_window_resize_and_borderless(self):
        from ctypes import wintypes as w
        user = ctypes.WinDLL('user32', use_last_error=True)
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.GetModuleHandleW.argtypes = [w.LPCWSTR]; kernel.GetModuleHandleW.restype = w.HMODULE
        proc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
        user.DefWindowProcW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]; user.DefWindowProcW.restype = ctypes.c_ssize_t
        @proc_type
        def wndproc(hwnd, msg, wp, lp):
            return user.DefWindowProcW(hwnd, msg, wp, lp)
        class WindowClass(ctypes.Structure):
            _fields_ = [('style', w.UINT), ('lpfnWndProc', proc_type), ('cbClsExtra', ctypes.c_int), ('cbWndExtra', ctypes.c_int), ('hInstance', w.HINSTANCE), ('hIcon', w.HICON), ('hCursor', w.HANDLE), ('hbrBackground', w.HBRUSH), ('lpszMenuName', w.LPCWSTR), ('lpszClassName', w.LPCWSTR)]
        user.RegisterClassW.argtypes = [ctypes.POINTER(WindowClass)]; user.RegisterClassW.restype = w.ATOM
        user.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]; user.CreateWindowExW.restype = w.HWND
        user.DestroyWindow.argtypes = [w.HWND]; user.DestroyWindow.restype = w.BOOL
        user.UnregisterClassW.argtypes = [w.LPCWSTR, w.HINSTANCE]; user.UnregisterClassW.restype = w.BOOL
        user.GetClientRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]; user.GetClientRect.restype = w.BOOL
        user.GetWindowLongW.argtypes = [w.HWND, ctypes.c_int]; user.GetWindowLongW.restype = w.LONG
        instance = kernel.GetModuleHandleW(None)
        wc = WindowClass(); wc.lpfnWndProc = wndproc; wc.hInstance = instance; wc.lpszClassName = 'ps3recomp_d3d12'
        self.assertTrue(user.RegisterClassW(ctypes.byref(wc)))
        hwnd = user.CreateWindowExW(0, wc.lpszClassName, 'Owned display fixture', 0x00CF0000, 0, 0, 320, 240, None, None, instance, None)
        self.assertTrue(hwnd)
        try:
            class Process:
                pid = os.getpid()
                def poll(self): return None
            notifications = []
            result = display.configure_game_window(Process(), WINDOWED, notifications.append, threading.Event(), timeout=1)
            self.assertIsNotNone(result)
            rect = w.RECT(); self.assertTrue(user.GetClientRect(hwnd, ctypes.byref(rect)))
            # CI monitor may be smaller than 720p; clamping must preserve 16:9.
            self.assertAlmostEqual(rect.right / rect.bottom, 16 / 9, places=2)
            self.assertGreater(rect.right, 320)
            display.apply_window(hwnd, dict(display.DEFAULTS, mode='borderless'))
            self.assertEqual(user.GetWindowLongW(hwnd, -16) & 0x00CF0000, 0)
            # The game already in its own full screen: the launcher's window size must not touch it.
            before = w.RECT(); self.assertTrue(user.GetClientRect(hwnd, ctypes.byref(before)))
            self.assertEqual(display.apply_window(hwnd, WINDOWED), (before.right, before.bottom))
            after = w.RECT(); self.assertTrue(user.GetClientRect(hwnd, ctypes.byref(after)))
            self.assertEqual((after.right, after.bottom), (before.right, before.bottom))
            self.assertEqual(len(notifications), 1)
        finally:
            user.DestroyWindow(hwnd); user.UnregisterClassW(wc.lpszClassName, instance)

    def test_window_that_enters_full_screen_before_answering_is_left_alone(self):
        """The game creates its window with a title bar, enters full screen and only then starts answering messages."""
        from ctypes import wintypes as w
        user = ctypes.WinDLL('user32', use_last_error=True)
        user.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]; user.CreateWindowExW.restype = w.HWND
        user.DestroyWindow.argtypes = [w.HWND]
        user.SetWindowLongW.argtypes = [w.HWND, ctypes.c_int, w.LONG]
        user.SetWindowPos.argtypes = [w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.UINT]
        user.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
        user.PeekMessageW.argtypes = [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT]
        user.DispatchMessageW.argtypes = [ctypes.POINTER(w.MSG)]
        created, done, window = threading.Event(), threading.Event(), []

        def game():
            hwnd = user.CreateWindowExW(0, 'STATIC', 'Owned display fixture', 0x00CF0000, 0, 0, 320, 240, None, None, None, None)
            window.append(hwnd); created.set()
            time.sleep(0.7)   # shaders, options...: no messages answered yet
            user.SetWindowLongW(hwnd, -16, 0)
            user.SetWindowPos(hwnd, None, 0, 0, 500, 300, 0x0020 | 0x0004 | 0x0010)
            message = w.MSG()
            while not done.is_set():
                while user.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
                    user.DispatchMessageW(ctypes.byref(message))
                time.sleep(0.01)
            user.DestroyWindow(hwnd)

        thread = threading.Thread(target=game); thread.start()
        try:
            self.assertTrue(created.wait(10)); self.assertTrue(window[0])
            self.assertEqual(display.apply_window(window[0], WINDOWED), (500, 300))
            rect = w.RECT(); self.assertTrue(user.GetWindowRect(window[0], ctypes.byref(rect)))
            self.assertEqual((rect.right - rect.left, rect.bottom - rect.top), (500, 300))
        finally:
            done.set(); thread.join(10)

    def test_gui_pages_and_settings_without_game(self):
        from launcher_gui import run_gui
        with tempfile.TemporaryDirectory() as root:
            app, show = run_gui(launcher.Backend, Path(root), 'test', lambda directory: False, preview=True)
            try:
                for page in ('Início', 'Vídeo', 'Preparação', 'Arquivos e suporte'):
                    show(page); app.update()
                self.assertTrue(app.winfo_exists())
                self.assertFalse((Path(root) / 'launcher-settings.json').exists())
                self.assertFalse((Path(root) / 'build-atual.json').exists())
            finally:
                app.destroy()


if __name__ == '__main__':
    unittest.main()

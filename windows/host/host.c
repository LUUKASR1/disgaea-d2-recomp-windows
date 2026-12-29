/* DisgaeaD2Launcher.exe: Python's own pythonw.exe (PC/WinMain.c) that always starts _internal\start.py.
 *
 * It carries no payload and unpacks nothing; the launcher also uses it as its Python interpreter for the build scripts
 * (see worker_mode() in windows/launcher.py).
 *
 * It is linked to python312.dll and to the shared C runtime, like pythonw.exe itself. It is not signed yet, and some
 * engines guess about small unsigned programs: Microsoft's "Wacatac!ml" came and went between builds of this same code.
 * The answer to that is a false positive report and a signature (docs/SIGNPATH-APPLICATION.md), not another build. */
#include <windows.h>
#include <stdlib.h>
#include <wchar.h>

__declspec(dllimport) int Py_Main(int argc, wchar_t **argv);

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, LPWSTR line, int show)
{
    static wchar_t script[32768];
    wchar_t **args = calloc(__argc + 2, sizeof(wchar_t *)), *name;
    (void)instance; (void)previous; (void)line; (void)show;
    if (!args || !GetModuleFileNameW(NULL, script, 32768) || (name = wcsrchr(script, L'\\')) == NULL) return 1;
    args[0] = _wcsdup(script);
    name[1] = 0;
    wcscat_s(script, 32768, L"_internal\\start.py");
    args[1] = script;
    for (int i = 1; i < __argc; i++) args[i + 1] = __wargv[i];
    return Py_Main(__argc + 1, args);
}

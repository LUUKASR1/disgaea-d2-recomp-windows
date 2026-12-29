/* Same as Python's own PC/WinMain.c, plus the script to start. */
#include <windows.h>
#include <stdlib.h>
#include <wchar.h>
__declspec(dllimport) int Py_Main(int argc, wchar_t **argv);
int WINAPI wWinMain(HINSTANCE a, HINSTANCE b, LPWSTR c, int d)
{
    static wchar_t script[32768];
    wchar_t **args = calloc(__argc + 2, sizeof(wchar_t *)), *name;
    (void)a; (void)b; (void)c; (void)d;
    if (!args || !GetModuleFileNameW(NULL, script, 32768) || !(name = wcsrchr(script, L'\\'))) return 1;
    args[0] = _wcsdup(script);
    name[1] = 0;
    wcscat_s(script, 32768, L"_internal\\start.py");
    args[1] = script;
    for (int i = 1; i < __argc; i++) args[i + 1] = __wargv[i];
    return Py_Main(__argc + 1, args);
}

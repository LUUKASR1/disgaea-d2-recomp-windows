/* DisgaeaD2Launcher.exe: starts the launcher with the Python that ships in the _internal folder.
 *
 * It carries no payload and unpacks nothing: it loads the official, signed python312.dll and hands it
 * _internal\start.py followed by the arguments it received. The launcher uses the same file as its Python interpreter
 * for the build scripts (see worker_mode() in windows/launcher.py). */
#include <windows.h>
#include <shellapi.h>
#include <wchar.h>

typedef int (*py_main)(int, wchar_t **);

static int fail(const wchar_t *what)
{
    wchar_t text[1024];
    _snwprintf_s(text, 1024, _TRUNCATE, L"%s\n\nCopie a pasta inteira do launcher, com \"_internal\".\nCopy the whole launcher folder, including \"_internal\".", what);
    MessageBoxW(NULL, text, L"Disgaea D2 Launcher", MB_ICONERROR);
    return 1;
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR line, int show)
{
    static wchar_t exe[32768], dll[32768], start[32768];
    int count = 0;
    (void)instance; (void)previous; (void)line; (void)show;
    if (!GetModuleFileNameW(NULL, exe, 32768)) return fail(L"GetModuleFileName");
    wcscpy_s(start, 32768, exe);
    wchar_t *name = wcsrchr(start, L'\\');
    if (!name) return fail(exe);
    name[1] = 0;
    _snwprintf_s(dll, 32768, _TRUNCATE, L"%s_internal\\" PYTHON_DLL, start);
    wcscat_s(start, 32768, L"_internal\\start.py");

    HMODULE python = LoadLibraryExW(dll, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    py_main run = python ? (py_main)GetProcAddress(python, "Py_Main") : NULL;
    if (!run) return fail(dll);

    wchar_t **given = CommandLineToArgvW(GetCommandLineW(), &count);
    if (!given) return fail(L"CommandLineToArgv");
    wchar_t **args = (wchar_t **)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof(wchar_t *) * (count + 2));
    if (!args) return fail(L"HeapAlloc");
    args[0] = exe;
    args[1] = start;
    for (int i = 1; i < count; i++) args[i + 1] = given[i];
    return run(count + 1 > 2 ? count + 1 : 2, args);
}

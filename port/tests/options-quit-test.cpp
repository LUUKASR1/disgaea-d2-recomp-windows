/* "Quit game" in the F1 panel and in the game's own System page (port/d2_d3d12_options.inc), with the real menu code on
 * real Windows: one press only arms it, the second closes the game through the normal path, never while the panel keeps
 * the game paused (a save in progress could not finish). Built by .github/workflows/sdk-windows.yml. */
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <winsock2.h>
#include <windows.h>
#include <windowsx.h>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include <mutex>
#include <string>
extern "C" unsigned cellGcm_flip_request_count(void);
#include "d2_d3d12_options.inc"

static int stops = 0, paused = -1, paused_at_stop = -1, page_open = 1, pending = 0;
static D2NativePage shown;
static D2NativeAction next_action;
extern "C" void ps3_host_request_stop(void) { stops++; paused_at_stop = paused; }
extern "C" void d2_graphics_set_menu_pause(int on) { paused = on; }
extern "C" int d2_native_options_available(void) { return 1; }
extern "C" int d2_native_page_open(void) { return page_open; }
extern "C" void d2_native_publish(const D2NativePage* page) { shown = *page; }
extern "C" int d2_native_take_action(D2NativeAction* out) { if (!pending) return 0; pending = 0; *out = next_action; return 1; }
static std::wstring d2_settings_ini_path(void) { return L"options-quit-test.ini"; }
std::vector<D2TrophyEntry> d2_trophy_list_read(const std::string&, const std::string&) { return {}; }
int d2_trophy_percent(const std::vector<D2TrophyEntry>&) { return 0; }

using namespace d2opt;
static int failures = 0;
#define CHECK(x) do { if (!(x)) { printf("FAILED line %d: %s\n", __LINE__, #x); failures++; } } while (0)

static void f1_panel()
{
    static Row rows[kRows];
    std::string hint;
    stops = 0; page = 3; is_open = true; paused = 1; quit_armed_until = 0;
    layout_rows(rows, hint);
    CHECK(rows[8].act == A_QUIT && rows[8].enabled && rows[9].act == A_CLOSE);
    const std::string before = rows[8].label;
    activate(A_QUIT, 1);
    CHECK(stops == 0 && quit_armed());
    layout_rows(rows, hint);
    CHECK(rows[8].label != before);
    printf("F1: %s -> %s\n", before.c_str(), rows[8].label.c_str());
    activate(A_FPS_POS, 1);                 // any other option disarms it
    CHECK(!quit_armed());
    activate(A_QUIT, 1); activate(A_QUIT, -1);
    CHECK(!quit_armed() && stops == 0);
    activate(A_QUIT, 1); quit_armed_until = GetTickCount64();   // too late: it asks again
    activate(A_QUIT, 1);
    CHECK(stops == 0 && quit_armed());
    activate(A_QUIT, 1);
    CHECK(stops == 1 && paused_at_stop == 0 && !is_open);
}

static void game_page()
{
    stops = 0; page_open = 1; quit_armed_until = 0;
    native_page_tick(); native_open_tab(T_SYSTEM); native_page_tick();
    const int row = shown.count - 1;
    CHECK(row >= 0 && native_acts[row] == A_QUIT && shown.rows[row].enabled && !shown.rows[row].adjust);
    const std::string before = shown.rows[row].label;
    auto press = [&] {
        next_action = D2NativeAction{};
        next_action.kind = D2_NATIVE_ROW; next_action.page = T_SYSTEM; next_action.row = row; next_action.dir = 1;
        pending = 1;
        native_page_tick();
    };
    press();
    CHECK(stops == 0 && before != shown.rows[row].label);
    printf("System page: %s -> %s\n", before.c_str(), shown.rows[row].label);
    page_open = 0; native_page_tick();      // leaving the menu disarms it
    page_open = 1; native_page_tick();
    CHECK(!quit_armed());
    native_open_tab(T_SYSTEM); native_page_tick();
    press();
    CHECK(stops == 0);
    press();
    CHECK(stops == 1);
}

int main()
{
    for (unsigned lang = 0; lang < 2; lang++) { cfg.lang = lang; f1_panel(); game_page(); }
    printf(failures ? "options quit test: %d FAILED\n" : "options quit test: OK\n", failures);
    return failures != 0;
}

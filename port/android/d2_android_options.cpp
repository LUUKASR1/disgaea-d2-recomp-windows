/* Android bridge for in-game native options (d2_native_options.cpp), battle-map camera projection (d2_tile_pick),
 * and touch-as-mouse control (d2_mouse.h), backed by d2_android.cfg. */
#include "d2_android_options.h"
#include "d2_mouse.h"
#include "src/d2_cheats.h"
#include "src/d2_native_options.h"
#include "src/d2_trophy_list.h"
#ifdef D2_ANDROID_SPLIT
#include "d2_split_bridge.h"
#endif

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>
#include <mutex>
#include <string>
#include <sys/stat.h>
#include <vector>

extern "C" void ps3_pad_set_aux(unsigned buttons, unsigned sticks);
extern "C" void d2_trophy_lock_set(int on);

#ifdef D2_ANDROID_SPLIT
#define CALL_BRIDGE(fn, fallback, ...) \
    ([&]() { const D2GameBridge* _b = d2_split_bridge(); return (_b && _b->fn) ? _b->fn(__VA_ARGS__) : (fallback); }())
#define CALL_BRIDGE_VOID(fn, ...) \
    do { const D2GameBridge* _b = d2_split_bridge(); if (_b && _b->fn) _b->fn(__VA_ARGS__); } while (0)
static inline int opt_available(void) { return CALL_BRIDGE(native_options_available, 0); }
static inline int opt_page_open(void) { return CALL_BRIDGE(native_page_open, 0); }
static inline void opt_publish(const D2NativePage* p) { CALL_BRIDGE_VOID(native_publish, p); }
static inline int opt_take_action(D2NativeAction* a) { return CALL_BRIDGE(native_take_action, 0, a); }
static inline int opt_hand(int* x, int* y, int box[4]) { return CALL_BRIDGE(native_hand, 0, x, y, box); }
static inline unsigned opt_button_at(int x, int y) { return CALL_BRIDGE(native_button_at, 0u, x, y); }
static inline void opt_pointer(int on, int x, int y) { CALL_BRIDGE_VOID(native_pointer, on, x, y); }
static inline int opt_map(void) { return CALL_BRIDGE(native_map, 0); }
static inline void opt_map_click(int x, int y) { CALL_BRIDGE_VOID(native_map_click, x, y); }
static inline int opt_map_answer(void) { return CALL_BRIDGE(native_map_answer, 0); }
static inline int opt_targets(void) { return CALL_BRIDGE(native_targets, 0); }
static inline int ch_snapshot(D2CheatsSnapshot* s) { return CALL_BRIDGE(cheats_snapshot, 0, s); }
static inline unsigned ch_fields(int sc, const D2CheatsField** f) { return CALL_BRIDGE(cheats_fields, 0u, sc, f); }
static inline int ch_set_general(const char* k, uint64_t v, uint64_t g) { return CALL_BRIDGE(cheats_set_general, -2, k, v, g); }
static inline int ch_set_toggle(const char* n, int on) { return CALL_BRIDGE(cheats_set_toggle, -2, n, on); }
static inline int ch_set_exp(unsigned m) { return CALL_BRIDGE(cheats_set_exp, -2, m); }
static inline int ch_disable_all(void) { return CALL_BRIDGE(cheats_disable_all, -2); }
static inline int ch_preset(int s, unsigned sl) { return CALL_BRIDGE(cheats_preset, -2, s, sl); }
static inline void ch_select_unit(int u) { CALL_BRIDGE_VOID(cheats_select_unit, u); }
static inline int ch_set_character(unsigned u, const char* k, uint64_t v, uint64_t g) { return CALL_BRIDGE(cheats_set_character, -2, u, k, v, g); }
#else
#define opt_available d2_native_options_available
#define opt_page_open d2_native_page_open
#define opt_publish d2_native_publish
#define opt_take_action d2_native_take_action
#define opt_hand d2_native_hand
#define opt_button_at d2_native_button_at
#define opt_pointer d2_native_pointer
#define opt_map d2_native_map
#define opt_map_click d2_native_map_click
#define opt_map_answer d2_native_map_answer
#define opt_targets d2_native_targets
#define ch_snapshot d2_cheats_snapshot
#define ch_fields d2_cheats_fields
#define ch_set_general d2_cheats_set_general
#define ch_set_toggle d2_cheats_set_toggle
#define ch_set_exp d2_cheats_set_exp_multiplier
#define ch_disable_all d2_cheats_disable_all
#define ch_preset d2_cheats_preset
#define ch_select_unit d2_cheats_select_unit
#define ch_set_character d2_cheats_set_character
#endif

namespace {

uint64_t now_ms()
{
    using namespace std::chrono;
    return (uint64_t)duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

std::mutex g_cfg_lock;
D2AndroidConfig g_cfg;
time_t g_cfg_mtime = 0;
unsigned g_cfg_poll = 0;

struct UiEv { int kind, arg; };
std::mutex g_ui_lock;
UiEv g_ui_q[16];
unsigned g_ui_head = 0, g_ui_tail = 0;

void push_ui_event(int kind, int arg = 0)
{
    std::lock_guard<std::mutex> hold(g_ui_lock);
    unsigned next = (g_ui_head + 1u) & 15u;
    if (next == g_ui_tail) g_ui_tail = (g_ui_tail + 1u) & 15u;
    g_ui_q[g_ui_head] = {kind, arg};
    g_ui_head = next;
}

extern "C" __attribute__((visibility("default")))
int d2_android_ui_event_pop(int* kind, int* arg)
{
    std::lock_guard<std::mutex> hold(g_ui_lock);
    if (g_ui_tail == g_ui_head) return 0;
    const UiEv e = g_ui_q[g_ui_tail];
    g_ui_tail = (g_ui_tail + 1u) & 15u;
    if (kind) *kind = e.kind;
    if (arg) *arg = e.arg;
    return 1;
}

// Asked on every draw, so it does not take the lock.
std::atomic<bool> g_diag{false};
std::atomic<bool> g_compare_ask{false}, g_compare_on{false};   // comparison test: asked for in the menu, running
void publish_live_locked() { g_diag.store(g_cfg.diag, std::memory_order_relaxed); }

void load_cfg_locked()
{
    D2AndroidConfig st;
    if (FILE* f = std::fopen("d2_android.cfg", "r")) {
        char line[128];
        while (std::fgets(line, sizeof line, f)) {
            unsigned v = 0;
            char sval[32] = {};
            if (std::sscanf(line, "scale=%u", &v) == 1 && v >= 25 && v <= 200) st.scale_pct = v;
            else if (std::sscanf(line, "bufscale=%u", &v) == 1 && v >= 25 && v <= 200) st.buffer_pct = v;
            else if (std::sscanf(line, "outres=%u", &v) == 1 && v <= 3) st.out_res = v;
            else if (std::sscanf(line, "upscaler=%u", &v) == 1 && v <= 2) st.upscaler = v;
            else if (std::sscanf(line, "fit=%u", &v) == 1 && v <= 2) st.picture_fit = v;
            else if (std::sscanf(line, "fpscap=%u", &v) == 1 && (v == 0 || v == 30 || v == 60 || v == 120)) st.fps_cap = v;
            else if (std::sscanf(line, "speed=%u", &v) == 1 && v >= 100 && v <= 300) st.speed_pct = v;
            else if (std::sscanf(line, "vsync=%u", &v) == 1) st.vsync = v != 0;
            else if (std::sscanf(line, "earlyflip=%u", &v) == 1) st.early_flip = v != 0;
            else if (std::sscanf(line, "showfps=%u", &v) == 1 && v <= 2) st.show_fps = v;
            else if (std::sscanf(line, "fpspos=%u", &v) == 1 && v <= 3) st.fps_pos = v;
            else if (std::sscanf(line, "perfmode=%u", &v) == 1) st.perf_mode = v != 0;
            else if (std::sscanf(line, "mouse=%u", &v) == 1) st.mouse = v != 0;
            else if (std::sscanf(line, "skipmovies=%u", &v) == 1) st.skip_movies = v != 0;
            else if (std::sscanf(line, "gametext=%u", &v) == 1) st.game_text_pt = v != 0;
            else if (std::sscanf(line, "trophylock=%u", &v) == 1) st.trophy_lock = v != 0;
            else if (std::sscanf(line, "diag=%u", &v) == 1) st.diag = v != 0;
            else if (std::sscanf(line, "lang=%31s", sval) == 1) {
                if (std::strcmp(sval, "pt") == 0 || std::strcmp(sval, "0") == 0) st.lang = 0u;
                else st.lang = 1u;
            }
            else if (std::sscanf(line, "tcmode=%u", &v) == 1 && v <= 2) st.tc_mode = v;
            else if (std::sscanf(line, "tcsize=%u", &v) == 1 && v >= 50 && v <= 200) st.tc_size = v;
            else if (std::sscanf(line, "tcalpha=%u", &v) == 1 && v >= 10 && v <= 100) st.tc_alpha = v;
            else if (std::sscanf(line, "tchaptic=%u", &v) == 1) st.tc_haptic = v != 0;
            else if (std::sscanf(line, "tclstick=%u", &v) == 1) st.tc_lstick = v != 0;
            else if (std::sscanf(line, "tcrstick=%u", &v) == 1) st.tc_rstick = v != 0;
            else if (std::sscanf(line, "sharpen=%u", &v) == 1 && v <= 3) st.sharpen = v;
            else if (std::sscanf(line, "scanlines=%u", &v) == 1 && v <= 3) st.scanlines = v;
            else if (std::sscanf(line, "crtmask=%u", &v) == 1 && v <= 3) st.crt_mask = v;
            else if (std::sscanf(line, "vignette=%u", &v) == 1 && v <= 3) st.vignette = v;
            else if (std::sscanf(line, "vivid=%u", &v) == 1 && v <= 3) st.vivid = v;
            else if (std::sscanf(line, "aa=%u", &v) == 1) st.aa = v != 0;
        }
        std::fclose(f);
    }
    if (std::getenv("D2_EARLY_FLIP_OFF")) st.early_flip = false;
    g_cfg = st;
    publish_live_locked();
    d2_trophy_lock_set(st.trophy_lock ? 1 : 0);
}

void save_cfg_locked()
{
    publish_live_locked();
    if (FILE* f = std::fopen("d2_android.cfg", "w")) {
        std::fprintf(f,
            "scale=%u\nbufscale=%u\noutres=%u\nupscaler=%u\nfit=%u\nfpscap=%u\nspeed=%u\nvsync=%u\nearlyflip=%u\nshowfps=%u\nfpspos=%u\n"
            "perfmode=%u\nmouse=%u\nskipmovies=%u\ngametext=%u\ntrophylock=%u\nlang=%s\n"
            "tcmode=%u\ntcsize=%u\ntcalpha=%u\ntchaptic=%u\ntclstick=%u\ntcrstick=%u\n"
            "sharpen=%u\nscanlines=%u\ncrtmask=%u\nvignette=%u\nvivid=%u\naa=%u\ndiag=%u\n",
            g_cfg.scale_pct, g_cfg.buffer_pct, g_cfg.out_res, g_cfg.upscaler, g_cfg.picture_fit, g_cfg.fps_cap, g_cfg.speed_pct, g_cfg.vsync ? 1u : 0u,
            g_cfg.early_flip ? 1u : 0u, g_cfg.show_fps, g_cfg.fps_pos, g_cfg.perf_mode ? 1u : 0u,
            g_cfg.mouse ? 1u : 0u, g_cfg.skip_movies ? 1u : 0u, g_cfg.game_text_pt ? 1u : 0u,
            g_cfg.trophy_lock ? 1u : 0u, g_cfg.lang ? "en" : "pt",
            g_cfg.tc_mode, g_cfg.tc_size, g_cfg.tc_alpha, g_cfg.tc_haptic ? 1u : 0u,
            g_cfg.tc_lstick ? 1u : 0u, g_cfg.tc_rstick ? 1u : 0u,
            g_cfg.sharpen, g_cfg.scanlines, g_cfg.crt_mask, g_cfg.vignette, g_cfg.vivid, g_cfg.aa,
            g_cfg.diag ? 1u : 0u);
        std::fclose(f);
        struct stat st{};
        if (::stat("d2_android.cfg", &st) == 0) g_cfg_mtime = st.st_mtime;
    }
    d2_trophy_lock_set(g_cfg.trophy_lock ? 1 : 0);
}

// ---- Battle-map camera matrix (shared with game_translate.inc & d2_native_options.cpp) ----
namespace camera {
std::mutex lock;
float target[4]{}, matrix[16]{};
std::atomic<uint64_t> asked{0}, given{0};
}

// ---- Touch-as-mouse state ----
std::mutex g_mouse_lock;
d2mouse::Control g_mouse;
bool g_touch_playing = false;

d2mouse::Hand mouse_hand()
{
    d2mouse::Hand h = {false, 0, 0};
    int box[4] = {};
    h.seen = opt_hand(&h.x, &h.y, box) != 0;
    if (h.seen && box[2]) h.within(box[0], box[1], box[2], box[3]);
    return h;
}

// ---- Native options screen inside the game (Settings -> □ Tela e Controles) ----
enum NativeTab { T_VIDEO, T_IMAGE, T_CONTROLS, T_SYSTEM, T_CHEATS, T_UNIT, T_TROPHIES, T_COUNT };
enum Act {
    A_NONE = -1, A_BUFSCALE, A_OUTRES, A_UPSCALER, A_FIT, A_FPSCAP, A_VSYNC, A_SPEED, A_EARLY, A_PERF, A_SKIP_MOVIES,
    A_MOUSE, A_TC_MODE, A_TC_SIZE, A_TC_ALPHA, A_TC_HAPTIC, A_TC_LSTICK, A_TC_RSTICK,
    A_FPS, A_FPS_POS, A_GAME_TEXT, A_LANG, A_SAVES, A_LAUNCHER, A_QUIT, A_TROPHY_GALLERY, A_RESET_VIDEO,
    A_DIAG, A_COMPARE,
    A_AA, A_SHARPEN, A_VIVID, A_VIGNETTE, A_SCAN, A_MASK, A_RESET_IMAGE,
    A_CH_TOG0 = 300, A_CH_EXP = 304, A_CH_OFF = 305, A_CH_PRESET = 306, A_CH_LOCK = 307, A_CH_UNIT = 308,
    A_CH_GEN0 = 320, A_CH_SAVE = 335, A_CH_ANY0 = 400
};

int g_tab = T_VIDEO;
int g_acts[D2_NATIVE_ROWS];
unsigned g_edit_step = 1;
int g_unit = 0;
uint64_t g_quit_armed_ms = 0;
D2CheatsSnapshot g_csnap{};
bool g_csnap_ok = false;
const D2CheatsField* g_gfields = nullptr;
const D2CheatsField* g_cfields = nullptr;
unsigned g_gcount = 0, g_ccount = 0;
std::vector<D2TrophyEntry> g_trophies;
std::mutex g_trophies_lock;
std::atomic<bool> g_trophies_showing{false};
std::atomic<int> g_trophies_count{0};
bool g_trophies_trp_loaded = false;
int (*g_native_cursor_fn)(void) = nullptr;
bool g_native_cursor_checked = false;

extern "C" __attribute__((visibility("default")))
int d2_core_trophy_preview(int* open, int* selected_id, int* row_idx, int* count, int* row0_gallery)
{
    const bool showing = g_trophies_showing.load(std::memory_order_acquire);
    if (!showing) {
        if (open) *open = 0;
        return 0;
    }
    if (!g_native_cursor_checked) {
        g_native_cursor_checked = true;
        g_native_cursor_fn = reinterpret_cast<int (*)(void)>(dlsym(RTLD_DEFAULT, "d2_native_cursor"));
    }
    const int cur = g_native_cursor_fn ? g_native_cursor_fn() : -1;
    std::lock_guard<std::mutex> hold(g_trophies_lock);
    const int cnt = (int)g_trophies.size();
    int sel = -1;
    if (cur >= 1 && cur - 1 < cnt) sel = g_trophies[cur - 1].id;
    if (open) *open = 1;
    if (selected_id) *selected_id = sel;
    if (row_idx) *row_idx = cur;
    if (count) *count = cnt;
    if (row0_gallery) *row0_gallery = 1;
    return 1;
}

const char* N(const char* pt, const char* en) { return d2_menu_text_active() ? pt : en; }

std::string game_text(const std::string& s, size_t most)
{
    static const char plain[] = "AAAAAAACEEEEIIIIDNOOOOOxOUUUUYTsaaaaaaaceeeeiiiidnooooo/ouuuuyty";
    const bool accents = d2_menu_text_active() != 0;
    std::string out;
    for (size_t i = 0; i < s.size(); i++) {
        const char c = s[i];
        if (out.size() + 4 > most) break;
        if ((unsigned char)c == 0xC3 && !accents && i + 1 < s.size()) { out += plain[(unsigned char)s[++i] & 0x3F]; continue; }
        if (c == '.') out += "．";
        else if (c == ',') out += "，";
        else if (c == '%') out += "％";
        else out += c;
    }
    return out;
}

void cheats_refresh()
{
    if (!g_gfields) g_gcount = ch_fields(D2_CHEATS_GENERAL, &g_gfields);
    if (!g_cfields) g_ccount = ch_fields(D2_CHEATS_CHARACTER, &g_cfields);
    g_csnap_ok = ch_snapshot(&g_csnap) != 0;
}

void trophies_refresh()
{
    const char* trp = std::getenv("D2_TROPHY_TRP");
    const char* data = std::getenv("PS3_GAMEDATA_ROOT");
    const std::string pdir = (data && *data ? std::string(data) : std::string("gamedata")) + "/trophies";
    std::vector<D2TrophyEntry> next;
    {
        std::lock_guard<std::mutex> hold(g_trophies_lock);
        if (!g_trophies_trp_loaded || g_trophies.empty()) {
            next = d2_trophy_list_read(trp ? trp : "", pdir);
            g_trophies_trp_loaded = true;
        } else {
            // Keep cached TROPHY.TRP XML metadata; only refresh tiny JSON progress files.
            next = g_trophies;
            for (D2TrophyEntry& e : next) { e.earned = false; e.when = 0; }
            const std::vector<D2TrophyEntry> prog = d2_trophy_list_read("", pdir);
            for (const D2TrophyEntry& pr : prog) {
                if (!pr.earned) continue;
                for (D2TrophyEntry& e : next) {
                    if (e.id == pr.id) { e.earned = true; e.when = pr.when; break; }
                }
            }
        }
        g_trophies = std::move(next);
        g_trophies_count.store((int)g_trophies.size(), std::memory_order_release);
    }
}

void open_tab(int tab)
{
    g_tab = (tab + T_COUNT) % T_COUNT;
    if (g_tab == T_UNIT) { cheats_refresh(); ch_select_unit(g_unit); }
    if (g_tab == T_TROPHIES) trophies_refresh();
}

void activate(int act, int dir, D2AndroidConfig& cfg)
{
    bool save = true;
    auto cycle_u = [&](unsigned& v, unsigned count) { v = (v + count + (dir < 0 ? count - 1 : 1)) % count; };
    switch (act) {
    case A_BUFSCALE: {
        static const unsigned kScales[5] = {50u, 60u, 67u, 75u, 100u};
        int cur = 4;
        for (int i = 0; i < 5; i++) if (kScales[i] == cfg.buffer_pct) cur = i;
        cfg.buffer_pct = kScales[(cur + 5 + (dir < 0 ? 4 : 1)) % 5];
        cfg.scale_pct = cfg.buffer_pct;
        break;
    }
    case A_UPSCALER: cycle_u(cfg.upscaler, 3); break;
    case A_FIT: cycle_u(cfg.picture_fit, 3); break;
    case A_FPSCAP: {
        static const unsigned kCaps[4] = {0u, 30u, 60u, 120u};
        int cur = 0;
        for (int i = 0; i < 4; i++) if (kCaps[i] == cfg.fps_cap) cur = i;
        cfg.fps_cap = kCaps[(cur + 4 + (dir < 0 ? 3 : 1)) % 4];
        break;
    }
    case A_VSYNC: cfg.vsync = !cfg.vsync; break;
    case A_SPEED: {
        static const unsigned kSpeeds[4] = {100u, 150u, 200u, 300u};
        int cur = 0;
        for (int i = 0; i < 4; i++) if (kSpeeds[i] == cfg.speed_pct) cur = i;
        cfg.speed_pct = kSpeeds[(cur + 4 + (dir < 0 ? 3 : 1)) % 4];
        break;
    }
    case A_OUTRES: cycle_u(cfg.out_res, 4); break;
    case A_EARLY: cfg.early_flip = !cfg.early_flip; break;
    case A_PERF: cfg.perf_mode = !cfg.perf_mode; break;
    case A_SKIP_MOVIES: cfg.skip_movies = !cfg.skip_movies; break;
    case A_MOUSE: cfg.mouse = !cfg.mouse; break;
    case A_TC_MODE: cycle_u(cfg.tc_mode, 3); break;
    case A_TC_SIZE: {
        static const unsigned kSizes[4] = {80u, 100u, 120u, 140u};
        int cur = 1;
        for (int i = 0; i < 4; i++) if (kSizes[i] == cfg.tc_size) cur = i;
        cfg.tc_size = kSizes[(cur + 4 + (dir < 0 ? 3 : 1)) % 4];
        break;
    }
    case A_TC_ALPHA: {
        static const unsigned kAlphas[4] = {30u, 45u, 60u, 80u};
        int cur = 1;
        for (int i = 0; i < 4; i++) if (kAlphas[i] == cfg.tc_alpha) cur = i;
        cfg.tc_alpha = kAlphas[(cur + 4 + (dir < 0 ? 3 : 1)) % 4];
        break;
    }
    case A_TC_HAPTIC: cfg.tc_haptic = !cfg.tc_haptic; break;
    case A_TC_LSTICK: cfg.tc_lstick = !cfg.tc_lstick; break;
    case A_TC_RSTICK: cfg.tc_rstick = !cfg.tc_rstick; break;
    case A_FPS: cycle_u(cfg.show_fps, 3); break;
    case A_FPS_POS: cycle_u(cfg.fps_pos, 4); break;
    case A_DIAG: cfg.diag = !cfg.diag; break;
    case A_COMPARE: g_compare_ask = true; g_compare_on = !g_compare_on; save = false; break;
    case A_GAME_TEXT: cfg.game_text_pt = !cfg.game_text_pt; break;
    case A_LANG: cfg.lang ^= 1u; break;
    case A_SAVES: push_ui_event(D2_UI_OPEN_SAVES); save = false; break;
    case A_LAUNCHER: push_ui_event(D2_UI_OPEN_LAUNCHER); save = false; break;
    case A_TROPHY_GALLERY: push_ui_event(D2_UI_OPEN_TROPHIES); save = false; break;
    case A_QUIT: {
        const uint64_t now = now_ms();
        if (g_quit_armed_ms && now - g_quit_armed_ms < 5000) {
            g_quit_armed_ms = 0;
            push_ui_event(D2_UI_QUIT_GAME);
        } else {
            g_quit_armed_ms = now;
        }
        save = false;
        break;
    }
    case A_RESET_VIDEO: cfg.scale_pct = 100; cfg.buffer_pct = 100; cfg.out_res = 0; cfg.upscaler = 0; cfg.picture_fit = 0; cfg.fps_cap = 0; cfg.vsync = true; cfg.speed_pct = 100; cfg.early_flip = true; cfg.perf_mode = true; cfg.skip_movies = false; cfg.mouse = true; break;
    case A_AA: cfg.aa ^= 1u; break;
    case A_SHARPEN: cycle_u(cfg.sharpen, 4); break;
    case A_VIVID: cycle_u(cfg.vivid, 4); break;
    case A_VIGNETTE: cycle_u(cfg.vignette, 4); break;
    case A_SCAN: cycle_u(cfg.scanlines, 4); break;
    case A_MASK: cycle_u(cfg.crt_mask, 4); break;
    case A_RESET_IMAGE: cfg.aa = cfg.sharpen = cfg.vivid = cfg.vignette = cfg.scanlines = cfg.crt_mask = 0; break;
    case A_CH_LOCK: cfg.trophy_lock = !cfg.trophy_lock; break;
    case A_CH_TOG0: ch_set_toggle("hp_lock", !g_csnap.hp_lock); save = false; break;
    case A_CH_TOG0 + 1: ch_set_toggle("sp_lock", !g_csnap.sp_lock); save = false; break;
    case A_CH_TOG0 + 2: ch_set_toggle("one_hit", !g_csnap.one_hit); save = false; break;
    case A_CH_TOG0 + 3: ch_set_toggle("free_shop", !g_csnap.free_shop); save = false; break;
    case A_CH_EXP: {
        unsigned cur = g_csnap.exp_multiplier ? g_csnap.exp_multiplier : 1u;
        unsigned next = dir < 0 ? (cur <= 1 ? 1024 : cur / 2) : (cur >= 1024 ? 1 : cur * 2);
        ch_set_exp(next);
        save = false;
        break;
    }
    case A_CH_OFF: ch_disable_all(); save = false; break;
    case A_CH_PRESET: ch_preset(0, 0); save = false; break;
    case A_CH_SAVE: ch_preset(1, 0); save = false; break;
    case A_CH_UNIT:
        if (g_csnap.party_count > 0) {
            g_unit = (g_unit + (int)g_csnap.party_count + (dir < 0 ? -1 : 1)) % (int)g_csnap.party_count;
            ch_select_unit(g_unit);
        }
        save = false;
        break;
    default:
        save = false;
        if (act >= A_CH_GEN0 && act < A_CH_GEN0 + (int)g_gcount) {
            const unsigned i = (unsigned)(act - A_CH_GEN0);
            const uint64_t step = g_edit_step;
            uint64_t val = g_csnap.general[i];
            val = dir < 0 ? (val > step + g_gfields[i].minimum ? val - step : g_gfields[i].minimum)
                          : (g_gfields[i].maximum - val > step ? val + step : g_gfields[i].maximum);
            ch_set_general(g_gfields[i].key, val, g_csnap.generation);
        } else if (act >= A_CH_ANY0 && act < A_CH_ANY0 + (int)g_ccount && g_csnap.unit >= 0) {
            const unsigned i = (unsigned)(act - A_CH_ANY0);
            const uint64_t step = g_edit_step;
            uint64_t val = g_csnap.character[i];
            val = dir < 0 ? (val > step + g_cfields[i].minimum ? val - step : g_cfields[i].minimum)
                          : (g_cfields[i].maximum - val > step ? val + step : g_cfields[i].maximum);
            ch_set_character((unsigned)g_csnap.unit, g_cfields[i].key, val, g_csnap.generation);
        }
        break;
    }
    if (save) {
        std::lock_guard<std::mutex> hold(g_cfg_lock);
        g_cfg = cfg;
        save_cfg_locked();
        push_ui_event(D2_UI_CFG_SYNC, act == A_GAME_TEXT ? 1 : 0);
    }
}

void fill_page(D2NativePage& p, const D2AndroidConfig& cfg)
{
    static const char* const names[T_COUNT][2] = {
        {"Vídeo", "Video"}, {"Imagem", "Image"}, {"Controles", "Controls"}, {"Sistema", "System"},
        {"Trapaças", "Cheats"}, {"Personagem", "Character"}, {"Troféus", "Trophies"}};
    p.id = g_tab;
    p.count = 0;
    p.modal = false;
    std::snprintf(p.title, sizeof p.title, "%s", N(names[g_tab][0], names[g_tab][1]));
    p.extra[0] = 0;
    auto add = [&](int act, const std::string& label, const std::string& value, const std::string& help,
                   bool enabled = true, bool adjust = true, bool repeat = false) {
        if (p.count >= D2_NATIVE_ROWS) return;
        g_acts[p.count] = act;
        D2NativeRow& row = p.rows[p.count++];
        std::snprintf(row.label, sizeof row.label, "%s", label.c_str());
        std::snprintf(row.value, sizeof row.value, "%s", value.c_str());
        std::snprintf(row.help, sizeof row.help, "%s", help.c_str());
        row.enabled = enabled;
        row.adjust = adjust;
        row.repeat = repeat;
    };
    auto run = [&](int act, const char* label, const char* help, bool enabled = true) { add(act, label, "", help, enabled, false); };
    auto on = [&](bool v) { return std::string(v ? N("Ligado", "On") : N("Desligado", "Off")); };
    const char* const levels[4] = {N("Desligado", "Off"), N("Leve", "Low"), N("Médio", "Medium"), N("Forte", "Strong")};
    switch (g_tab) {
    case T_VIDEO: {
        char spd[16], res[16];
        std::snprintf(spd, sizeof spd, cfg.speed_pct == 150 ? "1．5x" : "%ux", cfg.speed_pct / 100u);
        std::snprintf(res, sizeof res, "%u％", cfg.buffer_pct);
        add(A_BUFSCALE, N("Resolução Interna", "Internal Resolution"), res,
            N("67％ equivale a 720p nativo do PS3 em tela 1080p．", "67％ matches native PS3 720p on a 1080p screen．"));
        const char* const outres[4] = {N("Tela", "Screen"), "1080p", "720p", "540p"};
        add(A_OUTRES, N("Resolução Externa", "External Resolution"), outres[cfg.out_res % 4u],
            N("Tamanho da janela de vídeo no Android．", "Android display surface resolution．"));
        const char* const scales[3] = {N("Original", "Original"), "HD (FSR 1)", N("Pixel Perfeito", "Pixel Perfect")};
        const char* const fits[3] = {N("Ajustar", "Fit"), N("Esticar", "Stretch"), N("Preencher", "Fill")};
        char fcap[24];
        if (cfg.fps_cap == 0) std::snprintf(fcap, sizeof fcap, "%s", N("Tela", "Screen"));
        else std::snprintf(fcap, sizeof fcap, "%u FPS", cfg.fps_cap);
        add(A_UPSCALER, N("Modo de Imagem", "Scale Mode"), scales[cfg.upscaler % 3u],
            N("Original， HD (AMD FSR 1．0) ou Pixel Perfeito．", "Original， HD (AMD FSR 1．0) or Pixel Perfect．"));
        add(A_FIT, "Picture Fit", fits[cfg.picture_fit % 3u],
            N("Ajustar proporção， esticar ou preencher (cortar)．", "Fit aspect ratio， stretch or fill (crop)．"));
        add(A_FPSCAP, N("Trava de Frames", "Frame Limit"), fcap,
            N("Limita FPS em 30， 60， 120 ou taxa da tela．", "Caps FPS at 30， 60， 120 or display rate．"));
        add(A_VSYNC, "VSync", cfg.vsync ? on(true) : "Mailbox",
            N("Desligar permite ultrapassar travas de 30 FPS via Mailbox．", "Off uses Mailbox to avoid 30 FPS VSync snapping．"));
        add(A_SPEED, N("Velocidade (Turbo)", "Game Speed"), spd,
            N("Acelera o ritmo do jogo (1x a 3x)．", "Speeds up game pace (1x to 3x)．"));
        add(A_EARLY, N("Flip Antecipado", "Early Flip"), on(cfg.early_flip),
            N("Libera o jogo mais cedo entre quadros．", "Lets the game start the next frame earlier．"));
        add(A_PERF, N("Modo Desempenho", "Performance Mode"), on(cfg.perf_mode),
            N("Mantém os clocks altos no Android (ADPF)．", "Keeps Android CPU clocks boosted (ADPF)．"));
        add(A_SKIP_MOVIES, N("Pular Vídeos", "Skip Movies"), on(cfg.skip_movies),
            N("Pula animações de vídeo automaticamente．", "Automatically skips movie cutscenes．"));
        run(A_RESET_VIDEO, N("Restaurar Padrões", "Restore Defaults"), N("Volta vídeo ao padrão．", "Reset video defaults．"));
        break;
    }
    case T_CONTROLS: {
        const char* const tc_modes[3] = {N("Auto", "Auto"), N("Sempre", "Always"), N("Desligado", "Off")};
        char sz[16], al[16];
        std::snprintf(sz, sizeof sz, "%u％", cfg.tc_size);
        std::snprintf(al, sizeof al, "%u％", cfg.tc_alpha);
        add(A_TC_MODE, N("Botões na Tela", "On-screen Buttons"), tc_modes[cfg.tc_mode % 3u],
            N("Auto esconde quando um controle está conectado．", "Auto hides buttons when a gamepad is connected．"));
        add(A_TC_SIZE, N("Tamanho dos Botões", "Button Size"), sz,
            N("Escala dos botões virtuais (80％ a 140％)．", "Virtual button scale (80％ to 140％)．"));
        add(A_TC_ALPHA, N("Transparência", "Opacity"), al,
            N("Opacidade dos botões virtuais na tela．", "Virtual button opacity on screen．"));
        add(A_TC_HAPTIC, N("Vibração no Toque", "Touch Haptics"), on(cfg.tc_haptic),
            N("Vibra levemente ao tocar nos botões．", "Light vibration when tapping touch buttons．"));
        add(A_TC_LSTICK, N("Direcional Esquerdo", "Left Control"), cfg.tc_lstick ? N("Analógico", "Stick") : "D-pad",
            N("Escolhe entre D-pad ou analógico esquerdo no toque．", "Switch left touch control between D-pad and stick．"));
        add(A_TC_RSTICK, N("Analógico Direito", "Right Stick"), on(cfg.tc_rstick),
            N("Mostra ou esconde o analógico direito virtual．", "Show or hide the virtual right stick．"));
        add(A_MOUSE, N("Toque como Mouse", "Touch as Mouse"), on(cfg.mouse),
            N("Tocar fora dos botões clica nos menus e no mapa．", "Tapping outside buttons clicks menus and battle map．"));
        break;
    }
    case T_IMAGE:
        add(A_AA, N("Suavização", "Antialiasing"), on(cfg.aa != 0), N("Suaviza as bordas da imagem．", "Smooths image edges．"));
        add(A_SHARPEN, N("Nitidez", "Sharpness"), levels[cfg.sharpen], N("Realça detalhes (e ajusta o RCAS no FSR)．", "Sharpens details (drives RCAS with FSR)．"));
        add(A_VIVID, N("Cores Vivas", "Vivid Colors"), levels[cfg.vivid], N("Mais cor e contraste．", "More color and contrast．"));
        add(A_VIGNETTE, N("Vinheta", "Vignette"), levels[cfg.vignette], N("Escurece os cantos da tela．", "Darkens screen corners．"));
        add(A_SCAN, "Scanlines", levels[cfg.scanlines], N("Linhas de TV antiga．", "Retro TV scanlines．"));
        add(A_MASK, N("Máscara CRT", "CRT Mask"), levels[cfg.crt_mask], N("Grade de cor de TV antiga．", "Retro CRT shadow mask．"));
        run(A_RESET_IMAGE, N("Restaurar Padrões", "Restore Defaults"), N("Volta à imagem original．", "Back to original image．"));
        break;
    case T_SYSTEM: {
        const char* const fps[3] = {N("Desligado", "Off"), N("Simples", "Simple"), N("Detalhado", "Detailed")};
        const char* const corner[4] = {N("Esquerda em cima", "Top left"), N("Direita em cima", "Top right"),
                                       N("Esquerda embaixo", "Bottom left"), N("Direita embaixo", "Bottom right")};
        add(A_FPS, N("Mostrar FPS", "Show FPS"), fps[cfg.show_fps], N("Detalhado mostra também o tempo do quadro．", "Detailed also shows frame time．"));
        add(A_FPS_POS, N("Posição do FPS", "FPS Position"), corner[cfg.fps_pos], N("Canto onde o FPS aparece．", "Screen corner for FPS．"), cfg.show_fps != 0);
        add(A_GAME_TEXT, N("Tradução do Jogo", "Game Text"), cfg.game_text_pt ? "PT-BR" : "Original",
            N("Troca entre tradução PT-BR e texto original (reiniciar)．", "Switch between PT-BR and original text (restart)．"));
        add(A_LANG, N("Idioma dos Avisos", "Notice Language"), cfg.lang ? "English" : N("Português", "Portugues"),
            N("Idioma desta página．", "Language of this screen．"));
        add(A_DIAG, N("Modo Diagnóstico", "Diagnostic Mode"), on(cfg.diag),
            N("Grava um relatório de desempenho no log．", "Writes a performance report to the log．"));
        if (cfg.diag)
            run(A_COMPARE, g_compare_on ? N("Cancelar Teste", "Cancel Test") : N("Testar Desempenho (3 min)", "Performance Test (3 min)"),
                N("Compara 5 ajustes． Feche o menu e fique parado no lugar．", "Compares 5 setups． Close the menu and stand still．"), cfg.perf_mode);
        run(A_SAVES, N("Gerenciar Saves", "Manage Saves"),
            N("Abre o gerenciador de slots e backups no Android．", "Opens Android save slot and backup manager．"));
        run(A_LAUNCHER, N("Voltar ao Launcher", "Open Launcher"),
            N("Abre a tela inicial sem fechar o jogo．", "Opens the launcher screen without closing the game．"));
        const bool armed = g_quit_armed_ms && now_ms() - g_quit_armed_ms < 5000;
        run(A_QUIT, armed ? N("Confirmar Saída", "Confirm Quit") : N("Sair do Jogo", "Quit Game"),
            armed ? N("Pressione novamente para encerrar com segurança．", "Press again to quit safely．")
                  : N("Aguarda gravação de save antes de encerrar．", "Waits for active saves before closing．"));
        break;
    }
    case T_CHEATS:
    case T_UNIT: {
        cheats_refresh();
        const bool ok = g_csnap_ok && g_csnap.ready;
        std::snprintf(p.extra, sizeof p.extra, "%s %u", N("Passo", "Step"), g_edit_step);
        const char* load = N("Carregue um save para editar．", "Load a save to edit．");
        const char* hold = N("Segure para ir mais rápido．", "Hold to go faster．");
        if (g_tab == T_CHEATS) {
            auto flag = [&](int i, const char* label, int v, const char* help) { add(A_CH_TOG0 + i, label, ok ? on(v != 0) : "－", ok ? help : load, ok); };
            flag(0, N("HP Infinito", "Infinite HP"), g_csnap.hp_lock, N("Seu grupo não perde HP．", "Your party loses no HP．"));
            flag(1, N("SP Infinito", "Infinite SP"), g_csnap.sp_lock, N("Golpes sem custo de SP．", "Skills cost no SP．"));
            flag(2, N("Dano Máximo", "Max Damage"), g_csnap.one_hit, N("Um golpe derrota o inimigo．", "One hit defeats the enemy．"));
            flag(3, N("Loja Grátis", "Free Shop"), g_csnap.free_shop, N("Compras sem gastar HL．", "Buy without spending HL．"));
            add(A_CH_EXP, N("Multiplicador de EXP", "EXP Multiplier"), ok ? "x" + std::to_string(g_csnap.exp_multiplier ? g_csnap.exp_multiplier : 1u) : "－",
                ok ? N("EXP ganha em batalha．", "EXP earned in battle．") : load, ok);
            for (unsigned i = 0; i < g_gcount && i < 9; i++)
                add(A_CH_GEN0 + (int)i, game_text(g_gfields[i].label, 90), ok ? std::to_string(g_csnap.general[i]) : "－", ok ? hold : load, ok, true, true);
            add(A_CH_LOCK, N("Bloquear Troféus", "Block Trophies"), on(cfg.trophy_lock),
                N("Não grava troféus depois de usar trapaças．", "Records no trophies after cheating．"));
            run(A_CH_OFF, N("Desligar Todas", "Turn All Off"), ok ? "" : load, ok);
            run(A_CH_PRESET, N("Carregar Predefinição", "Load Preset"), ok ? "" : load, ok);
            run(A_CH_SAVE, N("Salvar Predefinição", "Save Preset"), ok ? "" : load, ok);
        } else {
            if (g_unit >= (int)g_csnap.party_count) g_unit = 0;
            const bool some = g_csnap_ok && g_csnap.party_count > 0, have = ok && some && g_csnap.unit == g_unit;
            add(A_CH_UNIT, N("Personagem", "Character"),
                some ? game_text(g_csnap.party[g_unit].name, 40) + "  Lv" + std::to_string(g_csnap.party[g_unit].level) : "－",
                some ? "" : load, some);
            for (unsigned i = 0; i < g_ccount; i++)
                add(A_CH_ANY0 + (int)i, game_text(g_cfields[i].label, 90), have ? std::to_string(g_csnap.character[i]) : "－",
                    have ? hold : load, have, true, true);
        }
        break;
    }
    case T_TROPHIES: {
        const long earned = (long)std::count_if(g_trophies.begin(), g_trophies.end(), [](const D2TrophyEntry& e) { return e.earned; });
        std::snprintf(p.title, sizeof p.title, "%s  %ld／%zu  %d％", N("Troféus", "Trophies"), earned, g_trophies.size(), d2_trophy_percent(g_trophies));
        run(A_TROPHY_GALLERY, N("Abrir Galeria (Imagens)", "Open Gallery (Images)"),
            N("Mostra ícones， nomes e progresso dos troféus．", "Shows trophy icons， names and progress．"));
        for (const D2TrophyEntry& e : g_trophies) {
            const char* grade = e.grade == 'P' ? N("Platina", "Platinum") : e.grade == 'G' ? N("Ouro", "Gold")
                                : e.grade == 'S' ? N("Prata", "Silver") : N("Bronze", "Bronze");
            const std::string name = e.name.empty() ? std::string(N("Troféu ", "Trophy ")) + std::to_string(e.id) : game_text(e.name, 90);
            add(A_NONE, (e.earned ? "★ " : "☆ ") + name, grade, game_text(e.detail.substr(0, e.detail.find('\n')), 190), false, false);
        }
        break;
    }
    }
}

}  // namespace

extern "C" void d2_camera_ask(const float target[4])
{
    std::lock_guard<std::mutex> hold(camera::lock);
    std::memcpy(camera::target, target, sizeof camera::target);
    camera::asked.store(now_ms(), std::memory_order_release);
}
extern "C" int d2_camera_wanted(void)
{
    const uint64_t at = camera::asked.load(std::memory_order_acquire);
    return at && now_ms() - at < 1000 ? 1 : 0;
}
extern "C" int d2_camera_asked(float target[4])
{
    if (!d2_camera_wanted()) return 0;
    std::lock_guard<std::mutex> hold(camera::lock);
    std::memcpy(target, camera::target, sizeof camera::target);
    return 1;
}
extern "C" void d2_camera_give(const float m[16], float error)
{
    (void)error;
    std::lock_guard<std::mutex> hold(camera::lock);
    std::memcpy(camera::matrix, m, sizeof camera::matrix);
    camera::given.store(now_ms(), std::memory_order_release);
}
extern "C" int d2_camera_get(float m[16])
{
    const uint64_t at = camera::given.load(std::memory_order_acquire);
    if (!at || now_ms() - at > 300) return 0;
    std::lock_guard<std::mutex> hold(camera::lock);
    std::memcpy(m, camera::matrix, sizeof camera::matrix);
    return 1;
}

D2AndroidConfig d2_android_config_snapshot(void)
{
    std::lock_guard<std::mutex> hold(g_cfg_lock);
    if (g_cfg_poll == 0) {
        struct stat st{};
        if (::stat("d2_android.cfg", &st) == 0) { g_cfg_mtime = st.st_mtime; load_cfg_locked(); }
    }
    if (++g_cfg_poll >= 60) {
        g_cfg_poll = 0;
        struct stat st{};
        if (::stat("d2_android.cfg", &st) == 0 && st.st_mtime != g_cfg_mtime) {
            g_cfg_mtime = st.st_mtime;
            load_cfg_locked();
        }
    }
    return g_cfg;
}

extern "C" __attribute__((visibility("default")))
void d2_android_touch_event(int action, int x, int y)
{
    const D2AndroidConfig cfg = d2_android_config_snapshot();
    if (!cfg.mouse) return;
    const uint64_t now = now_ms();
    std::lock_guard<std::mutex> hold(g_mouse_lock);
    if (action == 0) {
        opt_pointer(1, x, y);
        g_mouse.move(x, y, now);
        if (const unsigned hint = opt_button_at(x, y)) { g_mouse.press(hint); return; }
        g_mouse.left(true, x, y, mouse_hand().seen, now);
    } else if (action == 1) {
        opt_pointer(1, x, y);
        g_mouse.move(x, y, now);
    } else if (action == 2) {
        const d2mouse::Hand hand = mouse_hand();
        const bool target = opt_targets() && hand.outside(x, y);
        if (g_mouse.left(false, x, y, hand.seen && !target, now, target || opt_map() != 0))
            opt_map_click(x, y);
    } else if (action == 3) {
        g_mouse.press(d2mouse::CIRCLE);
    } else {
        g_mouse.reset();
        opt_pointer(0, 0, 0);
        ps3_pad_set_aux(0, d2mouse::kCentred);
    }
}

// Pacing of the game's frames (cellGcm_take_flip_pending): 1 = a frame that missed its 60 Hz beat is shown as soon as it is
// ready, still at most one per beat; 0 = it waits for the beat after that. Waiting turned 17 ms of work into 33 ms (37 FPS
// instead of 59). Until 1.0.4 this was only 1 when the game was opened with VSync off, through env.txt. Tearing is not
// affected: that is the swapchain's present mode. D2_GCM_IMMEDIATE=0 in debug.txt brings the old wait back.
extern "C" int d2_flip_immediate_now(void)
{
    static const int on = [] { const char* e = std::getenv("D2_GCM_IMMEDIATE"); return e && e[0] == '0' ? 0 : 1; }();
    return on;
}
bool d2_android_compare_asked(void) { return g_compare_ask.exchange(false); }
void d2_android_compare_finished(void) { g_compare_on = false; }
bool d2_android_diag(void) { return g_diag.load(std::memory_order_relaxed); }

void d2_android_options_tick(void)
{
    const D2AndroidConfig cfg = d2_android_config_snapshot();
    // 1) Touch-as-mouse tick
    {
        std::lock_guard<std::mutex> hold(g_mouse_lock);
        if (!cfg.mouse) {
            if (g_touch_playing) {
                g_mouse.reset();
                opt_pointer(0, 0, 0);
                ps3_pad_set_aux(0, d2mouse::kCentred);
                g_touch_playing = false;
            }
        } else {
            g_touch_playing = true;
            if (opt_map_answer()) g_mouse.press(d2mouse::CROSS);
            const d2mouse::Output out = g_mouse.tick(now_ms(), mouse_hand());
            ps3_pad_set_aux(out.buttons, out.sticks);
        }
    }
    // 2) In-game native options page
    if (opt_available()) {
        D2AndroidConfig mut = cfg;
        D2NativeAction a{};
        while (opt_take_action(&a)) {
            if (a.kind == D2_NATIVE_TAB) { open_tab(g_tab + a.dir); continue; }
            if (a.page != g_tab) continue;
            if (a.kind == D2_NATIVE_EXTRA) { g_edit_step = g_edit_step >= 100 ? 1 : g_edit_step * 10; continue; }
            const int act = a.row >= 0 && a.row < D2_NATIVE_ROWS ? g_acts[a.row] : A_NONE;
            if (act != A_NONE) activate(act, a.dir, mut);
        }
        static bool was_open = false;
        const bool now_open = opt_page_open() != 0;
        if (now_open && !was_open) open_tab(g_tab);
        was_open = now_open;
        g_trophies_showing.store(now_open && g_tab == T_TROPHIES, std::memory_order_release);
        if (now_open) {
            static D2NativePage shown;
            fill_page(shown, mut);
            opt_publish(&shown);
        }
    }
}

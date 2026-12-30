/* D2_D3D12_OPTIONS_V1: F1 options panel for the DirectX 12 window.
 *
 * The DirectX 12 backend (SDK) has no 2D drawing of its own, so this panel is a separate layered pop-up window owned
 * by the game window and drawn with GDI. It works the same way as the Vulkan panel (tabs, mouse, saved settings)
 * but only offers what the DirectX 12 path can do: screen mode, window size, V-Sync (next start), FPS counter,
 * image filters (FXAA, sharpness, scanlines, CRT mask, vignette, vivid colours: the post pass of the SDK backend),
 * keyboard remapping, language and the graphics API switch. Internal resolution scaling and FSR exist only in Vulkan.
 *
 * Settings live in the same settings.ini as the Vulkan panel (fullscreen, vsync, width, height, lang, key0..key13);
 * other lines are kept as they are. Included by main.cpp, Windows only, after the shutdown helpers. */

extern "C" void ps3_pad_set_keyboard_map(const int* vk, int count);
extern "C" void ps3_pad_set_aux(unsigned buttons, unsigned sticks); /* CELL_PAD_CTRL_* and lx|ly|rx|ry, merged into port 0 */
extern "C" void d2_restart_with_api(int api);
extern "C" void d2_graphics_set_post(const float* values, int enabled);
extern "C" void d2_graphics_set_fps_cap(unsigned cap);
extern "C" void d2_graphics_set_picture_fit(unsigned mode);
extern "C" void d2_texture_set_dump(int on);
extern "C" void d2_graphics_set_outline(int level);
extern "C" void d2_graphics_set_hdr(int level);
extern "C" void d2_graphics_set_pause_unfocused(int on);
extern "C" void d2_graphics_set_menu_pause(int on);
extern "C" void ps3_host_request_stop(void);   // the close path of the window button: waits for a save in progress
extern "C" void d2_trophy_test_event(int kind, int trophy);
extern "C" int d2_graphics_hdr_enabled(void);
extern "C" int d2_graphics_hdr_display(void);
extern "C" int d2_texture_dump_enabled(void);
extern "C" void d2_graphics_frame_times(float* average_ms, float* slowest_ms); /* last second; the slowest 1% */
extern "C" void d2_buttons_set(int style, const int* keys, int count); /* 0 as in the game, 1 Xbox, 2 keyboard */
extern "C" void d2_screenshot_request(void);
extern "C" unsigned d2_screenshot_last(char* path, unsigned size); /* port/graphics/graphics.cpp */
#include <memory>
#include <vector>
#include <algorithm>
#include "sys_overlay.h" /* SDK system dialogs (save/load lists, confirmations) */
#include "d2_mouse.h"
#include "src/d2_native_options.h" /* "Display and controls" page drawn by the game, and the menus' hand */
#ifndef D2_NATIVE_UI
static int d2_native_page_open_none() { return 0; }
#define d2_native_options_available() 0
#define d2_native_page_open() d2_native_page_open_none()
#define d2_native_publish(page) ((void)0)
#define d2_native_take_action(out) 0
#define d2_native_pointer(on, x, y) ((void)0)
#define d2_native_map() 0
#define d2_native_camera() 0
#define d2_native_zoom(steps) ((void)(steps))
#define d2_native_map_click(x, y) ((void)0)
#define d2_native_map_answer() 0
#define d2_native_targets() 0
#define d2_native_hand(x, y, box) ((void)(x), (void)(y), (void)(box), 0)
#define d2_native_button_at(x, y) ((void)(x), (void)(y), 0u)
#endif
#include "src/d2_trophy_list.h"
#include "src/d2_trophy_card.h" /* picture of the chosen trophy */
#ifdef D2_NATIVE_UI
extern "C" int d2_native_cursor(void); /* the chosen line of the page (src/d2_native_options.cpp) */
#else
#define d2_native_cursor() (-1)
#endif
#include "src/d2_cheats.h" /* cheats tab: same queued, validated calls the other front ends use */
#include <cstring>
extern "C" void d2_trophy_lock_set(int on);
static std::wstring d2_settings_ini_path(void);

namespace d2opt {

constexpr int kKeys = 15;     /* 14 pad actions + screenshot */
constexpr int kPadKeys = 14;
constexpr int kShotKey = 14;
constexpr int kRows = 10;
constexpr int kMaxHits = 48;
constexpr int A_KEY0 = 200;
enum Act { A_NONE = -1, A_MODE, A_WINSIZE, A_VSYNC, A_FPSCAP, A_FIT, A_LANG, A_API, A_RESET, A_CLOSE, A_KEYS_RESET, A_FPS, A_SHARPEN, A_SCAN, A_MASK, A_VIGNETTE, A_VIVID, A_AA, A_OUTRES, A_SCALE, A_UPSCALER, A_RESTART, A_TEXDUMP, A_OUTLINE, A_HDR, A_PAUSE, A_MOUSE, A_FPS_POS, A_BUTTONS, A_QUIT, A_TAB0 = 100 };
constexpr int kTabs = 6; // 0 video, 1 filters, 2 controls, 3 system, 4 cheats, 5 characters
/* Cheats / characters tab actions (>= 300 so they never clash with the key-listening range 200..214). */
constexpr int A_CH_TOG0 = 300, A_CH_EXP = 304, A_CH_OFF = 305, A_CH_PRESET = 306, A_CH_LOCK = 307, A_CH_UNIT = 308, A_CH_PAGE = 309, A_TR_TEST_OK = 310, A_TR_TEST_BLK = 311,
              A_CH_GEN0 = 320, A_CH_SAVE = 335, A_CH_CHR0 = 340, A_CH_ANY0 = 400, kCells = 16, kCharPerPage = 14;

constexpr int kDefaultKeys[kKeys] = {VK_UP, VK_DOWN, VK_LEFT, VK_RIGHT, 'Z', 'X', 'A', 'S', 'Q', 'W', '1', '2', VK_RETURN, VK_TAB, VK_F12};
constexpr int kResW[] = {960, 1280, 1600, 1920, 2560};
constexpr int kResH[] = {540, 720, 900, 1080, 1440};
constexpr int kResCount = 5;
// Output (swap chain) sizes and internal resolution percentages: they apply when the game starts (the swap chain and the
// scene textures are created once), so changing them marks a restart as pending.
constexpr int kOutW[] = {1280, 1600, 1920, 1920, 2560, 2560, 2560, 3440, 3840};
constexpr int kOutH[] = {720, 900, 1080, 1200, 1080, 1440, 1600, 1440, 2160};
constexpr int kOutCount = 9;
constexpr int kScalePct[] = {50, 75, 100, 150, 200};
constexpr int kScaleCount = 5;

struct Config {
    bool fullscreen = false, vsync = true;
    unsigned width = 1280, height = 720, lang = 0;
    unsigned show_fps = 0; // 0 off, 1 the number, 2 with frame times
    unsigned fps_pos = 0; // corner: 0 top left, 1 top right, 2 bottom left, 3 bottom right
    unsigned buttons = 0; // button icons in the game: 0 follow the device in use, 1 PlayStation, 2 Xbox, 3 keyboard
    bool texdump = false; // save every texture the game loads as PNG (texture pack)
    int out_idx = -1, scale_pct = -1, fsr = -1; // -1: not chosen in the game (fsr: 0 bilinear, 1 FSR1, 2 pixel perfect)
    unsigned fps_cap = 0; // 0: display/uncapped, 30, 60, 120
    unsigned picture_fit = 0; // 0: fit 16:9, 1: stretch, 2: fill (crop)
    unsigned menu_page = 0; // last tab open in F1
    bool mouse = true; // the mouse plays the game (d2_mouse.h)
    unsigned pause_focus = 1; // pause the game while its window is not in front
    unsigned trophy_lock = 0; // 1: no trophies are recorded once a cheat was used in the session
    unsigned hdr = 0; // 0 off, 1..3 on (highlight expansion); on/off needs a restart (swap chain format)
    unsigned outline = 0; // black outline around the world sprites: 0 off .. 3 thick
    unsigned sharpen = 0, scanlines = 0, crt_mask = 0, vignette = 0, vivid = 0, aa = 0; // 0 off .. 3 strong (aa: 0/1)
    int keys[kKeys] = {VK_UP, VK_DOWN, VK_LEFT, VK_RIGHT, 'Z', 'X', 'A', 'S', 'Q', 'W', '1', '2', VK_RETURN, VK_TAB, VK_F12};
};

static Config cfg;
static HWND game = nullptr, panel = nullptr, backdrop = nullptr;
static bool backdrop_on = false; /* full screen on a monitor that is not 16:9 */
static WNDPROC game_proc = nullptr;
static bool is_open = false;
static int page = 0, hover = A_NONE, listening = -1;
static ULONGLONG api_armed_until = 0;
static bool attached = false;

struct Hit { int act; RECT r; };
static Hit hits[kMaxHits];
static int nhits = 0;
static double ui_scale = 1.0;

static const char* L(const char* pt, const char* en) { return cfg.lang ? en : pt; }

static std::wstring W(const std::string& utf8)
{
    if (utf8.empty()) return std::wstring();
    const int n = MultiByteToWideChar(CP_UTF8, 0, utf8.c_str(), (int)utf8.size(), nullptr, 0);
    std::wstring out((size_t)(n > 0 ? n : 0), L'\0');
    if (n > 0) MultiByteToWideChar(CP_UTF8, 0, utf8.c_str(), (int)utf8.size(), &out[0], n);
    return out;
}

/* ---- settings.ini ------------------------------------------------------------------------------------------ */

static bool is_known_key(const std::string& key)
{
    if (key == "fullscreen" || key == "vsync" || key == "width" || key == "height" || key == "lang" || key == "showfps" || key == "fpspos" || key == "buttons" || key == "texdump" || key == "outline" || key == "hdr" || key == "pause_focus" || key == "mouse" || key == "trophy_lock" || key == "menu_page" || key == "sharpen" ||
        key == "scanlines" || key == "crtmask" || key == "vignette" || key == "vivid" || key == "aa" || key == "d3_out" || key == "d3_scale" ||
        key == "d3_fsr" || key == "fpscap" || key == "fit")
        return true;
    if (key.rfind("key", 0) == 0 && key.size() > 3) {
        for (size_t i = 3; i < key.size(); i++)
            if (key[i] < '0' || key[i] > '9') return false;
        return true;
    }
    return false;
}

static void load_config()
{
    cfg.lang = (PRIMARYLANGID(GetUserDefaultUILanguage()) == LANG_PORTUGUESE) ? 0u : 1u;
    const std::wstring path = d2_settings_ini_path();
    if (!path.empty()) {
        std::ifstream in(std::filesystem::path(path), std::ios::binary);
        std::string line;
        while (std::getline(in, line)) {
            const size_t eq = line.find('=');
            if (eq == std::string::npos) continue;
            const std::string key = line.substr(0, eq);
            const long value = atol(line.c_str() + eq + 1);
            if (key == "fullscreen") cfg.fullscreen = value != 0;
            else if (key == "vsync") cfg.vsync = value != 0;
            else if (key == "lang" && value >= 0 && value <= 1) cfg.lang = (unsigned)value;
            else if (key == "showfps" && value >= 0) cfg.show_fps = value > 2 ? 2u : (unsigned)value;
            else if (key == "fpspos" && value >= 0 && value <= 3) cfg.fps_pos = (unsigned)value;
            else if (key == "buttons" && value >= 0 && value <= 3) cfg.buttons = (unsigned)value;
            else if (key == "texdump") cfg.texdump = value != 0;
            else if (key == "menu_page" && value >= 0 && value < kTabs) cfg.menu_page = (unsigned)value;
            else if (key == "mouse") cfg.mouse = value != 0;
            else if (key == "pause_focus") cfg.pause_focus = value != 0;
            else if (key == "trophy_lock") cfg.trophy_lock = value != 0 ? 1u : 0u;
            else if (key == "hdr" && value >= 0 && value <= 3) cfg.hdr = (unsigned)value;
            else if (key == "outline" && value >= 0 && value <= 3) cfg.outline = (unsigned)value;
            else if (key == "d3_out" && value >= 0 && value < kOutCount) cfg.out_idx = (int)value;
            else if (key == "d3_scale" && value >= 25 && value <= 400) cfg.scale_pct = (int)value;
            else if (key == "d3_fsr" && value >= 0 && value <= 2) cfg.fsr = (int)value;
            else if (key == "fpscap" && (value == 0 || value == 30 || value == 60 || value == 120)) cfg.fps_cap = (unsigned)value;
            else if (key == "fit" && value >= 0 && value <= 2) cfg.picture_fit = (unsigned)value;
            else if (key == "sharpen" && value >= 0 && value <= 3) cfg.sharpen = (unsigned)value;
            else if (key == "scanlines" && value >= 0 && value <= 3) cfg.scanlines = (unsigned)value;
            else if (key == "crtmask" && value >= 0 && value <= 3) cfg.crt_mask = (unsigned)value;
            else if (key == "vignette" && value >= 0 && value <= 3) cfg.vignette = (unsigned)value;
            else if (key == "vivid" && value >= 0 && value <= 3) cfg.vivid = (unsigned)value;
            else if (key == "aa" && value >= 0 && value <= 1) cfg.aa = (unsigned)value;
            else if (key == "width" && value >= 640 && value <= 16384) cfg.width = (unsigned)value;
            else if (key == "height" && value >= 360 && value <= 16384) cfg.height = (unsigned)value;
            else if (key.rfind("key", 0) == 0 && key.size() > 3 && value >= 1 && value <= 254) {
                const int index = atoi(key.c_str() + 3);
                if (index >= 0 && index < kKeys) cfg.keys[index] = (int)value;
            }
        }
    }
    if (const char* vs = getenv("D2_VSYNC"); vs && *vs) cfg.vsync = vs[0] != '0';
}

static void save_config()
{
    const std::wstring path = d2_settings_ini_path();
    if (path.empty()) return;
    std::string text, line;
    {
        std::ifstream in(std::filesystem::path(path), std::ios::binary);
        while (std::getline(in, line)) {
            while (!line.empty() && (line.back() == '\r' || line.back() == '\n')) line.pop_back();
            const size_t eq = line.find('=');
            if (line.empty() || eq == std::string::npos) continue;
            if (!is_known_key(line.substr(0, eq))) text += line + "\n";
        }
    }
    text += "fullscreen=" + std::to_string(cfg.fullscreen ? 1 : 0) + "\n";
    text += "vsync=" + std::to_string(cfg.vsync ? 1 : 0) + "\n";
    text += "width=" + std::to_string(cfg.width) + "\n";
    text += "height=" + std::to_string(cfg.height) + "\n";
    text += "lang=" + std::to_string(cfg.lang) + "\n";
    text += "showfps=" + std::to_string(cfg.show_fps) + "\nfpspos=" + std::to_string(cfg.fps_pos) + "\nbuttons=" + std::to_string(cfg.buttons) + "\n";
    text += "texdump=" + std::to_string(cfg.texdump ? 1 : 0) + "\n";
    text += "outline=" + std::to_string(cfg.outline) + "\n";
    text += "hdr=" + std::to_string(cfg.hdr) + "\n";
    text += "mouse=" + std::to_string(cfg.mouse ? 1 : 0) + "\n";
    text += "pause_focus=" + std::to_string(cfg.pause_focus) + "\n";
    text += "trophy_lock=" + std::to_string(cfg.trophy_lock) + "\n";
    text += "menu_page=" + std::to_string(cfg.menu_page) + "\n";
    if (cfg.out_idx >= 0) text += "d3_out=" + std::to_string(cfg.out_idx) + "\n";
    if (cfg.scale_pct >= 0) text += "d3_scale=" + std::to_string(cfg.scale_pct) + "\n";
    if (cfg.fsr >= 0) text += "d3_fsr=" + std::to_string(cfg.fsr) + "\n";
    text += "fpscap=" + std::to_string(cfg.fps_cap) + "\n";
    text += "fit=" + std::to_string(cfg.picture_fit) + "\n";
    text += "sharpen=" + std::to_string(cfg.sharpen) + "\nscanlines=" + std::to_string(cfg.scanlines) + "\ncrtmask=" + std::to_string(cfg.crt_mask) +
            "\nvignette=" + std::to_string(cfg.vignette) + "\nvivid=" + std::to_string(cfg.vivid) + "\naa=" + std::to_string(cfg.aa) + "\n";
    for (int i = 0; i < kKeys; i++) text += "key" + std::to_string(i) + "=" + std::to_string(cfg.keys[i]) + "\n";
    std::ofstream out(std::filesystem::path(path), std::ios::binary | std::ios::trunc);
    out << text;
}

/* ---- resolution / upscaler (applied at start) --------------------------------------------------------------------- */

static unsigned env_number(const char* name, unsigned fallback)
{
    const char* e = getenv(name);
    return (e && *e) ? (unsigned)atoi(e) : fallback;
}
static unsigned effective_out_w() { return cfg.out_idx >= 0 ? (unsigned)kOutW[cfg.out_idx] : env_number("D2_OUTPUT_WIDTH", 1280); }
static unsigned effective_out_h() { return cfg.out_idx >= 0 ? (unsigned)kOutH[cfg.out_idx] : env_number("D2_OUTPUT_HEIGHT", 720); }
static int effective_upscaler()
{
    if (cfg.fsr >= 0) return cfg.fsr <= 2 ? cfg.fsr : 0;
    const char* e = getenv("D2_UPSCALER");
    if (e && strcmp(e, "fsr1") == 0) return 1;
    if (e && strcmp(e, "pixel") == 0) return 2;
    return 0;
}
static bool effective_fsr() { return effective_upscaler() == 1; }
static int effective_pct()
{
    if (cfg.scale_pct >= 0) return cfg.scale_pct;
    const unsigned rh = env_number("D2_RENDER_HEIGHT", 0);
    return rh ? (int)(rh * 100u / effective_out_h()) : 100;
}
static unsigned render_dim(unsigned out, int pct)
{
    unsigned v = (unsigned)((double)out * pct / 100.0 + 0.5);
    v &= ~1u;
    return v < 320 ? 320 : v > 4096 ? 4096 : v;
}
static bool restart_pending = false;
static ULONGLONG restart_armed_until = 0;
static ULONGLONG quit_armed_until = 0;
static bool quit_armed() { return GetTickCount64() < quit_armed_until; }
static void close_panel();

/* Called before the DirectX 12 backend starts: turns the choices made in the panel into the environment variables the
 * renderer reads (output size, internal resolution, upscaler), and switches the image filters on. */
static void prepare()
{
    load_config();
    if (cfg.out_idx >= 0 || cfg.scale_pct >= 0 || cfg.fsr >= 0) {
        const unsigned ow = effective_out_w(), oh = effective_out_h();
        const int up = effective_upscaler();
        const bool fsr = up == 1;
        int pct = effective_pct();
        if (fsr && pct > 100) pct = 100; // FSR 1 needs the render size to be at most the output size
        _putenv_s("D2_OUTPUT_WIDTH", std::to_string(ow).c_str());
        _putenv_s("D2_OUTPUT_HEIGHT", std::to_string(oh).c_str());
        _putenv_s("D2_RENDER_WIDTH", std::to_string(render_dim(ow, pct)).c_str());
        _putenv_s("D2_RENDER_HEIGHT", std::to_string(render_dim(oh, pct)).c_str());
        const char* up_env = up == 1 ? "fsr1" : up == 2 ? "pixel" : "native";
        _putenv_s("D2_UPSCALER", up_env);
        fprintf(stderr, "[d3d12][ui] start options: output %ux%u, internal %d%%, upscaler %s\n", ow, oh, pct, up_env);
    }
    d2_graphics_set_fps_cap(cfg.fps_cap);
    d2_graphics_set_picture_fit(cfg.picture_fit);
    d2_trophy_lock_set(cfg.trophy_lock ? 1 : 0);
    if (!getenv("D2_POST_FILTERS")) _putenv_s("D2_POST_FILTERS", "1");
    if (cfg.hdr && !getenv("D2_HDR")) _putenv_s("D2_HDR", "1");
}

/* ---- window handling --------------------------------------------------------------------------------------- */

/* What the player is using: decides the button icons (option "Auto") and whether the pointer replaces the menus' hand. */
enum Device { DEV_PAD, DEV_KEYS, DEV_MOUSE };
static Device device = DEV_PAD;

static void apply_buttons()
{
    const unsigned style = cfg.buttons == 0 ? (device == DEV_PAD ? 1u : 2u) : cfg.buttons - 1;
    d2_buttons_set((int)style, cfg.keys, kPadKeys);
}
static void apply_keymap() { ps3_pad_set_keyboard_map(cfg.keys, kPadKeys); apply_buttons(); }

// Image filter strengths for the post pass of the SDK backend (same table as the Vulkan panel).
static void apply_post()
{
    static const float sharpen[4] = {0.f, 0.3f, 0.6f, 1.0f}, scan[4] = {0.f, 0.2f, 0.4f, 0.6f}, mask[4] = {0.f, 0.25f, 0.5f, 0.75f},
                       vig[4] = {0.f, 0.3f, 0.55f, 0.8f}, sat[4] = {1.f, 1.15f, 1.3f, 1.5f}, con[4] = {1.f, 1.05f, 1.1f, 1.15f};
    const float params[8] = {sharpen[cfg.sharpen], scan[cfg.scanlines], mask[cfg.crt_mask], vig[cfg.vignette], sat[cfg.vivid], con[cfg.vivid],
                             cfg.aa ? 1.f : 0.f, 0.f};
    const bool active = cfg.sharpen || cfg.scanlines || cfg.crt_mask || cfg.vignette || cfg.vivid || cfg.aa;
    d2_graphics_set_post(params, active ? 1 : 0);
    d2_graphics_set_outline((int)cfg.outline);
    d2_graphics_set_hdr((int)cfg.hdr);
    d2_graphics_set_pause_unfocused(cfg.pause_focus ? 1 : 0);
}

// ---- FPS counter: a small click-through window in a corner of the game window, drawn with its own transparency ----
static HWND fps_wnd = nullptr;

static bool fps_paint(HWND h, int W_, int H_, double s, unsigned fps, float average, float slowest)
{
    BITMAPINFO bi = {};
    bi.bmiHeader.biSize = sizeof bi.bmiHeader;
    bi.bmiHeader.biWidth = W_;
    bi.bmiHeader.biHeight = -H_;
    bi.bmiHeader.biPlanes = 1;
    bi.bmiHeader.biBitCount = 32;
    void* bits = nullptr;
    HDC dc = CreateCompatibleDC(nullptr);
    HBITMAP bmp = CreateDIBSection(dc, &bi, DIB_RGB_COLORS, &bits, nullptr, 0);
    if (!bmp || !bits) { if (bmp) DeleteObject(bmp); DeleteDC(dc); return false; }
    HGDIOBJ old_bmp = SelectObject(dc, bmp);
    uint8_t* px = (uint8_t*)bits;
    // text first, white on black: its brightness is the coverage
    SetBkMode(dc, TRANSPARENT);
    SetTextColor(dc, RGB(255, 255, 255));
    auto font = [&](double size, int weight) {
        return CreateFontW(-(int)(size * s + 0.5), 0, 0, 0, weight, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, ANTIALIASED_QUALITY,
                           DEFAULT_PITCH | FF_DONTCARE, L"Segoe UI");
    };
    auto draw = [&](HFONT f, int x, int baseline, const wchar_t* t) {
        SelectObject(dc, f);
        SetTextAlign(dc, TA_BASELINE | TA_LEFT);
        TextOutW(dc, x, baseline, t, (int)wcslen(t));
        SIZE z = {0, 0};
        GetTextExtentPoint32W(dc, t, (int)wcslen(t), &z);
        return x + (int)z.cx;
    };
    HGDIOBJ old_font = GetCurrentObject(dc, OBJ_FONT);
    HFONT big = font(20, FW_BOLD), small_font = font(11, FW_SEMIBOLD);
    wchar_t t[48];
    swprintf(t, 48, L"%u", fps);
    const int base = (int)(22 * s);
    const int number_end = draw(big, (int)(20 * s), base, t);
    draw(small_font, number_end + (int)(4 * s), base, L"FPS");
    if (average > 0 || slowest > 0) {
        swprintf(t, 48, L"%.1f ms  ·  1%%: %.1f ms", average, slowest);
        draw(small_font, (int)(10 * s), (int)(38 * s), t);
    }
    GdiFlush();
    SelectObject(dc, old_font);
    DeleteObject(big);
    DeleteObject(small_font);
    // the card: dark, rounded, with a light that tells how it is running
    const int target = 60;
    const uint8_t light[3] = {uint8_t(fps * 100 >= target * 95 ? 96 : fps * 100 >= target * 75 ? 255 : 255),
                              uint8_t(fps * 100 >= target * 95 ? 224 : fps * 100 >= target * 75 ? 200 : 92),
                              uint8_t(fps * 100 >= target * 95 ? 130 : fps * 100 >= target * 75 ? 72 : 92)};
    const double radius = 7 * s, dot = 3.6 * s, dot_x = 11.5 * s, dot_y = 15 * s;
    for (int y = 0; y < H_; y++) {
        for (int x = 0; x < W_; x++) {
            uint8_t* p = px + ((size_t)y * W_ + x) * 4;
            const double dx = std::max({radius - x - 0.5, x + 0.5 - (W_ - radius), 0.0}), dy = std::max({radius - y - 0.5, y + 0.5 - (H_ - radius), 0.0});
            const double inside = std::clamp(radius - sqrt(dx * dx + dy * dy) + 0.5, 0.0, 1.0);
            const double text = p[1] / 255.0;
            const double d = std::clamp(dot - sqrt((x + 0.5 - dot_x) * (x + 0.5 - dot_x) + (y + 0.5 - dot_y) * (y + 0.5 - dot_y)) + 0.5, 0.0, 1.0);
            double alpha = 0.62 * inside, c[3] = {14 * alpha, 12 * alpha, 22 * alpha};
            for (int i = 0; i < 3; i++) c[i] = c[i] * (1 - d) + light[i] * d;
            alpha = alpha * (1 - d) + d;
            for (int i = 0; i < 3; i++) c[i] = c[i] * (1 - text) + 255 * text;
            alpha = alpha * (1 - text) + text;
            p[0] = (uint8_t)(c[2] + 0.5); p[1] = (uint8_t)(c[1] + 0.5); p[2] = (uint8_t)(c[0] + 0.5); p[3] = (uint8_t)(alpha * 255 + 0.5);
        }
    }
    SIZE size = {W_, H_};
    POINT from = {0, 0};
    BLENDFUNCTION blend = {AC_SRC_OVER, 0, 255, AC_SRC_ALPHA};
    const BOOL ok = UpdateLayeredWindow(h, nullptr, nullptr, &size, dc, &from, 0, &blend, ULW_ALPHA);
    SelectObject(dc, old_bmp);
    DeleteObject(bmp);
    DeleteDC(dc);
    return ok != 0;
}

/* Follows the game window; `fresh` also redraws the numbers. */
static void fps_place(bool fresh)
{
    if (!fps_wnd || !game) return;
    if (!cfg.show_fps || !IsWindowVisible(game) || IsIconic(game)) { ShowWindow(fps_wnd, SW_HIDE); return; }
    RECT c;
    GetClientRect(game, &c);
    const double s = std::clamp(c.bottom / 720.0, 0.8, 3.0);
    const bool more = cfg.show_fps == 2;
    const int w = (int)((more ? 142 : 84) * s), h = (int)((more ? 46 : 30) * s), gap = (int)(10 * s);
    static unsigned value = 0, last_flips = 0;
    static ULONGLONG last_tick = 0;
    static int last_w = 0;
    if (fresh || w != last_w) {
        const ULONGLONG now = GetTickCount64();
        const unsigned flips = cellGcm_flip_request_count();
        if (last_tick && now > last_tick && fresh) {
            const unsigned v = (unsigned)(((flips - last_flips) * 1000ull + (now - last_tick) / 2) / (now - last_tick));
            value = value && v + 2 >= value && value + 2 >= v ? (value + v + 1) / 2 : v;   // steady number, quick to follow a real change
        }
        if (fresh) { last_tick = now; last_flips = flips; }
        float average = 0, slowest = 0;
        if (more) d2_graphics_frame_times(&average, &slowest);
        last_w = w;
        fps_paint(fps_wnd, w, h, s, value, average, slowest);
    }
    POINT o = {0, 0};
    ClientToScreen(game, &o);
    const int x = o.x + (cfg.fps_pos & 1 ? (int)c.right - w - gap : gap), y = o.y + (cfg.fps_pos & 2 ? (int)c.bottom - h - gap : gap);
    SetWindowPos(fps_wnd, HWND_TOP, x, y, 0, 0, SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW);
}

static LRESULT CALLBACK fps_proc(HWND h, UINT m, WPARAM w, LPARAM l)
{
    if (m == WM_NCHITTEST) return HTTRANSPARENT;
    if (m == WM_TIMER) { fps_place(true); return 0; }
    return DefWindowProcW(h, m, w, l);
}

static void ensure_fps_window()
{
    if (fps_wnd || !game) return;
    WNDCLASSEXW wc = {sizeof(wc)};
    wc.lpfnWndProc = fps_proc;
    wc.hInstance = GetModuleHandleW(nullptr);
    wc.lpszClassName = L"d2_fps_counter";
    RegisterClassExW(&wc);
    fps_wnd = CreateWindowExW(WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, L"d2_fps_counter", L"", WS_POPUP, 0, 0, 84, 30,
                              game, nullptr, GetModuleHandleW(nullptr), nullptr);
    if (fps_wnd) SetTimer(fps_wnd, 1, 500, nullptr);
}

static void apply_window_size(unsigned w, unsigned h)
{
    cfg.width = w;
    cfg.height = h;
    if (!game || cfg.fullscreen) return;
    RECT r = {0, 0, (LONG)w, (LONG)h};
    AdjustWindowRect(&r, (DWORD)GetWindowLongPtrA(game, GWL_STYLE), FALSE);
    SetWindowPos(game, nullptr, 0, 0, r.right - r.left, r.bottom - r.top, SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE);
}

static LRESULT CALLBACK backdrop_proc(HWND h, UINT m, WPARAM w, LPARAM l)
{
    if (m == WM_ERASEBKGND) {
        RECT r;
        GetClientRect(h, &r);
        FillRect((HDC)w, &r, (HBRUSH)GetStockObject(BLACK_BRUSH));
        return 1;
    }
    if (m == WM_SETCURSOR) { SetCursor(nullptr); return TRUE; }
    if (m == WM_MOUSEACTIVATE) return MA_NOACTIVATEANDEAT; /* a click on the bars never puts them in front of the game */
    return DefWindowProcW(h, m, w, l);
}

/* Keeps the black window right behind the game. It follows the game instead of owning it: Windows takes an owned window out
 * of the taskbar, WS_EX_APPWINDOW included when the window is already on the screen (issue #53). */
static void place_backdrop()
{
    if (!backdrop || !backdrop_on) return;
    if (IsIconic(game)) { ShowWindow(backdrop, SW_HIDE); return; }
    SetWindowPos(backdrop, game, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER | SWP_SHOWWINDOW);
}

/* Borderless fullscreen. The game image keeps its 16:9 shape: when the monitor is wider, the game window is centred
 * and a black window behind it fills the rest of the monitor. */
static void set_fullscreen(bool on)
{
    static WINDOWPLACEMENT previous = {sizeof(WINDOWPLACEMENT)};
    static LONG_PTR previous_style = 0;
    if (!game || on == cfg.fullscreen) return;
    if (on) {
        MONITORINFO mi = {sizeof(mi)};
        if (!GetWindowPlacement(game, &previous) || !GetMonitorInfoA(MonitorFromWindow(game, MONITOR_DEFAULTTONEAREST), &mi)) return;
        previous_style = GetWindowLongPtrA(game, GWL_STYLE);
        const int mx = mi.rcMonitor.left, my = mi.rcMonitor.top;
        const int mw = mi.rcMonitor.right - mi.rcMonitor.left, mh = mi.rcMonitor.bottom - mi.rcMonitor.top;
        int gw = mw, gh = mh;
        if (mw * 9 > mh * 16) gw = mh * 16 / 9; /* wider than 16:9 */
        else if (mw * 9 < mh * 16) gh = mw * 9 / 16; /* taller than 16:9 */
        const bool bars = gw != mw || gh != mh;
        if (bars) {
            if (!backdrop) {
                WNDCLASSEXW wc = {sizeof(wc)};
                wc.lpfnWndProc = backdrop_proc;
                wc.hInstance = GetModuleHandleW(nullptr);
                wc.lpszClassName = L"d2_letterbox";
                RegisterClassExW(&wc);
                backdrop = CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, L"d2_letterbox", L"", WS_POPUP, mx, my, mw, mh, nullptr, nullptr,
                                           GetModuleHandleW(nullptr), nullptr);
            }
            if (backdrop) {
                SetWindowPos(backdrop, nullptr, mx, my, mw, mh, SWP_NOZORDER | SWP_NOACTIVATE);
                backdrop_on = true;
            }
        }
        SetWindowLongPtrA(game, GWL_STYLE, (previous_style & ~(LONG_PTR)WS_OVERLAPPEDWINDOW) | WS_VISIBLE);
        SetWindowPos(game, HWND_TOP, mx + (mw - gw) / 2, my + (mh - gh) / 2, gw, gh, SWP_NOOWNERZORDER | SWP_FRAMECHANGED);
        place_backdrop();
    } else {
        SetWindowLongPtrA(game, GWL_STYLE, previous_style ? previous_style : (LONG_PTR)(WS_OVERLAPPEDWINDOW | WS_VISIBLE));
        backdrop_on = false;
        if (backdrop) ShowWindow(backdrop, SW_HIDE);
        SetWindowPlacement(game, &previous);
        SetWindowPos(game, nullptr, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOOWNERZORDER | SWP_FRAMECHANGED);
    }
    cfg.fullscreen = on;
    SetForegroundWindow(game);
}

/* ---- key names --------------------------------------------------------------------------------------------- */

static std::string key_name(int vk)
{
    switch (vk) {
    case VK_UP: return L("Seta cima", "Up");
    case VK_DOWN: return L("Seta baixo", "Down");
    case VK_LEFT: return L("Seta esq.", "Left");
    case VK_RIGHT: return L("Seta dir.", "Right");
    case VK_RETURN: return "Enter";
    case VK_TAB: return "Tab";
    case VK_SPACE: return L("Espaço", "Space");
    case VK_BACK: return "Backspace";
    case VK_SHIFT: return "Shift";
    case VK_CONTROL: return "Ctrl";
    case VK_MENU: return "Alt";
    case VK_CAPITAL: return "Caps";
    case VK_DELETE: return "Del";
    case VK_INSERT: return "Ins";
    case VK_HOME: return "Home";
    case VK_END: return "End";
    case VK_PRIOR: return "PgUp";
    case VK_NEXT: return "PgDn";
    case VK_SNAPSHOT: return "Print Screen";
    default: break;
    }
    if ((vk >= '0' && vk <= '9') || (vk >= 'A' && vk <= 'Z')) return std::string(1, (char)vk);
    if (vk >= VK_NUMPAD0 && vk <= VK_NUMPAD9) return "Num" + std::string(1, (char)('0' + (vk - VK_NUMPAD0)));
    if (vk >= VK_F1 && vk <= VK_F12) return "F" + std::to_string(vk - VK_F1 + 1);
    char name[64] = {};
    if (GetKeyNameTextA((LONG)(MapVirtualKeyA((UINT)vk, MAPVK_VK_TO_VSC) << 16), name, (int)sizeof name) > 0) return name;
    return "VK" + std::to_string(vk);
}

static bool key_bindable(int vk)
{
    return vk > 0 && vk < 255 && vk != VK_F1 && vk != VK_F11 && vk != VK_ESCAPE && vk != VK_LWIN && vk != VK_RWIN && vk != VK_APPS;
}

static void assign_key(int index, int vk)
{
    if (index < 0 || index >= kKeys) return;
    for (int i = 0; i < kKeys; i++)
        if (i != index && cfg.keys[i] == vk) cfg.keys[i] = cfg.keys[index];
    cfg.keys[index] = vk;
    fprintf(stderr, "[d3d12][keys] action %d -> VK %d\n", index, vk);
    apply_keymap();
}

/* ---- actions ----------------------------------------------------------------------------------------------- */

static void panel_redraw() { if (panel) InvalidateRect(panel, nullptr, FALSE); }
static bool api_armed() { return GetTickCount64() < api_armed_until; }


/* ---- cheats / characters tabs (the engine lives in this process: direct calls, no pipe) ------------------------- */

static D2CheatsSnapshot csnap;
static bool csnap_ok = false;
static const D2CheatsField* gfields = nullptr;
static const D2CheatsField* cfields = nullptr;
static unsigned gcount = 0, ccount = 0;
static int cunit = 0, chpage = 0;

static void cheats_refresh()
{
    gcount = d2_cheats_fields(D2_CHEATS_GENERAL, &gfields);
    ccount = d2_cheats_fields(D2_CHEATS_CHARACTER, &cfields);
    std::memset(&csnap, 0, sizeof csnap);
    csnap_ok = d2_cheats_snapshot(&csnap) != 0;
    csnap.status[sizeof csnap.status - 1] = 0;
}

/* The engine labels are English; show Portuguese when the panel is in Portuguese (stat abbreviations stay as they are). */
static std::string tr_label(const char* english)
{
    if (cfg.lang) return english;
    static const struct { const char *en, *pt; } table[] = {
        {"Bonus Gauge", "Barra de bônus"}, {"Bonus Gauge progress", "Progresso da barra"}, {"Cheat Shop CP", "Loja: CP"},
        {"Cheat Shop EXP %", "Loja: EXP %"}, {"Cheat Shop Mana %", "Loja: Mana %"}, {"Cheat Shop HL %", "Loja: HL %"},
        {"Cheat Shop Weapon mastery %", "Loja: maestria de arma %"}, {"Cheat Shop Skill EXP %", "Loja: EXP de habilidade %"},
        {"Level", "Nível"}, {"Max HP", "HP máx."}, {"Max SP", "SP máx."}, {"Class ID", "ID da classe"},
        {"Movement (base)", "Movimento (base)"}, {"Jump (base)", "Salto (base)"}, {"Counters (base)", "Contra-ataques (base)"},
        {"Throw range (base)", "Alcance de arremesso"}, {"Critical % (base)", "Crítico % (base)"}};
    for (const auto& e : table)
        if (!strcmp(e.en, english)) return e.pt;
    const std::string label = english;
    const std::string apt = " aptitude %";
    if (label.size() > apt.size() && label.compare(label.size() - apt.size(), apt.size(), apt) == 0)
        return "Aptidão " + label.substr(0, label.size() - apt.size()) + " %";
    if (label.rfind("Base ", 0) == 0) return label.substr(5) + " base";
    return label;
}

static unsigned edit_step = 1; // x1, x10, x100: chosen with the square button in the game's page

static unsigned long long edit_value(unsigned long long cur, const D2CheatsField& f, int dir)
{
    const bool shift = (GetKeyState(VK_SHIFT) & 0x8000) != 0, ctrl = (GetKeyState(VK_CONTROL) & 0x8000) != 0;
    if (shift && ctrl) return dir > 0 ? f.maximum : f.minimum;
    unsigned long long step = f.maximum <= 10000ull ? 1ull : f.maximum <= 1000000ull ? 100ull : f.maximum <= 1000000000ull ? 10000ull : 1000000ull;
    step *= edit_step;
    if (shift) step *= 10ull;
    else if (ctrl) step *= 100ull;
    if (dir > 0) return (cur + step > f.maximum || cur + step < cur) ? f.maximum : cur + step;
    return cur < f.minimum + step ? f.minimum : cur - step;
}

static unsigned char_pages() { return ccount ? (ccount + kCharPerPage - 1) / kCharPerPage : 1; }

static ULONGLONG tr_test_until = 0;   // shows "pop-up sent" in the hint for a few seconds

static void cheat_activate(int act, int dir)
{
    if (act == A_TR_TEST_OK || act == A_TR_TEST_BLK) {
        d2_trophy_test_event(act == A_TR_TEST_BLK ? 1 : 0, 1);
        tr_test_until = GetTickCount64() + 5000;
        return;
    }
    cheats_refresh();
    if (act == A_CH_LOCK) {
        cfg.trophy_lock = cfg.trophy_lock ? 0u : 1u;
        d2_trophy_lock_set(cfg.trophy_lock ? 1 : 0);
        save_config();
        return;
    }
    if (act == A_CH_UNIT) {
        if (csnap.party_count) cunit = (cunit + dir + (int)csnap.party_count) % (int)csnap.party_count;
        d2_cheats_select_unit(cunit);
        return;
    }
    if (act == A_CH_PAGE) {
        chpage = (chpage + dir + (int)char_pages()) % (int)char_pages();
        return;
    }
    if (!csnap_ok || !csnap.ready) return;   // edits need a loaded save
    if (act >= A_CH_TOG0 && act < A_CH_TOG0 + 4) {
        static const char* names[4] = {"hp_lock", "sp_lock", "one_hit", "free_shop"};
        const int now[4] = {csnap.hp_lock, csnap.sp_lock, csnap.one_hit, csnap.free_shop};
        d2_cheats_set_toggle(names[act - A_CH_TOG0], now[act - A_CH_TOG0] ? 0 : 1);
    } else if (act == A_CH_EXP) {
        unsigned cur = csnap.exp_multiplier ? csnap.exp_multiplier : 1u;
        cur = dir > 0 ? (cur >= 1024u ? 1u : cur * 2u) : (cur <= 1u ? 1024u : cur / 2u);
        d2_cheats_set_exp_multiplier(cur);
    } else if (act == A_CH_OFF) {
        d2_cheats_disable_all();
    } else if (act == A_CH_PRESET) {
        d2_cheats_preset(dir > 0 ? 0 : 1, 0);   // click: load the default preset; right click: save the current ones as default
    } else if (act >= A_CH_GEN0 && act < A_CH_GEN0 + 9) {
        const unsigned i = (unsigned)(act - A_CH_GEN0);
        if (i < gcount) d2_cheats_set_general(gfields[i].key, edit_value(csnap.general[i], gfields[i], dir), D2_CHEATS_ANY_GENERATION);
    } else if (act == A_CH_SAVE) {
        d2_cheats_preset(1, 0);
    } else if (act >= A_CH_CHR0) {
        const unsigned i = act >= A_CH_ANY0 ? (unsigned)(act - A_CH_ANY0) : (unsigned)chpage * kCharPerPage + (unsigned)(act - A_CH_CHR0);
        if (i < ccount && csnap.unit == cunit)
            d2_cheats_set_character((unsigned)cunit, cfields[i].key, edit_value(csnap.character[i], cfields[i], dir), csnap.generation);
    }
}

struct Cell { int act; std::string label, value; bool enabled; };

static int layout_cells(Cell* cells)
{
    int n = 0;
    auto add = [&](int act, const std::string& label, const std::string& value, bool enabled) {
        if (n < kCells) cells[n++] = Cell{act, label, value, enabled};
    };
    const bool ok = csnap_ok && csnap.ready;
    auto onoff = [&](int v) { return std::string("« ") + (v ? L("Ligado", "On") : L("Desligado", "Off")) + " »"; };
    if (page == 4) {
        add(A_CH_TOG0 + 0, L("HP infinito", "Infinite HP"), ok ? onoff(csnap.hp_lock) : "-", ok);
        add(A_CH_TOG0 + 1, L("SP infinito", "Infinite SP"), ok ? onoff(csnap.sp_lock) : "-", ok);
        add(A_CH_TOG0 + 2, L("Dano máximo", "Max damage"), ok ? onoff(csnap.one_hit) : "-", ok);
        add(A_CH_TOG0 + 3, L("Loja grátis", "Free shop"), ok ? onoff(csnap.free_shop) : "-", ok);
        add(A_CH_EXP, L("Multiplicador de EXP", "EXP multiplier"), ok ? "« x" + std::to_string(csnap.exp_multiplier ? csnap.exp_multiplier : 1u) + " »" : "-", ok);
        for (unsigned i = 0; i < gcount && i < 9; i++)
            add(A_CH_GEN0 + (int)i, tr_label(gfields[i].label), ok ? std::to_string(csnap.general[i]) : "-", ok);
        add(A_CH_OFF, L("Desligar todos", "Turn all off"), "", ok);
        add(A_CH_PRESET, L("Preset: carregar / salvar (dir.)", "Preset: load / save (right)"), "", ok);
    } else {
        std::string who = "-";
        if (csnap_ok && csnap.party_count) {
            if (cunit >= (int)csnap.party_count) cunit = 0;
            who = std::string("« ") + csnap.party[cunit].name + "  Lv " + std::to_string(csnap.party[cunit].level) + " »";
        }
        add(A_CH_UNIT, L("Personagem", "Character"), who, csnap_ok && csnap.party_count > 0);
        add(A_CH_PAGE, L("Campos", "Fields"), "« " + std::to_string(chpage + 1) + "/" + std::to_string(char_pages()) + " »", true);
        const bool have = ok && csnap.unit == cunit;
        for (int k = 0; k < kCharPerPage; k++) {
            const unsigned i = (unsigned)chpage * kCharPerPage + (unsigned)k;
            if (i >= ccount) break;
            add(A_CH_CHR0 + k, tr_label(cfields[i].label), have ? std::to_string(csnap.character[i]) : "-", have);
        }
    }
    return n;
}

static void activate(int act, int dir)
{
    if (act >= A_KEY0 && act < A_KEY0 + kKeys) {
        if (dir == 1) listening = act - A_KEY0;
        else listening = -1;
        panel_redraw();
        return;
    }
    listening = -1;
    if (act != A_API) api_armed_until = 0;
    if (act != A_RESTART) restart_armed_until = 0;
    if (act != A_QUIT) quit_armed_until = 0;
    if (act >= A_TAB0 && act < A_TAB0 + kTabs) {
        page = act - A_TAB0;
        cfg.menu_page = (unsigned)page;
        if (page == 5) { cheats_refresh(); d2_cheats_select_unit(cunit); }
        save_config();
        panel_redraw();
        return;
    }
    if (act >= A_CH_TOG0) { cheat_activate(act, dir); panel_redraw(); return; }
    switch (act) {
    case A_MODE: set_fullscreen(!cfg.fullscreen); break;
    case A_WINSIZE: {
        if (cfg.fullscreen) return;
        int cur = 0;
        for (int i = 0; i < kResCount; i++)
            if ((unsigned)kResH[i] <= cfg.height) cur = i;
        cur = (cur + dir + kResCount) % kResCount;
        apply_window_size((unsigned)kResW[cur], (unsigned)kResH[cur]);
        break;
    }
    case A_VSYNC: cfg.vsync = !cfg.vsync; restart_pending = true; break;
    case A_FPSCAP: {
        static const unsigned kCaps[4] = {0u, 30u, 60u, 120u};
        int cur = 0;
        for (int i = 0; i < 4; i++) if (kCaps[i] == cfg.fps_cap) cur = i;
        cfg.fps_cap = kCaps[(cur + 4 + dir) % 4];
        d2_graphics_set_fps_cap(cfg.fps_cap);
        break;
    }
    case A_FIT:
        cfg.picture_fit = (cfg.picture_fit + 3u + (dir < 0 ? 2u : 1u)) % 3u;
        d2_graphics_set_picture_fit(cfg.picture_fit);
        break;
    case A_OUTRES: {
        int cur = cfg.out_idx >= 0 ? cfg.out_idx : 0;
        if (cfg.out_idx < 0) {
            const unsigned ow = effective_out_w(), oh = effective_out_h();
            for (int i = 0; i < kOutCount; i++)
                if ((unsigned)kOutW[i] == ow && (unsigned)kOutH[i] == oh) cur = i;
        }
        cfg.out_idx = (cur + dir + kOutCount) % kOutCount;
        restart_pending = true;
        break;
    }
    case A_SCALE: {
        int cur = 2;
        for (int i = 0; i < kScaleCount; i++)
            if (kScalePct[i] <= effective_pct()) cur = i;
        int next = (cur + dir + kScaleCount) % kScaleCount;
        if (effective_fsr() && kScalePct[next] > 100) next = dir > 0 ? 0 : 2; // FSR 1 cannot render above the output size
        cfg.scale_pct = kScalePct[next];
        restart_pending = true;
        break;
    }
    case A_UPSCALER:
        cfg.fsr = (effective_upscaler() + 3 + (dir < 0 ? -1 : 1)) % 3;
        if (cfg.fsr == 1 && effective_pct() > 100) cfg.scale_pct = 100;
        restart_pending = true;
        break;
    case A_RESTART:
        if (dir != 1) { restart_armed_until = 0; break; }
        if (GetTickCount64() >= restart_armed_until) { restart_armed_until = GetTickCount64() + 6000; panel_redraw(); return; }
        restart_armed_until = 0;
        save_config();
        fprintf(stderr, "[d3d12] restart requested to apply the new start options\n");
        d2_restart_with_api(-1);
        break;
    case A_QUIT:
        if (dir != 1) { quit_armed_until = 0; break; }
        if (!quit_armed()) { quit_armed_until = GetTickCount64() + 6000; panel_redraw(); return; }
        quit_armed_until = 0;
        save_config();
        fprintf(stderr, "[d3d12] quit requested from the options\n");
        close_panel();             // the panel pauses the game, and a save in progress has to finish
        ps3_host_request_stop();
        return;
    case A_FPS:
        cfg.show_fps = (cfg.show_fps + 3 + (unsigned)dir) % 3;
        ensure_fps_window();
        fps_place(false);
        break;
    case A_FPS_POS: cfg.fps_pos = (cfg.fps_pos + 4 + (unsigned)dir) % 4; fps_place(false); break;
    case A_BUTTONS: cfg.buttons = (cfg.buttons + 4 + (unsigned)dir) % 4; apply_buttons(); break;
    case A_SHARPEN: cfg.sharpen = (cfg.sharpen + 4 + (unsigned)dir) % 4; apply_post(); break;
    case A_SCAN: cfg.scanlines = (cfg.scanlines + 4 + (unsigned)dir) % 4; apply_post(); break;
    case A_MASK: cfg.crt_mask = (cfg.crt_mask + 4 + (unsigned)dir) % 4; apply_post(); break;
    case A_VIGNETTE: cfg.vignette = (cfg.vignette + 4 + (unsigned)dir) % 4; apply_post(); break;
    case A_VIVID: cfg.vivid = (cfg.vivid + 4 + (unsigned)dir) % 4; apply_post(); break;
    case A_AA: cfg.aa = cfg.aa ? 0u : 1u; apply_post(); break;
    case A_PAUSE: cfg.pause_focus = cfg.pause_focus ? 0u : 1u; apply_post(); break;
    case A_HDR: {
        const unsigned old = cfg.hdr;
        cfg.hdr = (cfg.hdr + 4 + (unsigned)dir) % 4;
        if ((old == 0) != (cfg.hdr == 0)) restart_pending = true; // the swap chain format changes
        apply_post();
        break;
    }
    case A_OUTLINE: cfg.outline = (cfg.outline + 4 + (unsigned)dir) % 4; apply_post(); break;
    case A_MOUSE: cfg.mouse = !cfg.mouse; break;
    case A_LANG: cfg.lang = cfg.lang ? 0u : 1u; break;
    case A_TEXDUMP: cfg.texdump = !d2_texture_dump_enabled(); d2_texture_set_dump(cfg.texdump ? 1 : 0); break;
    case A_API:
#ifdef D2_VULKAN_GAME_BACKEND
        if (dir != 1) { api_armed_until = 0; break; }
        if (!api_armed()) { api_armed_until = GetTickCount64() + 6000; panel_redraw(); return; }
        api_armed_until = 0;
        save_config();
        fprintf(stderr, "[d3d12] graphics API switch requested: restarting with Vulkan\n");
        d2_restart_with_api(1);
#endif
        break;
    case A_RESET:
        if (page == 1) {
            cfg.sharpen = cfg.scanlines = cfg.crt_mask = cfg.vignette = cfg.vivid = cfg.aa = cfg.outline = 0;
            if (cfg.hdr) restart_pending = true;
            cfg.hdr = 0;
            apply_post();
        } else {
            cfg.vsync = true;
            cfg.show_fps = 0;
            cfg.out_idx = cfg.scale_pct = cfg.fsr = -1;
            restart_pending = true;
            if (fps_wnd) ShowWindow(fps_wnd, SW_HIDE);
            if (cfg.fullscreen) set_fullscreen(false);
            apply_window_size(1280, 720);
        }
        break;
    case A_KEYS_RESET:
        for (int i = 0; i < kKeys; i++) cfg.keys[i] = kDefaultKeys[i];
        apply_keymap();
        break;
    case A_CLOSE: break; /* handled by the caller */
    default: return;
    }
    save_config();
    panel_redraw();
}

/* ---- drawing ----------------------------------------------------------------------------------------------- */

/* Window/taskbar icon from the exe's icon resource (id 1, see app.rc). */
static void d2_set_window_icon(HWND w)
{
    HINSTANCE hi = GetModuleHandleW(nullptr);
    HICON big = (HICON)LoadImageW(hi, MAKEINTRESOURCEW(1), IMAGE_ICON, GetSystemMetrics(SM_CXICON), GetSystemMetrics(SM_CYICON), LR_DEFAULTCOLOR);
    HICON small_icon = (HICON)LoadImageW(hi, MAKEINTRESOURCEW(1), IMAGE_ICON, GetSystemMetrics(SM_CXSMICON), GetSystemMetrics(SM_CYSMICON), LR_DEFAULTCOLOR);
    if (w && big) SendMessageW(w, WM_SETICON, ICON_BIG, (LPARAM)big);
    if (w && small_icon) SendMessageW(w, WM_SETICON, ICON_SMALL, (LPARAM)small_icon);
}

static COLORREF rgb(int r, int g, int b) { return RGB(r, g, b); }
static COLORREF mix(COLORREF a, COLORREF b, double t)
{
    return RGB((int)(GetRValue(a) + (GetRValue(b) - GetRValue(a)) * t), (int)(GetGValue(a) + (GetGValue(b) - GetGValue(a)) * t),
               (int)(GetBValue(a) + (GetBValue(b) - GetBValue(a)) * t));
}

static void gradient(HDC dc, int x, int y, int w, int h, COLORREF top, COLORREF bottom)
{
    if (w <= 0 || h <= 0) return;
    const int steps = h < 48 ? h : 48;
    for (int i = 0; i < steps; i++) {
        const int y0 = y + h * i / steps, y1 = y + h * (i + 1) / steps;
        HBRUSH brush = CreateSolidBrush(mix(top, bottom, steps > 1 ? (double)i / (steps - 1) : 0.0));
        RECT r = {x, y0, x + w, y1};
        FillRect(dc, &r, brush);
        DeleteObject(brush);
    }
}

static void fill(HDC dc, int x, int y, int w, int h, COLORREF c)
{
    HBRUSH brush = CreateSolidBrush(c);
    RECT r = {x, y, x + w, y + h};
    FillRect(dc, &r, brush);
    DeleteObject(brush);
}

static void text_outline(HDC dc, int x, int y, const std::string& utf8, COLORREF color, COLORREF ink, int o)
{
    const std::wstring t = W(utf8);
    if (t.empty()) return;
    SetBkMode(dc, TRANSPARENT);
    SetTextColor(dc, ink);
    for (int dy = -o; dy <= o; dy++)
        for (int dx = -o; dx <= o; dx++)
            if (dx || dy) TextOutW(dc, x + dx, y + dy, t.c_str(), (int)t.size());
    SetTextColor(dc, color);
    TextOutW(dc, x, y, t.c_str(), (int)t.size());
}

static int text_width(HDC dc, const std::string& utf8)
{
    const std::wstring t = W(utf8);
    SIZE size = {0, 0};
    GetTextExtentPoint32W(dc, t.c_str(), (int)t.size(), &size);
    return size.cx;
}

static HFONT make_font(int px) { return CreateFontW(-px, 0, 0, 0, FW_BOLD, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE, L"Segoe UI"); }

struct Row { int act; std::string label, value; bool enabled, button; };

static void layout_rows(Row* rows, std::string& hint)
{
    const std::string on_off[2] = {std::string("« ") + L("Desligado", "Off") + " »", std::string("« ") + L("Ligado", "On") + " »"};
    char res[48];
    snprintf(res, sizeof res, "« %u × %u »", cfg.width, cfg.height);
    for (int i = 0; i < kRows; i++) rows[i] = Row{A_NONE, "", "", false, false};
    if (page == 0) {
        rows[0] = Row{A_MODE, L("Modo de tela", "Display mode"), cfg.fullscreen ? std::string("« ") + L("Tela cheia", "Fullscreen") + " »" : std::string("« ") + L("Janela", "Windowed") + " »", true, false};
        rows[1] = Row{A_WINSIZE, L("Tamanho da janela", "Window size"), cfg.fullscreen ? L("só em modo janela", "windowed mode only") : res, !cfg.fullscreen, false};
        char out_text[48], scale_text[64];
        snprintf(out_text, sizeof out_text, "« %u × %u »", effective_out_w(), effective_out_h());
        snprintf(scale_text, sizeof scale_text, "« %d%%  (%u × %u) »", effective_pct(), render_dim(effective_out_w(), effective_pct()),
                 render_dim(effective_out_h(), effective_pct()));
        rows[2] = Row{A_OUTRES, L("Resolução de saída", "Output resolution"), out_text, true, false};
        rows[3] = Row{A_SCALE, L("Resolução interna", "Internal resolution"), scale_text, true, false};
        const int up = effective_upscaler();
        const char* up_txt = up == 1 ? "« AMD FSR 1.0 »" : up == 2 ? L("« Pixel Perfeito »", "« Pixel Perfect »") : "« Bilinear »";
        rows[4] = Row{A_UPSCALER, "Upscaler", up_txt, true, false};
        rows[5] = Row{A_VSYNC, "V-Sync", on_off[cfg.vsync ? 1 : 0], true, false};
        rows[6] = Row{A_FPS, L("Mostrar FPS", "Show FPS"), cfg.show_fps == 2 ? std::string("« ") + L("Detalhado", "Detailed") + " »" : on_off[cfg.show_fps ? 1 : 0], true, false};
        if (restart_pending)
            rows[7] = Row{A_RESTART, GetTickCount64() < restart_armed_until ? L("Clique de novo: reiniciar o jogo", "Click again: restart the game") : L("Reiniciar agora para aplicar", "Restart now to apply"), "", true, true};
        rows[8] = Row{A_RESET, L("Restaurar padrões", "Restore defaults"), "", true, true};
        rows[9] = Row{A_CLOSE, L("Voltar ao jogo", "Back to game"), "", true, true};
        hint = L("Resolução de saída, resolução interna, upscaler e V-Sync valem depois de reiniciar o jogo (botão acima). O FSR 1.0 funciona com resolução interna até 100%.",
                 "Output resolution, internal resolution, upscaler and V-Sync apply after restarting the game (button above). FSR 1.0 works with an internal resolution up to 100%.");
    } else if (page == 1) {
        const std::string levels[4] = {std::string("« ") + L("Desligado", "Off") + " »", std::string("« ") + L("Leve", "Low") + " »",
                                       std::string("« ") + L("Médio", "Medium") + " »", std::string("« ") + L("Forte", "Strong") + " »"};
        rows[0] = Row{A_SHARPEN, L("Nitidez", "Sharpness"), levels[cfg.sharpen], true, false};
        rows[1] = Row{A_SCAN, "Scanlines", levels[cfg.scanlines], true, false};
        rows[2] = Row{A_MASK, L("Máscara CRT", "CRT mask"), levels[cfg.crt_mask], true, false};
        rows[3] = Row{A_VIGNETTE, L("Vinheta", "Vignette"), levels[cfg.vignette], true, false};
        rows[4] = Row{A_VIVID, L("Cores vivas", "Vivid colors"), levels[cfg.vivid], true, false};
        rows[5] = Row{A_AA, L("Suavização (FXAA)", "Anti-aliasing (FXAA)"), on_off[cfg.aa ? 1 : 0], true, false};
        rows[6] = Row{A_OUTLINE, L("Contorno nos personagens", "Character outline"), levels[cfg.outline], true, false};
        rows[7] = Row{A_HDR, L("HDR (reinicia ao ligar/desligar)", "HDR (restart to toggle)"), levels[cfg.hdr], true, false};
        rows[8] = Row{A_RESET, L("Restaurar padrões", "Restore defaults"), "", true, true};
        rows[9] = Row{A_CLOSE, L("Voltar ao jogo", "Back to game"), "", true, true};
        hint = L("Os filtros valem para a imagem inteira, na resolução do jogo. \"Desligado\" volta ao original.",
                 "Filters apply to the whole image at the game's resolution. \"Off\" restores the original.");
        if (restart_pending && cfg.hdr != 0 && d2_graphics_hdr_enabled() == 0)
            hint = L("HDR: reinicie o jogo (aba Vídeo) para ligar. Ative também \"Usar HDR\" nas configurações de vídeo do Windows.",
                     "HDR: restart the game (Video tab) to turn it on. Also enable \"Use HDR\" in Windows display settings.");
        else if (cfg.hdr != 0 && d2_graphics_hdr_enabled() && !d2_graphics_hdr_display())
            hint = L("HDR ligado, mas o Windows está sem HDR neste monitor: a imagem fica igual ao SDR.",
                     "HDR is on, but Windows HDR is off for this monitor: the image stays SDR.");
    } else if (page >= 4) {
        cheats_refresh();
        if (page == 4) rows[8] = Row{A_CH_LOCK, L("Bloquear troféus ao usar cheats", "Block trophies when cheating"), on_off[cfg.trophy_lock ? 1 : 0], true, false};
        rows[9] = Row{A_CLOSE, L("Voltar ao jogo", "Back to game"), "", true, true};
        const std::string status = !csnap_ok ? std::string(L("Aguardando o jogo...", "Waiting for the game...")) :
                                   !csnap.ready ? std::string(L("Abra um save para editar. ", "Open a save to edit. ")) + csnap.status : std::string(csnap.status);
        hint = status + "\n" + L("Clique: + · botão direito: − · Shift ×10 · Ctrl ×100 · Shift+Ctrl: máx./mín. · roda do mouse também funciona.",
                                 "Click: + · right click: − · Shift ×10 · Ctrl ×100 · Shift+Ctrl: max/min · the mouse wheel works too.");
    } else if (page == 2) {
        rows[8] = Row{A_KEYS_RESET, L("Restaurar teclas", "Restore keys"), "", true, true};
        rows[9] = Row{A_CLOSE, L("Voltar ao jogo", "Back to game"), "", true, true};
        hint = L("Clique em uma ação e aperte a nova tecla (Esc cancela). Vale quando não há controle conectado ou junto com ele.",
                 "Click an action and press the new key (Esc cancels). Applies with no controller connected or together with one.");
    } else {
        rows[0] = Row{A_LANG, L("Idioma", "Language"), cfg.lang ? "« English »" : "« Português »", true, false};
        rows[1] = Row{A_PAUSE, L("Pausar ao perder o foco", "Pause when unfocused"), on_off[cfg.pause_focus ? 1 : 0], true, false};
        rows[4] = Row{A_MOUSE, L("Jogar com o mouse", "Play with the mouse"), on_off[cfg.mouse ? 1 : 0], true, false};
        {
            char cap_txt[32];
            if (cfg.fps_cap == 0) snprintf(cap_txt, sizeof cap_txt, "« %s »", L("Tela", "Display"));
            else snprintf(cap_txt, sizeof cap_txt, "« %u FPS »", cfg.fps_cap);
            rows[5] = Row{A_FPSCAP, L("Trava de FPS", "Frame limit"), cap_txt, true, false};
        }
        {
            const char* const fits[3] = {L("« Ajustar (16:9) »", "« Fit (16:9) »"), L("« Esticar »", "« Stretch »"), L("« Preencher »", "« Fill (Crop) »")};
            rows[6] = Row{A_FIT, "Picture Fit", fits[cfg.picture_fit % 3u], true, false};
        }
        rows[2] = Row{A_TR_TEST_OK, L("Testar aviso: troféu conquistado", "Test pop-up: trophy earned"), "", true, true};
        rows[3] = Row{A_TR_TEST_BLK, L("Testar aviso: troféu bloqueado", "Test pop-up: trophy blocked"), "", true, true};
        rows[8] = Row{A_QUIT, quit_armed() ? L("Clique de novo: sair do jogo", "Click again: quit the game") : L("Sair do jogo", "Quit game"), "", true, true};
        rows[9] = Row{A_CLOSE, L("Voltar ao jogo", "Back to game"), "", true, true};
        hint = L("O jogo fica pausado enquanto este menu está aberto. Os botões de teste mostram o aviso de troféu no launcher aberto, sem gravar nenhum troféu.",
                 "The game stays paused while this menu is open. The test buttons show the trophy pop-up from the open launcher without recording any trophy.");
        if (quit_armed())
            hint = L("O que não foi salvo no jogo se perde. Se um save estiver sendo gravado, o jogo espera terminar antes de fechar.",
                     "Anything not saved in the game is lost. If a save is being written, the game waits for it before closing.");
        else if (GetTickCount64() < tr_test_until)
            hint = L("Aviso de teste enviado. Ele aparece no launcher aberto, no canto da tela; nenhum troféu é gravado.",
                     "Test pop-up sent. It shows from the open launcher, in the screen corner; no trophy is recorded.");
    }
}

static void paint(HDC dc, int W_, int H_)
{
    const double s = ui_scale;
    const COLORREF pink = rgb(255, 89, 166), gold = rgb(255, 214, 77), white = rgb(255, 255, 255), ink = rgb(8, 3, 24), soft = rgb(232, 219, 255);
    const int head_h = (int)(70 * s), tab_h = (int)(42 * s), rowh = (int)(44 * s), foot_h = H_ - head_h - tab_h - rowh * kRows;
    HFONT fnt = make_font((int)(25 * s)), fsmall = make_font((int)(19 * s)), fbig = make_font((int)(40 * s)), ftab = make_font((int)(20 * s));
    nhits = 0;
    auto add_hit = [&](int act, int x, int y, int w, int h) {
        if (nhits < kMaxHits) hits[nhits++] = Hit{act, RECT{x, y, x + w, y + h}};
    };

    gradient(dc, 0, 0, W_, H_, rgb(56, 23, 92), rgb(15, 10, 41));
    fill(dc, 0, 0, W_, (int)(3 * s) + 1, gold);
    // frame: magenta outer, gold inner
    fill(dc, 0, 0, W_, (int)(4 * s), pink);
    fill(dc, 0, H_ - (int)(4 * s), W_, (int)(4 * s), pink);
    fill(dc, 0, 0, (int)(4 * s), H_, pink);
    fill(dc, W_ - (int)(4 * s), 0, (int)(4 * s), H_, pink);

    // title banner
    gradient(dc, (int)(4 * s), (int)(4 * s), W_ - (int)(8 * s), head_h - (int)(4 * s), rgb(199, 41, 115), rgb(92, 20, 102));
    fill(dc, (int)(4 * s), head_h, W_ - (int)(8 * s), (int)(3 * s), gold);
    SelectObject(dc, fbig);
    const std::string title = L("OPÇÕES", "OPTIONS");
    text_outline(dc, (W_ - text_width(dc, title)) / 2, (int)((head_h - 40 * s * 1.3) / 2), title, white, ink, (int)(2 * s) + 1);

    // tabs
    const char* tab_names[kTabs] = {L("VÍDEO", "VIDEO"), L("FILTROS", "FILTERS"), L("TECLAS", "KEYS"), L("SISTEMA", "SYSTEM"), "CHEATS", L("PERSON.", "CHARS")};
    const int gap = (int)(10 * s), tab_w = (W_ - (int)(48 * s) - (kTabs - 1) * gap) / kTabs;
    SelectObject(dc, ftab);
    for (int t = 0; t < kTabs; t++) {
        const int tx = (int)(24 * s) + t * (tab_w + gap), ty = head_h + (int)(8 * s), th = tab_h - (int)(8 * s);
        const bool active = page == t, hot = hover == A_TAB0 + t;
        add_hit(A_TAB0 + t, tx, ty, tab_w, th);
        if (active) gradient(dc, tx, ty, tab_w, th, rgb(255, 89, 166), rgb(158, 31, 128));
        else gradient(dc, tx, ty, tab_w, th, hot ? rgb(89, 46, 128) : rgb(41, 20, 66), rgb(26, 13, 46));
        if (active) fill(dc, tx, ty + th - (int)(3 * s), tab_w, (int)(3 * s), gold);
        const std::string name = tab_names[t];
        text_outline(dc, tx + (tab_w - text_width(dc, name)) / 2, ty + (int)(6 * s), name, active ? white : soft, ink, (int)(1 * s) + 1);
    }

    Row rows[kRows];
    std::string hint;
    layout_rows(rows, hint);
    const int rows_y = head_h + tab_h;
    SelectObject(dc, fnt);
    if (page == 2) {
        const char* names[kKeys] = {L("Cima", "Up"), L("Baixo", "Down"), L("Esquerda", "Left"), L("Direita", "Right"), L("Cruz", "Cross"), L("Círculo", "Circle"),
                                    L("Quadrado", "Square"), L("Triângulo", "Triangle"), "L1", "R1", "L2", "R2", "Start", "Select",
                                    L("Captura de tela", "Screenshot")};
        const int col_w = (W_ - (int)(60 * s)) / 2;
        for (int i = 0; i < kKeys; i++) {
            const int col = i / 8, row = i % 8;
            const int cx = (int)(22 * s) + col * (col_w + (int)(16 * s)), cy = rows_y + rowh * row;
            add_hit(A_KEY0 + i, cx, cy, col_w, rowh);
            const bool wait = listening == i, hot = hover == A_KEY0 + i;
            gradient(dc, cx, cy + (int)(3 * s), col_w, rowh - (int)(6 * s), wait ? rgb(255, 140, 51) : hot ? rgb(255, 89, 166) : rgb(46, 23, 77),
                     wait ? rgb(191, 64, 26) : hot ? rgb(158, 31, 128) : rgb(26, 13, 51));
            if (wait || hot) fill(dc, cx, cy + (int)(3 * s), (int)(5 * s), rowh - (int)(6 * s), gold);
            const int ty = cy + (int)(6 * s);
            text_outline(dc, cx + (int)(16 * s), ty, names[i], white, ink, (int)(1 * s) + 1);
            const std::string key = wait ? std::string(L("Pressione…", "Press a key…")) : key_name(cfg.keys[i]);
            text_outline(dc, cx + col_w - (int)(16 * s) - text_width(dc, key), ty, key, gold, ink, (int)(1 * s) + 1);
        }
    }
    if (page >= 4) {
        Cell cells[kCells];
        const int count = layout_cells(cells);
        const int col_w = (W_ - (int)(60 * s)) / 2;
        for (int i = 0; i < count; i++) {
            const int col = i / 8, row = i % 8;
            const int cx = (int)(22 * s) + col * (col_w + (int)(16 * s)), cy = rows_y + rowh * row;
            add_hit(cells[i].act, cx, cy, col_w, rowh);
            const bool hot = hover == cells[i].act && cells[i].enabled;
            gradient(dc, cx, cy + (int)(3 * s), col_w, rowh - (int)(6 * s), hot ? rgb(255, 89, 166) : rgb(46, 23, 77), hot ? rgb(158, 31, 128) : rgb(26, 13, 51));
            if (hot) fill(dc, cx, cy + (int)(3 * s), (int)(5 * s), rowh - (int)(6 * s), gold);
            const int ty = cy + (int)(6 * s);
            const COLORREF label_color = cells[i].enabled ? white : rgb(179, 168, 209);
            text_outline(dc, cx + (int)(12 * s), ty, cells[i].label, label_color, ink, (int)(1 * s) + 1);
            if (!cells[i].value.empty())
                text_outline(dc, cx + col_w - (int)(12 * s) - text_width(dc, cells[i].value), ty, cells[i].value, cells[i].enabled ? gold : rgb(179, 168, 209), ink, (int)(1 * s) + 1);
        }
    }
    for (int i = 0; i < kRows; i++) {
        if ((page == 2 || page >= 4) && i < 8) continue;
        const Row& row = rows[i];
        const int ry = rows_y + rowh * i;
        if (row.act != A_NONE) add_hit(row.act, 0, ry, W_, rowh);
        if (row.act == A_NONE) continue;
        const bool hot = row.act == hover && row.enabled;
        if (i > 0 && !row.button) fill(dc, (int)(30 * s), ry, W_ - (int)(60 * s), 1, rgb(80, 66, 40));
        if (hot) {
            gradient(dc, (int)(14 * s), ry + (int)(3 * s), W_ - (int)(28 * s), rowh - (int)(6 * s), rgb(255, 89, 166), rgb(158, 31, 128));
            fill(dc, (int)(14 * s), ry + (int)(3 * s), (int)(5 * s), rowh - (int)(6 * s), gold);
        }
        const COLORREF label_color = row.enabled ? white : rgb(179, 168, 209);
        const int ty = ry + (int)(6 * s);
        if (row.button) {
            const int bw = text_width(dc, row.label);
            text_outline(dc, (W_ - bw) / 2, ty, row.label, row.enabled ? (hot ? white : gold) : label_color, ink, (int)(1 * s) + 1);
        } else {
            text_outline(dc, (int)(36 * s), ty, row.label, label_color, ink, (int)(1 * s) + 1);
            if (!row.value.empty())
                text_outline(dc, W_ - (int)(36 * s) - text_width(dc, row.value), ty, row.value, row.enabled ? (hot ? white : gold) : rgb(179, 168, 209), ink, (int)(1 * s) + 1);
        }
    }

    // footer: hint (word-wrapped) and the closing line
    const int fy = rows_y + rowh * kRows + (int)(6 * s);
    fill(dc, (int)(30 * s), fy, W_ - (int)(60 * s), (int)(2 * s) + 1, rgb(255, 71, 148));
    SelectObject(dc, fsmall);
    SetBkMode(dc, TRANSPARENT);
    SetTextColor(dc, soft);
    std::wstring text = W(hint + "\n" + std::string(L("F1, Start+Select ou Esc fecha · as opções são salvas sozinhas.", "F1, Start+Select or Esc closes · options are saved automatically.")));
    RECT tr = {(int)(35 * s), fy + (int)(10 * s), W_ - (int)(35 * s), H_ - (int)(4 * s)};
    DrawTextW(dc, text.c_str(), (int)text.size(), &tr, DT_WORDBREAK | DT_NOPREFIX);
    (void)foot_h;
    DeleteObject(fnt);
    DeleteObject(fsmall);
    DeleteObject(fbig);
    DeleteObject(ftab);
}

/* ---- panel window ------------------------------------------------------------------------------------------ */

static void close_panel();

static int hit_test(int x, int y)
{
    for (int i = 0; i < nhits; i++)
        if (x >= hits[i].r.left && x < hits[i].r.right && y >= hits[i].r.top && y < hits[i].r.bottom) return hits[i].act;
    return A_NONE;
}

static LRESULT CALLBACK panel_proc(HWND h, UINT m, WPARAM w, LPARAM l)
{
    switch (m) {
    case WM_ERASEBKGND: return 1;
    case WM_PAINT: {
        PAINTSTRUCT ps;
        HDC dc = BeginPaint(h, &ps);
        RECT cr;
        GetClientRect(h, &cr);
        HDC mem = CreateCompatibleDC(dc);
        HBITMAP bmp = CreateCompatibleBitmap(dc, cr.right, cr.bottom);
        HGDIOBJ old = SelectObject(mem, bmp);
        paint(mem, cr.right, cr.bottom);
        BitBlt(dc, 0, 0, cr.right, cr.bottom, mem, 0, 0, SRCCOPY);
        SelectObject(mem, old);
        DeleteObject(bmp);
        DeleteDC(mem);
        EndPaint(h, &ps);
        return 0;
    }
    case WM_MOUSEMOVE: {
        const int hit = hit_test((short)LOWORD(l), (short)HIWORD(l));
        if (hit != hover) { hover = hit; panel_redraw(); }
        return 0;
    }
    case WM_LBUTTONDOWN: {
        const int hit = hit_test((short)LOWORD(l), (short)HIWORD(l));
        if (hit == A_CLOSE) close_panel();
        else if (hit != A_NONE) activate(hit, 1);
        return 0;
    }
    case WM_RBUTTONDOWN: {
        const int hit = hit_test((short)LOWORD(l), (short)HIWORD(l));
        if (hit != A_NONE && hit != A_CLOSE) activate(hit, -1);
        return 0;
    }
    case WM_MOUSEWHEEL: {
        POINT p = {(short)LOWORD(l), (short)HIWORD(l)};
        ScreenToClient(h, &p);
        const int hit = hit_test(p.x, p.y);
        if (hit != A_NONE && hit != A_CLOSE && hit != A_API && hit != A_RESTART && hit != A_QUIT && (hit < A_KEY0 || hit >= A_CH_TOG0) && !(hit >= A_TAB0 && hit < A_TAB0 + kTabs))
            activate(hit, (short)HIWORD(w) > 0 ? -1 : 1);
        return 0;
    }
    case WM_KEYDOWN:
    case WM_SYSKEYDOWN:
        if (listening >= 0) {
            if (w == VK_ESCAPE) listening = -1;
            else if (key_bindable((int)w)) { assign_key(listening, (int)w); listening = -1; save_config(); }
            panel_redraw();
            return 0;
        }
        if (w == VK_F1 || w == VK_ESCAPE) { close_panel(); return 0; }
        return 0;
    case WM_TIMER:
        if (is_open && (page >= 4 || quit_armed_until)) panel_redraw();   // keep the cheat values live (the engine publishes ~4 times a second)
        return 0;
    case WM_SETCURSOR:
        SetCursor(LoadCursor(nullptr, IDC_ARROW));
        return TRUE;
    case WM_MOUSEACTIVATE: return MA_ACTIVATE;
    }
    return DefWindowProcW(h, m, w, l);
}

static void open_panel()
{
    if (!game) return;
    if (!panel) {
        WNDCLASSEXW wc = {sizeof(wc)};
        wc.lpfnWndProc = panel_proc;
        wc.hInstance = GetModuleHandleW(nullptr);
        wc.hCursor = LoadCursor(nullptr, IDC_ARROW);
        wc.lpszClassName = L"d2_options_panel";
        RegisterClassExW(&wc);
        panel = CreateWindowExW(WS_EX_LAYERED | WS_EX_TOOLWINDOW, L"d2_options_panel", L"Disgaea D2", WS_POPUP, 0, 0, 100, 100, game, nullptr,
                                GetModuleHandleW(nullptr), nullptr);
        if (!panel) return;
        SetLayeredWindowAttributes(panel, 0, 245, LWA_ALPHA);
    }
    RECT client;
    GetClientRect(game, &client);
    ui_scale = client.bottom / 720.0;
    if (ui_scale < 0.8) ui_scale = 0.8;
    if (ui_scale > 2.0) ui_scale = 2.0;
    int pw = (int)(720 * ui_scale), ph = (int)((70 + 42 + 44 * kRows + 120) * ui_scale);
    if (pw > client.right - 20) pw = client.right - 20;
    if (ph > client.bottom - 10) ph = client.bottom - 10;
    POINT origin = {0, 0};
    ClientToScreen(game, &origin);
    SetWindowPos(panel, HWND_TOP, origin.x + (client.right - pw) / 2, origin.y + (client.bottom - ph) / 2, pw, ph, SWP_NOACTIVATE);
    page = (int)(cfg.menu_page < (unsigned)kTabs ? cfg.menu_page : 0u);
    hover = A_NONE;
    listening = -1;
    is_open = true;
    d2_graphics_set_menu_pause(1);   // the game stands still while the menu is open
    ShowWindow(panel, SW_SHOW);
    SetForegroundWindow(panel);
    SetFocus(panel);
    SetTimer(panel, 7, 250, nullptr);
    if (page == 5) { cheats_refresh(); d2_cheats_select_unit(cunit); }
    panel_redraw();
}

static void close_panel()
{
    if (!is_open) return;
    is_open = false;
    d2_graphics_set_menu_pause(0);
    listening = -1;
    api_armed_until = 0;
    quit_armed_until = 0;
    if (panel) { KillTimer(panel, 7); ShowWindow(panel, SW_HIDE); }
    if (game) SetForegroundWindow(game);
}

/* ---- system dialogs (save / load slot lists, confirmations) ------------------------------------------------ *
 * The SDK keeps the dialog state (ps3_overlay_*) and the game thread waits inside cellSaveData. Without a renderer
 * the SDK answers every dialog by itself, so ps3_overlay_set_renderer(1) is called once this window exists. The
 * dialog is drawn in a pop-up like the F1 panel (never activated, so the game keeps the keyboard and the pad/keyboard
 * path of the SDK works as usual); mouse clicks are turned into the same results the pad produces. */

constexpr int D_ROW = 1000, D_OK = 1100, D_BACK = 1101, D_YES = 1102, D_NO = 1103, kDlgRows = 8;
static HWND dlg = nullptr;
static std::unique_ptr<SysOverlaySnapshot> dsnap;
static uint64_t dlg_rev = ~0ull, dlg_token = 0;
static int dlg_hover = A_NONE, dlg_top = 0;
static Hit dhits[kDlgRows + 4];
static int ndhits = 0;
static double dlg_scale = 1.0;

static std::string dlg_tr(const char* text)
{
    struct Tr { const char *raw, *pt, *en; };
    static const Tr exact[] = {
        {"Save saved data", "SALVAR JOGO", "SAVE GAME"}, {"Load saved data", "CARREGAR JOGO", "LOAD GAME"},
        {"Delete saved data", "APAGAR SAVE", "DELETE SAVE"}, {"Overwrite saved data", "SOBRESCREVER SAVE", "OVERWRITE SAVE"},
        {"Choose a save slot.", "Escolha um slot de save.", "Choose a save slot."},
        {"There is no saved data.", "Não há saves.", "There is no saved data."},
        {"The existing saved data will be replaced.", "O save existente será substituído.", "The existing saved data will be replaced."},
        {"Your current progress will be saved to this slot.", "Seu progresso será salvo neste slot.", "Your current progress will be saved to this slot."},
        {"This saved data will be deleted.", "Este save será apagado.", "This saved data will be deleted."}};
    for (const Tr& p : exact)
        if (!strcmp(text, p.raw)) return cfg.lang ? p.en : p.pt;
    static const Tr prefixes[] = {{"New saved data: ", "Novo save: ", "New save: "}, {"Overwrite ", "Sobrescrever ", "Overwrite "},
                                  {"Load ", "Carregar ", "Load "}, {"Save ", "Salvar ", "Save "}, {"Delete ", "Apagar ", "Delete "}};
    for (const Tr& p : prefixes) {
        const size_t n = strlen(p.raw);
        if (!strncmp(text, p.raw, n)) return std::string(cfg.lang ? p.en : p.pt) + (text + n);
    }
    return text;
}

struct DlgLayout {
    bool list = false, yesno = false, progress = false, ok_button = false;
    int pw = 0, ph = 0, head_h = 0, rowh = 0, rows = 0, text_w = 0, msg_h = 0, hint_h = 0, foot_h = 0;
    std::wstring msg, hint;
};

static DlgLayout dlg_layout(HDC dc, const SysOverlaySnapshot& sn, double s)
{
    DlgLayout d;
    d.list = (sn.kind == SYS_OVERLAY_LIST || sn.kind == SYS_OVERLAY_EDITOR) && sn.count > 0;
    d.yesno = sn.kind == SYS_OVERLAY_YESNO;
    d.progress = sn.kind == SYS_OVERLAY_PROGRESS;
    d.ok_button = !d.list && !d.progress && !d.yesno && sn.buttons;
    d.rows = d.list ? std::min(sn.count, kDlgRows) : 0;
    d.rowh = (int)(44 * s);
    d.head_h = (int)(68 * s);
    d.pw = (int)(720 * s);
    d.text_w = d.pw - (int)(70 * s);
    std::string m, cur;
    for (const char* c = sn.message; *c; c++) {
        if (*c == '\n') { m += dlg_tr(cur.c_str()) + "\n"; cur.clear(); }
        else cur += *c;
    }
    if (!cur.empty()) m += dlg_tr(cur.c_str());
    d.msg = W(m);
    std::string hint;
    if (d.progress) hint = L("Aguarde…", "Please wait…");
    else if (sn.cancel_disabled)
        hint = std::string(L("Clique ou ", "Click or ")) + key_name(cfg.keys[4]) + L(": confirmar · Setas: mover", ": confirm · Arrows: move");
    else
        hint = std::string(L("Clique ou ", "Click or ")) + key_name(cfg.keys[4]) + L(": confirmar · ", ": confirm · ") + key_name(cfg.keys[5]) +
               L(" ou botão direito: voltar · Setas: mover", " or right click: back · Arrows: move");
    d.hint = W(hint);
    HFONT f = make_font((int)(25 * s)), fs = make_font((int)(19 * s));
    HGDIOBJ old = SelectObject(dc, f);
    RECT r = {0, 0, d.text_w, 0};
    if (!d.msg.empty()) {
        DrawTextW(dc, d.msg.c_str(), (int)d.msg.size(), &r, DT_WORDBREAK | DT_CALCRECT | DT_NOPREFIX);
        d.msg_h = r.bottom + (int)(10 * s);
    }
    SelectObject(dc, fs);
    r = RECT{0, 0, d.text_w, 0};
    DrawTextW(dc, d.hint.c_str(), (int)d.hint.size(), &r, DT_WORDBREAK | DT_CALCRECT | DT_NOPREFIX);
    d.hint_h = r.bottom;
    SelectObject(dc, old);
    DeleteObject(f);
    DeleteObject(fs);
    d.foot_h = (int)(22 * s) + d.hint_h;
    const int body = (d.list ? d.rowh * d.rows + (int)(22 * s) : 0) + d.msg_h + (d.progress ? (int)(40 * s) * std::max(1, sn.progress_count) : 0) +
                     ((d.yesno || d.ok_button) ? (int)(66 * s) : 0) + (int)(24 * s);
    d.ph = d.head_h + body + d.foot_h;
    return d;
}

static void wrapped_outline(HDC dc, RECT rc, const std::wstring& t, COLORREF col, COLORREF ink, int o)
{
    SetTextColor(dc, ink);
    for (int dy = -o; dy <= o; dy++)
        for (int dx = -o; dx <= o; dx++)
            if (dx || dy) {
                RECT q = rc;
                OffsetRect(&q, dx, dy);
                DrawTextW(dc, t.c_str(), (int)t.size(), &q, DT_WORDBREAK | DT_NOPREFIX);
            }
    SetTextColor(dc, col);
    DrawTextW(dc, t.c_str(), (int)t.size(), &rc, DT_WORDBREAK | DT_NOPREFIX);
}

static std::string fit_text(HDC dc, std::string t, int max_w)
{
    if (text_width(dc, t) <= max_w) return t;
    while (t.size() > 1 && text_width(dc, t + "…") > max_w) {
        size_t n = t.size() - 1;
        while (n > 0 && (t[n] & 0xC0) == 0x80) n--; /* keep UTF-8 intact */
        t.resize(n);
    }
    return t + "…";
}

static void paint_dialog(HDC dc, int W_, int H_)
{
    const SysOverlaySnapshot& sn = *dsnap;
    const double s = dlg_scale;
    const COLORREF pink = rgb(255, 89, 166), gold = rgb(255, 214, 77), white = rgb(255, 255, 255), ink = rgb(8, 3, 24), soft = rgb(232, 219, 255);
    const DlgLayout d = dlg_layout(dc, sn, s);
    HFONT fnt = make_font((int)(25 * s)), fsmall = make_font((int)(19 * s)), fbig = make_font((int)(34 * s));
    ndhits = 0;
    auto add_hit = [&](int act, int x, int y, int w, int h) {
        if (ndhits < kDlgRows + 4) dhits[ndhits++] = Hit{act, RECT{x, y, x + w, y + h}};
    };
    gradient(dc, 0, 0, W_, H_, rgb(56, 23, 92), rgb(15, 10, 41));
    fill(dc, 0, 0, W_, (int)(4 * s), pink);
    fill(dc, 0, H_ - (int)(4 * s), W_, (int)(4 * s), pink);
    fill(dc, 0, 0, (int)(4 * s), H_, pink);
    fill(dc, W_ - (int)(4 * s), 0, (int)(4 * s), H_, pink);
    gradient(dc, (int)(4 * s), (int)(4 * s), W_ - (int)(8 * s), d.head_h - (int)(4 * s), rgb(199, 41, 115), rgb(92, 20, 102));
    fill(dc, (int)(4 * s), d.head_h, W_ - (int)(8 * s), (int)(3 * s), gold);
    SelectObject(dc, fbig);
    const std::string title = fit_text(dc, dlg_tr(sn.title), W_ - (int)(120 * s));
    text_outline(dc, (W_ - text_width(dc, title)) / 2, (int)((d.head_h - 34 * s * 1.3) / 2), title, white, ink, (int)(2 * s) + 1);

    SelectObject(dc, fnt);
    SetBkMode(dc, TRANSPARENT);
    int y = d.head_h + (int)(14 * s);
    if (!d.msg.empty()) {
        wrapped_outline(dc, RECT{(int)(35 * s), y, (int)(35 * s) + d.text_w, y + d.msg_h}, d.msg, white, ink, std::max(1, (int)(1 * s)));
        y += d.msg_h;
    }
    if (d.list) {
        const int top = dlg_top;
        y += (int)(6 * s);
        for (int i = 0; i < d.rows; i++) {
            const int idx = top + i, ry = y + d.rowh * i;
            add_hit(D_ROW + i, 0, ry, W_, d.rowh);
            const bool selected = idx == sn.selected, hot = dlg_hover == D_ROW + i;
            if (selected || hot) {
                gradient(dc, (int)(14 * s), ry + (int)(3 * s), W_ - (int)(28 * s), d.rowh - (int)(6 * s),
                         selected ? rgb(255, 89, 166) : rgb(115, 51, 153), selected ? rgb(158, 31, 128) : rgb(77, 31, 115));
                if (selected) fill(dc, (int)(14 * s), ry + (int)(3 * s), (int)(5 * s), d.rowh - (int)(6 * s), gold);
            }
            const std::string label = fit_text(dc, dlg_tr(sn.items[idx].label), W_ - (int)(90 * s));
            text_outline(dc, (int)(38 * s), ry + (int)(6 * s), label, selected ? gold : white, ink, (int)(1 * s) + 1);
        }
        if (sn.count > kDlgRows) {
            const std::string more = std::to_string(sn.selected + 1) + " / " + std::to_string(sn.count);
            SelectObject(dc, fsmall);
            text_outline(dc, W_ - (int)(30 * s) - text_width(dc, more), y + d.rowh * d.rows + (int)(2 * s), more, soft, ink, 1);
            SelectObject(dc, fnt);
        }
        y += d.rowh * d.rows + (int)(16 * s);
    }
    if (d.progress) {
        for (int i = 0; i < std::max(1, sn.progress_count); i++) {
            const int bw = W_ - (int)(80 * s);
            fill(dc, (int)(40 * s), y + (int)(8 * s), bw, (int)(14 * s), rgb(26, 13, 51));
            fill(dc, (int)(40 * s), y + (int)(8 * s), bw * (int)std::min(100u, sn.progress[i]) / 100, (int)(14 * s), rgb(255, 89, 166));
            y += (int)(40 * s);
        }
    }
    auto button = [&](int act, const char* label, int x, int bw, bool selected) {
        const int bh = (int)(46 * s), by = y + (int)(6 * s);
        const bool hot = dlg_hover == act;
        add_hit(act, x, by, bw, bh);
        gradient(dc, x, by, bw, bh, selected || hot ? rgb(255, 89, 166) : rgb(51, 26, 82), selected || hot ? rgb(158, 31, 128) : rgb(26, 13, 51));
        if (selected || act == D_OK) fill(dc, x, by + bh - (int)(4 * s), bw, (int)(3 * s), gold);
        text_outline(dc, x + (bw - text_width(dc, label)) / 2, by + (int)(6 * s), label, selected || act == D_OK ? gold : white, ink, (int)(1 * s) + 1);
    };
    if (d.yesno) {
        const int bw = (int)(170 * s), gap = (int)(24 * s), bx = (W_ - bw * 2 - gap) / 2;
        button(D_YES, L("Sim", "Yes"), bx, bw, sn.selected == 0);
        button(D_NO, L("Não", "No"), bx + bw + gap, bw, sn.selected == 1);
    } else if (d.ok_button) {
        const int bw = (int)(190 * s);
        button(D_OK, "OK", (W_ - bw) / 2, bw, true);
    }
    const int fy = H_ - d.foot_h + (int)(8 * s);
    fill(dc, (int)(30 * s), fy - (int)(6 * s), W_ - (int)(60 * s), (int)(2 * s) + 1, rgb(255, 71, 148));
    SelectObject(dc, fsmall);
    SetTextColor(dc, soft);
    RECT tr = {(int)(35 * s), fy + (int)(6 * s), (int)(35 * s) + d.text_w, H_};
    DrawTextW(dc, d.hint.c_str(), (int)d.hint.size(), &tr, DT_WORDBREAK | DT_NOPREFIX);
    DeleteObject(fnt);
    DeleteObject(fsmall);
    DeleteObject(fbig);
}

static void dlg_activate(int act, int dir)
{
    if (act < 0) return;
    auto snap = std::make_unique<SysOverlaySnapshot>();
    ps3_overlay_snapshot(snap.get());
    if (!snap->active) return;
    const uint64_t token = snap->token;
    auto pulse = [](uint16_t b) { ps3_overlay_input(0); ps3_overlay_input(b); };
    if (act >= D_ROW && act < D_ROW + kDlgRows) {
        const int target = dlg_top + (act - D_ROW);
        if (target < 0 || target >= snap->count) return;
        int cur = snap->selected;
        while (cur < target) { pulse(0x40); cur++; }
        while (cur > target) { pulse(0x10); cur--; }
        ps3_overlay_input(0);
        if (dir > 0) ps3_overlay_finish(token, SYS_OVERLAY_OK);
        else if (!snap->cancel_disabled) ps3_overlay_finish(token, SYS_OVERLAY_BACK);
    } else if (act == D_OK || act == D_YES) {
        ps3_overlay_finish(token, SYS_OVERLAY_OK);
    } else if (act == D_NO) {
        ps3_overlay_finish(token, SYS_OVERLAY_NO);
    } else if (act == D_BACK) {
        if (!snap->cancel_disabled) ps3_overlay_finish(token, SYS_OVERLAY_BACK);
    }
}

static int dlg_hit(int x, int y)
{
    for (int i = 0; i < ndhits; i++)
        if (x >= dhits[i].r.left && x < dhits[i].r.right && y >= dhits[i].r.top && y < dhits[i].r.bottom) return dhits[i].act;
    return A_NONE;
}

static void dlg_tick(HWND h)
{
    if (!dsnap) dsnap = std::make_unique<SysOverlaySnapshot>();
    ps3_overlay_snapshot(dsnap.get());
    const SysOverlaySnapshot& sn = *dsnap;
    if (!sn.active || !game || IsIconic(game) || !IsWindowVisible(game)) {
        if (IsWindowVisible(h)) ShowWindow(h, SW_HIDE);
        dlg_rev = ~0ull;
        dlg_hover = A_NONE;
        return;
    }
    if (sn.revision == dlg_rev && sn.token == dlg_token && sn.kind != SYS_OVERLAY_PROGRESS && IsWindowVisible(h)) return;
    dlg_rev = sn.revision;
    dlg_token = sn.token;
    if (is_open) close_panel();
    RECT client;
    GetClientRect(game, &client);
    dlg_scale = client.bottom / 720.0;
    if (dlg_scale < 0.8) dlg_scale = 0.8;
    if (dlg_scale > 2.0) dlg_scale = 2.0;
    if (sn.count > kDlgRows) dlg_top = std::clamp(sn.selected - kDlgRows / 2, 0, std::max(0, sn.count - kDlgRows));
    else dlg_top = 0;
    HDC dc = GetDC(h);
    const DlgLayout d = dlg_layout(dc, sn, dlg_scale);
    ReleaseDC(h, dc);
    const int pw = std::min(d.pw, (int)client.right - 20), ph = std::min(d.ph, (int)client.bottom - 10);
    POINT o = {0, 0};
    ClientToScreen(game, &o);
    SetWindowPos(h, HWND_TOP, o.x + (client.right - pw) / 2, o.y + (client.bottom - ph) / 2, pw, ph, SWP_NOACTIVATE | SWP_SHOWWINDOW);
    InvalidateRect(h, nullptr, FALSE);
}

static LRESULT CALLBACK dlg_proc(HWND h, UINT m, WPARAM w, LPARAM l)
{
    switch (m) {
    case WM_ERASEBKGND: return 1;
    case WM_MOUSEACTIVATE: return MA_NOACTIVATE;
    case WM_TIMER: dlg_tick(h); return 0;
    case WM_PAINT: {
        PAINTSTRUCT ps;
        HDC dc = BeginPaint(h, &ps);
        RECT cr;
        GetClientRect(h, &cr);
        if (dsnap && dsnap->active) {
            HDC mem = CreateCompatibleDC(dc);
            HBITMAP bmp = CreateCompatibleBitmap(dc, cr.right, cr.bottom);
            HGDIOBJ old = SelectObject(mem, bmp);
            paint_dialog(mem, cr.right, cr.bottom);
            BitBlt(dc, 0, 0, cr.right, cr.bottom, mem, 0, 0, SRCCOPY);
            SelectObject(mem, old);
            DeleteObject(bmp);
            DeleteDC(mem);
        }
        EndPaint(h, &ps);
        return 0;
    }
    case WM_MOUSEMOVE: {
        const int hit = dlg_hit((short)LOWORD(l), (short)HIWORD(l));
        if (hit != dlg_hover) { dlg_hover = hit; InvalidateRect(h, nullptr, FALSE); }
        return 0;
    }
    case WM_LBUTTONDOWN:
        dlg_activate(dlg_hit((short)LOWORD(l), (short)HIWORD(l)), 1);
        return 0;
    case WM_RBUTTONDOWN: {
        const int hit = dlg_hit((short)LOWORD(l), (short)HIWORD(l));
        dlg_activate(hit >= D_ROW && hit < D_ROW + kDlgRows ? hit : D_BACK, -1);
        return 0;
    }
    case WM_MOUSEWHEEL: {
        auto snap = std::make_unique<SysOverlaySnapshot>();
        ps3_overlay_snapshot(snap.get());
        if (snap->active && snap->kind == SYS_OVERLAY_LIST && snap->count) {
            ps3_overlay_input(0);
            ps3_overlay_input((short)HIWORD(w) > 0 ? 0x10 : 0x40);
            ps3_overlay_input(0);
        }
        return 0;
    }
    }
    return DefWindowProcW(h, m, w, l);
}

static void ensure_dialog_window()
{
    if (dlg || !game) return;
    WNDCLASSEXW wc = {sizeof(wc)};
    wc.lpfnWndProc = dlg_proc;
    wc.hInstance = GetModuleHandleW(nullptr);
    wc.hCursor = LoadCursor(nullptr, IDC_ARROW);
    wc.lpszClassName = L"d2_system_dialog";
    RegisterClassExW(&wc);
    dlg = CreateWindowExW(WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, L"d2_system_dialog", L"Disgaea D2", WS_POPUP, 0, 0, 100, 100, game, nullptr,
                          GetModuleHandleW(nullptr), nullptr);
    if (!dlg) return;
    SetLayeredWindowAttributes(dlg, 0, 245, LWA_ALPHA);
    dsnap = std::make_unique<SysOverlaySnapshot>();
    SetTimer(dlg, 1, 50, nullptr);
    ps3_overlay_set_renderer(1); /* from now on the dialogs wait for the player */
}

/* ---- screenshot confirmation ---------------------------------------------------------------------------- */

static HWND toast = nullptr;
static unsigned toast_seen = 0;

/* Notices (screenshot saved, controller plugged/unplugged) slide up from the bottom-right corner, Steam style, in the
 * panel's colours. The window is anchored on the game window's bottom edge and grows upwards, so the card appears to rise
 * from below the edge; it holds for a moment and slides back down. */
struct Notice { std::string title, text; int kind; }; // kind: 0 screenshot, 1 controller connected, 2 controller disconnected
static std::vector<Notice> toast_queue;
static bool toast_active = false;
static Notice toast_cur;
static ULONGLONG toast_t0 = 0;
constexpr ULONGLONG kToastIn = 320, kToastHold = 3800, kToastOut = 320;

static void push_notice(const std::string& title, const std::string& text, int kind)
{
    if (toast_queue.size() < 6) toast_queue.push_back(Notice{title, text, kind});
}

/* Controller hot-plug notice: XInput is polled from the toast timer (no extra link dependency). */
typedef DWORD(WINAPI* XInputGetStateFn)(DWORD, void*);
static void poll_controllers()
{
    static XInputGetStateFn get = nullptr;
    static bool tried = false, primed = false;
    static unsigned mask = 0;
    static ULONGLONG next = 0;
    if (GetTickCount64() < next) return;
    next = GetTickCount64() + 500;
    if (!tried) {
        tried = true;
        for (const wchar_t* dll : {L"xinput1_4.dll", L"xinput1_3.dll", L"xinput9_1_0.dll"})
            if (HMODULE m = LoadLibraryW(dll)) { get = (XInputGetStateFn)GetProcAddress(m, "XInputGetState"); if (get) break; }
    }
    if (!get) return;
    unsigned now = 0;
    char state[32];
    for (DWORD i = 0; i < 4; i++) if (get(i, state) == ERROR_SUCCESS) now |= 1u << i;
    if (!primed) { primed = true; mask = now; return; }
    if (now == mask) return;
    const unsigned added = now & ~mask, removed = mask & ~now;
    mask = now;
    for (int i = 0; i < 4; i++) {
        const std::string who = std::string(L("Jogador ", "Player ")) + std::to_string(i + 1);
        if (added & (1u << i)) push_notice(L("Controle conectado", "Controller connected"), who, 1);
        else if (removed & (1u << i)) push_notice(L("Controle desconectado", "Controller disconnected"), who, 2);
    }
}

static void native_page_tick();
static void use_device(Device d);

/* F1 and Start+Select: the panel where the game has no pages of its own, or a reminder of where the options are. */
static void open_options()
{
    if (!d2_native_options_available()) { open_panel(); return; }
    if (d2_native_page_open()) return;
    for (const Notice& n : toast_queue) if (n.kind == 3) return;
    if (toast_active && toast_cur.kind == 3) return;
    push_notice(L("As opções ficam no jogo", "Options are in the game"), L("Menu do jogo › Settings › □", "Game menu › Settings › □"), 3);
}

/* Controller access to the menu: Start + Select opens/closes it; with it open the D-pad moves, left/right change a value,
 * A selects, B closes and LB/RB switch tabs. Polled from the toast timer (16 ms); XInput is loaded at run time like above. */
static void pad_menu_poll()
{
    static XInputGetStateFn get = nullptr;
    static bool tried = false;
    static WORD prev = 0;
    static ULONGLONG repeat_at = 0;
    if (!tried) {
        tried = true;
        for (const wchar_t* dll : {L"xinput1_4.dll", L"xinput1_3.dll", L"xinput9_1_0.dll"})
            if (HMODULE m = LoadLibraryW(dll)) { get = (XInputGetStateFn)GetProcAddress(m, "XInputGetState"); if (get) break; }
    }
    if (!get) return;
    WORD buttons = 0;
    bool connected = false, moved = false;
    for (DWORD i = 0; i < 4; i++) {
        char state[32] = {};
        WORD b = 0;
        if (get(i, state) != ERROR_SUCCESS) continue;
        connected = true;
        memcpy(&b, state + 4, sizeof b);
        buttons |= b;
        short stick[4];
        memcpy(stick, state + 8, sizeof stick);
        for (short v : stick) if (v > 16000 || v < -16000) moved = true;
        if ((unsigned char)state[6] > 60 || (unsigned char)state[7] > 60) moved = true;
    }
    static bool first = true;
    if (first) { first = false; if (!connected) use_device(DEV_KEYS); }
    if (buttons || moved) use_device(DEV_PAD);
    constexpr WORD kUp = 0x0001, kDown = 0x0002, kLeft = 0x0004, kRight = 0x0008, kStart = 0x0010, kBack = 0x0020, kLb = 0x0100, kRb = 0x0200, kA = 0x1000, kB = 0x2000;
    const WORD pressed = (WORD)(buttons & ~prev);
    const bool combo = (buttons & (kStart | kBack)) == (kStart | kBack) && (prev & (kStart | kBack)) != (kStart | kBack);
    prev = buttons;
    if (!game || IsIconic(game)) return;
    if (combo) {
        if (dlg && IsWindowVisible(dlg)) return;   // a save/load dialog owns the pad
        if (is_open) close_panel(); else open_options();
        return;
    }
    if (!is_open || listening >= 0) return;
    const ULONGLONG now = GetTickCount64();
    const WORD dirs = (WORD)(kUp | kDown | kLeft | kRight);
    WORD moves = (WORD)(pressed & dirs);
    if (moves) repeat_at = now + 400;
    else if ((buttons & dirs) && now >= repeat_at) { moves = (WORD)(buttons & dirs); repeat_at = now + 110; }
    int nav[kMaxHits], nnav = 0;
    for (int i = 0; i < nhits; i++)
        if (!(hits[i].act >= A_TAB0 && hits[i].act < A_TAB0 + kTabs) && nnav < kMaxHits) nav[nnav++] = hits[i].act;
    int at = -1;
    for (int i = 0; i < nnav; i++) if (nav[i] == hover) at = i;
    if (moves & (kUp | kDown) && nnav > 0) {
        at = at < 0 ? 0 : (at + ((moves & kDown) ? 1 : nnav - 1)) % nnav;
        hover = nav[at];
        panel_redraw();
    } else if ((moves & (kLeft | kRight)) && at >= 0 && hover != A_CLOSE) {
        activate(hover, (moves & kRight) ? 1 : -1);
    }
    if ((pressed & kA) && hover != A_NONE) {
        if (hover == A_CLOSE) close_panel(); else activate(hover, 1);
    } else if (pressed & kB) {
        close_panel();
    } else if (pressed & (kLb | kRb)) {
        activate(A_TAB0 + (page + ((pressed & kRb) ? 1 : kTabs - 1)) % kTabs, 1);
    }
}

static void mouse_tick();
static void trophy_card_tick();
static double ease_out(double t) { t = t < 0 ? 0 : t > 1 ? 1 : t; return 1.0 - (1.0 - t) * (1.0 - t) * (1.0 - t); }

static double toast_scale()
{
    RECT client = {0, 0, 1280, 720};
    if (game) GetClientRect(game, &client);
    double s = client.bottom / 720.0 * 0.7;
    return s < 0.8 ? 0.8 : s > 2.1 ? 2.1 : s;
}

static LRESULT CALLBACK toast_proc(HWND h, UINT m, WPARAM w, LPARAM l)
{
    switch (m) {
    case WM_ERASEBKGND: return 1;
    case WM_NCHITTEST: return HTTRANSPARENT;
    case WM_TIMER: {
        char path[520] = {};
        poll_controllers();
        pad_menu_poll();
        native_page_tick();
        trophy_card_tick();
        mouse_tick();
        const unsigned n = d2_screenshot_last(path, sizeof path);
        if (n != toast_seen) {
            toast_seen = n;
            const char* base = strrchr(path, '\\');
            push_notice(L("Captura salva", "Screenshot saved"), base ? base + 1 : path, 0);
        }
        const ULONGLONG now = GetTickCount64();
        if (!toast_active && !toast_queue.empty()) {
            toast_cur = toast_queue.front();
            toast_queue.erase(toast_queue.begin());
            toast_active = true;
            toast_t0 = now;
        }
        if (!toast_active || !game || !IsWindowVisible(game) || IsIconic(game)) {
            if (IsWindowVisible(h)) ShowWindow(h, SW_HIDE);
            if (toast_active && (!game || !IsWindowVisible(game) || IsIconic(game))) toast_active = false;
            return 0;
        }
        const ULONGLONG elapsed = now - toast_t0, total = kToastIn + kToastHold + kToastOut;
        if (elapsed >= total) { toast_active = false; ShowWindow(h, SW_HIDE); return 0; }
        double p = 1.0;
        if (elapsed < kToastIn) p = ease_out((double)elapsed / kToastIn);
        else if (elapsed > total - kToastOut) p = 1.0 - ease_out((double)(elapsed - (total - kToastOut)) / kToastOut);
        const double s = toast_scale();
        RECT client;
        GetClientRect(game, &client);
        const int cw = (int)((toast_cur.kind == 3 ? 300 : 250) * s), ch = (int)(56 * s), margin = (int)(12 * s);
        const int shown = (int)((ch + margin) * p); // how far the card has risen above the bottom edge
        if (shown <= 0) { ShowWindow(h, SW_HIDE); return 0; }
        POINT o = {0, 0};
        ClientToScreen(game, &o);
        const int width = std::min(cw, (int)client.right - 2 * margin);
        SetWindowPos(h, HWND_TOP, o.x + client.right - width - margin, o.y + client.bottom - shown, width, shown, SWP_NOACTIVATE | SWP_SHOWWINDOW);
        InvalidateRect(h, nullptr, FALSE);
        return 0;
    }
    case WM_PAINT: {
        PAINTSTRUCT ps;
        HDC dc = BeginPaint(h, &ps);
        RECT r;
        GetClientRect(h, &r);
        fill(dc, 0, 0, r.right, r.bottom, RGB(255, 0, 255)); // colour key: the strip below the card stays see-through
        const double s = toast_scale();
        const int cw = r.right, ch = (int)(56 * s), bw = ch;
        const COLORREF gold = rgb(255, 214, 77), ink = rgb(8, 3, 24), soft = rgb(232, 219, 255), pink = rgb(255, 71, 148);
        gradient(dc, 0, 0, cw, ch, rgb(56, 23, 92), rgb(15, 10, 41));
        const int bd = std::max(2, (int)(2 * s));
        fill(dc, 0, 0, cw, bd, pink); fill(dc, 0, ch - bd, cw, bd, pink); fill(dc, 0, 0, bd, ch, pink); fill(dc, cw - bd, 0, bd, ch, pink);
        gradient(dc, bd, bd, bw - bd, ch - 2 * bd, toast_cur.kind == 2 ? rgb(120, 60, 130) : rgb(199, 41, 115), toast_cur.kind == 2 ? rgb(50, 25, 80) : rgb(92, 20, 102));
        // Icon: a monochrome emoji glyph.
        HFONT icon = CreateFontW(-(int)(ch * 0.46), 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, ANTIALIASED_QUALITY,
                                 DEFAULT_PITCH | FF_DONTCARE, L"Segoe UI Emoji");
        HGDIOBJ old = SelectObject(dc, icon);
        SetBkMode(dc, TRANSPARENT);
        const wchar_t* glyph = toast_cur.kind == 0 ? L"\xD83D\xDCF7" : L"\xD83C\xDFAE";
        SIZE gz = {0, 0};
        GetTextExtentPoint32W(dc, glyph, 2, &gz);
        SetTextColor(dc, toast_cur.kind == 2 ? rgb(190, 175, 215) : gold);
        TextOutW(dc, bd + (bw - bd - gz.cx) / 2, (ch - gz.cy) / 2, glyph, 2);
        SelectObject(dc, old);
        DeleteObject(icon);
        // Title and text.
        const int tx = bw + (int)(10 * s), room = cw - tx - (int)(8 * s);
        HFONT tfont = make_font((int)(17 * s)), bfont = make_font((int)(13 * s));
        SelectObject(dc, tfont);
        text_outline(dc, tx, (int)(8 * s), toast_cur.title, gold, ink, (int)(1 * s) + 1);
        SelectObject(dc, bfont);
        std::string line = toast_cur.text;
        if (text_width(dc, line) > room) { // shorten (never loops: the text only ever gets shorter)
            std::string cut = line;
            while (cut.size() > 1) {
                cut.pop_back();
                while (cut.size() > 1 && ((unsigned char)cut.back() & 0xC0) == 0x80) cut.pop_back(); // do not split a UTF-8 character
                if (text_width(dc, cut + "…") <= room) break;
            }
            line = cut + "…";
        }
        text_outline(dc, tx, (int)(31 * s), line, soft, ink, 1);
        SelectObject(dc, old);
        DeleteObject(tfont);
        DeleteObject(bfont);
        EndPaint(h, &ps);
        return 0;
    }
    }
    return DefWindowProcW(h, m, w, l);
}

static void ensure_toast_window()
{
    if (toast || !game) return;
    WNDCLASSEXW wc = {sizeof(wc)};
    wc.lpfnWndProc = toast_proc;
    wc.hInstance = GetModuleHandleW(nullptr);
    wc.lpszClassName = L"d2_toast";
    RegisterClassExW(&wc);
    toast = CreateWindowExW(WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, L"d2_toast", L"", WS_POPUP, 0, 0, 100, 44, game, nullptr,
                            GetModuleHandleW(nullptr), nullptr);
    if (!toast) return;
    SetLayeredWindowAttributes(toast, RGB(255, 0, 255), 0, LWA_COLORKEY);
    SetTimer(toast, 1, 16, nullptr);
}

/* ---- the page inside the game's options screen, and the mouse ------------------------------------------------ */

/* The game's font: no accents without the translation, and full-width punctuation. */
static const char* N(const char* pt, const char* en) { return d2_menu_text_active() ? pt : en; }

enum NativeTab { T_SCREEN, T_IMAGE, T_CONTROLS, T_SYSTEM, T_CHEATS, T_UNIT, T_TROPHIES, T_COUNT };
static int native_tab = T_SCREEN;
static int native_acts[D2_NATIVE_ROWS];
static ULONGLONG listen_until = 0;
static std::vector<D2TrophyEntry> trophies;

static void trophies_refresh()
{
    const char* trp = getenv("D2_TROPHY_TRP");
    const char* data = getenv("PS3_GAMEDATA_ROOT");
    trophies = d2_trophy_list_read(trp ? trp : "", (data && *data ? std::string(data) : std::string("gamedata")) + "/trophies");
}

/* The game draws a string byte by byte: ASCII punctuation that its texts never use goes in as full width. */
static std::string game_text(const std::string& s, size_t most)
{
    // Latin-1 letters 0xC0..0xFF, for the original font, which has no accents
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

static void native_fill(D2NativePage& p)
{
    static const char* const names[T_COUNT][2] = {{"Tela", "Display"}, {"Imagem", "Image"}, {"Controles", "Controls"}, {"Sistema", "System"},
                                                  {"Trapaças", "Cheats"}, {"Personagem", "Character"}, {"Troféus", "Trophies"}};
    p.id = native_tab;
    p.count = 0;
    p.modal = listening >= 0;
    snprintf(p.title, sizeof p.title, "%s", N(names[native_tab][0], names[native_tab][1]));
    p.extra[0] = 0;
    auto add = [&](int act, const std::string& label, const std::string& value, const std::string& help, bool enabled = true, bool adjust = true, bool repeat = false) {
        if (p.count >= D2_NATIVE_ROWS) return;
        native_acts[p.count] = act;
        D2NativeRow& row = p.rows[p.count++];
        snprintf(row.label, sizeof row.label, "%s", label.c_str());
        snprintf(row.value, sizeof row.value, "%s", value.c_str());
        snprintf(row.help, sizeof row.help, "%s", help.c_str());
        row.enabled = enabled;
        row.adjust = adjust;
        row.repeat = repeat;
    };
    auto run = [&](int act, const char* label, const char* help, bool enabled = true) { add(act, label, "", help, enabled, false); };
    auto on = [&](bool v) { return std::string(v ? N("Ligado", "On") : N("Desligado", "Off")); };
    auto size = [](unsigned w, unsigned h) { return std::to_string(w) + " x " + std::to_string(h); };
    const char* const levels[4] = {N("Desligado", "Off"), N("Leve", "Low"), N("Médio", "Medium"), N("Forte", "Strong")};
    const char* later = N("Vale depois de reiniciar o jogo．", "Applies after restarting the game．");
    auto restart = [&] {
        if (!restart_pending) return;
        run(A_RESTART, GetTickCount64() < restart_armed_until ? N("Aperte de novo para reiniciar", "Press again to restart") : N("Reiniciar Agora", "Restart Now"),
            N("O que não foi salvo no jogo se perde．", "Anything not saved in the game is lost．"));
    };
    switch (native_tab) {
    case T_SCREEN:
        add(A_MODE, N("Modo de Tela", "Display Mode"), cfg.fullscreen ? N("Tela Cheia", "Full Screen") : N("Janela", "Windowed"),
            N("Janela ou tela cheia sem bordas． F11 também troca．", "Window or borderless full screen． F11 also switches．"));
        add(A_WINSIZE, N("Tamanho da Janela", "Window Size"), cfg.fullscreen ? "－" : size(cfg.width, cfg.height),
            N("Tamanho da janela do jogo．", "Size of the game window．"), !cfg.fullscreen);
        add(A_OUTRES, N("Resolução", "Resolution"), size(effective_out_w(), effective_out_h()), later);
        add(A_SCALE, N("Resolução Interna", "Internal Resolution"), std::to_string(effective_pct()) + "％", later);
        {
            const int up = effective_upscaler();
            add(A_UPSCALER, N("Ampliação", "Upscaler"), up == 1 ? "FSR 1" : up == 2 ? N("Pixel Perfeito", "Pixel Perfect") : "Normal", later);
        }
        {
            const char* const fits[3] = {N("Ajustar", "Fit"), N("Esticar", "Stretch"), N("Preencher", "Fill")};
            add(A_FIT, "Picture Fit", fits[cfg.picture_fit % 3u],
                N("Ajustar proporção 16：9， esticar ou preencher (16：10 ／ 21：9)．", "Fit 16：9， stretch or fill (great for 16：10 ／ 21：9)．"));
        }
        add(A_VSYNC, "VSync", on(cfg.vsync), later);
        {
            char cap_txt[24];
            if (cfg.fps_cap == 0) snprintf(cap_txt, sizeof cap_txt, "%s", N("Tela", "Display"));
            else snprintf(cap_txt, sizeof cap_txt, "%u FPS", cfg.fps_cap);
            add(A_FPSCAP, N("Trava de FPS", "Frame Limit"), cap_txt,
                N("Limita FPS em 30， 60， 120 ou taxa da tela．", "Caps FPS at 30， 60， 120 or display rate．"));
        }
        add(A_HDR, "HDR", levels[cfg.hdr],
            cfg.hdr && d2_graphics_hdr_enabled() && !d2_graphics_hdr_display()
                ? N("O HDR está desligado no Windows para este monitor．", "HDR is off in Windows for this monitor．")
                : N("Precisa de monitor HDR． Ligar ou desligar pede reinício．", "Needs an HDR monitor． Turning it on or off needs a restart．"));
        run(A_RESET, N("Restaurar Padrões", "Restore Defaults"), N("Volta tela e resolução ao padrão．", "Display and resolution back to default．"));
        restart();
        break;
    case T_IMAGE:
        add(A_AA, N("Suavização", "Antialiasing"), on(cfg.aa != 0), N("Suaviza as bordas da imagem．", "Smooths the edges of the image．"));
        add(A_SHARPEN, N("Nitidez", "Sharpness"), levels[cfg.sharpen], N("Realça os detalhes．", "Brings out details．"));
        add(A_VIVID, N("Cores Vivas", "Vivid Colors"), levels[cfg.vivid], N("Mais cor e contraste．", "More color and contrast．"));
        add(A_OUTLINE, N("Contorno nos Personagens", "Character Outline"), levels[cfg.outline], N("Linha escura em volta dos personagens．", "Dark line around the characters．"));
        add(A_VIGNETTE, N("Vinheta", "Vignette"), levels[cfg.vignette], N("Escurece os cantos da tela．", "Darkens the corners of the screen．"));
        add(A_SCAN, "Scanlines", levels[cfg.scanlines], N("Linhas de TV antiga．", "Lines of an old TV．"));
        add(A_MASK, N("Máscara CRT", "CRT Mask"), levels[cfg.crt_mask], N("Grade de cor de TV antiga．", "Color grid of an old TV．"));
        run(A_RESET, N("Restaurar Padrões", "Restore Defaults"), N("Volta à imagem original．", "Back to the original image．"));
        restart();
        break;
    case T_CONTROLS: {
        const char* const icons[4] = {"Auto", "PlayStation", "Xbox", N("Teclado", "Keyboard")};
        add(A_MOUSE, "Mouse", on(cfg.mouse), N("Esquerdo confirma， direito volta， roda sobe e desce．", "Left confirms， right goes back， wheel moves up and down．"));
        add(A_BUTTONS, N("Ícones dos Botões", "Button Icons"), icons[cfg.buttons], N("Auto segue o que você está usando．", "Auto follows the device in use．"));
        const char* const keys[kKeys] = {N("Cima", "Up"), N("Baixo", "Down"), N("Esquerda", "Left"), N("Direita", "Right"), "Cross", "Circle", "Square", "Triangle",
                                         "L1", "R1", "L2", "R2", "START", "SELECT", N("Captura de Tela", "Screenshot")};
        const bool translated = d2_menu_text_active() != 0;
        static const char* const shapes[4] = {"Cruz", "Círculo", "Quadrado", "Triângulo"};
        for (int i = 0; i < kKeys; i++)
            add(A_KEY0 + i, std::string(N("Tecla： ", "Key： ")) + (translated && i >= 4 && i < 8 ? shapes[i - 4] : keys[i]),
                listening == i ? N("Aperte uma tecla", "Press a key") : game_text(key_name(cfg.keys[i]), 40),
                N("Confirme e aperte a nova tecla． Esc cancela．", "Confirm and press the new key． Esc cancels．"), true, false);
        run(A_KEYS_RESET, N("Restaurar Teclas", "Restore Keys"), N("Volta às teclas padrão．", "Back to the default keys．"));
        break;
    }
    case T_SYSTEM: {
        const char* const fps[3] = {N("Desligado", "Off"), N("Simples", "Simple"), N("Detalhado", "Detailed")};
        const char* const corner[4] = {N("Esquerda em cima", "Top left"), N("Direita em cima", "Top right"), N("Esquerda embaixo", "Bottom left"), N("Direita embaixo", "Bottom right")};
        add(A_FPS, N("Mostrar FPS", "Show FPS"), fps[cfg.show_fps], N("Detalhado mostra também o tempo de cada quadro．", "Detailed also shows the time of each frame．"));
        add(A_FPS_POS, N("Posição do FPS", "FPS Position"), corner[cfg.fps_pos], N("Canto da tela onde ele aparece．", "Corner of the screen where it shows．"), cfg.show_fps != 0);
        add(A_PAUSE, N("Pausar em Segundo Plano", "Pause in Background"), on(cfg.pause_focus != 0), N("Pausa ao trocar de janela．", "Pauses when you switch windows．"));
        add(A_LANG, N("Idioma dos Avisos", "Notice Language"), cfg.lang ? "English" : N("Português", "Portugues"), N("Avisos do port e telas de save．", "Notices of the port and save screens．"));
        run(A_QUIT, quit_armed() ? N("Aperte de novo para sair", "Press again to quit") : N("Sair do Jogo", "Quit Game"),
            quit_armed() ? N("O que não foi salvo no jogo se perde．", "Anything not saved in the game is lost．")
                         : N("Fecha o jogo． Espera um save em andamento terminar．", "Closes the game． Waits for a save in progress．"));
        break;
    }
    case T_CHEATS:
    case T_UNIT: {
        cheats_refresh();
        const bool ok = csnap_ok && csnap.ready;
        snprintf(p.extra, sizeof p.extra, "%s %u", N("Passo", "Step"), edit_step);
        const char* load = N("Carregue um save para editar．", "Load a save to edit．");
        const char* hold = N("Segure para ir mais rápido．", "Hold to go faster．");
        if (native_tab == T_CHEATS) {
            auto flag = [&](int i, const char* label, int v, const char* help) { add(A_CH_TOG0 + i, label, ok ? on(v != 0) : "－", ok ? help : load, ok); };
            flag(0, N("HP Infinito", "Infinite HP"), csnap.hp_lock, N("Seu grupo não perde HP．", "Your party loses no HP．"));
            flag(1, N("SP Infinito", "Infinite SP"), csnap.sp_lock, N("Golpes sem custo de SP．", "Skills cost no SP．"));
            flag(2, N("Dano Máximo", "Max Damage"), csnap.one_hit, N("Um golpe derrota o inimigo．", "One hit defeats the enemy．"));
            flag(3, N("Loja Grátis", "Free Shop"), csnap.free_shop, N("Compras sem gastar HL．", "Buy without spending HL．"));
            add(A_CH_EXP, N("Multiplicador de EXP", "EXP Multiplier"), ok ? "x" + std::to_string(csnap.exp_multiplier ? csnap.exp_multiplier : 1u) : "－", ok ? N("EXP ganha em batalha．", "EXP earned in battle．") : load, ok);
            for (unsigned i = 0; i < gcount && i < 9; i++)
                add(A_CH_GEN0 + (int)i, game_text(d2_menu_text_active() ? tr_label(gfields[i].label) : gfields[i].label, 90), ok ? std::to_string(csnap.general[i]) : "－", ok ? hold : load, ok, true, true);
            add(A_CH_LOCK, N("Bloquear Troféus", "Block Trophies"), on(cfg.trophy_lock != 0), N("Não grava troféus depois de usar trapaças．", "Records no trophies after cheating．"));
            run(A_CH_OFF, N("Desligar Todas", "Turn All Off"), ok ? "" : load, ok);
            run(A_CH_PRESET, N("Carregar Predefinição", "Load Preset"), ok ? "" : load, ok);
            run(A_CH_SAVE, N("Salvar Predefinição", "Save Preset"), ok ? "" : load, ok);
        } else {
            if (cunit >= (int)csnap.party_count) cunit = 0;
            const bool some = csnap_ok && csnap.party_count > 0, have = ok && some && csnap.unit == cunit;
            add(A_CH_UNIT, N("Personagem", "Character"), some ? game_text(csnap.party[cunit].name, 40) + "  Lv" + std::to_string(csnap.party[cunit].level) : "－", some ? "" : load, some);
            for (unsigned i = 0; i < ccount; i++)
                add(A_CH_ANY0 + (int)i, game_text(d2_menu_text_active() ? tr_label(cfields[i].label) : cfields[i].label, 90), have ? std::to_string(csnap.character[i]) : "－", have ? hold : load, have, true, true);
        }
        break;
    }
    case T_TROPHIES: {
        const long earned = (long)std::count_if(trophies.begin(), trophies.end(), [](const D2TrophyEntry& e) { return e.earned; });
        snprintf(p.title, sizeof p.title, "%s  %ld／%zu  %d％", N("Troféus", "Trophies"), earned, trophies.size(), d2_trophy_percent(trophies));
        for (const D2TrophyEntry& e : trophies) {
            const char* grade = e.grade == 'P' ? N("Platina", "Platinum") : e.grade == 'G' ? N("Ouro", "Gold") : e.grade == 'S' ? N("Prata", "Silver") : N("Bronze", "Bronze");
            // nearly every trophy of the game is marked as hidden: a list that hides them would say nothing
            const std::string name = e.name.empty() ? std::string(N("Troféu ", "Trophy ")) + std::to_string(e.id) : game_text(e.name, 90);
            add(A_NONE, (e.earned ? "★ " : "☆ ") + name, grade,
                game_text(e.detail.substr(0, e.detail.find('\n')), 190), false, false);
        }
        break;
    }
    }
}

static void native_open_tab(int tab)
{
    native_tab = (tab + T_COUNT) % T_COUNT;
    listening = -1;
    if (native_tab == T_UNIT) { cheats_refresh(); d2_cheats_select_unit(cunit); }
    if (native_tab == T_TROPHIES) trophies_refresh();
}

static void native_page_tick()
{
    D2NativeAction a;
    while (d2_native_take_action(&a)) {
        if (a.kind == D2_NATIVE_TAB) { native_open_tab(native_tab + a.dir); continue; }
        if (a.page != native_tab) continue;   // chosen on a page that is no longer there
        if (a.kind == D2_NATIVE_EXTRA) { edit_step = edit_step >= 100 ? 1 : edit_step * 10; continue; }
        const int act = a.row >= 0 && a.row < D2_NATIVE_ROWS ? native_acts[a.row] : A_NONE;
        if (act == A_NONE) continue;
        page = native_tab == T_IMAGE ? 1 : 0;   // which defaults A_RESET restores
        activate(act, a.dir);
        if (listening >= 0) listen_until = GetTickCount64() + 8000;
    }
    if (listening >= 0 && !is_open && GetTickCount64() > listen_until) listening = -1;
    static bool was_open = false;
    const bool now_open = d2_native_page_open() != 0;
    if (now_open && !was_open) native_open_tab(native_tab);
    if (!now_open && was_open) { listening = -1; restart_armed_until = quit_armed_until = 0; }
    was_open = now_open;
    if (!now_open) return;
    static D2NativePage shown;
    native_fill(shown);
    d2_native_publish(&shown);
}

/* ---- picture of the chosen trophy ------------------------------------------------------------------------------ */

static HWND card_wnd = nullptr;

static d2card::Card trophy_card(const D2TrophyEntry& e)
{
    d2card::Card c;
    const long done = (long)std::count_if(trophies.begin(), trophies.end(), [](const D2TrophyEntry& t) { return t.earned; });
    const char* grade = e.grade == 'P' ? N("Platina", "Platinum") : e.grade == 'G' ? N("Ouro", "Gold") : e.grade == 'S' ? N("Prata", "Silver") : N("Bronze", "Bronze");
    c.name = W(e.name.empty() ? std::string(N("Troféu ", "Trophy ")) + std::to_string(e.id) : e.name);
    c.meta = W(std::string(e.earned ? "★ " : "☆ ") + grade + "  •  " + (e.earned ? N("Conquistado", "Earned") : N("Bloqueado", "Locked")));
    c.detail = W(e.detail);
    std::replace(c.detail.begin(), c.detail.end(), L'\n', L' ');
    c.percent = d2_trophy_percent(trophies);
    c.progress = W(std::to_string(done) + " / " + std::to_string(trophies.size()) + "  •  " + std::to_string(c.percent) + "%");
    c.earned = e.earned;
    if (e.earned) c.meta_color = e.grade == 'P' ? 0xD9E6F5 : e.grade == 'G' ? 0xF0C35E : e.grade == 'S' ? 0xBFC8D6 : 0xCD8F5A;
    return c;
}

/* Shown only on the Trophies page, and only when the trophy has a picture in the player's TROPHY.TRP. */
static void trophy_card_tick()
{
    static int drawn_id = -1, drawn_w = 0, drawn_h = 0;
    static bool drawn_earned = false, drawn_pt = false, usable = false;
    static ULONGLONG since = 0;
    const ULONGLONG now = GetTickCount64();
    const bool page_shown = game && IsWindowVisible(game) && !IsIconic(game) && !is_open && !(dlg && IsWindowVisible(dlg)) && d2_native_page_open() && native_tab == T_TROPHIES;
    if (!page_shown) {
        since = 0;
        drawn_id = -1;
        if (card_wnd && IsWindowVisible(card_wnd)) ShowWindow(card_wnd, SW_HIDE);
        return;
    }
    if (!since) since = now;
    const int at = d2_native_cursor();
    if (now - since < 60 || at < 0 || at >= (int)trophies.size()) return;   // the line is still the one of the page before
    const D2TrophyEntry& e = trophies[(size_t)at];
    RECT client;
    GetClientRect(game, &client);
    double x, y, sx, sy;
    d2card::place(client.right, client.bottom, cfg.picture_fit, x, y, sx, sy);
    const double s = std::min(sx, sy);
    const int w = (int)(d2card::W * s + 0.5), h = (int)(d2card::H * s + 0.5);
    if (w < 80 || h < 80) return;
    const bool pt = d2_menu_text_active() != 0;
    if (e.id != drawn_id || e.earned != drawn_earned || pt != drawn_pt || w != drawn_w || h != drawn_h) {
        drawn_id = e.id; drawn_earned = e.earned; drawn_pt = pt; drawn_w = w; drawn_h = h;
        char file[24];
        snprintf(file, sizeof file, "TROP%03d.PNG", e.id);
        const char* trp = getenv("D2_TROPHY_TRP");
        const int px = (int)(d2card::ICON * s + 0.5);
        const std::vector<uint8_t> icon = trp && *trp ? d2card::picture(d2card::member(std::filesystem::path(trp), file), px) : std::vector<uint8_t>();
        usable = !icon.empty();
        if (usable && !card_wnd) {
            WNDCLASSEXW wc = {sizeof(wc)};
            wc.lpfnWndProc = DefWindowProcW;
            wc.hInstance = GetModuleHandleW(nullptr);
            wc.lpszClassName = L"d2_trophy_card";
            RegisterClassExW(&wc);
            card_wnd = CreateWindowExW(WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, L"d2_trophy_card", L"", WS_POPUP, 0, 0, w, h, game,
                                       nullptr, GetModuleHandleW(nullptr), nullptr);
        }
        d2card::Canvas canvas(w, h);
        if (usable && card_wnd && canvas.bits) {
            d2card::paint(canvas.dc, canvas.bits, w, h, s, trophy_card(e), icon, px);
            SIZE size = {w, h};
            POINT from = {0, 0};
            BLENDFUNCTION blend = {AC_SRC_OVER, 0, 255, AC_SRC_ALPHA};
            usable = UpdateLayeredWindow(card_wnd, nullptr, nullptr, &size, canvas.dc, &from, 0, &blend, ULW_ALPHA) != 0;
        } else usable = false;
    }
    if (!card_wnd) return;
    if (!usable) { ShowWindow(card_wnd, SW_HIDE); return; }
    POINT o = {0, 0};
    ClientToScreen(game, &o);
    const int right = std::min((int)(x + (d2card::X + d2card::W) * sx), (int)client.right);   // its right edge is that of the box with the buttons
    SetWindowPos(card_wnd, HWND_TOP, o.x + right - w, o.y + std::max((int)(y + d2card::Y * sy), 0), 0, 0, SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW);
}

/* The next key pressed goes to the action that is waiting for one. */
static bool native_listen(UINT m, WPARAM w)
{
    if (listening < 0 || is_open) return false;
    if (m == WM_KEYDOWN || m == WM_SYSKEYDOWN) {
        if (w == VK_ESCAPE) listening = -1;
        else if (key_bindable((int)w)) { assign_key(listening, (int)w); listening = -1; save_config(); }
        return true;
    }
    if (m == WM_LBUTTONDOWN || m == WM_RBUTTONDOWN) { listening = -1; return true; }
    return m == WM_CHAR || m == WM_SYSCHAR;
}

/* ---- pointer --------------------------------------------------------------------------------------------------- */

/* The port's own arrow, drawn at the size of the window. */
static HCURSOR make_pointer(int px)
{
    // outline of the arrow in a 24x24 box, tip at the top left
    static const double shape[][2] = {{1.5, 1.5}, {1.5, 19.2}, {6.1, 15.2}, {9.0, 21.8}, {12.4, 20.3}, {9.5, 13.9}, {15.6, 13.4}};
    constexpr int points = sizeof shape / sizeof shape[0];
    const double k = px / 24.0;
    BITMAPINFO bi = {};
    bi.bmiHeader.biSize = sizeof bi.bmiHeader;
    bi.bmiHeader.biWidth = px;
    bi.bmiHeader.biHeight = -px;
    bi.bmiHeader.biPlanes = 1;
    bi.bmiHeader.biBitCount = 32;
    void* bits = nullptr;
    HBITMAP color = CreateDIBSection(nullptr, &bi, DIB_RGB_COLORS, &bits, nullptr, 0);
    if (!color || !bits) { if (color) DeleteObject(color); return nullptr; }
    for (int y = 0; y < px; y++)
        for (int x = 0; x < px; x++) {
            const double X = (x + 0.5) / k, Y = (y + 0.5) / k;
            double nearest = 1e9;
            bool in = false;
            for (int i = 0, j = points - 1; i < points; j = i++) {
                const double ax = shape[j][0], ay = shape[j][1], bx = shape[i][0] - ax, by = shape[i][1] - ay;
                const double t = std::clamp(((X - ax) * bx + (Y - ay) * by) / (bx * bx + by * by), 0.0, 1.0);
                nearest = std::min(nearest, hypot(X - ax - t * bx, Y - ay - t * by));
                if ((shape[i][1] > Y) != (ay > Y) && X < ax + bx * (Y - ay) / by) in = !in;
            }
            const double d = (in ? -nearest : nearest) * k;             // signed distance in pixels
            const double alpha = std::clamp(0.5 - (d - 0.9 * k), 0.0, 1.0), body = std::clamp(0.5 - (d + 0.7 * k), 0.0, 1.0);
            const double t = std::clamp((X + Y) / 32.0, 0.0, 1.0);      // white to gold
            const double fill_rgb[3] = {255, 250 - 48 * t, 235 - 150 * t}, ink[3] = {52, 14, 40};
            uint8_t* p = (uint8_t*)bits + ((size_t)y * px + x) * 4;
            for (int i = 0; i < 3; i++) p[2 - i] = (uint8_t)((fill_rgb[i] * body + ink[i] * (1 - body)) * alpha + 0.5);
            p[3] = (uint8_t)(alpha * 255 + 0.5);
        }
    HBITMAP mask = CreateBitmap(px, px, 1, 1, nullptr);
    ICONINFO info = {FALSE, (DWORD)(1.5 * k), (DWORD)(1.5 * k), mask, color};
    HCURSOR cursor = (HCURSOR)CreateIconIndirect(&info);
    DeleteObject(mask);
    DeleteObject(color);
    return cursor;
}

static HCURSOR pointer_cursor()
{
    static HCURSOR cursor = nullptr;
    static int made = 0;
    RECT c = {0, 0, 1280, 720};
    GetClientRect(game, &c);
    const int px = std::clamp((int)(c.bottom / 720.0 * 28), 24, 96);
    if (px != made) {
        HCURSOR next = make_pointer(px);
        if (next) { if (cursor) { SetCursor(next); DestroyCursor(cursor); } cursor = next; }
        made = px;
    }
    return cursor ? cursor : LoadCursor(nullptr, IDC_ARROW);
}

static int pointer_x = 640, pointer_y = 360;

/* The device that was used last takes over: icons, pointer and hand follow it. */
static void use_device(Device d)
{
    if (d == DEV_MOUSE && !cfg.mouse) return;
    if (d == device) return;
    device = d;
    apply_buttons();
    d2_native_pointer(d == DEV_MOUSE, pointer_x, pointer_y);
    POINT at;
    if (game && GetCursorPos(&at) && WindowFromPoint(at) == game) SetCursor(d == DEV_MOUSE ? pointer_cursor() : nullptr);
}

static d2mouse::Control mouse;

static bool mouse_playing() { return cfg.mouse && !is_open && !(dlg && IsWindowVisible(dlg)) && GetForegroundWindow() == game; }

static void mouse_point(LPARAM l, int& x, int& y)
{
    RECT r;
    GetClientRect(game, &r);
    x = r.right > 0 ? (int)((short)LOWORD(l)) * 1280 / (int)r.right : 0;
    y = r.bottom > 0 ? (int)((short)HIWORD(l)) * 720 / (int)r.bottom : 0;
}

static d2mouse::Hand mouse_hand()
{
    d2mouse::Hand h = {false, 0, 0};
    int box[4] = {};
    h.seen = d2_native_hand(&h.x, &h.y, box) != 0;
    if (h.seen && box[2]) h.within(box[0], box[1], box[2], box[3]);
    return h;
}

/* True when the message was the mouse playing. */
static bool mouse_message(UINT m, WPARAM w, LPARAM l)
{
    if (m < WM_MOUSEFIRST || m > WM_MOUSELAST || !mouse_playing()) return false;
    const ULONGLONG now = GetTickCount64();
    int x = 0, y = 0;
    if (m != WM_MOUSEWHEEL && m != WM_MOUSEHWHEEL) mouse_point(l, x, y);
    static int last_x = -1, last_y = -1;
    switch (m) {
    case WM_MOUSEMOVE:
        if (x == last_x && y == last_y) return true; // Windows repeats the position when windows change
        // a nudge of the table does not take the hand away from who plays with a controller
        if (device != DEV_MOUSE && last_x >= 0 && std::abs(x - pointer_x) + std::abs(y - pointer_y) < 12) { last_x = x; last_y = y; return true; }
        last_x = x; last_y = y;
        pointer_x = x; pointer_y = y;
        use_device(DEV_MOUSE);
        d2_native_pointer(1, x, y);
        mouse.move(x, y, now);
        return true;
    case WM_LBUTTONDOWN: case WM_LBUTTONDBLCLK:
        pointer_x = x; pointer_y = y;
        use_device(DEV_MOUSE);
        if (const unsigned hint = d2_native_button_at(x, y)) { mouse.press(hint); return true; }
        SetCapture(game); mouse.left(true, x, y, mouse_hand().seen, now); return true;
    case WM_LBUTTONUP: {
        ReleaseCapture();
        const d2mouse::Hand hand = mouse_hand();
        const bool target = d2_native_targets() && hand.outside(x, y);   // the map beside a list of targets
        if (mouse.left(false, x, y, hand.seen && !target, now, target || d2_native_map() != 0)) d2_native_map_click(x, y);
        return true;
    }
    case WM_RBUTTONDOWN: case WM_RBUTTONDBLCLK: SetCapture(game); mouse.right(true, x, y, mouse_hand().seen); return true;
    case WM_RBUTTONUP: ReleaseCapture(); mouse.right(false, x, y); return true;
    case WM_MBUTTONDOWN: mouse.press(d2mouse::TRIANGLE); return true;
    case WM_XBUTTONDOWN: mouse.press(HIWORD(w) == XBUTTON1 ? d2mouse::L1 : d2mouse::R1); return true;
    case WM_MOUSEWHEEL: {
        static int rest = 0;
        rest += (short)HIWORD(w);
        if (const int steps = rest / WHEEL_DELTA) {
            if (d2_native_camera() && !mouse_hand().seen) d2_native_zoom(steps);   // on the map: distance of the camera
            else mouse.wheel(steps);
        }
        rest %= WHEEL_DELTA;
        return true;
    }
    }
    return false;
}

static void mouse_tick()
{
    static bool playing = false;
    const ULONGLONG now = GetTickCount64();
    if (!cfg.mouse && device == DEV_MOUSE) { device = DEV_KEYS; apply_buttons(); d2_native_pointer(0, 0, 0); }
    if (!mouse_playing()) {
        if (playing) { mouse.reset(); ps3_pad_set_aux(0, d2mouse::kCentred); }
        playing = false;
        return;
    }
    playing = true;
    if (d2_native_map_answer()) mouse.press(d2mouse::CROSS);
    const d2mouse::Output out = mouse.tick(now, mouse_hand());
    ps3_pad_set_aux(out.buttons, out.sticks);   // cross confirms in every version: the SDK tells the game so
}

/* ---- game window hook -------------------------------------------------------------------------------------- */

static LRESULT CALLBACK game_hook(HWND h, UINT m, WPARAM w, LPARAM l)
{
    if (native_listen(m, w) || mouse_message(m, w, l)) return 0;
    switch (m) {
    case WM_MOVE: case WM_SIZE:
        fps_place(false);
        break;
    case WM_WINDOWPOSCHANGED: /* brought forward, minimised or restored */
        place_backdrop();
        break;
    case WM_KEYDOWN:
        for (int i = 0; i < kPadKeys; i++) if ((int)w == cfg.keys[i]) use_device(DEV_KEYS);
        if ((int)w == cfg.keys[kShotKey] && w != VK_SNAPSHOT) { if (!(l & (1 << 30))) d2_screenshot_request(); return 0; }
        if (w == VK_F1) { if (dlg && IsWindowVisible(dlg)) return 0; if (is_open) close_panel(); else open_options(); return 0; }
        if (w == VK_F11) { set_fullscreen(!cfg.fullscreen); save_config(); return 0; }
        if (w == VK_ESCAPE) return 0; /* the SDK window would close the game: Alt+F4 / the window button do that */
        break;
    case WM_KEYUP:
        if (w == VK_SNAPSHOT && cfg.keys[kShotKey] == VK_SNAPSHOT) { d2_screenshot_request(); return 0; }
        break;
    case WM_SYSKEYDOWN:
        if (w == VK_RETURN && (l & (1 << 29))) { set_fullscreen(!cfg.fullscreen); save_config(); return 0; }
        break;
    case WM_SETCURSOR:
        if (LOWORD(l) == HTCLIENT && !is_open) {
            if (cfg.mouse && device == DEV_MOUSE) { SetCursor(pointer_cursor()); return TRUE; }
            if (cfg.fullscreen || cfg.mouse) { SetCursor(nullptr); return TRUE; }
        }
        break;
    }
    return CallWindowProcA(game_proc, h, m, w, l);
}

static BOOL CALLBACK find_game_window(HWND h, LPARAM out)
{
    char name[64] = {};
    GetClassNameA(h, name, (int)sizeof name);
    if (strcmp(name, "ps3recomp_d3d12") != 0) return TRUE;
    *(HWND*)out = h;
    return FALSE;
}

/* Called on the render thread, right after the DirectX 12 window exists. */
static void attach()
{
    if (attached) return;
    HWND found = nullptr;
    EnumThreadWindows(GetCurrentThreadId(), find_game_window, (LPARAM)&found);
    if (!found) { fprintf(stderr, "[d3d12][ui] options panel unavailable: window not found\n"); return; }
    game = found;
    d2_set_window_icon(game);
    load_config();
    apply_keymap();
    apply_post();
    if (cfg.show_fps) ensure_fps_window();
    ensure_dialog_window();
    ensure_toast_window();
    if (!getenv("D2_PRESENT_INTERVAL")) _putenv_s("D2_PRESENT_INTERVAL", cfg.vsync ? "1" : "0");
    game_proc = (WNDPROC)SetWindowLongPtrA(game, GWLP_WNDPROC, (LONG_PTR)game_hook);
    if (!game_proc) { fprintf(stderr, "[d3d12][ui] options panel unavailable: could not hook the window\n"); return; }
    attached = true;
    const bool fullscreen = cfg.fullscreen;
    cfg.fullscreen = false;
    if (const char* ow = getenv("D2_OUTPUT_WIDTH"); !(ow && *ow)) apply_window_size(cfg.width, cfg.height);
    if (fullscreen) set_fullscreen(true);
    fprintf(stderr, "[d3d12][ui] options panel ready (F1), keyboard map applied, vsync=%d\n", cfg.vsync ? 1 : 0);
}

} // namespace d2opt

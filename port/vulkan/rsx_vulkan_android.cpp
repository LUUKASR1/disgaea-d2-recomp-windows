// Disgaea D2 - Vulkan RSX backend for Android.
//
// Same draw translation as the Windows Vulkan backend (game_translate.inc: RSX vertex/fragment programs -> HLSL ->
// SPIR-V, textures, draw lists), presented on the app's ANativeWindow. There is no Win32 window, settings menu or
// keyboard handling here: the Activity owns the surface and hands it over with d2_core_set_window().
#ifdef __ANDROID__
#include <android/log.h>
#include <android/native_window.h>
#include <sys/stat.h>
#include <dirent.h>
#include <dlfcn.h>
#include <sched.h>
#include <unistd.h>

#include <algorithm>
#include <array>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <filesystem>
#include <map>
#include <memory>
#include <mutex>
#include <set>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>
#include <tuple>
#include <vector>

#include "rsx_commands.h"
#include "compiler.h"
#include "fixtures.h"
#include "rsx_fragment_text.h"
#include "rsx_fp_decompiler.h"
#include "rsx_texture_layout.h"
#include "rsx_vertex_fetch.h"
#include "rsx_vp_decompiler.h"
#include "vulkan_renderer.h"
#include "post_shaders.h"
#include "rsx_contract.h"
#include "../graphics/graphics.h"
#include "../android/d2_android_options.h"
#include "sys_overlay.h"

extern "C" uint8_t *vm_base;
extern "C" void d2_android_audio_pause(int paused);
extern "C" void d2_android_pad_get(unsigned *buttons, unsigned char axes[4]);

// Guest clock: stopped while the app is in the background, and scaled smoothly by settings.speed_pct (100..300)
// without ever jumping backwards when speed changes or returning from pause.
static std::mutex g_clock_mtx;
static uint64_t g_clock_last_real_ns = 0;
static uint64_t g_clock_accum_guest_ns = 0;
static bool g_clock_paused = false;
static std::atomic<uint32_t> g_speed_pct{100};

static uint64_t real_now_ns() {
  timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return uint64_t(ts.tv_sec) * 1000000000ull + uint64_t(ts.tv_nsec);
}
static uint64_t advance_clock_locked(uint64_t real_ns) {
  if (!g_clock_last_real_ns) {
    g_clock_last_real_ns = real_ns;
    g_clock_accum_guest_ns = real_ns;
    return g_clock_accum_guest_ns;
  }
  if (!g_clock_paused && real_ns > g_clock_last_real_ns) {
    const uint64_t dt = real_ns - g_clock_last_real_ns;
    const uint64_t spd = g_speed_pct.load(std::memory_order_relaxed);
    g_clock_accum_guest_ns += (spd == 100u) ? dt : (dt * spd) / 100u;
    g_clock_last_real_ns = real_ns;
  }
  return g_clock_accum_guest_ns;
}
extern "C" unsigned long long d2_guest_ns(unsigned long long real_ns) {
  std::lock_guard<std::mutex> lock(g_clock_mtx);
  return advance_clock_locked(real_ns);
}
extern "C" unsigned long long d2_scale_usleep(unsigned long long usec) {
  if (usec == 0) return 0;
  const uint32_t spd = g_speed_pct.load(std::memory_order_relaxed);
  if (spd <= 100u) return usec;
  const unsigned long long scaled = (usec * 100ull) / spd;
  return scaled > 0 ? scaled : 1ull;
}
extern "C" unsigned long long d2_scale_wait_ns(unsigned long long ns) {
  const uint32_t spd = g_speed_pct.load(std::memory_order_relaxed);
  if (spd <= 100u || ns == 0) return ns;
  return (ns * 100ull) / spd;
}
static void guest_clock_pause(bool paused) {
  std::lock_guard<std::mutex> lock(g_clock_mtx);
  const uint64_t now = real_now_ns();
  advance_clock_locked(now);
  g_clock_paused = paused;
  g_clock_last_real_ns = now;
}
extern "C" u32 cellGcmResolveLocated(int local, u32 offset);
extern "C" int cellGcmOffsetIsDisplay(u32 offset);
extern "C" int d2_fp_extract_consts(const u8 *, u32, float *, int) __asm__("rsx_fp_extract_consts");
extern "C" u32 d2_fp_code_hash(const u8 *, u32) __asm__("rsx_fp_code_hash");

// Texture dump / texture pack belong to the Windows build: always off here.
extern "C" {
void d2_texture_dump(const uint8_t *, uint32_t, uint32_t, uint32_t, uint32_t, int, const void *, uint32_t) {}
void d2_texture_set_dump(int) {}
int d2_texture_dump_enabled(void) { return 0; }
int d2_texture_pack_enabled(void) { return 0; }
uint8_t *d2_texture_replacement(const uint8_t *, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t *, uint32_t *) { return nullptr; }
void d2_texture_free(void *p) { std::free(p); }
}

namespace {

// ---- window handed over by the Activity ------------------------------------------------------------------------
std::mutex g_window_mutex;
std::condition_variable g_window_cv;
ANativeWindow *g_window = nullptr;
uint64_t g_window_gen = 1;   // bumped whenever the Activity hands over a different surface (or takes it away)

struct State {
  ANativeWindow *window = nullptr;
  std::unique_ptr<d2::vulkan::Renderer> renderer;
  rsx_backend backend{};
  std::array<float, 4> clear{0.f, 0.f, 0.f, 1.f};
  bool closed = false;
  bool initialized = false;
  uint64_t window_gen = 0;      // generation of g.window; differs from g_window_gen after a minimise/restore
  bool surface_lost = false;    // the swapchain reported VK_ERROR_SURFACE_LOST_KHR
  uint64_t frames = 0, draws = 0;
} g;
const rsx_state *g_state = nullptr;

#define D2LOG(...) do { std::fprintf(stderr, __VA_ARGS__); } while (0)

#ifdef __ANDROID__
extern "C" {
int d2_camera_asked(float target[4]);
void d2_camera_give(const float m[16], float error);
}
#endif

#define D2_EARLY_FLIP_RETIRE 1
#include "game_translate.inc"

void cb_init_unused() {}
int cb_init(void *, u32, u32) { return 0; }
void cb_shutdown(void *) {}
void cb_begin_frame(void *) {}
void cb_end_frame(void *) {}
void cb_present(void *, u32) {}
void cb_set_state(void *, const rsx_state *state) { g_state = state; }

void cb_clear(void *, u32 flags, u32 color, float, u8) {
  if (!(flags & 0xF0u))
    return;
  g.clear = {((color >> 16) & 0xFF) / 255.f, ((color >> 8) & 0xFF) / 255.f,
             (color & 0xFF) / 255.f, ((color >> 24) & 0xFF) / 255.f};
}

void translate(bool indexed, u32 prim, u32 first, u32 count) {
  g.draws++;
  if (!tr::ready || !g.renderer) return;
  try {
    tr::record(*g.renderer, g_state, indexed, prim, first, count);
  } catch (const std::exception &e) {
    tr::cnt.skipped_other++;
    tr::log_once("record", "draw skipped: %.300s", e.what());
  }
}
void cb_draw_arrays(void *, u32 prim, u32 first, u32 count) { translate(false, prim, first, count); }
void cb_draw_indexed(void *, u32 prim, u32 first, u32 count) { translate(true, prim, first, count); }
void cb_bind_texture(void *, u32, const rsx_texture_state *) {}

} // namespace

// The Activity calls this (through libd2android) when its surface is created (non-null) or destroyed (null).
extern "C" __attribute__((visibility("default"))) void d2_core_set_window(void *window) {
  std::lock_guard<std::mutex> lock(g_window_mutex);
  ANativeWindow *next = static_cast<ANativeWindow *>(window);
  if (next != g_window) g_window_gen++;
  if (g_window) ANativeWindow_release(g_window);
  g_window = next;
  if (g_window) ANativeWindow_acquire(g_window);
  g_window_cv.notify_all();
}

extern std::atomic<void *(*)()> d2_vulkan_library_opener;
// The Android host hands over a function that opens libvulkan with a user-supplied driver (Turnip). Call before the game starts.
extern "C" __attribute__((visibility("default"))) void d2_core_set_vulkan_loader(void *(*opener)()) { d2_vulkan_library_opener.store(opener); }

extern "C" {

int rsx_vulkan_backend_init(uint32_t width, uint32_t height, const char *) {
  if (g.initialized) return 0;
  try {
    {
      // The Activity may still be creating its surface: wait for it instead of failing the whole boot.
      std::unique_lock<std::mutex> lock(g_window_mutex);
      if (!g_window_cv.wait_for(lock, std::chrono::seconds(20), [] { return g_window != nullptr; })) {
        D2LOG("[vulkan] no window from the Activity after 20 s\n");
        return -1;
      }
      g.window = g_window;
      g.window_gen = g_window_gen;
      ANativeWindow_acquire(g.window);
    }
    g.renderer = std::make_unique<d2::vulkan::Renderer>();
    g.renderer->start(g.window, std::getenv("D2_VULKAN_VALIDATION") != nullptr);
    tr::init(*g.renderer);
    ps3_overlay_set_renderer(1); // save/load slot picker and overwrite confirmations
    uint32_t w = (uint32_t)ANativeWindow_getWidth(g.window), h = (uint32_t)ANativeWindow_getHeight(g.window);
    if (w < 2 || h < 2) { w = width; h = height; }
    if (!g.renderer->resize(w, h, true)) throw std::runtime_error("initial swapchain creation failed");
    const auto info = g.renderer->info();
    D2LOG("[vulkan] adapter: %s (api 0x%x), surface %ux%u\n", info.adapter.c_str(), info.api_version, w, h);
    __android_log_print(ANDROID_LOG_INFO, "d2core", "Vulkan adapter: %s", info.adapter.c_str());
  } catch (const std::exception &e) {
    D2LOG("[vulkan] init failed: %s\n", e.what());
    __android_log_print(ANDROID_LOG_ERROR, "d2core", "Vulkan init failed: %s", e.what());
    if (g.renderer) g.renderer->close();
    g.renderer.reset();
    if (g.window) { ANativeWindow_release(g.window); g.window = nullptr; }
    return -1;
  }
  g.backend = {};
  g.backend.init = cb_init;
  g.backend.shutdown = cb_shutdown;
  g.backend.begin_frame = cb_begin_frame;
  g.backend.end_frame = cb_end_frame;
  g.backend.present = cb_present;
  g.backend.clear = cb_clear;
  g.backend.set_render_target = cb_set_state;
  g.backend.set_viewport = cb_set_state;
  g.backend.set_blend = cb_set_state;
  g.backend.set_depth_stencil = cb_set_state;
  g.backend.set_color_mask = cb_set_state;
  g.backend.set_alpha_test = cb_set_state;
  g.backend.set_shader = cb_set_state;
  g.backend.set_vertex_attribs = cb_set_state;
  g.backend.draw_arrays = cb_draw_arrays;
  g.backend.draw_indexed = cb_draw_indexed;
  g.backend.bind_texture = cb_bind_texture;
  rsx_set_backend(&g.backend);
  g.initialized = true;
  return 0;
}

void rsx_vulkan_backend_shutdown(void) {
  if (!g.initialized) return;
  ps3_overlay_set_renderer(0);
  tr::print_counters();
  rsx_set_backend(nullptr);
  if (g.renderer) g.renderer->close();
  g.renderer.reset();
  if (g.window) { ANativeWindow_release(g.window); g.window = nullptr; }
  g.initialized = false;
}

int rsx_vulkan_backend_pump_messages(void) { return g.closed ? -1 : 0; }

static bool window_force_resize = false;

// Presented frames per second (what the player sees), refreshed twice a second, drawn with the shared UI font.
static void draw_fps_counter(uint32_t w, uint32_t h, unsigned mode, unsigned pos) {
  static auto last = std::chrono::steady_clock::now();
  static auto prev_frame = last;
  static unsigned count = 0, shown = 0;
  static double sum_ms = 0.0, max_ms = 0.0, shown_avg = 0.0, shown_max = 0.0;
  const auto now = std::chrono::steady_clock::now();
  const double ft = std::chrono::duration<double, std::milli>(now - prev_frame).count();
  prev_frame = now;
  if (ft > 0.0 && ft < 500.0) { sum_ms += ft; max_ms = std::max(max_ms, ft); }
  count++;
  const double elapsed = std::chrono::duration<double, std::milli>(now - last).count();
  if (elapsed >= 500.0) {
    shown = unsigned(count * 1000.0 / elapsed + 0.5);
    shown_avg = count ? sum_ms / count : 0.0;
    shown_max = max_ms;
    count = 0; sum_ms = 0.0; max_ms = 0.0;
    last = now;
  }
  const float s = std::max(0.6f, float(h) / 720.f);
  const float sz = 22.f * s;
  char text[64];
  if (mode >= 2) std::snprintf(text, sizeof text, "FPS %u  (%.1f / %.1f ms)", shown, shown_avg, shown_max);
  else std::snprintf(text, sizeof text, "FPS %u", shown);
  using Color = std::array<float, 4>;
  const Color good{0.55f, 1.f, 0.65f, 1.f}, warn{1.f, 0.82f, 0.30f, 1.f}, ink{0.03f, 0.01f, 0.09f, 1.f};
  const float tw = tr::ui_text_width(text, sz);
  const float lh = tr::ui_line_height(sz);
  const float pad_x = 14.f * s, pad_y = 10.f * s;
  const float x = (pos == 1 || pos == 3) ? std::max(pad_x, float(w) - tw - pad_x) : pad_x;
  const float y = (pos == 2 || pos == 3) ? std::max(pad_y, float(h) - lh - pad_y) : pad_y;
  tr::ui_text_outline(x, y, text, sz, shown >= 28 ? good : warn, ink, 1.5f * s);
}

// In-game system dialogs (PS3 save/load slot picker and overwrite confirmation) drawn with tr::ui_*.
static std::string dlg_tr(const char *text, bool pt) {
  struct Tr { const char *raw, *pt, *en; };
  static const Tr exact[] = {
      {"Save saved data", "SALVAR JOGO", "SAVE GAME"}, {"Load saved data", "CARREGAR JOGO", "LOAD GAME"},
      {"Delete saved data", "APAGAR SAVE", "DELETE SAVE"}, {"Overwrite saved data", "SOBRESCREVER SAVE", "OVERWRITE SAVE"},
      {"Choose a save slot.", "Escolha um slot de save.", "Choose a save slot."},
      {"There is no saved data.", "N\303\243o h\303\241 saves.", "There is no saved data."},
      {"The existing saved data will be replaced.", "O save existente ser\303\241 substitu\303\255do.", "The existing saved data will be replaced."},
      {"Your current progress will be saved to this slot.", "Seu progresso ser\303\241 salvo neste slot.", "Your current progress will be saved to this slot."},
      {"This saved data will be deleted.", "Este save ser\303\241 apagado.", "This saved data will be deleted."}};
  for (const Tr &p : exact)
    if (!std::strcmp(text, p.raw)) return pt ? p.pt : p.en;
  static const Tr prefixes[] = {{"New saved data: ", "Novo save: ", "New save: "}, {"Overwrite ", "Sobrescrever ", "Overwrite "},
                                {"Load ", "Carregar ", "Load "}, {"Save ", "Salvar ", "Save "}, {"Delete ", "Apagar ", "Delete "}};
  for (const Tr &p : prefixes) {
    const size_t n = std::strlen(p.raw);
    if (!std::strncmp(text, p.raw, n)) return std::string(pt ? p.pt : p.en) + (text + n);
  }
  return text;
}
static std::string dlg_fit(const std::string &text, float size, float max_w) {
  if (tr::ui_text_width(text.c_str(), size) <= max_w) return text;
  std::string t = text;
  while (!t.empty()) {
    do t.pop_back(); while (!t.empty() && (static_cast<unsigned char>(t.back()) & 0xC0) == 0x80);
    if (tr::ui_text_width((t + "...").c_str(), size) <= max_w) break;
  }
  return t + "...";
}
static std::vector<std::string> dlg_wrap(const std::string &text, float size, float max_w) {
  std::vector<std::string> lines;
  std::string cur, word;
  auto flush = [&]() {
    if (word.empty()) return;
    const std::string cand = cur.empty() ? word : cur + " " + word;
    if (!cur.empty() && tr::ui_text_width(cand.c_str(), size) > max_w) { lines.push_back(cur); cur = word; }
    else cur = cand;
    word.clear();
  };
  for (char c : text) {
    if (c == '\n') { flush(); lines.push_back(cur); cur.clear(); }
    else if (c == ' ') flush();
    else word += c;
  }
  flush();
  if (!cur.empty() || lines.empty()) lines.push_back(cur);
  return lines;
}
static void draw_system_dialog(uint32_t w, uint32_t h, bool pt) {
  using Color = std::array<float, 4>;
  static std::unique_ptr<SysOverlaySnapshot> snap = std::make_unique<SysOverlaySnapshot>();
  ps3_overlay_snapshot(snap.get());
  if (!snap->active) return;
  unsigned pad_b = 0;
  unsigned char pad_axes[4];
  d2_android_pad_get(&pad_b, pad_axes);
  ps3_overlay_input(uint16_t(pad_b & 0xFFFFu));
  ps3_overlay_snapshot(snap.get());
  if (!snap->active) return;
  constexpr int kRows = 8;
  const float s = std::max(0.6f, float(h) / 720.f);
  // Disgaea D2 in-game window palette: obsidian/charcoal body, brushed silver double rim, warm amber/gold highlight.
  const Color white{0.96f, 0.96f, 0.98f, 1.f}, gold{0.98f, 0.84f, 0.42f, 1.f}, silver{0.62f, 0.64f, 0.70f, 1.f},
      rim_dark{0.20f, 0.21f, 0.26f, 1.f}, ink{0.02f, 0.02f, 0.04f, 1.f}, soft{0.78f, 0.80f, 0.86f, 1.f};
  const Color sel_top{0.66f, 0.50f, 0.16f, 0.95f}, sel_bot{0.34f, 0.24f, 0.08f, 0.95f};
  const bool list = (snap->kind == SYS_OVERLAY_LIST || snap->kind == SYS_OVERLAY_EDITOR) && snap->count > 0;
  const bool yesno = snap->kind == SYS_OVERLAY_YESNO;
  const bool progress = snap->kind == SYS_OVERLAY_PROGRESS;
  const int rows = list ? std::min(snap->count, kRows) : 0;
  const int top = list ? std::clamp(snap->selected - kRows / 2, 0, std::max(0, snap->count - kRows)) : 0;
  const float rowh = 44.f * s, head_h = 64.f * s, line_h = 32.f * s, fs = 25.f * s, hint_fs = 19.f * s;
  const float pw = std::min(float(w) - 20.f, 720.f * s), text_w = pw - 70.f * s;
  std::vector<std::string> shown;
  {
    std::string msg = snap->message, cur;
    for (char c : msg) {
      if (c == '\n') { for (const auto &p : dlg_wrap(dlg_tr(cur.c_str(), pt), fs, text_w)) shown.push_back(p); cur.clear(); }
      else cur += c;
    }
    if (!cur.empty()) for (const auto &p : dlg_wrap(dlg_tr(cur.c_str(), pt), fs, text_w)) shown.push_back(p);
  }
  const std::string hint = progress ? (pt ? "Aguarde..." : "Please wait...")
      : snap->cancel_disabled ? (pt ? "X / A: confirmar  D-pad: mover" : "Cross / A: confirm  D-pad: move")
                              : (pt ? "X / A: confirmar  O / B: voltar  D-pad: mover" : "Cross / A: confirm  Circle / B: back  D-pad: move");
  const auto hint_lines = dlg_wrap(hint, hint_fs, text_w);
  const float hint_lh = 25.f * s, foot_h = 22.f * s + hint_lh * float(hint_lines.size());
  const float body_h = (list ? rowh * rows + 22.f * s : 0.f) + line_h * float(shown.size()) +
                       (progress ? 40.f * s * float(std::max(1, snap->progress_count)) : 0.f) +
                       ((yesno || (!list && !progress && snap->buttons)) ? 66.f * s : 0.f) + 24.f * s;
  const float ph = head_h + body_h + foot_h;
  const float px = std::max(0.f, (float(w) - pw) * 0.5f), py = std::max(0.f, (float(h) - ph) * 0.5f);
  tr::ui_rect(0.f, 0.f, float(w), float(h), {0.0f, 0.0f, 0.02f, 0.65f});
  tr::ui_rect(px - 6.f * s, py - 6.f * s, pw + 12.f * s, ph + 12.f * s, rim_dark);
  tr::ui_rect(px - 3.f * s, py - 3.f * s, pw + 6.f * s, ph + 6.f * s, silver);
  tr::ui_gradient(px, py, pw, ph, {0.11f, 0.11f, 0.14f, 0.96f}, {0.06f, 0.06f, 0.09f, 0.96f});
  tr::ui_gradient(px, py, pw, head_h, {0.20f, 0.20f, 0.25f, 1.f}, {0.10f, 0.10f, 0.13f, 1.f});
  tr::ui_rect(px, py + head_h, pw, 2.f * s, gold);
  tr::ui_diamond(px + 34.f * s, py + head_h * 0.5f, 7.f * s, gold);
  tr::ui_diamond(px + pw - 34.f * s, py + head_h * 0.5f, 7.f * s, gold);
  const std::string title = dlg_fit(dlg_tr(snap->title, pt), 34.f * s, pw - 120.f * s);
  const float tw = tr::ui_text_width(title.c_str(), 34.f * s);
  tr::ui_text_outline(px + (pw - tw) * 0.5f, py + (head_h - tr::ui_line_height(34.f * s)) * 0.5f, title.c_str(), 34.f * s, white, ink, 2.2f * s);
  float y = py + head_h + 14.f * s;
  for (const auto &line : shown) { tr::ui_text_outline(px + 35.f * s, y, line.c_str(), fs, white, ink, 2.0f * s); y += line_h; }
  if (list) {
    y += 6.f * s;
    for (int i = 0; i < rows; i++) {
      const int idx = top + i;
      const float ry = y + rowh * i;
      const bool sel = idx == snap->selected;
      if (sel) {
        tr::ui_gradient(px + 16.f * s, ry + 3.f * s, pw - 32.f * s, rowh - 6.f * s, sel_top, sel_bot);
        tr::ui_rect(px + 16.f * s, ry + 3.f * s, 4.f * s, rowh - 6.f * s, gold);
      } else {
        tr::ui_rect(px + 16.f * s, ry + rowh - 1.f * s, pw - 32.f * s, 1.f * s, {0.26f, 0.27f, 0.32f, 0.6f});
      }
      const std::string label = dlg_fit(dlg_tr(snap->items[idx].label, pt), fs, pw - 90.f * s);
      tr::ui_text_outline(px + 36.f * s, ry + (rowh - tr::ui_line_height(fs)) * 0.5f, label.c_str(), fs, sel ? gold : white, ink, 2.0f * s);
    }
    if (snap->count > kRows) {
      char more[48];
      std::snprintf(more, sizeof more, "%d / %d", snap->selected + 1, snap->count);
      const float mw = tr::ui_text_width(more, 19.f * s);
      tr::ui_text_outline(px + pw - 30.f * s - mw, y + rowh * rows + 2.f * s, more, 19.f * s, soft, ink, 1.6f * s);
    }
    y += rowh * rows + 16.f * s;
  }
  if (progress) {
    for (int i = 0; i < std::max(1, snap->progress_count); i++) {
      const float bw = pw - 80.f * s;
      tr::ui_rect(px + 40.f * s, y + 8.f * s, bw, 14.f * s, {0.14f, 0.14f, 0.18f, 1.f});
      tr::ui_rect(px + 40.f * s, y + 8.f * s, bw * float(std::min(100u, snap->progress[i])) / 100.f, 14.f * s, gold);
      y += 40.f * s;
    }
  }
  if (yesno) {
    const char *names[2] = {pt ? "Sim" : "Yes", pt ? "N\303\243o" : "No"};
    const float bw = 170.f * s, bh = 46.f * s, gap = 24.f * s, bx = px + (pw - bw * 2 - gap) * 0.5f;
    for (int i = 0; i < 2; i++) {
      const float x = bx + (bw + gap) * i;
      const bool sel = snap->selected == i;
      tr::ui_gradient(x, y + 6.f * s, bw, bh, sel ? sel_top : Color{0.18f, 0.18f, 0.23f, 1.f},
                      sel ? sel_bot : Color{0.10f, 0.10f, 0.14f, 1.f});
      tr::ui_rect(x, y + 6.f * s + bh - 3.f * s, bw, sel ? 3.f * s : 1.f * s, sel ? gold : silver);
      const float nw = tr::ui_text_width(names[i], fs);
      tr::ui_text_outline(x + (bw - nw) * 0.5f, y + 6.f * s + (bh - tr::ui_line_height(fs)) * 0.5f, names[i], fs, sel ? gold : white, ink, 2.0f * s);
    }
  } else if (!list && !progress && snap->buttons) {
    const float bw = 190.f * s, bh = 46.f * s, x = px + (pw - bw) * 0.5f;
    tr::ui_gradient(x, y + 6.f * s, bw, bh, sel_top, sel_bot);
    tr::ui_rect(x, y + 6.f * s + bh - 3.f * s, bw, 3.f * s, gold);
    const float nw = tr::ui_text_width("OK", fs);
    tr::ui_text_outline(x + (bw - nw) * 0.5f, y + 6.f * s + (bh - tr::ui_line_height(fs)) * 0.5f, "OK", fs, gold, ink, 2.0f * s);
  }
  float fy = py + ph - foot_h + 8.f * s;
  tr::ui_rect(px + 26.f * s, fy - 6.f * s, pw - 52.f * s, 1.5f * s, {0.42f, 0.44f, 0.50f, 0.8f});
  fy += 6.f * s;
  for (const auto &line : hint_lines) { tr::ui_text_outline(px + 35.f * s, fy, line.c_str(), hint_fs, soft, ink, 1.8f * s); fy += hint_lh; }
}

}  // extern "C" (the performance helpers below keep C++ linkage)

// ---- Performance mode (perfmode=1) ----
// 1) Affinity (opt-in, D2_PERF_AFFINITY=1): every second, every thread of the process is pinned to the cores whose
//    maximum clock is above the slowest cluster. Off by default: see on_present().
// 2) ADPF (Android 13+): a performance hint session reports each frame's real duration against a 60 FPS target, so the
//    CPU governor raises clocks as soon as a frame runs late instead of after a long hitch. Loaded with dlsym, so older
//    Android versions simply skip it.
namespace perf {
std::atomic<bool> enabled{true};
std::atomic<bool> affinity_started{false};

cpu_set_t fast_cores(unsigned *count, unsigned *slowest, unsigned *fastest) {
  cpu_set_t set; CPU_ZERO(&set);
  std::vector<std::pair<int, unsigned>> cores;
  for (int cpu = 0; cpu < CPU_SETSIZE && cpu < 64; ++cpu) {
    char path[96];
    std::snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%d/cpufreq/cpuinfo_max_freq", cpu);
    FILE *f = std::fopen(path, "r");
    if (!f) { if (cpu > 16) break; continue; }
    unsigned khz = 0;
    if (std::fscanf(f, "%u", &khz) == 1 && khz) cores.emplace_back(cpu, khz);
    std::fclose(f);
  }
  unsigned lo = ~0u, hi = 0;
  for (auto &c : cores) { lo = std::min(lo, c.second); hi = std::max(hi, c.second); }
  *count = 0; *slowest = lo == ~0u ? 0 : lo; *fastest = hi;
  for (auto &c : cores)
    if (lo == hi || c.second > lo) { CPU_SET(c.first, &set); ++*count; }
  return set;
}

void affinity_loop() {
  unsigned count = 0, lo = 0, hi = 0;
  const cpu_set_t set = fast_cores(&count, &lo, &hi);
  if (count == 0) { D2LOG("[perf] could not read CPU clusters; affinity off\n"); return; }
  D2LOG("[perf] fast cores: %u (max %u MHz; slowest cluster %u MHz left out)\n", count, hi / 1000, lo / 1000);
  bool logged = false;
  while (enabled.load()) {
    if (DIR *dir = opendir("/proc/self/task")) {
      unsigned pinned = 0;
      while (dirent *e = readdir(dir)) {
        const int tid = std::atoi(e->d_name);
        if (tid > 0 && sched_setaffinity(tid, sizeof set, &set) == 0) ++pinned;
      }
      closedir(dir);
      if (!logged) { D2LOG("[perf] %u threads pinned to the fast cores\n", pinned); logged = true; }
    }
    std::this_thread::sleep_for(std::chrono::seconds(1));
  }
  cpu_set_t all; CPU_ZERO(&all);
  for (int cpu = 0; cpu < 64; ++cpu) CPU_SET(cpu, &all);
  if (DIR *dir = opendir("/proc/self/task")) {
    while (dirent *e = readdir(dir)) { const int tid = std::atoi(e->d_name); if (tid > 0) sched_setaffinity(tid, sizeof all, &all); }
    closedir(dir);
  }
  affinity_started = false;
  D2LOG("[perf] performance mode off: threads may use every core again\n");
}

struct Hint {
  void *session = nullptr, *manager = nullptr;
  void *(*create)(void *, const int32_t *, size_t, int64_t) = nullptr;
  void (*close)(void *) = nullptr;
  void (*report)(void *, int64_t) = nullptr;
  bool tried = false;
  std::chrono::steady_clock::time_point last{};
};
Hint hint;
// Busiest threads measured by steer_loop() while the game runs; the render thread renews the session with them. The first
// session is created on the first frame, before the threads that do the heavy work exist or have run.
std::mutex g_busy_lock;
std::vector<int32_t> g_busy_tids;
std::atomic<bool> g_busy_ready{false};
constexpr int64_t kFrameNs = 16666667;
int64_t g_hint_target = kFrameNs;   // render thread only

// Ways to place the heavy threads. kPairOnce is what every player gets; the others only run inside the comparison test
// (namespace compare), which measures them one after another in the same scene of the same phone.
enum Plan { kNoSteering, kPairOnce, kThreeKept, kPairTogether, kPlans };
std::atomic<int> g_plan{kPairOnce};

// The threads named in the performance-hint session: the one presenting plus the busiest ones so far.
// Never the whole process. MediaTek's kernel driver (powerhal_cpu_ctrl, seen on MT6897) copies the list into a fixed
// 32-entry array without checking its length: a session with the ~46 threads of the game overwrote kernel memory and
// restarted the device ("kernel_panic", adpf_notify_callback <- adpf_create_session_hint).
constexpr size_t kMaxHintThreads = 16;

std::vector<int32_t> hint_threads() {
  std::vector<std::pair<unsigned long long, int32_t>> busy;
  const int32_t self = int32_t(gettid());
  if (DIR *dir = opendir("/proc/self/task")) {
    while (dirent *e = readdir(dir)) {
      const int tid = std::atoi(e->d_name);
      if (tid <= 0 || tid == self) continue;
      char path[64], buf[1024] = {};
      std::snprintf(path, sizeof path, "/proc/self/task/%d/stat", tid);
      FILE *f = std::fopen(path, "r");
      if (!f) continue;
      const size_t n = std::fread(buf, 1, sizeof buf - 1, f);
      std::fclose(f);
      buf[n] = 0;
      const char *open = std::strchr(buf, '(');
      char *close = std::strrchr(buf, ')');
      if (!open || !close || close < open) continue;
      const char *name = open + 1;
      if (!std::strncmp(name, "binder", 6) || !std::strncmp(name, "HwBinder", 8) || !std::strncmp(name, "Jit", 3) ||
          !std::strncmp(name, "Signal", 6) || !std::strncmp(name, "Heap", 4) || !std::strncmp(name, "Reference", 9) ||
          !std::strncmp(name, "Finalizer", 9) || !std::strncmp(name, "Profile", 7) || !std::strncmp(name, "ADB", 3))
        continue;
      unsigned long long ut = 0, st = 0;   // fields 14 and 15; the first token after the name is field 3
      if (std::sscanf(close + 1, " %*s %*s %*s %*s %*s %*s %*s %*s %*s %*s %*s %llu %llu", &ut, &st) != 2) continue;
      busy.emplace_back(ut + st, int32_t(tid));
    }
    closedir(dir);
  }
  std::sort(busy.begin(), busy.end(), [](const auto &a, const auto &b) { return a.first > b.first; });
  std::vector<int32_t> tids{self};
  for (const auto &b : busy) {
    if (tids.size() >= kMaxHintThreads) break;
    tids.push_back(b.second);
  }
  return tids;
}

void hint_frame() {
  static int64_t session_target = kFrameNs;
  const auto now = std::chrono::steady_clock::now();
  if (!hint.tried) {
    hint.tried = true;
    pthread_setname_np(pthread_self(), "renderer");
    void *lib = dlopen("libandroid.so", RTLD_NOW | RTLD_LOCAL);
    auto get_manager = lib ? reinterpret_cast<void *(*)()>(dlsym(lib, "APerformanceHint_getManager")) : nullptr;
    auto create = lib ? reinterpret_cast<void *(*)(void *, const int32_t *, size_t, int64_t)>(dlsym(lib, "APerformanceHint_createSession")) : nullptr;
    hint.report = lib ? reinterpret_cast<void (*)(void *, int64_t)>(dlsym(lib, "APerformanceHint_reportActualWorkDuration")) : nullptr;
    hint.close = lib ? reinterpret_cast<void (*)(void *)>(dlsym(lib, "APerformanceHint_closeSession")) : nullptr;
    hint.create = create;
    void *manager = get_manager ? get_manager() : nullptr;
    hint.manager = manager;
    if (manager && create && hint.report) {
      const std::vector<int32_t> tids = hint_threads();
      hint.session = create(manager, tids.data(), tids.size(), kFrameNs);
    }
    D2LOG("[perf] Android performance hints (ADPF): %s\n", hint.session ? "on, 60 FPS target, key threads only" : "not available on this system");
    hint.last = now;
    return;
  }
  if (hint.session && hint.close && (g_busy_ready.exchange(false) || session_target != g_hint_target)) {
    std::vector<int32_t> tids{int32_t(gettid())};
    {
      std::lock_guard<std::mutex> hold(g_busy_lock);
      for (int32_t t : g_busy_tids)
        if (t != tids[0] && tids.size() < kMaxHintThreads) tids.push_back(t);
    }
    if (tids.size() == 1) tids = hint_threads();   // asked before the first measurement
    const bool same_target = session_target == g_hint_target;
    session_target = g_hint_target;   // refused or not, ask once
    if (void *next = hint.create(hint.manager, tids.data(), tids.size(), g_hint_target)) {   // null when a thread just ended: keep the old one
      hint.close(hint.session);
      hint.session = next;
      if (same_target) D2LOG("[perf] performance hints now follow the %zu busiest threads\n", tids.size());
    }
  }
  if (hint.session && hint.report) {
    const int64_t ns = std::chrono::duration_cast<std::chrono::nanoseconds>(now - hint.last).count();
    if (ns > 0 && ns < 2000000000LL) hint.report(hint.session, ns);
  }
  hint.last = now;
}

// Every 2 s: which threads did the most work? The busiest goes to the fastest core and the second to the next cluster, so
// neither drifts to the slow cores. Phones with only two clusters (4 fast + 4 slow, most mid-range ones) have no middle:
// both threads go to the fast cluster. The same list keeps the performance-hint session on the right threads.
// Keeping three threads there and undoing what the system changes (kThreeKept) looked right in theory and was measured
// slower on a Mali-G615 MC6 phone: 55 instead of 59 FPS in the hall.
void steer_loop() {
  pthread_setname_np(pthread_self(), "core steering");
  std::vector<std::pair<int, unsigned>> cores;
  unsigned lo = ~0u, hi = 0;
  for (int cpu = 0; cpu < CPU_SETSIZE && cpu < 64; ++cpu) {
    char path[96];
    std::snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%d/cpufreq/cpuinfo_max_freq", cpu);
    FILE *f = std::fopen(path, "r");
    if (!f) { if (cpu > 16) break; continue; }
    unsigned khz = 0;
    if (std::fscanf(f, "%u", &khz) == 1 && khz) {
      cores.emplace_back(cpu, khz);
      lo = std::min(lo, khz);
      hi = std::max(hi, khz);
    }
    std::fclose(f);
  }
  cpu_set_t first_set, second_set, all;
  CPU_ZERO(&first_set); CPU_ZERO(&second_set); CPU_ZERO(&all);
  for (int cpu = 0; cpu < 64; ++cpu) CPU_SET(cpu, &all);
  int n_prime = 0, n_mid = 0;
  for (auto &c : cores) {
    if (c.second == hi) { CPU_SET(c.first, &first_set); n_prime++; }
    else if (c.second > lo) { CPU_SET(c.first, &second_set); n_mid++; }
  }
  const bool steer = !cores.empty() && lo != hi;
  if (steer && n_mid == 0) {
    if (n_prime >= 2) second_set = first_set;
    else second_set = all;
  }
  if (steer) D2LOG("[perf] clusters: %d fastest cores (%u MHz), %d middle, %d slowest (%u MHz)\n", n_prime, hi / 1000, n_mid,
                   int(cores.size()) - n_prime - n_mid, lo / 1000);
  else D2LOG("[perf] one kind of CPU core: threads are not steered\n");

  // A thread that lost its place gets every fast core instead of one cluster: the system had a reason to move it.
  cpu_set_t any_fast;
  CPU_OR(&any_fast, &first_set, &second_set);

  struct Steered { int tid; bool prime; cpu_set_t want; };
  std::vector<Steered> steered;
  std::map<int, unsigned long long> last_ticks;
  std::vector<int32_t> hinted;
  bool first_blocked = false, logged = false;
  unsigned undone = 0;
  int plan = g_plan.load();
  auto release = [&](int tid) { sched_setaffinity(tid, sizeof all, &all); };
  auto place = [&](int tid, bool prime) {
    if (prime && !first_blocked && plan != kPairTogether) {
      if (sched_setaffinity(tid, sizeof first_set, &first_set) == 0) { steered.push_back({tid, true, first_set}); return 0; }
      if (errno == EINVAL) first_blocked = true;   // some systems reserve the fastest core
    }
    const int rc = sched_setaffinity(tid, sizeof second_set, &second_set);
    if (rc == 0) steered.push_back({tid, prime, second_set});
    return rc;
  };
  for (unsigned scan = 1; enabled.load(); scan++) {
    std::this_thread::sleep_for(std::chrono::seconds(2));
    if (!enabled.load()) break;
    std::vector<std::pair<unsigned long long, int>> busy;
    if (DIR *dir = opendir("/proc/self/task")) {
      while (dirent *e = readdir(dir)) {
        const int tid = std::atoi(e->d_name);
        if (tid <= 0) continue;
        char path[64], buf[1024] = {};
        std::snprintf(path, sizeof path, "/proc/self/task/%d/stat", tid);
        FILE *f = std::fopen(path, "r");
        if (!f) continue;
        const size_t n = std::fread(buf, 1, sizeof buf - 1, f);
        std::fclose(f);
        buf[n] = 0;
        const char *close = std::strrchr(buf, ')');
        unsigned long long ut = 0, st = 0;   // fields 14 and 15; the first token after the name is field 3
        if (!close || std::sscanf(close + 1, " %*s %*s %*s %*s %*s %*s %*s %*s %*s %*s %*s %llu %llu", &ut, &st) != 2) continue;
        const unsigned long long ticks = ut + st;
        const auto it = last_ticks.find(tid);
        if (it != last_ticks.end() && ticks > it->second) busy.emplace_back(ticks - it->second, tid);
        last_ticks[tid] = ticks;
      }
      closedir(dir);
    }
    if (busy.size() < 2) continue;
    std::sort(busy.begin(), busy.end(), [](const auto &a, const auto &b) { return a.first > b.first; });
    if (scan % 30 == 8) {   // after 16 s, then once a minute
      std::vector<int32_t> tids;
      for (const auto &b : busy)
        if (tids.size() < kMaxHintThreads - 1 && b.first >= 4) tids.push_back(b.second);   // 2% of a core or more
      std::vector<int32_t> sorted = tids;
      std::sort(sorted.begin(), sorted.end());
      if (!tids.empty() && sorted != hinted) {
        hinted = sorted;
        std::lock_guard<std::mutex> hold(g_busy_lock);
        g_busy_tids = tids;
        g_busy_ready = true;
      }
    }
    if (!steer) continue;
    if (const int next = g_plan.load(); next != plan) {
      for (const auto &t : steered) release(t.tid);
      steered.clear();
      plan = next;
    }
    if (plan == kNoSteering) continue;
    const size_t max_steered = plan == kThreeKept && n_prime + n_mid >= 4 ? 3 : 2;   // leave a fast core for the vertex helpers
    const auto ticks_of = [&](int tid) {
      for (const auto &b : busy) if (b.second == tid) return b.first;
      return 0ull;
    };
    // The first two always, the third only when it does real work (an eighth of a core).
    std::vector<int> pick;
    for (size_t i = 0; i < busy.size() && i < max_steered; i++)
      if (i < 2 || busy[i].first * 8 >= 2ull * static_cast<unsigned long long>(sysconf(_SC_CLK_TCK))) pick.push_back(busy[i].second);
    // Keep the thread on the fastest core unless another one is noticeably busier (>15%).
    int prime_tid = pick[0];
    if (plan == kPairOnce) {
      bool keep = false;
      for (const auto &t : steered)
        if (t.prime && t.tid != pick[0] && ticks_of(t.tid) && busy[0].first * 100 <= ticks_of(t.tid) * 115) keep = true;
      if (keep) continue;
    }
    for (const auto &t : steered)
      if (t.prime && std::find(pick.begin(), pick.end(), t.tid) != pick.end() && busy[0].first * 100 <= ticks_of(t.tid) * 115) prime_tid = t.tid;
    bool same = steered.size() == pick.size();
    for (const auto &t : steered)
      if (std::find(pick.begin(), pick.end(), t.tid) == pick.end() || t.prime != (t.tid == prime_tid)) same = false;
    if (same) {
      if (plan == kPairOnce) continue;
      for (auto &t : steered) {
        cpu_set_t now;
        CPU_ZERO(&now);
        if (sched_getaffinity(t.tid, sizeof now, &now) != 0 || CPU_EQUAL(&now, &t.want)) continue;
        if (++undone <= 3 || undone % 100 == 0) D2LOG("[perf] the system moved thread %d off its core (%u times): it may now use every fast core\n", t.tid, undone);
        const cpu_set_t &back = plan == kPairTogether ? second_set : any_fast;
        t.want = back;
        if (sched_setaffinity(t.tid, sizeof back, &back) == 0) sched_getaffinity(t.tid, sizeof t.want, &t.want);   // a parked core may be missing
      }
      continue;
    }
    for (const auto &t : steered)
      if (std::find(pick.begin(), pick.end(), t.tid) == pick.end()) release(t.tid);   // no longer busy: every core again
    steered.clear();
    std::string line;
    for (int tid : pick) {
      const int rc = place(tid, tid == prime_tid);
      line += " " + std::to_string(tid) + (tid == prime_tid && !first_blocked ? "=fastest" : "=fast") + (rc ? "(refused)" : "");
    }
    if (!logged) D2LOG("[perf] core steering:%s\n", line.c_str());
    logged = true;
  }
  for (const auto &t : steered) release(t.tid);
  affinity_started = false;
  D2LOG("[perf] performance mode off: threads may use every core again\n");
}

// Pinning every thread to the fast cores starved the vertex-fetch helpers, so by default we only steer the
// single busiest thread to the prime core and the second busiest to the mid/performance cluster, leaving worker
// threads free. D2_PERF_AFFINITY=0 disables it; D2_PERF_AFFINITY=all uses the legacy all-threads pin.
void on_present(bool want) {
  enabled = want;
  static const int mode = [] {
    const char *e = std::getenv("D2_PERF_AFFINITY");
    if (!e || !*e) return 1;
    if (!std::strcmp(e, "0")) return 0;
    if (!std::strcmp(e, "all")) return 2;
    return 1;
  }();
  if (want && mode != 0 && !affinity_started.exchange(true))
    std::thread(mode == 2 ? affinity_loop : steer_loop).detach();
  if (want) hint_frame();
  else hint.last = std::chrono::steady_clock::now();
}
}  // namespace perf

// ---- Performance report ----
// Always: one line every 1800 frames with the real frame rate and the settings in use (cheap: one clock read per frame).
// Diagnostic mode: a full breakdown every 5 s, so a log says what holds the game back (game code, renderer or GPU).
namespace report {
using Clock = std::chrono::steady_clock;
const Clock::time_point t_start = Clock::now();
struct Window {
  uint32_t bins[201] = {};   // frame times in 1 ms steps; the last one is "200 ms or more"
  uint32_t frames = 0;
  double sum = 0, max = 0;
  void add(double ms) { bins[std::min(200, int(ms))]++; frames++; sum += ms; max = std::max(max, ms); }
  int percentile(double p) const {
    uint32_t left = uint32_t(frames * p);
    for (int i = 0; i < 201; i++) { if (bins[i] > left) return i + 1; left -= bins[i]; }
    return 201;
  }
  double fps() const { return sum > 0 ? frames * 1000.0 / sum : 0; }
};
Window normal, detail;
double cap_sleep_ms = 0;   // time given back by the FPS limit since the last detailed report
std::string config;        // settings in use, one line

// 0 = none ... 3 = severe (the system is already slowing the chip down); headroom 1.0 = the severe threshold.
void thermal(int *status, float *headroom) {
  static void *lib = dlopen("libandroid.so", RTLD_NOW | RTLD_LOCAL);
  static auto acquire = lib ? reinterpret_cast<void *(*)()>(dlsym(lib, "AThermal_acquireManager")) : nullptr;
  static auto get_status = lib ? reinterpret_cast<int (*)(void *)>(dlsym(lib, "AThermal_getCurrentThermalStatus")) : nullptr;
  static auto get_headroom = lib ? reinterpret_cast<float (*)(void *, int)>(dlsym(lib, "AThermal_getThermalHeadroom")) : nullptr;
  static void *manager = acquire ? acquire() : nullptr;
  static float last = -1.f;
  static Clock::time_point asked{};
  *status = manager && get_status ? get_status(manager) : -1;
  const auto now = Clock::now();
  if (manager && get_headroom && now - asked > std::chrono::seconds(10)) {   // the system refuses to answer more often
    asked = now;
    const float h = get_headroom(manager, 0);
    if (h == h) last = h;
  }
  *headroom = last;
}

void settings(const D2AndroidConfig &c, uint32_t w, uint32_t h, uint32_t rw, uint32_t rh, bool filters) {
  char line[320];
  std::snprintf(line, sizeof line, "window %ux%u, scene %ux%u, vsync=%d cap=%u speed=%u early=%d perf=%d upscaler=%u filters=%s fit=%u diag=%d",
                w, h, rw, rh, c.vsync ? 1 : 0, c.fps_cap, c.speed_pct, c.early_flip ? 1 : 0, c.perf_mode ? 1 : 0, c.upscaler,
                filters ? "on" : "off", c.picture_fit, c.diag ? 1 : 0);
  if (config == line) return;
  config = line;
  D2LOG("[config] %.0fs %s\n", std::chrono::duration<double>(Clock::now() - t_start).count(), line);
  normal = {};   // never mix two configurations in one average
  detail = {};
  tr::diag_sums = {};
  cap_sleep_ms = 0;
}

// Comparison test (System tab of the in-game options): the same scene with each way of placing the threads, 15 s each,
// forwards and then backwards so that a phone that heats up does not favour whoever ran first. The first 4 s of each turn
// are not counted: the threads are moved up to 2 s after the plan changes and the clocks need a moment to settle.
namespace compare {
struct Variant { const char *name; int plan; int64_t target; };
constexpr Variant kVariants[] = {
    {"A no steering", perf::kNoSteering, perf::kFrameNs},
    {"B two threads, once (default)", perf::kPairOnce, perf::kFrameNs},
    {"C three threads, kept", perf::kThreeKept, perf::kFrameNs},
    {"D two threads in one cluster", perf::kPairTogether, perf::kFrameNs},
    {"E default + higher clock request", perf::kPairOnce, 13000000},
};
constexpr int kCount = int(std::size(kVariants)), kTurns = kCount * 2;
constexpr double kWait = 15, kTurn = 15, kSkip = 4;
int turn = -2;   // -2 = not running, -1 = waiting for the player to close the menu
Clock::time_point at{};
Window total[kCount], now_window;
uint64_t draws0 = 0;
bool counting = false;

int variant_of(int t) { return t < kCount ? t : kTurns - 1 - t; }
void choose(int plan, int64_t target) { perf::g_plan = plan; perf::g_hint_target = target; }

void frame(double ms, bool usable) {
  const auto now = Clock::now();
  if (d2_android_compare_asked()) {
    if (turn != -2) { D2LOG("[diag] compare: cancelled\n"); choose(perf::kPairOnce, perf::kFrameNs); turn = -2; return; }
    D2LOG("[diag] compare: starts in %.0f s | %s\n", kWait, config.c_str());
    turn = -1; at = now;
    for (auto &w : total) w = {};
    return;
  }
  if (turn == -2) return;
  const double in = std::chrono::duration<double>(now - at).count();
  if (turn == -1) { if (in < kWait) return; }
  else {
    if (in >= kSkip && !counting) { counting = true; now_window = {}; draws0 = g.draws; }
    else if (counting && usable) { now_window.add(ms); total[variant_of(turn)].add(ms); }
    if (in < kTurn) return;
    int status; float headroom;
    thermal(&status, &headroom);
    D2LOG("[diag] compare %d/%d %s: %.1f FPS, 95%% under %d ms, worst %.0f ms, draws=%.0f thermal=%d headroom=%.2f\n", turn + 1, kTurns,
          kVariants[variant_of(turn)].name, now_window.fps(), now_window.percentile(0.95), now_window.max,
          now_window.frames ? double(g.draws - draws0) / now_window.frames : 0.0, status, headroom);
  }
  turn++;
  at = now;
  counting = false;
  if (turn < kTurns) { choose(kVariants[variant_of(turn)].plan, kVariants[variant_of(turn)].target); return; }
  for (int i = 0; i < kCount; i++)
    D2LOG("[diag] compare result %s: %.1f FPS, 95%% under %d ms\n", kVariants[i].name, total[i].fps(), total[i].percentile(0.95));
  choose(perf::kPairOnce, perf::kFrameNs);
  turn = -2;
  d2_android_compare_finished();
}

// What the player sees while it runs; empty = nothing.
void label(char *out, size_t cap, bool pt) {
  static Clock::time_point done{};
  static int was = -2;
  const auto now = Clock::now();
  if (was == kTurns - 1 && turn == -2) done = now;
  was = turn;
  out[0] = 0;
  const int left = int(kWait - std::chrono::duration<double>(now - at).count() + 0.99);
  if (turn == -1) std::snprintf(out, cap, pt ? "TESTE EM %d s: feche o menu e fique parado" : "TEST IN %d s: close the menu and stand still", std::max(0, left));
  else if (turn >= 0) std::snprintf(out, cap, pt ? "TESTE %d/%d: fique parado" : "TEST %d/%d: stand still", turn + 1, kTurns);
  else if (done != Clock::time_point{} && now - done < std::chrono::seconds(12)) std::snprintf(out, cap, "%s", pt ? "TESTE PRONTO: envie o log" : "TEST DONE: send the log");
}
}  // namespace compare

void frame(bool diag) {
  static Clock::time_point last{}, since{};
  static bool was = false;
  const auto now = Clock::now();
  const double ms = std::chrono::duration<double, std::milli>(now - last).count();
  const bool usable = last != Clock::time_point{} && ms < 2000.0;   // not the time spent in the background
  last = now;
  if (diag != was) { was = diag; since = now; detail = {}; tr::diag_sums = {}; cap_sleep_ms = 0; }
  compare::frame(ms, usable);
  if (!usable) return;
  normal.add(ms);
  if (normal.frames >= 1800) {
    int status; float headroom;
    thermal(&status, &headroom);
    D2LOG("[fps] last %u frames: %.1f FPS, 95%% under %d ms, worst %.0f ms, thermal=%d headroom=%.2f | %s\n", normal.frames, normal.fps(),
          normal.percentile(0.95), normal.max, status, headroom, config.c_str());
    normal = {};
  }
  if (!diag) return;
  detail.add(ms);
  if (now - since < std::chrono::seconds(5) || !detail.frames) return;
  since = now;
  const tr::DiagSums d = tr::diag_sums;
  const double n = d.frames ? double(d.frames) : 1.0, period = detail.sum / detail.frames;
  const double render = (d.record + d.geom + d.draw) / n, cap = cap_sleep_ms / n;
  int status; float headroom;
  thermal(&status, &headroom);
  D2LOG("[diag] %.0fs %.1f FPS | frame avg=%.1f 95%%=%d max=%.0f ms | gpu=%.1f | render thread=%.1f: record=%.1f (textures=%.1f, waiting for gpu=%.1f) "
        "geometry=%.1f (wait=%.1f) draw+present=%.1f (wait=%.1f acquire=%.1f present=%.1f) | game and waits=%.1f, fps limit=%.1f | "
        "draws=%.0f vertices=%.0f textures=%zu | thermal=%d headroom=%.2f\n",
        std::chrono::duration<double>(now - t_start).count(), detail.fps(), period, detail.percentile(0.95), detail.max,
        d.gpu_frames ? d.gpu / double(d.gpu_frames) : -1.0, render, d.record / n, d.tex / n, d.wait_begin / n, d.geom / n, d.wait_upload / n,
        d.draw / n, d.wait_draw / n, d.wait_acquire / n, d.wait_present / n, std::max(0.0, period - render - cap), cap,
        double(d.draws) / n, double(d.verts) / n, tr::tex_cache.size(), status, headroom);
  char threads[640] = {};
  d2_android_thread_report(threads, sizeof threads);
  D2LOG("[diag] threads: %s\n", threads);
  detail = {};
  tr::diag_sums = {};
  cap_sleep_ms = 0;
}
}  // namespace report

extern "C" {

void rsx_vulkan_backend_present(void) {
  if (!g.initialized || g.closed || !g.renderer) return;
  try {
    // The app was minimised (surface destroyed) or restored (new surface): pause here, then rebuild the swapchain.
    {
      std::unique_lock<std::mutex> lock(g_window_mutex);
      if (g.surface_lost || g_window == nullptr || g_window_gen != g.window_gen) {
        if (!g_window || g.surface_lost) D2LOG("[vulkan] surface %s; pausing until the window returns\n", g_window ? "lost" : "destroyed");
        const auto t0 = std::chrono::steady_clock::now();
        guest_clock_pause(true);
        d2_android_audio_pause(1);
        while (!g.closed) {
          const bool fresh = g_window != nullptr && g_window_gen != g.window_gen;
          if (fresh) break;
          // A lost surface the Activity never reported: after 3 s try the window we still have.
          if (g.surface_lost && g_window != nullptr && std::chrono::steady_clock::now() - t0 > std::chrono::seconds(3)) break;
          g_window_cv.wait_for(lock, std::chrono::milliseconds(100));
        }
        d2_android_audio_pause(0);
        guest_clock_pause(false);
        if (g.closed || !g_window) return;
        ANativeWindow *next = g_window;
        const uint64_t gen = g_window_gen;
        ANativeWindow_acquire(next);
        lock.unlock();
        if (!g.renderer->replaceWindow(next)) {
          ANativeWindow_release(next);
          D2LOG("[vulkan] could not create a surface on the new window\n");
          g.closed = true;
          return;
        }
        if (g.window) ANativeWindow_release(g.window);
        g.window = next;
        g.window_gen = gen;
        g.surface_lost = false;
        D2LOG("[vulkan] surface recreated after %.1f s\n",
              std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count());
        window_force_resize = true;
        // The frame that was being built, and every cached texture, are rebuilt from guest memory: a map that loaded while
        // the app was in the background must not be drawn with textures cached before it.
        tr::drop_frame();
        tr::flush_textures(*g.renderer);
      }
    }
    uint32_t w = (uint32_t)ANativeWindow_getWidth(g.window), h = (uint32_t)ANativeWindow_getHeight(g.window);
    if (w < 2 || h < 2) return;
    d2_android_options_tick();
    const D2AndroidConfig settings = d2_android_config_snapshot();
    g_speed_pct.store(settings.speed_pct >= 100u && settings.speed_pct <= 300u ? settings.speed_pct : 100u,
                      std::memory_order_relaxed);
    tr::d2_early_flip = settings.early_flip;
    perf::on_present(settings.perf_mode);
    {
      static bool timing = false;
      if (settings.diag != timing) { timing = settings.diag; g.renderer->setGpuTiming(timing); }
    }
    // Allow internal resolution scaling below 100% with Original (bilinear), HD (FSR 1.0), and Pixel Perfect (nearest).
    const float desired_scale = (settings.buffer_pct < 100) ? float(settings.buffer_pct) / 100.f : 1.f;
    const bool is_fsr = (settings.upscaler == 1);
    const bool is_pp = (settings.upscaler == 2);
    g.renderer->setRenderScale(desired_scale);
    g.renderer->setPresentationMode(is_pp, settings.picture_fit);
    bool filters_on = false;
    {   // image filters + AMD FSR 1.0 RCAS (same strengths as rsx_vulkan_backend.cpp)
      static const float sharpen[4] = {0.f, 0.3f, 0.6f, 1.0f}, scan[4] = {0.f, 0.2f, 0.4f, 0.6f}, mask[4] = {0.f, 0.25f, 0.5f, 0.75f},
                         vig[4] = {0.f, 0.3f, 0.55f, 0.8f}, sat[4] = {1.f, 1.15f, 1.3f, 1.5f}, con[4] = {1.f, 1.05f, 1.1f, 1.15f},
                         rcas[4] = {0.5f, 0.7f, 0.87f, 1.0f};
      const std::array<float, 8> params{sharpen[settings.sharpen], scan[settings.scanlines], mask[settings.crt_mask], vig[settings.vignette],
                                        sat[settings.vivid], con[settings.vivid], settings.aa ? 1.f : 0.f,
                                        is_fsr ? rcas[settings.sharpen] : 0.f};
      const bool active = !is_pp && (settings.sharpen || settings.scanlines || settings.crt_mask || settings.vignette || settings.vivid || settings.aa || is_fsr);
      static std::array<float, 8> last_params{-1.f};
      static bool last_active = false, first = true;
      filters_on = active;
      if (first || params != last_params || active != last_active) {
        first = false; last_params = params; last_active = active;
        g.renderer->setPostParams(params, active);
        D2LOG("[vulkan] image filters %s (mode=%u fit=%u fpscap=%u)\n", active ? "on" : "off", settings.upscaler, settings.picture_fit, settings.fps_cap);
      }
    }
    static uint32_t last_w = 0, last_h = 0;
    static bool last_vsync = true;
    const bool want_vsync = settings.vsync && (settings.speed_pct <= 100u);
    if (window_force_resize) { last_w = last_h = 0; window_force_resize = false; }
    if (g.renderer->needsResize() || w != last_w || h != last_h || want_vsync != last_vsync) {
      if (w != last_w || h != last_h || want_vsync != last_vsync)
        D2LOG("[vulkan] swapchain resize %ux%u (vsync=%d)\n", w, h, want_vsync ? 1 : 0);
      last_w = w; last_h = h; last_vsync = want_vsync;
      if (!g.renderer->resize(w, h, want_vsync)) return;
    }
    uint32_t rw = w, rh = h;
    g.renderer->renderExtent(rw, rh);
    {
      static uint32_t logged_w = 0, logged_h = 0;
      if (rw != logged_w || rh != logged_h) { logged_w = rw; logged_h = rh; D2LOG("[vulkan] rendering at %ux%u (window %ux%u)\n", rw, rh, w, h); }
    }
    report::settings(settings, w, h, rw, rh, filters_on);
    tr::ui_begin(rw, rh);
    if (settings.show_fps) draw_fps_counter(rw, rh, settings.show_fps, settings.fps_pos);
    {
      char text[96];
      report::compare::label(text, sizeof text, settings.lang == 0);
      if (text[0]) {
        const float k = std::max(0.6f, float(rh) / 720.f), size = 26.f * k;
        tr::ui_text_outline((float(rw) - tr::ui_text_width(text, size)) / 2.f, 14.f * k, text, size, {1.f, 0.9f, 0.4f, 1.f}, {0.03f, 0.01f, 0.09f, 1.f}, 2.f * k);
      }
    }
    draw_system_dialog(rw, rh, settings.lang == 0);
    const bool presented = tr::submit(*g.renderer, rw, rh, g.clear, tr::guest_w, tr::guest_h);
    if (presented) {
      if (settings.fps_cap == 30 || settings.fps_cap == 60 || settings.fps_cap == 120) {
        using namespace std::chrono;
        static steady_clock::time_point next_frame{};
        const auto period = nanoseconds(1000000000LL / settings.fps_cap);
        const auto now = steady_clock::now();
        if (next_frame == steady_clock::time_point{} || now > next_frame + period * 2)
          next_frame = now + period;
        else {
          if (now < next_frame) {
            std::this_thread::sleep_until(next_frame);
            report::cap_sleep_ms += duration<double, std::milli>(steady_clock::now() - now).count();
          }
          next_frame += period;
        }
      }
      report::frame(settings.diag);
      g.frames++;
      if (g.frames == 300 || (g.frames % 1800) == 0) {
        D2LOG("[vulkan] frames=%llu draws=%llu\n", (unsigned long long)g.frames, (unsigned long long)g.draws);
        tr::print_counters();
      }
    }
  } catch (const std::exception &e) {
    D2LOG("[vulkan] present failed: %s\n", e.what());
    // VK_ERROR_SURFACE_LOST_KHR (-1000000000) is the app being minimised, not a reason to end the game.
    if (std::strstr(e.what(), "-1000000000")) { g.surface_lost = true; tr::drop_frame(); }
    else g.closed = true;
  }
}

} // extern "C"
#endif // __ANDROID__

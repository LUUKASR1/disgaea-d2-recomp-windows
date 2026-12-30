#pragma once
#include <cstddef>

struct D2AndroidConfig {
    unsigned scale_pct = 100;
    unsigned buffer_pct = 100;
    unsigned out_res = 0;      // 0 = Screen/native, 1 = 1080p, 2 = 720p, 3 = 540p
    unsigned upscaler = 0;     // 0 = Original (Bilinear), 1 = HD (AMD FSR 1.0), 2 = Pixel Perfect (Nearest)
    unsigned picture_fit = 0;  // 0 = Fit (16:9), 1 = Stretch, 2 = Fill (zoom crop)
    unsigned fps_cap = 0;      // 0 = Display/Screen, 30, 60, 120
    unsigned speed_pct = 100;  // 100 = 1x, 150 = 1.5x, 200 = 2x, 300 = 3x
    bool vsync = true;
    bool early_flip = true;
    unsigned show_fps = 0;     // 0 = off, 1 = simple, 2 = detailed
    unsigned fps_pos = 0;      // 0 = TL, 1 = TR, 2 = BL, 3 = BR
    bool perf_mode = true;
    bool mouse = true;         // touch-as-mouse on menus and battle map
    bool skip_movies = true;   // on some phones the opening video is black with sound
    bool game_text_pt = true;  // 1 = PT-BR translation overlay, 0 = original game text
    bool trophy_lock = false;
    bool diag = false;         // diagnostic mode: performance report in the log every 5 s
    unsigned lang = 0;         // 0 = pt, 1 = en
    unsigned tc_mode = 0;      // 0 = auto, 1 = always, 2 = never
    unsigned tc_size = 100;    // 80, 100, 120, 140
    unsigned tc_alpha = 45;    // 30, 45, 60, 80
    bool tc_haptic = true;
    bool tc_lstick = false;
    bool tc_rstick = false;
    unsigned sharpen = 0, scanlines = 0, crt_mask = 0, vignette = 0, vivid = 0, aa = 0;
};

enum D2AndroidUiEvent {
    D2_UI_CFG_SYNC = 1,
    D2_UI_OPEN_SAVES = 2,
    D2_UI_OPEN_TROPHIES = 3,
    D2_UI_OPEN_LAUNCHER = 4,
    D2_UI_QUIT_GAME = 5,
};

D2AndroidConfig d2_android_config_snapshot(void);
void d2_android_options_tick(void);
bool d2_android_diag(void);           // diagnostic mode, cheap enough to ask on every draw
bool d2_android_compare_asked(void);       // the player started (or cancelled) the comparison test since the last call
void d2_android_compare_finished(void);
void d2_android_thread_report(char* out, size_t cap);   // d2_core_entry.cpp: busiest threads since the last call
extern "C" void d2_android_touch_event(int action, int x, int y);
extern "C" int d2_android_ui_event_pop(int* kind, int* arg);

/* Game-side entry exported by libd2game.so (compiled on the device from the user's lifted game). */
#include "d2_split_bridge.h"

extern "C" {
void ppu_recomp_register(void);
void d2_spu_register_all(void) __attribute__((weak));
void d2_register_audio(void);
void d2_register_debug_warp(void);
void d2_register_cheats(void);
int d2_cheats_used(void);
}

#if D2_GAME_VERSION == 140
static constexpr uint32_t kEntry = 0x461000u, kToc = 0x47DF98u;
#elif D2_GAME_VERSION == 130
static constexpr uint32_t kEntry = 0x450FF8u, kToc = 0x46DF28u;
#else
static constexpr uint32_t kEntry = 0x3E0EE8u, kToc = 0x3FDE60u;
#endif

static void spu_reg_safe(void) { if (d2_spu_register_all) d2_spu_register_all(); }

static const D2GameBridge kBridge = {
    1u,
    (uint32_t)D2_GAME_VERSION,
    kEntry,
    kToc,
    function_table,
    function_table_count,
    ppu_recomp_register,
    spu_reg_safe,
    d2_register_audio,
    d2_register_debug_warp,
    d2_register_cheats,
    d2_cheats_used,
    d2_cheats_snapshot,
    d2_cheats_fields,
    d2_cheats_set_general,
    d2_cheats_set_toggle,
    d2_cheats_set_exp_multiplier,
    d2_cheats_disable_all,
    d2_cheats_preset,
    d2_cheats_select_unit,
    d2_cheats_set_character,
#ifdef D2_NATIVE_UI
    d2_native_options_available,
    d2_native_page_open,
    d2_native_publish,
    d2_native_take_action,
    d2_native_hand,
    d2_native_button_at,
    d2_native_pointer,
    d2_native_camera,
    d2_native_zoom,
    d2_native_map,
    d2_native_map_click,
    d2_native_map_answer,
    d2_native_targets,
#else
    nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr,
    nullptr, nullptr, nullptr, nullptr, nullptr, nullptr,
#endif
};

extern "C" __attribute__((visibility("default")))
const D2GameBridge* d2_game_get_bridge(void)
{
    return &kBridge;
}

/* Runtime-side state for Android split loading (libd2runtime.so + libd2game.so). */
#ifdef D2_ANDROID_SPLIT
#include "d2_split_bridge.h"

namespace {
const D2GameBridge* g_bridge = nullptr;
}

extern "C" {
const func_entry* d2_dyn_function_table = nullptr;
uint64_t d2_dyn_function_table_count = 0;

uint32_t d2_dyn_game_version(void) { return g_bridge ? g_bridge->game_version : 140; }
uint32_t d2_dyn_expected_entry(void) { return g_bridge ? g_bridge->expected_entry : 0x461000u; }
uint32_t d2_dyn_expected_toc(void) { return g_bridge ? g_bridge->expected_toc : 0x47DF98u; }
void d2_dyn_ppu_register(void) { if (g_bridge && g_bridge->ppu_recomp_register) g_bridge->ppu_recomp_register(); }
void d2_dyn_spu_register(void) { if (g_bridge && g_bridge->spu_register_all) g_bridge->spu_register_all(); }
void d2_dyn_register_game_hooks(void) {
    if (!g_bridge) return;
    if (g_bridge->register_audio) g_bridge->register_audio();
    if (g_bridge->register_debug_warp) g_bridge->register_debug_warp();
    if (g_bridge->register_cheats) g_bridge->register_cheats();
}
int d2_split_cheats_used(void) { return (g_bridge && g_bridge->cheats_used) ? g_bridge->cheats_used() : 0; }
}

const D2GameBridge* d2_split_bridge(void) { return g_bridge; }

void d2_split_register_game(const D2GameBridge* bridge)
{
    g_bridge = bridge;
    d2_dyn_function_table = bridge ? bridge->func_table : nullptr;
    d2_dyn_function_table_count = bridge ? bridge->func_table_count : 0;
}
#endif

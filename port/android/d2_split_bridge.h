#pragma once
#include <cstdint>
#include "ppu_recomp.h"
#include "src/d2_cheats.h"
#include "src/d2_native_options.h"

struct D2GameBridge {
    uint32_t abi_version;
    uint32_t game_version;
    uint32_t expected_entry;
    uint32_t expected_toc;
    const func_entry* func_table;
    uint64_t func_table_count;
    void (*ppu_recomp_register)(void);
    void (*spu_register_all)(void);
    void (*register_audio)(void);
    void (*register_debug_warp)(void);
    void (*register_cheats)(void);
    int (*cheats_used)(void);
    int (*cheats_snapshot)(D2CheatsSnapshot*);
    unsigned (*cheats_fields)(int, const D2CheatsField**);
    int (*cheats_set_general)(const char*, uint64_t, uint64_t);
    int (*cheats_set_toggle)(const char*, int);
    int (*cheats_set_exp)(unsigned);
    int (*cheats_disable_all)(void);
    int (*cheats_preset)(int, unsigned);
    void (*cheats_select_unit)(int);
    int (*cheats_set_character)(unsigned, const char*, uint64_t, uint64_t);
    int (*native_options_available)(void);
    int (*native_page_open)(void);
    void (*native_publish)(const D2NativePage*);
    int (*native_take_action)(D2NativeAction*);
    int (*native_hand)(int*, int*, int[4]);
    unsigned (*native_button_at)(int, int);
    void (*native_pointer)(int, int, int);
    int (*native_camera)(void);
    void (*native_zoom)(int);
    int (*native_map)(void);
    void (*native_map_click)(int, int);
    int (*native_map_answer)(void);
    int (*native_targets)(void);
};

#ifdef D2_ANDROID_SPLIT
const D2GameBridge* d2_split_bridge(void);
void d2_split_register_game(const D2GameBridge* bridge);
extern "C" {
extern const func_entry* d2_dyn_function_table;
extern uint64_t d2_dyn_function_table_count;
uint32_t d2_dyn_game_version(void);
uint32_t d2_dyn_expected_entry(void);
uint32_t d2_dyn_expected_toc(void);
void d2_dyn_ppu_register(void);
void d2_dyn_spu_register(void);
void d2_dyn_register_game_hooks(void);
int d2_split_cheats_used(void);
}
#endif

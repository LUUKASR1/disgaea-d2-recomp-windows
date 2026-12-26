/* Where the menu functions and variables of d2_native_options.cpp are in each executable. The code names functions after
 * their place in 1.40 (USA); here those names become the ones of the version being built. Europe was compiled with other
 * options and was mapped by hand (order, content, callers); Japan 1.30 has the bodies of 1.40, and d2_ui_find.py looks
 * them up in the player's executable while the build is configured. */
#pragma once
#include <cstdint>

#if D2_GAME_VERSION == 130
#include "d2_ui_map_130.h"
#elif D2_GAME_VERSION == 100
#define func_0001666C func_000164C4
#define func_00049A70 func_000495B8
#define func_0004ABC8 func_0004A764
#define func_0005A39C func_0005975C
#define func_0005E798 func_0005DC18
#define func_0006A678 func_000695B8
#define func_0006AF8C func_00069EEC
#define func_0006C1A8 func_0006B20C
#define func_00077F68 func_0007703C
#define func_00081E2C func_00080CF4
#define func_000F0DCC func_000EA988
#define func_000F0DEC func_000EA9A8
#define func_000F0E1C func_000EA9D8
#define func_000F1240 func_000EAD84
#define func_000F1B34 func_000EB65C
#define func_0017CBF4 func_00174054
#define func_0017D84C func_00174B28
#define func_0018EEDC func_00185F7C
#define func_0018FCF0 func_00186D70
#define func_0018FD64 func_00186DE4
#define func_00192C60 func_00189DB4
#define func_00192D54 func_00189E94
#define func_00193C78 func_0018ACA4
#define func_00194148 func_0018B200
#define func_00194390 func_0018B3D4
#define func_00198A78 func_0018FB5C
#define func_0019971C func_001907D4
#define func_0019AE90 func_00191F0C
#define func_0019BB3C func_00192BC4
#define func_0019BF58 func_00192FE0
#define func_0019C044 func_001930C8
#define func_0019CBC4 func_00193C1C
#define func_0019CF7C func_00193FD0
#define func_0019D904 func_001948F4
#define func_0019DC84 func_00194C64
#define func_0019DF10 func_00194EDC
#define func_0019E474 func_00195444
#define func_0023F1C8 func_002333C8
#define func_0024CFDC func_00240884
#define d2_original_00049A70 d2_original_000495B8
#define d2_original_0004ABC8 d2_original_0004A764
#define d2_original_0005E798 d2_original_0005DC18
#define d2_original_00081E2C d2_original_00080CF4
#define d2_original_000F1B34 d2_original_000EB65C
#define d2_original_0017D84C d2_original_00174B28
#define d2_original_0018FCF0 d2_original_00186D70
#define d2_original_0018FD64 d2_original_00186DE4
#define d2_original_00192C60 d2_original_00189DB4
#define d2_original_00192D54 d2_original_00189E94
#define d2_original_0019AE90 d2_original_00191F0C
#define d2_original_0019BF58 d2_original_00192FE0
#define d2_original_0019C044 d2_original_001930C8
#define d2_original_0019CBC4 d2_original_00193C1C
#define d2_original_0019CF7C d2_original_00193FD0
#define d2_original_0019D904 d2_original_001948F4
#define d2_original_0019DC84 d2_original_00194C64
#define d2_original_0019DF10 d2_original_00194EDC
#define d2_original_0023F1C8 d2_original_002333C8
#define d2_original_0024CFDC d2_original_00240884
enum : uint32_t {
    SCREEN = 0x94D0D0, BUSY = 0xF9A8B0, CONFIRM = 0x40B760, CANCEL = 0x40B764, CAMERA = 0xDAC630, MAP_CURSOR = 0xEF0620,
    LAYERS = 0x1546088, TINT = 0x391EF0, WHITE = 0x14D3E78, COLOURS = 0x398610, UNITS = 0xDAC960, ACTING = 0x16777DC, BATTLE = 0x16775F0,
    NEAR_IDS = 0x1677B98, NEAR_COUNT = 0x1677CDC, FAR_IDS = 0x1677E24, FAR_COUNT = 0x1677F68,
    MAP_RETURN = 0x5F794, LAYERS_FROM = 0x18B778, LAYERS_TO = 0x190148
};
#else
enum : uint32_t {
    SCREEN = 0x9CD7D0, BUSY = 0x101AFB0, CONFIRM = 0x48BE60, CANCEL = 0x48BE64, CAMERA = 0xE2CD30, MAP_CURSOR = 0xF70D20,
    LAYERS = 0x15C6888, TINT = 0x3E6D44, WHITE = 0x1554678, COLOURS = 0x4044F8, UNITS = 0xE2D060, ACTING = 0x16F7FCC, BATTLE = 0x16F7DE0,
    NEAR_IDS = 0x16F8388, NEAR_COUNT = 0x16F84CC, FAR_IDS = 0x16F8614, FAR_COUNT = 0x16F8758,
    MAP_RETURN = 0x603E8, LAYERS_FROM = 0x1947C0, LAYERS_TO = 0x199000
};
#endif

/* The colours of the game's bar for the chosen line, and the registers that hold the limits of the map (x0, z0, x1, z1)
 * when the cursor's update is called. */
#if D2_GAME_VERSION == 100
enum : uint32_t { BAR_EDGE = COLOURS + 0x10, BAR_MIDDLE = COLOURS + 0x20 };
enum { LIMIT_X0 = 20, LIMIT_Z0 = 21, LIMIT_X1 = 19, LIMIT_Z1 = 29 };
#else
enum : uint32_t { BAR_EDGE = COLOURS + 0x340, BAR_MIDDLE = COLOURS + 0x350 };
enum { LIMIT_X0 = 21, LIMIT_Z0 = 22, LIMIT_X1 = 20, LIMIT_Z1 = 29 };
#endif

/* Between the game's thread (the options screen, src/d2_native_options.cpp) and the window's thread, which owns the
 * settings (d2_d3d12_options.inc). Rows go one way, the player's choices the other; neither side waits. */
#pragma once

struct D2NativeRow { char label[72], value[72], help[200]; bool enabled; };
enum { D2_NATIVE_ROWS = 12 };

extern "C" {
int d2_native_options_available(void);                          // 1 when this build of the game has the page
int d2_native_page_open(void);
void d2_native_publish(const D2NativeRow* rows, int count);
int d2_native_take_action(int* row, int* dir);                  // 1 and the oldest choice, or 0
int d2_native_hand(int* x, int* y);                             // the menus' pointing hand, if on screen now (1280x720)
unsigned d2_native_button_at(int x, int y);                     // CELL_PAD_CTRL_* of the button hint drawn there, or 0
int d2_menu_text_active(void);                                  // the translated font and menu texts are in use
}

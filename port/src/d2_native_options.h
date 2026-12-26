/* Between the game's thread (the options screen, src/d2_native_options.cpp) and the window's thread, which owns the
 * settings (d2_d3d12_options.inc). Pages go one way, the player's choices the other; neither side waits. */
#pragma once

struct D2NativeRow {
    char label[96], value[72], help[200];
    bool enabled;
    bool adjust;                                                // left and right change it (shown between arrows)
    bool repeat;                                                // and keep changing it while held
};
enum { D2_NATIVE_ROWS = 80 };
struct D2NativePage {
    int id;                                                     // the cursor goes back to the top when it changes
    int count;
    bool modal;                                                 // a key is being chosen: the page takes no input
    char title[48], extra[48];                                  // extra: what the square button does here, or ""
    D2NativeRow rows[D2_NATIVE_ROWS];
};
enum D2NativeKind { D2_NATIVE_ROW, D2_NATIVE_TAB, D2_NATIVE_EXTRA };
struct D2NativeAction { int kind, page, row, dir; };

extern "C" {
int d2_native_options_available(void);                          // 1 when this build of the game has the pages
int d2_native_page_open(void);
void d2_native_publish(const D2NativePage* page);
int d2_native_take_action(D2NativeAction* out);                 // 1 and the oldest choice, or 0
int d2_native_hand(int* x, int* y, int box[4]);                 // the menus' pointing hand, if on screen now (1280x720), and its window: x, y, w, h (w 0 = not known)
unsigned d2_native_button_at(int x, int y);                     // CELL_PAD_CTRL_* of the button hint drawn there, or 0
void d2_native_pointer(int on, int x, int y);                   // on: the mouse is in use, the pointer replaces the hand
int d2_native_camera(void);                                     // the player may turn and zoom the camera now
void d2_native_zoom(int steps);                                 // > 0: closer
int d2_native_map(void);                                        // the battle map's cursor is being moved now
void d2_native_map_click(int x, int y);
int d2_native_map_answer(void);                                 // 1 once when the click was on the cursor's own square, or on a target of the list
int d2_native_targets(void);                                    // a list of targets is on screen: a click on the map may choose one
int d2_native_swapped(void);                                    // this version confirms with circle
int d2_menu_text_active(void);                                  // the translated font and menu texts are in use
}

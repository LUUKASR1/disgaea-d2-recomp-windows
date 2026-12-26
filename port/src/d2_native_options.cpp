/* The port's own option pages inside the game's options screen, where the menus' hand is, and the
 * mouse pointer taking its place.
 *
 * func_0004ABC8 is the whole options screen: it reads the pad, changes the settings and draws, once per frame, and
 * returns 1 to leave. The pages below replace it while open and draw with the same functions, in the game's font. What
 * the rows are and do is up to d2_d3d12_options.inc.
 * func_0019BF58 draws the pointing hand of nearly every menu (r4 x, r5 y, r8 1 = the active one). While the mouse is in
 * use the hand is not drawn: the line it points at gets the bar the game has for some of its lists, as wide as the
 * window it is in, which is why the window and text functions are watched too. That one goes through the layers most
 * menus use; the battle's menus (commands, who to send, skills...) and some others draw at once instead, with their own
 * hands (func_0018FD64, func_0018FCF0), windows and text. func_00049A70 is the main menu, whose icons have no hand.
 * func_0005E798 tells the battle map's cursor which way to go, once per frame while it stands still; a click on a
 * square slides it there the way the game does (func_0001666C), and a click on its own square confirms.
 *
 * func_000F1B34 is the camera's control (L1/R1 turn it a quarter, square with them changes its distance): the wheel
 * changes the distance through the same function the game uses.
 *
 * func_0023F1C8 and func_0024CFDC are the lists of targets of the battle: a click on the target itself, on the map,
 * chooses its line. func_0019C044 is what lights the line of the lists that do it themselves.
 *
 * Functions are named after their place in the 1.40 executable; d2_ui_map.h says where each one is in the others. */
#include "ppu_recomp.h"
#include "d2_native_options.h"
#include "d2_ui_map.h"
#include "d2_tile_pick.h"
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <initializer_list>
#include <mutex>

void d2_original_0004ABC8(ppu_context*);
void d2_original_0019BF58(ppu_context*);
void d2_original_0019C044(ppu_context*);
void d2_original_0023F1C8(ppu_context*);
void d2_original_0024CFDC(ppu_context*);
void d2_original_00049A70(ppu_context*);
void d2_original_000F1B34(ppu_context*);
void d2_original_0019AE90(ppu_context*);
void d2_original_0019CBC4(ppu_context*);
void d2_original_0019CF7C(ppu_context*);
void d2_original_0019D904(ppu_context*);
void d2_original_0019DC84(ppu_context*);
void d2_original_0019DF10(ppu_context*);
void d2_original_0005E798(ppu_context*);
void d2_original_00081E2C(ppu_context*);
void d2_original_0017D84C(ppu_context*);
void d2_original_0018FCF0(ppu_context*);
void d2_original_0018FD64(ppu_context*);
void d2_original_00192C60(ppu_context*);
void d2_original_00192D54(ppu_context*);
void func_0005A39C(ppu_context*);   // ground height at f1 = x, f2 = z; 0 where there is none
void func_0001666C(ppu_context*);   // slide object r3 to f1, f2, f3 in f4 frames
void func_000F0DCC(ppu_context*);   // the camera is turning
void func_000F0DEC(ppu_context*);   // the camera is changing its distance
void func_000F0E1C(ppu_context*);   // distance chosen
void func_000F1240(ppu_context*);   // go to distance r3 in r4 frames
extern "C" void d2_camera_ask(const float target[4]);
extern "C" int d2_camera_get(float world_to_clip[16]);
void func_0019BF58(ppu_context*);
void func_00198A78(ppu_context*);   // the game's own bar for the chosen line of a list: layer, x, y, z, w, h, &rgba, &rgba
void func_0018EEDC(ppu_context*);   // the same bar, drawn at once: no layer
void func_0019BB3C(ppu_context*);   // filled rectangle: layer, x, y, z, w, h, &rgba, blend
void func_0019E474(ppu_context*);   // layer(root, order, 0x7f)
void func_00194148(ppu_context*);   // blend state (three calls every screen makes)
void func_00194390(ppu_context*);
void func_00193C78(ppu_context*);
void func_0019DF10(ppu_context*);   // window
void func_0019971C(ppu_context*);   // title plate
void func_0019CF7C(ppu_context*);   // text, unscaled
void func_0019CBC4(ppu_context*);   // text, scaled
void func_0017CBF4(ppu_context*);   // text width
void func_00077F68(ppu_context*);   // help bar
void func_0006AF8C(ppu_context*);   // button state: 2 = just pressed, 1 = repeat
void func_0006A678(ppu_context*);   // the press was used
void func_0006C1A8(ppu_context*);   // menu sound

extern "C" PPU_THREAD_LOCAL void (*g_trampoline_fn)(void*);

namespace {
/* Lifted code leaves a tail branch for its caller to run. */
void run(void (*f)(ppu_context*), ppu_context* ctx)
{
    f(ctx);
    while (g_trampoline_fn) {
        void (*next)(void*) = g_trampoline_fn;
        g_trampoline_fn = 0;
        next(ctx);
    }
}

enum Button { LEFT = 0, BELOW = 1, RIGHT = 2, ABOVE = 3, SQUARE = 6, L1 = 10, R1 = 13 };
enum Sound { MOVE = 3, CHANGE = 1, BACK = 7 };
constexpr float SCALE = 0.95f;                 // the options screen's own text size and line height
constexpr int LINE_TOP = 103, LINE_100 = 3230; // y = 103 + 32.3 * row
constexpr int VIEW = 15;                       // lines that fit above the help bar
constexpr int BOX_X = 0x5A, BOX_W = 0x2D0;

std::mutex page_lock;
D2NativePage page_now;
std::atomic<int> open_page{0};
int cursor = 0, top = 0, shown_id = -1;
uint64_t quiet_until = 0;                      // after a key was chosen, its own press must not act on the page
std::atomic<uint32_t> actions[8];              // 1 << 31 | page << 16 | kind << 12 | row << 1 | (dir > 0), 0 = free
std::atomic<unsigned> put{0}, take{0};
struct Hint { uint64_t seen; int x, y, w, h; unsigned button; };
enum { HINT_BOX = 0, HINT_TITLE = 4, HINTS = 6 };
std::mutex hints_lock;
Hint hints[HINTS];                             // places where a click presses a button
std::atomic<uint64_t> hand{0};                 // milliseconds << 24 | x << 12 | y
std::atomic<uint64_t> hand_box{0};             // the window it is in: x << 36 | y << 24 | w << 12 | h, 0 = none known
std::atomic<uint32_t> pointer{0};              // 1 << 31 | x << 12 | y while the mouse is in use
std::atomic<uint64_t> map_seen{0}, map_clicked{0};
std::atomic<uint32_t> map_click{0};            // 1 << 31 | x << 12 | y
std::atomic<int> map_answer{0};
struct Box { uint64_t seen; int x, y, w, h, z; uint64_t order; };   // z: 0 when it is not a window but the frame of a list
struct Text { uint64_t seen; int x, y; uint64_t order; };
Text texts[192];                                // where text was drawn lately, same thread
unsigned text_next = 0;
std::atomic<uint64_t> camera_seen{0};
std::atomic<int> camera_zoom{0};
Box boxes[96];                                 // windows drawn lately; only the thread that draws uses them
unsigned box_next = 0;
bool in_list = false;                          // inside a list that lights its own line
std::atomic<uint64_t> targets_seen{0};
std::atomic<bool> swapped{false};              // circle confirms
uint64_t drawn = 0;                            // counts what is drawn, to tell what came first

uint64_t now_ms()
{
    using namespace std::chrono;
    return (uint64_t)duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

/* A guest stack frame for the calls this file makes. One string at a time lives in it: the game copies what it draws. */
class Frame {
public:
    explicit Frame(ppu_context* c) : ctx(c), old(c->gpr[1])
    {
        ctx->gpr[1] = (uint32_t)old - 0x300u;
        vm_write64(ctx->gpr[1], old);
    }
    ~Frame() { ctx->gpr[1] = old; }
    uint32_t text(const char* s)
    {
        const uint32_t at = (uint32_t)ctx->gpr[1] + 0x80;
        for (uint32_t i = 0; i < 0x200; i++) { vm_write8(at + i, (uint8_t)s[i]); if (!s[i]) return at; }
        vm_write8(at + 0x1FF, 0);
        return at;
    }
    int64_t call(void (*f)(ppu_context*), std::initializer_list<int64_t> args, float scale = 0)
    {
        int i = 3;
        for (int64_t a : args) ctx->gpr[i++] = (uint64_t)a;   // at most eight
        if (scale != 0) ctx->fpr[1] = ctx->fpr[2] = scale;
        ctx->lr = 0x4D3C0;
        run(f, ctx);
        return (int32_t)ctx->gpr[3];
    }
    void rect(uint32_t layer, int x, int y, int z, int w, int h, int red, int green, int blue, int alpha)
    {
        const uint32_t at = (uint32_t)ctx->gpr[1] + 0x290;
        const int rgba[4] = {red, green, blue, alpha};
        for (int i = 0; i < 4; i++) vm_write32(at + 4 * i, (uint32_t)rgba[i]);
        if (w > 0 && h > 0) call(func_0019BB3C, {(int64_t)layer, x, y, z, w, h, (int64_t)at, 7});
    }
    /* The colours are the game's: the ones its lists give this same bar. */
    void bar(uint32_t layer, int x, int y, int z, int w, int h)
    {
        vm_write64(ctx->gpr[1] + 0x70, 0x80);
        vm_write64(ctx->gpr[1] + 0x78, 7);
        if (w > 0 && h > 0) call(func_00198A78, {(int64_t)layer, x, y, z, w, h, BAR_EDGE, BAR_MIDDLE});
    }
    void bar_now(int x, int y, int z, int w, int h)
    {
        vm_write64(ctx->gpr[1] + 0x70, 7);
        if (w > 0 && h > 0) call(func_0018EEDC, {x, y, z, w, h, BAR_EDGE, BAR_MIDDLE, 0x80});
    }
private:
    ppu_context* ctx;
    uint64_t old;
};

bool pointing(int* x, int* y)
{
    const uint32_t v = pointer.load(std::memory_order_relaxed);
    *x = (int)(v >> 12 & 0xFFF);
    *y = (int)(v & 0xFFF);
    return v >> 31 != 0;
}

void saw_box(int64_t x, int64_t y, int64_t w, int64_t h, int64_t z = 0)
{
    boxes[box_next++ % 96] = Box{now_ms(), (int)(int32_t)x, (int)(int32_t)y, (int)(int32_t)w, (int)(int32_t)h, (int)(int32_t)z, ++drawn};
}

void saw_text(int x, int y, uint32_t s)
{
    swapped.store(vm_read32(CONFIRM) == 7, std::memory_order_relaxed);
    if (s && vm_read8(s) && !(vm_read8(s) == ' ' && !vm_read8(s + 1))) texts[text_next++ % 192] = Text{now_ms(), x, y, ++drawn};
}

/* When the newest text on that line was drawn (see `drawn`), or 0. */
uint64_t text_beside(int left, int right, int y)
{
    const uint64_t now = now_ms();
    uint64_t newest = 0;
    for (const Text& t : texts)
        if (t.seen && now - t.seen <= 100 && t.x >= left && t.x < right && std::abs(t.y - y) <= 14 && t.order > newest) newest = t.order;
    return newest;
}

/* The smallest window drawn lately around that point, or the last one drawn there. */
const Box* box_around(int x, int y, bool last = false)
{
    const Box* best = nullptr;
    const uint64_t now = now_ms();
    for (const Box& b : boxes)
        if (b.seen && now - b.seen <= 100 && x >= b.x && x < b.x + b.w && y >= b.y && y < b.y + b.h &&
            (!last || b.z) && (!best || (last ? b.order > best->order : (int64_t)b.w * b.h < (int64_t)best->w * best->h))) best = &b;
    return best;
}

void point_hand(int x, int y, const Box* in)
{
    if (x < 0 || x >= 1280 || y < 0 || y >= 720) return;
    auto fit = [](int v) { return (uint64_t)(v < 0 ? 0 : v > 4095 ? 4095 : v); };
    hand_box.store(in ? fit(in->x) << 36 | fit(in->y) << 24 | fit(in->w) << 12 | fit(in->h) : 0, std::memory_order_relaxed);
    hand.store(now_ms() << 24 | (uint64_t)x << 12 | (uint64_t)y, std::memory_order_release);
}

/* Layers are drawn at the end through the same functions the menus without layers call: those calls were seen already. */
bool from_layer(const ppu_context* ctx) { return (uint32_t)ctx->lr >= LAYERS_FROM && (uint32_t)ctx->lr < LAYERS_TO; }

/* How far back the bar of a line goes: behind the hand's place, but never behind the window. */
int bar_depth(int x, int y, int z, uint64_t text)
{
    const Box* window = box_around(x + 14, y + 14, true);
    return !window ? z + 1 : text < window->order || window->z < z + 1 ? window->z : z + 1;
}

/* The hand of the menus without layers: the same line lit in its place. False when the hand has to be drawn. */
bool light_now(ppu_context* ctx, int x, int y, int z)
{
    const Box* b = box_around(x + 14, y + 14);
    point_hand(x, y, b);
    int px, py;
    if (!pointing(&px, &py)) return false;
    const int left = b ? b->x + 5 : x - 4, right = b ? b->x + b->w - 5 : x + 280;
    const uint64_t text = text_beside(left, right, y);
    if (!text) return false;
    const int depth = bar_depth(x, y, z, text);
    Frame f(ctx);
    f.bar_now(left, y - 1, depth, right - left, 32);
    return true;
}

int state(Frame& f, int button) { return (int)f.call(func_0006AF8C, {button, 0}); }
void used(Frame& f, int sound) { f.call(func_0006A678, {}); f.call(func_0006C1A8, {sound}); }

uint32_t layer(Frame& f, int order, int a)
{
    const uint32_t l = (uint32_t)f.call(func_0019E474, {LAYERS, order, 0x7F});
    f.call(func_00194148, {(int64_t)l + 0x804, a, 8, 4});
    if (a != 1) f.call(func_00194390, {(int64_t)l + 0x804, 5, 4, 0});
    else if (order == 0x50) f.call(func_00194390, {(int64_t)l + 0x804, 1, 4, 0});
    f.call(func_00193C78, {(int64_t)l + 0x804, 1});
    return l;
}

/* The two float arguments take the place of r9 and r10, so what follows starts at the eighth word of the frame. */
void put_text(Frame& f, ppu_context* ctx, uint32_t l, int x, int y, const char* s)
{
    vm_write64(ctx->gpr[1] + 0x70, 7);
    vm_write64(ctx->gpr[1] + 0x78, 0);
    f.call(func_0019CBC4, {(int64_t)l, x, y, 0x14, (int64_t)WHITE, (int64_t)f.text(s)}, SCALE);
}

int width(Frame& f, const char* s) { return (int)f.call(func_0017CBF4, {(int64_t)f.text(s)}, 1.0f); }

const char* local(const char* pt, const char* en) { return d2_menu_text_active() ? pt : en; }

void choose(int kind, int row, int dir)
{
    const unsigned at = put.load(std::memory_order_relaxed);
    std::atomic<uint32_t>& slot = actions[at % 8];
    if (slot.load(std::memory_order_acquire)) return;   // the window is behind: drop the press
    slot.store(1u << 31 | (uint32_t)(shown_id & 0xFF) << 16 | (uint32_t)kind << 12 | (uint32_t)row << 1 | (dir > 0 ? 1u : 0u), std::memory_order_release);
    put.store(at + 1, std::memory_order_relaxed);
}

void set_hint(int at, int x, int y, int w, int h, unsigned button)
{
    std::lock_guard<std::mutex> hold(hints_lock);
    hints[at] = Hint{button ? now_ms() : 0, x, y, w, h, button};
}

/* The plate at the top; with the arrows, a click on either side turns the page. */
void title(Frame& f, const char* s)
{
    char line[80];
    std::snprintf(line, sizeof line, "＜　%s　＞", s);
    const uint32_t l = layer(f, 0xA5, 1);
    const int w = width(f, line) + 20, x = (1280 - w) / 2;
    f.call(func_0019971C, {(int64_t)l + 0x87C, 0, x, 0x30, 0x23, w, 0x30});
    f.call(func_0019CF7C, {(int64_t)l, x + 10, 0x37, 0x14, (int64_t)SCREEN + 0x68, (int64_t)f.text(line), 7, 0});
    set_hint(HINT_TITLE, x - 20, 0x28, w / 2 + 20, 0x3C, 1u << 10);
    set_hint(HINT_TITLE + 1, x + w / 2, 0x28, w / 2 + 20, 0x3C, 1u << 11);
}

/* The small box with the buttons, in the corner the screen already uses for them; `bottom` is where it ends. */
void guide(Frame& f, int bottom, const char* const* texts, const unsigned* buttons, int count)
{
    int w = 0;
    for (int i = 0; i < count; i++) { const int n = width(f, texts[i]); if (n > w) w = n; }
    const uint32_t l = layer(f, 0x50, 1);
    const int x = 0x4A6 - (w + 20), y = bottom - (count * 0x22 + 8);
    f.call(func_0019DF10, {(int64_t)l, x, y, 0x23, w + 20, count * 0x22 + 8, 0x80, 7});
    for (int i = 0; i < HINT_TITLE; i++) {
        if (i < count) f.call(func_0019CF7C, {(int64_t)l, x + 10, y + 7 + i * 0x22, 0x14, (int64_t)WHITE, (int64_t)f.text(texts[i]), 7, 0});
        set_hint(HINT_BOX + i, x, y + 4 + i * 0x22, w + 20, 0x22, i < count ? buttons[i] : 0);
    }
}

void shown_value(char* out, size_t size, const D2NativeRow& row)
{
    std::snprintf(out, size, row.adjust && row.enabled && row.value[0] ? "＜　%s　＞" : "%s", row.value);
}

int line_y(int line) { return LINE_TOP + line * LINE_100 / 100; }

void run_page(ppu_context* ctx, Frame& f)
{
    static D2NativePage p;
    {
        std::lock_guard<std::mutex> hold(page_lock);
        p = page_now;
    }
    if (p.id != shown_id) { shown_id = p.id; cursor = top = 0; }
    const int count = p.count, lines = count < VIEW ? count : VIEW;
    if (cursor >= count) cursor = count ? count - 1 : 0;

    int px = 0, py = 0;
    static uint32_t last_pointer = 0;
    const bool mouse = pointing(&px, &py);
    const uint32_t pointer_now = pointer.load(std::memory_order_relaxed);
    int under = -1;   // the row under the pointer
    if (mouse && px >= BOX_X && px < BOX_X + BOX_W)
        for (int i = 0; i < lines; i++) if (py >= line_y(i) - 2 && py < line_y(i + 1) - 2) under = top + i;
    if (p.modal) quiet_until = now_ms() + 350;
    const bool listens = !p.modal && now_ms() >= quiet_until && !vm_read32(BUSY);
    if (listens && under >= 0 && under < count && pointer_now != last_pointer) cursor = under;
    last_pointer = pointer_now;

    int value_x[VIEW] = {};
    char value[VIEW][96];
    for (int i = 0; i < lines; i++) {
        const D2NativeRow& row = p.rows[top + i < count ? top + i : count - 1];
        shown_value(value[i], sizeof value[i], row);
        value_x[i] = BOX_X + BOX_W - 14 - (int)((float)width(f, value[i]) * SCALE);
    }

    if (listens) {
        const int confirm = (int32_t)vm_read32(CONFIRM), cancel = (int32_t)vm_read32(CANCEL);
        if (state(f, cancel) == 2) { used(f, BACK); open_page = 0; }
        else if (state(f, L1) == 2) { used(f, CHANGE); choose(D2_NATIVE_TAB, 0, -1); }
        else if (state(f, R1) == 2) { used(f, CHANGE); choose(D2_NATIVE_TAB, 0, 1); }
        else if (p.extra[0] && state(f, SQUARE) == 2) { used(f, CHANGE); choose(D2_NATIVE_EXTRA, 0, 1); }
        else if (count && state(f, ABOVE) > 0) { used(f, MOVE); cursor = (cursor + count - 1) % count; }
        else if (count && state(f, BELOW) > 0) { used(f, MOVE); cursor = (cursor + 1) % count; }
        else if (count && p.rows[cursor].enabled) {
            const D2NativeRow& row = p.rows[cursor];
            const int least = row.repeat ? 1 : 2;
            int dir = 0;
            if (row.adjust && state(f, LEFT) >= least) dir = -1;
            else if (row.adjust && state(f, RIGHT) >= least) dir = 1;
            else if (state(f, confirm) == 2) {
                const int line = cursor - top;
                const bool back = row.adjust && mouse && under == cursor && line >= 0 && line < lines && px >= value_x[line] - 12 &&
                                  px < (value_x[line] + BOX_X + BOX_W - 14) / 2;
                dir = back ? -1 : 1;   // a click on the left half of a value goes back
            }
            if (dir) { used(f, CHANGE); choose(D2_NATIVE_ROW, cursor, dir); }
        }
    }
    if (cursor < top) top = cursor;
    if (cursor >= top + VIEW) top = cursor - VIEW + 1;
    if (top > count - lines) top = count - lines;

    title(f, p.title);
    const uint32_t l = layer(f, 0x4D, 4);
    const int box_h = (lines ? lines : 1) * LINE_100 / 100 + 14;
    f.call(func_0019DF10, {(int64_t)l, BOX_X, 0x60, 0x23, BOX_W, box_h, 0x80, 7});
    for (int i = 0; i < lines; i++) {
        const D2NativeRow& row = p.rows[top + i];
        shown_value(value[i], sizeof value[i], row);   // again: the list may have scrolled
        put_text(f, ctx, l, 0x64, line_y(i), row.label);
        if (value[i][0]) put_text(f, ctx, l, BOX_X + BOX_W - 14 - (int)((float)width(f, value[i]) * SCALE), line_y(i), value[i]);
    }
    if (count > lines) {   // scroll bar
        const int bar = box_h - 12, size = bar * lines / count, at = bar * top / count;
        f.rect(l, BOX_X + BOX_W - 8, 0x66, 0x13, 4, bar, 20, 20, 24, 120);
        f.rect(l, BOX_X + BOX_W - 8, 0x66 + at, 0x12, 4, size, 255, 214, 110, 128);
    }
    if (count)
        f.call(func_0019BF58, {(int64_t)l, 0x64, line_y(cursor - top), 0xA, TINT + 4, 1, 7});
    const char* keys[4];
    unsigned buttons[4];
    char extra[64];
    int n = 0;
    if (p.extra[0]) { std::snprintf(extra, sizeof extra, "□ %s", p.extra); keys[n] = extra; buttons[n++] = 1u << 15; }
    keys[n] = local("ъэ Página", "ъэ Page"); buttons[n++] = 1u << 11;
    keys[n] = local("φ Ajustar", "φ Adjust"); buttons[n++] = 0;
    keys[n] = local("× Voltar", "× Back"); buttons[n++] = 1u << 13;   // the game shows its cancel button for ×
    guide(f, 0x26C, keys, buttons, n);
    f.call(func_00077F68, {(int64_t)f.text(count ? p.rows[cursor].help : ""), (int64_t)WHITE, 0});
}
}

void func_0019CBC4(ppu_context* ctx) { saw_text((int)(int32_t)ctx->gpr[4], (int)(int32_t)ctx->gpr[5], (uint32_t)ctx->gpr[8]); d2_original_0019CBC4(ctx); }
void func_0019CF7C(ppu_context* ctx) { saw_text((int)(int32_t)ctx->gpr[4], (int)(int32_t)ctx->gpr[5], (uint32_t)ctx->gpr[8]); d2_original_0019CF7C(ctx); }
void func_0019DF10(ppu_context* ctx) { saw_box(ctx->gpr[4], ctx->gpr[5], ctx->gpr[7], ctx->gpr[8], ctx->gpr[6]); d2_original_0019DF10(ctx); }
void func_0019DC84(ppu_context* ctx) { saw_box(ctx->gpr[4], ctx->gpr[5], ctx->gpr[7], ctx->gpr[8], ctx->gpr[6]); d2_original_0019DC84(ctx); }
void func_0019D904(ppu_context* ctx) { saw_box(ctx->gpr[4], ctx->gpr[5], ctx->gpr[7], ctx->gpr[8], ctx->gpr[6]); d2_original_0019D904(ctx); }
void func_0019AE90(ppu_context* ctx) { saw_box(ctx->gpr[4], ctx->gpr[5], ctx->gpr[6], ctx->gpr[7]); d2_original_0019AE90(ctx); }
void func_0017D84C(ppu_context* ctx)
{
    if (!from_layer(ctx)) saw_text((int)(int32_t)ctx->gpr[3], (int)(int32_t)ctx->gpr[4], (uint32_t)ctx->gpr[7]);
    d2_original_0017D84C(ctx);
}
void func_00192D54(ppu_context* ctx)
{
    if (!from_layer(ctx)) saw_box(ctx->gpr[3], ctx->gpr[4], ctx->gpr[6], ctx->gpr[7], ctx->gpr[5]);
    d2_original_00192D54(ctx);
}
void func_00192C60(ppu_context* ctx)
{
    if (!from_layer(ctx)) saw_box(ctx->gpr[3], ctx->gpr[4], ctx->gpr[6], ctx->gpr[7], ctx->gpr[5]);
    d2_original_00192C60(ctx);
}
void func_00081E2C(ppu_context* ctx)
{
    if (!from_layer(ctx)) saw_box(ctx->gpr[3], ctx->gpr[4], ctx->gpr[5], ctx->gpr[6]);
    d2_original_00081E2C(ctx);
}

void func_0018FD64(ppu_context* ctx)
{
    const bool active = (uint32_t)ctx->gpr[6] != 0;
    if (active && light_now(ctx, (int32_t)ctx->gpr[3], (int32_t)ctx->gpr[4], (int32_t)ctx->gpr[5])) return;
    d2_original_0018FD64(ctx);
}

void func_0018FCF0(ppu_context* ctx)
{
    const bool active = (uint32_t)ctx->gpr[7] != 0;
    if (active && !from_layer(ctx) && light_now(ctx, (int32_t)ctx->gpr[3], (int32_t)ctx->gpr[4], (int32_t)ctx->gpr[5])) return;
    d2_original_0018FCF0(ctx);
}

/* The lists that light their own line and put the hand on it. */
void func_0019C044(ppu_context* ctx)
{
    in_list = true;
    run(d2_original_0019C044, ctx);
    in_list = false;
}

void func_0019BF58(ppu_context* ctx)
{
    const int x = (int32_t)ctx->gpr[4], y = (int32_t)ctx->gpr[5], z = (int32_t)ctx->gpr[6];
    const bool active = (uint32_t)ctx->gpr[8] != 0;
    int px, py;
    if (active) point_hand(x, y, box_around(x + 14, y + 14));
    if (!pointing(&px, &py)) { d2_original_0019BF58(ctx); return; }
    if (in_list) return;   // the list has lit this line already
    const uint32_t l = (uint32_t)ctx->gpr[3];
    const Box* b = box_around(x + 14, y + 14);
    const int left = b ? b->x + 5 : x - 4, right = b ? b->x + b->w - 5 : x + 280;
    const uint64_t text = text_beside(left, right, y);
    if (!text) {   // an empty line, or a picture: nothing to light
        if (active) d2_original_0019BF58(ctx);
        return;
    }
    /* Nearer things hide what is drawn later behind them. A menu that writes the line after the hand gets the bar at
     * the depth of its window, as the game does, behind the text to come; otherwise the bar goes over what is already there. */
    const int depth = bar_depth(x, y, z, text);
    Frame f(ctx);
    if (active) f.bar(l, left, y - 1, depth, right - left, 32);
    else f.rect(l, left, y - 1, depth, right - left, 31, 255, 206, 96, 26);
}

float guest_float(uint32_t at)
{
    const uint32_t v = vm_read32(at);
    float f;
    std::memcpy(&f, &v, 4);
    return f;
}

/* Called by the cursor's per-frame update, which keeps the limits of the map in these registers. */
void func_0005E798(ppu_context* ctx)
{
    const bool map = (uint32_t)ctx->gpr[3] == CAMERA && (uint32_t)ctx->gpr[31] == MAP_CURSOR && (uint32_t)ctx->lr == MAP_RETURN;
    const d2tile::Bounds bounds = {(int32_t)ctx->gpr[LIMIT_X0], (int32_t)ctx->gpr[LIMIT_Z0], (int32_t)ctx->gpr[LIMIT_X1], (int32_t)ctx->gpr[LIMIT_Z1]};
    run(d2_original_0005E798, ctx);
    if (!map) return;
    map_seen.store(now_ms(), std::memory_order_relaxed);
    const float looks_at[4] = {guest_float(CAMERA + 0xD0), guest_float(CAMERA + 0xD4), guest_float(CAMERA + 0xD8), guest_float(CAMERA + 0x17C)};
    int px, py;
    if (pointing(&px, &py)) d2_camera_ask(looks_at);
    const uint32_t click = map_click.exchange(0, std::memory_order_acq_rel);
    float m[16];
    if (!click || now_ms() - map_clicked.load() > 1500) return;
    if (!d2_camera_get(m) || bounds.x1 - bounds.x0 > 200 || bounds.z1 - bounds.z0 > 200) { map_answer = 1; return; }   // no camera: a click confirms, as before
    const int64_t answer = (int64_t)ctx->gpr[3];
    const float x = guest_float(MAP_CURSOR + 4), y = guest_float(MAP_CURSOR + 8), z = guest_float(MAP_CURSOR + 0xC);
    const int here_x = (int)std::floor(x / 12), here_z = (int)std::floor(z / 12);
    Frame f(ctx);
    auto level = [&](float gx, float gz, float* out) {
        ctx->fpr[1] = gx;
        ctx->fpr[2] = gz;
        f.call(func_0005A39C, {0, 0, -1});
        *out = (float)ctx->fpr[1];
        return *out != 0;
    };
    float own = 0;
    level(here_x * 12.f + 6, here_z * 12.f + 6, &own);
    const float side = std::fabs(y - own) <= std::fabs(y + own) ? 1.f : -1.f;   // which way the map counts heights
    const d2tile::Pick to = d2tile::pick(m, bounds, (float)(click >> 12 & 0xFFF), (float)(click & 0xFFF),
                                         [&](float gx, float gz, float* out) { const bool ok = level(gx, gz, out); *out *= side; return ok; });
    std::fprintf(stderr, "[D2MOUSE] map click %u,%u -> %s %d,%d (cursor %d,%d height %.1f ground %.1f)\n", click >> 12 & 0xFFF, click & 0xFFF,
                 to.found ? "square" : "nothing", to.x, to.z, here_x, here_z, y, own);
    if (to.found && to.x == here_x && to.z == here_z) map_answer = 1;
    else if (to.found) {
        const int far_off = std::abs(to.x - here_x) + std::abs(to.z - here_z);
        ctx->fpr[1] = to.x * 12 + 6;
        ctx->fpr[2] = 0;
        ctx->fpr[3] = to.z * 12 + 6;
        ctx->fpr[4] = far_off < 3 ? 6 : far_off < 8 ? 10 : 14;
        f.call(func_0001666C, {(int64_t)MAP_CURSOR});
        ctx->gpr[3] = (uint64_t)(int64_t)-1;   // no step on top of the slide
        return;
    }
    ctx->gpr[3] = (uint64_t)answer;
}

/* The lists of targets beside the map: attacks (six names) and what reaches further (eight). A click on someone who is
 * in the list, on the map, chooses that line; the press that confirms it comes next. */
void choose_target(uint32_t ids, uint32_t count_at, uint32_t row_at, int lines)
{
    targets_seen.store(now_ms(), std::memory_order_relaxed);
    const float looks_at[4] = {guest_float(CAMERA + 0xD0), guest_float(CAMERA + 0xD4), guest_float(CAMERA + 0xD8), guest_float(CAMERA + 0x17C)};
    int px, py;
    if (pointing(&px, &py)) d2_camera_ask(looks_at);
    const uint32_t click = map_click.exchange(0, std::memory_order_acq_rel);
    const int count = (int16_t)vm_read16(count_at);
    float m[16];
    if (!click || now_ms() - map_clicked.load() > 1500 || count < 1 || count > 162 || !d2_camera_get(m)) return;
    d2tile::Nearest nearest((float)(click >> 12 & 0xFFF), (float)(click & 0xFFF));
    for (int i = 0; i < count; i++) {
        const uint32_t unit = UNITS + (uint32_t)(int16_t)vm_read16(ids + 2 * i) * 0xAD0;
        nearest.see(m, i, guest_float(unit + 4), guest_float(unit + 8), guest_float(unit + 0xC));
    }
    std::fprintf(stderr, "[D2MOUSE] target click %u,%u -> %d of %d\n", click >> 12 & 0xFFF, click & 0xFFF, nearest.found, count);
    if (nearest.found < 0) return;
    const int most = count > lines ? count - lines : 0, now_top = (int32_t)vm_read32(row_at + 4);
    int first = now_top < 0 ? 0 : now_top > most ? most : now_top;
    if (nearest.found < first) first = nearest.found;
    if (nearest.found >= first + lines) first = nearest.found - lines + 1;
    vm_write32(row_at, (uint32_t)(nearest.found - first));
    vm_write32(row_at + 4, (uint32_t)first);
    map_answer = 1;
}

void func_0023F1C8(ppu_context* ctx)
{
    if (!vm_read32(BUSY)) choose_target(FAR_IDS, FAR_COUNT, BATTLE + 8, 6);
    d2_original_0023F1C8(ctx);
}

void func_0024CFDC(ppu_context* ctx)
{
    // someone who carries another aims with the map's cursor instead
    const bool list = (int16_t)vm_read16(UNITS + vm_read32(ACTING) * 0xAD0 + 0x264) < 0;
    if (list && !vm_read32(BUSY)) choose_target(NEAR_IDS, NEAR_COUNT, BATTLE + 0x58, 8);
    d2_original_0024CFDC(ctx);
}

void func_000F1B34(ppu_context* ctx)
{
    camera_seen.store(now_ms(), std::memory_order_relaxed);
    const int zoom = camera_zoom.exchange(0);
    if (zoom) {
        static const int first[5] = {0, 3, 7, 10, 13};   // groups of three distances, near to far
        const int level = (int)vm_read32(CAMERA + 0x154);
        Frame f(ctx);
        const bool busy = (f.call(func_000F0DCC, {}) & 0xFF) || (f.call(func_000F0DEC, {}) & 0xFF);
        for (int from : first) {
            if (busy || level < from || level > from + 2) continue;
            const int next = level - (zoom > 0 ? 1 : -1);
            if (next < from || next > from + 2) break;
            f.call(func_000F0E1C, {next});
            f.call(func_000F1240, {next, 10});
        }
    }
    d2_original_000F1B34(ctx);
}

/* Main menu: five icons in a zigzag at the right, chosen with up and down. */
void func_00049A70(ppu_context* ctx)
{
    static const int middle[5] = {112, 170, 230, 295, 345};
    run(d2_original_00049A70, ctx);
    const uint32_t at = vm_read32(SCREEN + 0x452C);
    if (!vm_read32(BUSY) && !vm_read32(SCREEN + 0x4538) && !vm_read8(SCREEN + 0x354A) && !vm_read32(SCREEN + 0x4714) && at < 5)
        point_hand(1040, middle[at] - 14, nullptr);
}

void func_0004ABC8(ppu_context* ctx)
{
    if (!open_page) {
        run(d2_original_0004ABC8, ctx);
        if (!(uint32_t)ctx->gpr[3] && !vm_read32(BUSY) && !vm_read32(SCREEN + 0x4724) && !vm_read8(SCREEN + 0x4728)) {
            Frame f(ctx);
            if (state(f, SQUARE) == 2) { used(f, CHANGE); shown_id = -1; open_page = 1; }
            const char* key[] = {local("□ Tela e Controles", "□ Display and Controls")};
            const unsigned button[] = {1u << 15};
            guide(f, 0x216, key, button, 1);
            ctx->gpr[3] = 0;
        }
        return;
    }
    Frame f(ctx);
    run_page(ctx, f);
    ctx->gpr[3] = 0;
}

extern "C" int d2_native_options_available(void) { return 1; }
extern "C" int d2_native_page_open(void) { return open_page; }

extern "C" void d2_native_publish(const D2NativePage* from)
{
    std::lock_guard<std::mutex> hold(page_lock);
    page_now = *from;
    if (page_now.count < 0) page_now.count = 0;
    if (page_now.count > D2_NATIVE_ROWS) page_now.count = D2_NATIVE_ROWS;
}

extern "C" int d2_native_take_action(D2NativeAction* out)
{
    const unsigned at = take.load(std::memory_order_relaxed);
    const uint32_t v = actions[at % 8].exchange(0, std::memory_order_acq_rel);
    if (!v) return 0;
    take.store(at + 1, std::memory_order_relaxed);
    *out = D2NativeAction{(int)(v >> 12 & 0xF), (int)(v >> 16 & 0xFF), (int)(v >> 1 & 0x7FF), v & 1 ? 1 : -1};
    return 1;
}

extern "C" void d2_native_pointer(int on, int x, int y)
{
    auto fit = [](int v, int most) { return (uint32_t)(v < 0 ? 0 : v > most ? most : v); };
    pointer.store(on ? 1u << 31 | fit(x, 1279) << 12 | fit(y, 719) : 0u, std::memory_order_relaxed);
}

extern "C" int d2_native_camera(void) { const uint64_t v = camera_seen.load(std::memory_order_relaxed); return v && now_ms() - v < 100; }
extern "C" void d2_native_zoom(int steps) { camera_zoom.store(steps); }

/* The cursor is not asked where to go while it slides: a click then waits for it. */
extern "C" int d2_native_map(void)
{
    const uint64_t v = map_seen.load(std::memory_order_relaxed), age = v ? now_ms() - v : ~0ull;
    return age < 100 || (age < 1200 && vm_read16(MAP_CURSOR + 0x6E));
}
extern "C" void d2_native_map_click(int x, int y) { map_clicked.store(now_ms()); map_click.store(1u << 31 | (uint32_t)(x & 0xFFF) << 12 | (uint32_t)(y & 0xFFF), std::memory_order_release); }
extern "C" int d2_native_targets(void) { const uint64_t v = targets_seen.load(std::memory_order_relaxed); return v && now_ms() - v < 100; }
/* Japan confirms with circle and cancels with cross: the game's own choice. */
extern "C" int d2_native_swapped(void) { return swapped.load(std::memory_order_relaxed); }
extern "C" int d2_native_map_answer(void) { return map_answer.exchange(0); }

extern "C" unsigned d2_native_button_at(int x, int y)
{
    std::lock_guard<std::mutex> hold(hints_lock);
    for (const Hint& h : hints)
        if (h.seen && now_ms() - h.seen <= 100 && x >= h.x && x < h.x + h.w && y >= h.y && y < h.y + h.h) return h.button;
    return 0;
}

extern "C" int d2_native_hand(int* x, int* y, int box[4])
{
    const uint64_t v = hand.load(std::memory_order_acquire), b = hand_box.load(std::memory_order_relaxed);
    if (!v || now_ms() - (v >> 24) > 100) return 0;
    *x = (int)(v >> 12 & 0xFFF);
    *y = (int)(v & 0xFFF);
    for (int i = 0; i < 4; i++) box[i] = (int)(b >> (36 - 12 * i) & 0xFFF);
    return 1;
}

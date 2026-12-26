/* "Display and controls" inside the game's own options screen (BLUS31313 1.40), and where the menus' hand is.
 *
 * func_0004ABC8 is the whole options screen: it reads the pad, changes the settings and draws, once per frame, and
 * returns 1 to leave. func_0019BF58 draws the pointing hand of nearly every menu (r4 x, r5 y, r8 1 = the active one).
 * The page below replaces the first one while open and draws with the same functions, in the game's font. What the
 * rows are and do is up to d2_d3d12_options.inc.
 *
 * Addresses come from the 1.40 executable; other versions build without this file. */
#include "ppu_recomp.h"
#include "d2_native_options.h"
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <initializer_list>
#include <mutex>

void d2_original_0004ABC8(ppu_context*);
void d2_original_0019BF58(ppu_context*);
void func_0019BF58(ppu_context*);
void func_0019E474(ppu_context*);   // layer(root, order, 0x7f)
void func_00194148(ppu_context*);   // blend state (three calls every screen makes)
void func_00194390(ppu_context*);
void func_00193C78(ppu_context*);
void func_0019DF10(ppu_context*);   // window
void func_0019DBA8(ppu_context*);   // divider line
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

enum : uint32_t { TOC = 0x47DF98, SCREEN = 0x9CD7D0, BUSY = 0x101AFB0, WHITE = 0x1554678 };
enum Button { LEFT = 0, BELOW = 1, RIGHT = 2, ABOVE = 3, SQUARE = 6 };
enum Sound { MOVE = 3, CHANGE = 1, BACK = 7 };
constexpr float SCALE = 0.95f;                 // the options screen's own text size and line height
constexpr int LINE_TOP = 103, LINE_100 = 3230; // y = 103 + 32.3 * row

std::mutex rows_lock;
D2NativeRow rows[D2_NATIVE_ROWS];
int row_count = 0;
std::atomic<int> page{0};
int cursor = 0;
std::atomic<uint32_t> actions[8];              // 1 + row * 2 + (dir > 0), 0 = free
std::atomic<unsigned> put{0}, take{0};
struct Hint { uint64_t seen; int x, y, w, h; unsigned button; };
std::mutex hints_lock;
Hint hints[2];                                 // lines of the button boxes that a click presses
std::atomic<uint64_t> hand{0};                 // milliseconds << 24 | x << 12 | y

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
private:
    ppu_context* ctx;
    uint64_t old;
};

uint32_t toc(int32_t offset) { return vm_read32(TOC + (uint32_t)offset); }
int state(Frame& f, int button) { return (int)f.call(func_0006AF8C, {button, 0}); }
void used(Frame& f, int sound) { f.call(func_0006A678, {}); f.call(func_0006C1A8, {sound}); }

uint32_t layer(Frame& f, int order, int a)
{
    const uint32_t l = (uint32_t)f.call(func_0019E474, {(int64_t)toc(-0x7A24), order, 0x7F});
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

void choose(int row, int dir)
{
    const unsigned at = put.load(std::memory_order_relaxed);
    std::atomic<uint32_t>& slot = actions[at % 8];
    if (slot.load(std::memory_order_acquire)) return;   // the window is behind: drop the press
    slot.store(1u + (uint32_t)row * 2u + (dir > 0 ? 1u : 0u), std::memory_order_release);
    put.store(at + 1, std::memory_order_relaxed);
}

void title(Frame& f, const char* s)
{
    const uint32_t l = layer(f, 0xA5, 1);
    const int w = width(f, s) + 20, x = (1280 - w) / 2;
    f.call(func_0019971C, {(int64_t)l + 0x87C, 0, x, 0x30, 0x23, w, 0x30});
    f.call(func_0019CF7C, {(int64_t)l, x + 10, 0x37, 0x14, (int64_t)SCREEN + 0x68, (int64_t)f.text(s), 7, 0});
}

/* The small box with the buttons, in the corner the screen already uses for them. */
void guide(Frame& f, int y, const char* const* texts, const unsigned* buttons, int count)
{
    int w = 0;
    for (int i = 0; i < count; i++) { const int n = width(f, texts[i]); if (n > w) w = n; }
    const uint32_t l = layer(f, 0x50, 1);
    const int x = 0x4A6 - (w + 20);
    f.call(func_0019DF10, {(int64_t)l, x, y, 0x23, w + 20, count * 0x22 + 8, 0x80, 7});
    for (int i = 0; i < count; i++) {
        f.call(func_0019CF7C, {(int64_t)l, x + 10, y + 7 + i * 0x22, 0x14, (int64_t)WHITE, (int64_t)f.text(texts[i]), 7, 0});
        std::lock_guard<std::mutex> hold(hints_lock);
        hints[i] = Hint{buttons[i] ? now_ms() : 0, x, y + 4 + i * 0x22, w + 20, 0x22, buttons[i]};
    }
}

void run_page(ppu_context* ctx, Frame& f)
{
    static D2NativeRow shown[D2_NATIVE_ROWS];
    int count;
    {
        std::lock_guard<std::mutex> hold(rows_lock);
        count = row_count;
        std::memcpy(shown, rows, sizeof shown);
    }
    if (count > 0 && !vm_read32(BUSY)) {
        if (cursor >= count) cursor = count - 1;
        const int confirm = (int32_t)vm_read32(toc(-0x79EC)), cancel = (int32_t)vm_read32(toc(-0x79F8));
        if (state(f, cancel) == 2) { used(f, BACK); page = 0; }
        else if (state(f, ABOVE) > 0) { used(f, MOVE); cursor = (cursor + count - 1) % count; }
        else if (state(f, BELOW) > 0) { used(f, MOVE); cursor = (cursor + 1) % count; }
        else if (shown[cursor].enabled) {
            const int dir = state(f, LEFT) == 2 ? -1 : state(f, RIGHT) == 2 || state(f, confirm) == 2 ? 1 : 0;
            if (dir) { used(f, CHANGE); choose(cursor, dir); }
        }
    }
    title(f, local("Tela e Controles", "Display and Controls"));
    const uint32_t l = layer(f, 0x4D, 4);
    f.call(func_0019DF10, {(int64_t)l, 0x5A, 0x60, 0x23, 0x2D0, (count > 0 ? count : 1) * LINE_100 / 100 + 14, 0x80, 7});
    for (int i = 0; i < count; i++) {
        const int y = LINE_TOP + i * LINE_100 / 100;
        put_text(f, ctx, l, 0x64, y, shown[i].label);
        if (shown[i].value[0]) put_text(f, ctx, l, 0x5A + 0x2D0 - 14 - (int)((float)width(f, shown[i].value) * SCALE), y, shown[i].value);
    }
    if (count > 0)
        f.call(func_0019BF58, {(int64_t)l, 0x64, LINE_TOP + cursor * LINE_100 / 100, 0xA, (int64_t)toc(-0x7A1C) + 4, 1, 7});
    const char* keys[] = {local("φ Ajustar", "φ Adjust"), local("× Voltar", "× Back")   /* the game shows its confirm button for ○ and its cancel button for × */};
    const unsigned buttons[] = {0, 1u << 13};
    guide(f, 0x220, keys, buttons, 2);
    f.call(func_00077F68, {(int64_t)f.text(count > 0 ? shown[cursor].help : ""), (int64_t)WHITE, 0});
}
}

void func_0019BF58(ppu_context* ctx)
{
    const int x = (int32_t)ctx->gpr[4], y = (int32_t)ctx->gpr[5];
    if ((uint32_t)ctx->gpr[8] && x >= 0 && x < 1280 && y >= 0 && y < 720)
        hand.store(now_ms() << 24 | (uint64_t)x << 12 | (uint64_t)y, std::memory_order_relaxed);
    d2_original_0019BF58(ctx);
}

void func_0004ABC8(ppu_context* ctx)
{
    if (!page) {
        run(d2_original_0004ABC8, ctx);
        if (!(uint32_t)ctx->gpr[3] && !vm_read32(BUSY) && !vm_read32(SCREEN + 0x4724) && !vm_read8(SCREEN + 0x4728)) {
            Frame f(ctx);
            if (state(f, SQUARE) == 2) { used(f, CHANGE); cursor = 0; page = 1; }
            const char* key[] = {local("□ Tela e Controles", "□ Display and Controls")};
            const unsigned button[] = {1u << 15};
            guide(f, 0x1EC, key, button, 1);
            ctx->gpr[3] = 0;
        }
        return;
    }
    Frame f(ctx);
    run_page(ctx, f);
    ctx->gpr[3] = 0;
}

extern "C" int d2_native_options_available(void) { return 1; }
extern "C" int d2_native_page_open(void) { return page; }

extern "C" void d2_native_publish(const D2NativeRow* from, int count)
{
    std::lock_guard<std::mutex> hold(rows_lock);
    row_count = count < 0 ? 0 : count > D2_NATIVE_ROWS ? D2_NATIVE_ROWS : count;
    std::memcpy(rows, from, sizeof(D2NativeRow) * (size_t)row_count);
}

extern "C" int d2_native_take_action(int* row, int* dir)
{
    const unsigned at = take.load(std::memory_order_relaxed);
    const uint32_t v = actions[at % 8].exchange(0, std::memory_order_acq_rel);
    if (!v) return 0;
    take.store(at + 1, std::memory_order_relaxed);
    *row = (int)((v - 1) / 2);
    *dir = (v - 1) & 1 ? 1 : -1;
    return 1;
}

extern "C" unsigned d2_native_button_at(int x, int y)
{
    std::lock_guard<std::mutex> hold(hints_lock);
    for (const Hint& h : hints)
        if (h.seen && now_ms() - h.seen <= 100 && x >= h.x && x < h.x + h.w && y >= h.y && y < h.y + h.h) return h.button;
    return 0;
}

extern "C" int d2_native_hand(int* x, int* y)
{
    const uint64_t v = hand.load(std::memory_order_relaxed);
    if (!v || now_ms() - (v >> 24) > 100) return 0;
    *x = (int)(v >> 12 & 0xFFF);
    *y = (int)(v & 0xFFF);
    return 1;
}

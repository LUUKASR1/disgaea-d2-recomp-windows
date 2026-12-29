/* The game's sound mixer (Sony's libmixer, linked into the executable) works with two helper threads,
 * "_sys_mixerSurBusReq" (effect buses) and "_sys_MixerChStripMain" (channel strips). Each step is a hand-over:
 *
 *   mixer                                          helper
 *   request = n                                    lock(A); cond_wait(A); unlock(A)     <- waits without a condition
 *   lock(A); cond_signal(A); unlock(A)             do the work
 *   lock(B); while/if (not done) cond_wait(B)      lock(B); done = n; cond_signal(B); unlock(B); back to the top
 *
 * The helper has to be waiting on A again before the next request. The console's thread priorities guarantee that; a
 * host does not. If the helper is preempted right there, the signal finds nobody and is lost, and both threads wait
 * for each other for good: every sound of the game stops while the game itself goes on (a Mali-G615 MC2 phone with
 * 1.0.2: "[cellAtrac] WARNING ... no Decode for 32.00s"). For the channel strips the mixer even gives up on the mutex
 * after 100 us and signals without it.
 *
 * Fix: signals are counted, and these two threads -- only them -- compare the count before and after waiting. A signal
 * that found nobody is taken instead of waiting, and one signal never wakes a helper twice (a repeated bus request would
 * apply its effect twice). Because a signal may come without the mutex, between the look at the count and the wait, they
 * look again every 3 ms; blocks come every 5.3 ms, so that timeout normally only passes when nothing is being asked. */
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>

#include "sys_cond.h"
#include "sys_ppu_thread.h"

extern "C" uint32_t vm_read32(uint64_t address);

namespace {
constexpr uint64_t LOOK_AGAIN_US = 3000;
std::atomic<uint32_t> signals[SYS_COND_MAX + 1];
std::atomic<uint32_t> taken[SYS_COND_MAX + 1];   // written by the one helper that waits on that condition

bool mixer_helper(const ppu_context* ctx)
{
    const uint64_t tid = ctx->thread_id;
    if (tid < 1 || tid > PPU_THREAD_MAX) return false;
    const char* name = g_ppu_threads[tid - 1].name;
    return !std::strcmp(name, "_sys_mixerSurBusReq") || !std::strcmp(name, "_sys_MixerChStripMain");
}

int64_t mixer_cond_wait(ppu_context* ctx)
{
    const uint32_t id = LV2_ARG_U32(ctx, 0);
    if (!id || id > SYS_COND_MAX || LV2_ARG_U64(ctx, 1) || !mixer_helper(ctx)) return sys_cond_wait(ctx);
    for (bool waited = false;; waited = true) {
        const uint32_t now = signals[id];
        if (now != taken[id]) {
            taken[id] = now;
            if (!waited) {
                static std::atomic<unsigned> times{0};
                const unsigned n = ++times;
                if (n <= 3 || n % 10000 == 0) std::fprintf(stderr, "[D2 audio] mixer request kept (%u): its helper was not waiting yet\n", n);
            }
            return CELL_OK;
        }
        ctx->gpr[4] = LOOK_AGAIN_US;
        const int64_t rc = sys_cond_wait(ctx);
        ctx->gpr[4] = 0;
        if (rc != CELL_OK && rc != (int64_t)(int32_t)CELL_ETIMEDOUT) return rc;
    }
}

void count(ppu_context* ctx)   // before the real signal: whoever it wakes has to see it
{
    const uint32_t id = LV2_ARG_U32(ctx, 0);
    if (id && id <= SYS_COND_MAX) signals[id]++;
}
int64_t mixer_cond_signal(ppu_context* ctx) { count(ctx); return sys_cond_signal(ctx); }
int64_t mixer_cond_signal_all(ppu_context* ctx) { count(ctx); return sys_cond_signal_all(ctx); }
int64_t mixer_cond_signal_to(ppu_context* ctx) { count(ctx); return sys_cond_signal_to(ctx); }

int64_t mixer_cond_create(ppu_context* ctx)   // a reused id must not inherit an old signal
{
    const uint32_t out = LV2_ARG_PTR(ctx, 0);
    const int64_t rc = sys_cond_create(ctx);
    if (rc == CELL_OK && out) {
        const uint32_t id = vm_read32(out);
        if (id && id <= SYS_COND_MAX) taken[id] = signals[id].load();
    }
    return rc;
}
}  // namespace

/* Call after lv2_init_syscalls(), which fills the whole table. */
extern "C" void d2_register_mixer_wait(void)
{
    lv2_syscall_register(&g_lv2_syscalls, SYS_COND_CREATE, mixer_cond_create);
    lv2_syscall_register(&g_lv2_syscalls, SYS_COND_WAIT, mixer_cond_wait);
    lv2_syscall_register(&g_lv2_syscalls, SYS_COND_SIGNAL, mixer_cond_signal);
    lv2_syscall_register(&g_lv2_syscalls, SYS_COND_SIGNAL_ALL, mixer_cond_signal_all);
    lv2_syscall_register(&g_lv2_syscalls, SYS_COND_SIGNAL_TO, mixer_cond_signal_to);
    std::fprintf(stderr, "[D2 audio] mixer hand-over guard on\n");
}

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
 * Fix: a signal that finds nobody waiting is remembered, and these two threads -- only them -- take it instead of
 * waiting. Because a signal may come without the mutex, they also look again every 10 ms; blocks come every 5.3 ms,
 * so that timeout is only reached when nothing is being asked. */
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>

#include "sys_cond.h"
#include "sys_ppu_thread.h"

extern "C" uint32_t vm_read32(uint64_t address);

namespace {
constexpr uint64_t LOOK_AGAIN_US = 10000;
std::atomic<unsigned char> missed[SYS_COND_MAX + 1];

bool mixer_helper(const ppu_context* ctx)
{
    const uint64_t tid = ctx->thread_id;
    if (tid < 1 || tid > PPU_THREAD_MAX) return false;
    const char* name = g_ppu_threads[tid - 1].name;
    return !std::strcmp(name, "_sys_mixerSurBusReq") || !std::strcmp(name, "_sys_MixerChStripMain");
}

bool nobody_waiting(uint32_t id)
{
    sys_cond_info* c = &g_sys_conds[id - 1];
    if (!c->active) return false;
#ifdef _WIN32
    EnterCriticalSection(&c->signal_lock);
    const bool none = c->waiters == nullptr;
    LeaveCriticalSection(&c->signal_lock);
#else
    pthread_mutex_lock(&c->signal_lock);
    const bool none = c->waiters == nullptr;
    pthread_mutex_unlock(&c->signal_lock);
#endif
    return none;
}

int64_t mixer_cond_wait(ppu_context* ctx)
{
    const uint32_t id = LV2_ARG_U32(ctx, 0);
    if (!id || id > SYS_COND_MAX || LV2_ARG_U64(ctx, 1) || !mixer_helper(ctx)) return sys_cond_wait(ctx);
    for (;;) {
        if (missed[id].exchange(0)) {
            static std::atomic<unsigned> times{0};
            const unsigned n = ++times;
            if (n <= 3 || n % 10000 == 0) std::fprintf(stderr, "[D2 audio] mixer request kept (%u): its helper was not waiting yet\n", n);
            return CELL_OK;
        }
        ctx->gpr[4] = LOOK_AGAIN_US;
        const int64_t rc = sys_cond_wait(ctx);
        ctx->gpr[4] = 0;
        if (rc != (int64_t)(int32_t)CELL_ETIMEDOUT) return rc;
    }
}

int64_t mixer_cond_signal(ppu_context* ctx)
{
    const uint32_t id = LV2_ARG_U32(ctx, 0);
    if (id && id <= SYS_COND_MAX && nobody_waiting(id)) missed[id] = 1;
    return sys_cond_signal(ctx);
}

int64_t mixer_cond_create(ppu_context* ctx)   // a reused id must not inherit an old signal
{
    const uint32_t out = LV2_ARG_PTR(ctx, 0);
    const int64_t rc = sys_cond_create(ctx);
    if (rc == CELL_OK && out) {
        const uint32_t id = vm_read32(out);
        if (id && id <= SYS_COND_MAX) missed[id] = 0;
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
    std::fprintf(stderr, "[D2 audio] mixer hand-over guard on\n");
}

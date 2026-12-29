/* The mixer's hand-over to its two helper threads (src/d2_mixer_wait.cpp), with the SDK's real mutexes and condition
 * variables and with the helper preempted at the worst moment. No game code or data.
 * Build: SDK=<ps3recomp>; I="-I$SDK/include -I$SDK/runtime/syscalls -I$SDK/runtime/ppu -I$SDK/runtime/memory"
 *   cc -c $I $SDK/runtime/syscalls/sys_cond.c $SDK/runtime/syscalls/sys_mutex.c
 *   c++ -std=c++20 $I BD.mixer-test.cpp ../src/d2_mixer_wait.cpp sys_cond.o sys_mutex.o -pthread
 * Run with "old" to see the original behaviour hang; with "calm" nothing is preempted on purpose, to compare the speed
 * ("old calm" may still hang). The game needs 187.5 blocks/s. */
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <thread>
#include "sys_cond.h"
#include "sys_ppu_thread.h"

extern "C" {
lv2_syscall_table g_lv2_syscalls;
ppu_thread_info g_ppu_threads[PPU_THREAD_MAX];
static uint8_t memory[1 << 16];
uint8_t* vm_base = memory;
uint32_t vm_read32(uint64_t a) { return __builtin_bswap32(*(uint32_t*)(memory + a)); }
void ppu_thread_note_block(uint64_t) {}
int64_t lv2_syscall_unimplemented(ppu_context*) { return -1; }
int ppu_thread_exists(uint64_t) { return 1; }
void d2_register_mixer_wait(void);
#ifdef _WIN32                                              // sys_timer.c, which would bring the rest of the runtime in
static int64_t qpc(bool frequency) { LARGE_INTEGER v; frequency ? QueryPerformanceFrequency(&v) : QueryPerformanceCounter(&v); return v.QuadPart; }
int64_t lv2_usec_deadline(uint64_t us) { return qpc(false) + (int64_t)(us * (uint64_t)qpc(true) / 1000000); }
int lv2_deadline_passed(int64_t deadline) { return qpc(false) >= deadline; }
#endif
}

static int64_t call(int tid, int number, uint64_t a = 0, uint64_t b = 0, uint64_t c = 0)
{
    ppu_context* ctx = &g_ppu_threads[tid - 1].ctx;
    ctx->thread_id = tid; ctx->gpr[3] = a; ctx->gpr[4] = b; ctx->gpr[5] = c; ctx->gpr[11] = number;
    lv2_syscall_dispatch(&g_lv2_syscalls, ctx);
    return (int64_t)ctx->gpr[3];
}
enum { MIXER = 1, BUS = 2, STRIP = 3 };
static uint32_t bm, bc, bm2, bc2, sm, sc, sm2, sc2;   // the game's mutexes and conditions
static std::atomic<int> request{0}, done{0}, seq{0}, busy{0}, ready{0}, quit{0};
static std::atomic<long> blocks{0}, asked{0}, served{0};

static bool calm = false;
static void preempted(std::minstd_rand& r, int one_in, int us)
{
    if (!calm && r() % one_in == 0) std::this_thread::sleep_for(std::chrono::microseconds(us));
}
static void lock(int t, uint32_t m, uint64_t us = 0) { call(t, SYS_MUTEX_LOCK, m, us); }
static void unlock(int t, uint32_t m) { call(t, SYS_MUTEX_UNLOCK, m); }

static void bus_helper()                                   // 00305208
{
    std::minstd_rand r(1);
    ready++;
    while (!quit) {
        lock(BUS, bm); call(BUS, SYS_COND_WAIT, bc); unlock(BUS, bm);
        lock(BUS, bm2); done = request.load(); served++; call(BUS, SYS_COND_SIGNAL, bc2); unlock(BUS, bm2);
        preempted(r, 50, 300);                             // here a signal used to be lost
    }
}
static void strip_helper()                                 // 0030B55C, 0030CA7C
{
    std::minstd_rand r(2);
    int last = 0;
    ready++;
    auto finished = [] { lock(STRIP, sm2); busy = 0; call(STRIP, SYS_COND_SIGNAL_ALL, sc2); unlock(STRIP, sm2); };
    while (!quit) {
        lock(STRIP, sm);
        const int now = seq;
        if (now - last == 1) { unlock(STRIP, sm); last = now; finished(); continue; }
        if (now != last) { unlock(STRIP, sm); finished(); lock(STRIP, sm); }
        preempted(r, 50, 300);                             // holding the mutex: the mixer gives up after 100 us
        call(STRIP, SYS_COND_WAIT, sc);
        unlock(STRIP, sm);
        last = now;
    }
}
static void mixer()                                        // 00307FC0..00308230, 0030D324
{
    while (!quit) {
        busy = 1;
        const int64_t got = call(MIXER, SYS_MUTEX_LOCK, sm, 100);
        seq++; call(MIXER, SYS_COND_SIGNAL, sc);
        if (got == CELL_OK) unlock(MIXER, sm);
        for (int bus = 0; bus < 4; bus++) {
            request = bus; asked++;
            lock(MIXER, bm); call(MIXER, SYS_COND_SIGNAL, bc); unlock(MIXER, bm);
            lock(MIXER, bm2);
            if (done != request) call(MIXER, SYS_COND_WAIT, bc2);
            unlock(MIXER, bm2);
        }
        lock(MIXER, sm2);
        while (busy && !quit) call(MIXER, SYS_COND_WAIT, sc2);
        unlock(MIXER, sm2);
        blocks++;
    }
}

int main(int argc, char** argv)
{
    lv2_syscall_table_init(&g_lv2_syscalls);
    sys_mutex_init(&g_lv2_syscalls); sys_cond_init(&g_lv2_syscalls);
    bool old = false;
    for (int i = 1; i < argc; i++) { old |= !std::strcmp(argv[i], "old"); calm |= !std::strcmp(argv[i], "calm"); }
    if (!old) d2_register_mixer_wait();
    std::strcpy(g_ppu_threads[MIXER - 1].name, "_cellsurMixerMain");
    std::strcpy(g_ppu_threads[BUS - 1].name, "_sys_mixerSurBusReq");
    std::strcpy(g_ppu_threads[STRIP - 1].name, "_sys_MixerChStripMain");
    uint32_t at = 0x1000;
    auto mutex = [&](uint32_t& id) {
        uint8_t* attr = memory + 0x800; std::memset(attr, 0, 64);
        attr[3] = 2; attr[7] = 0x20; attr[10] = 2;         // priority, not recursive, not shared
        if (call(MIXER, SYS_MUTEX_CREATE, at, 0x800)) { std::puts("mutex"); std::exit(2); }
        id = vm_read32(at); at += 8;
    };
    auto cond = [&](uint32_t& id, uint32_t m) {
        if (call(MIXER, SYS_COND_CREATE, at, m)) { std::puts("cond"); std::exit(2); }
        id = vm_read32(at); at += 8;
    };
    mutex(bm); mutex(bm2); mutex(sm); mutex(sm2); cond(bc, bm); cond(bc2, bm2); cond(sc, sm); cond(sc2, sm2);
    std::thread(bus_helper).detach(); std::thread(strip_helper).detach();
    while (ready < 2) std::this_thread::yield();
    std::this_thread::sleep_for(std::chrono::milliseconds(20));
    const auto start = std::chrono::steady_clock::now();
    std::thread(mixer).detach();
    const long wanted = calm ? 5000 : 20000;
    long seen = 0;
    for (int still = 0; blocks < wanted;) {
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
        const long now = blocks;
        still = now == seen ? still + 1 : 0;
        seen = now;
        if (!old && served > asked + 1) { std::fprintf(stderr, "FAILED: %ld bus requests served %ld times\n", (long)asked, (long)served); std::_Exit(1); }
        if (still == 20) {
            std::fprintf(stderr, "%s: the mixer stopped for good after %ld blocks\n", old ? "old behaviour" : "FAILED", seen);
            std::_Exit(old ? 0 : 1);
        }
    }
    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    std::fprintf(stderr, "%ld blocks without a stop, %.0f per second%s\n", (long)blocks, blocks / seconds, old ? " (old behaviour did not hang this time)" : "");
    std::_Exit(old ? 3 : 0);
}

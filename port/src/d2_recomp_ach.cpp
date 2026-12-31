#include "d2_recomp_ach.h"
#include "rl_achievements.h"

#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <mutex>

#ifndef D2_RELEASE_VERSION
#define D2_RELEASE_VERSION "0.0.0"
#endif

namespace {
std::mutex g_ach_mutex;
std::atomic<bool> g_quiet{false};
bool g_initialized = false;
bool g_atexit_registered = false;
} // namespace

extern "C" void d2_recomp_ach_init(void)
{
    std::lock_guard<std::mutex> lock(g_ach_mutex);
    if (g_initialized) return;
    g_initialized = true;
    rl_ach_set_info("disgaea-d2-recomp-windows", D2_RELEASE_VERSION);
    const int connected = rl_ach_init("ps3", nullptr, nullptr);
    g_quiet.store(rl_ach_quiet_toasts() != 0, std::memory_order_relaxed);
    if (!g_atexit_registered) {
        g_atexit_registered = true;
        std::atexit(d2_recomp_ach_shutdown);
    }
    if (connected) {
        std::fprintf(stderr, "[d2] RecompAchievements connected (ps3, version %s)\n", D2_RELEASE_VERSION);
    } else if (std::getenv("RL_SESSION")) {
        std::fprintf(stderr, "[d2] RecompAchievements waiting for launcher channel\n");
    }
}

extern "C" void d2_recomp_ach_frame(void)
{
    std::lock_guard<std::mutex> lock(g_ach_mutex);
    if (!g_initialized) return;
    rl_ach_frame();
    g_quiet.store(rl_ach_quiet_toasts() != 0, std::memory_order_relaxed);
}

extern "C" void d2_recomp_ach_native(int trophy_id, int earlier)
{
    /* PS3 platinum (id 0) is omitted from Recomp Achievements lists: earning every other trophy grants Mastered. */
    if (trophy_id <= 0) return;
    std::lock_guard<std::mutex> lock(g_ach_mutex);
    if (!g_initialized) return;
    if (earlier) rl_ach_native_earlier((uint32_t)trophy_id);
    else rl_ach_native((uint32_t)trophy_id);
}

extern "C" void d2_recomp_ach_save_loaded(void)
{
    std::lock_guard<std::mutex> lock(g_ach_mutex);
    if (!g_initialized) return;
    rl_ach_save_loaded();
}

extern "C" void d2_recomp_ach_casual(const char* reason)
{
    std::lock_guard<std::mutex> lock(g_ach_mutex);
    if (!g_initialized) return;
    rl_ach_casual(reason);
}

extern "C" int d2_recomp_ach_quiet_toasts(void)
{
    return g_quiet.load(std::memory_order_relaxed) ? 1 : 0;
}

extern "C" void d2_recomp_ach_shutdown(void)
{
    std::lock_guard<std::mutex> lock(g_ach_mutex);
    if (!g_initialized) return;
    rl_ach_shutdown();
    g_initialized = false;
    g_quiet.store(false, std::memory_order_relaxed);
}

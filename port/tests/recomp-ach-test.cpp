/* Exercises port/src/d2_recomp_ach.cpp: standalone no-op safety and live RecompLauncher channel messages. */
#include "../src/d2_recomp_ach.h"
#include <cstdio>
#include <cstdlib>
#include <thread>
#include <chrono>

int main()
{
    d2_recomp_ach_init();
    d2_recomp_ach_frame();
    d2_recomp_ach_native(0, 0);   /* platinum (id 0) must never be sent */
    d2_recomp_ach_native(0, 1);
    d2_recomp_ach_native(-1, 0);
    d2_recomp_ach_native(1, 1);   /* already earned from previous session */
    d2_recomp_ach_save_loaded();
    d2_recomp_ach_casual("cheats");
    d2_recomp_ach_native(2, 0);   /* newly unlocked */
    for (int i = 0; i < 15; ++i) {
        d2_recomp_ach_frame();
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    std::printf("quiet=%d\n", d2_recomp_ach_quiet_toasts());
    std::fflush(stdout);
    d2_recomp_ach_shutdown();
    return 0;
}

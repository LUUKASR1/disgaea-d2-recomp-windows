/* Bridge between Disgaea D2's trophy/cheat/save hooks and the RecompAchievements SDK
 * (port/third_party/rl_achievements). Safe when started outside RecompLauncher: when
 * RL_SESSION (or RL_ACH_TEST) is unset, every call becomes a lightweight no-op. */
#ifndef D2_RECOMP_ACH_H
#define D2_RECOMP_ACH_H

#ifdef __cplusplus
extern "C" {
#endif

void d2_recomp_ach_init(void);
void d2_recomp_ach_frame(void);
void d2_recomp_ach_native(int trophy_id, int earlier);
void d2_recomp_ach_save_loaded(void);
void d2_recomp_ach_casual(const char* reason);
int  d2_recomp_ach_quiet_toasts(void);
void d2_recomp_ach_shutdown(void);

#ifdef __cplusplus
}
#endif

#endif

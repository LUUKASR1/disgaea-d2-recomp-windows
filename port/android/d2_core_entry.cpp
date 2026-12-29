/* Exported entry point of libd2core.so (the recompiled game for Android ARM64).
 * The app loads this library from its private storage, calls d2_core_run on a worker thread and reads the log. */
#include <android/log.h>
#include <atomic>
#include <csignal>
#include <dlfcn.h>
#include <ucontext.h>
#include <sys/syscall.h>
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <dirent.h>
#include <sched.h>
#include <map>
#include <thread>
#include <vector>
#include <cstdlib>
#include <cstring>
#include <string>
#include <sys/stat.h>
#include <unistd.h>

#ifdef D2_ANDROID_SPLIT
#include "d2_split_bridge.h"
#endif

#include "d2_android_options.h"

int d2_game_main(int argc, char** argv);   /* port/main.cpp's main() */
extern "C" int vm_inline_ok;
extern "C" int vm_inline_st_ok;
extern "C" int cellSaveDataHostRequestStop(void);
extern "C" int d2_save_host_lock(void);       /* added to the SDK copy by tools/android_sdk_tweaks.py */
extern "C" void d2_save_host_unlock(void);

/* "Quit game" from the app: closes admission of new save/load operations and says whether none is running right now
 * (1 = quiet, safe to end the process; 0 = a save is being written, ask again). Same gate the Windows host uses. */
extern "C" __attribute__((visibility("default"))) int d2_core_request_stop(void) { return cellSaveDataHostRequestStop(); }

/* Trophy pop-up: pops one pending trophy event (1 = got one; kind 0 = recorded, 1 = blocked by the trophy lock). */
extern "C" int d2_trophy_event_pop(int* kind, int* trophy);
extern "C" __attribute__((visibility("default"))) int d2_core_trophy_event(int* kind, int* trophy) { return d2_trophy_event_pop(kind, trophy); }
extern "C" int d2_android_ui_event_pop(int* kind, int* arg);
extern "C" __attribute__((visibility("default"))) int d2_core_ui_event(int* kind, int* arg) { return d2_android_ui_event_pop(kind, arg); }

/* Save slots while the game runs: hold the savedata gate (1 = held, 0 = a save is being written) around a copy/swap. */
extern "C" __attribute__((visibility("default"))) int d2_core_save_lock(void) { return d2_save_host_lock(); }
extern "C" __attribute__((visibility("default"))) void d2_core_save_unlock(void) { d2_save_host_unlock(); }


/* Diagnostic mode: the busiest threads of the process since the last call (CPU % of one core, which core they last ran
 * on) and the current frequency of each CPU core. Shows whether one thread (the game's PPU thread, the renderer...) is
 * the bottleneck or everything is waiting. Called from the render thread only. */
void d2_android_thread_report(char* out, size_t cap) {
    static const long hz = sysconf(_SC_CLK_TCK);
    static std::map<int, unsigned long long> last;
    static auto last_t = std::chrono::steady_clock::now();
    const auto now = std::chrono::steady_clock::now();
    const double elapsed = std::chrono::duration<double>(now - last_t).count();
    last_t = now;
    struct Row { double pct; int tid; std::string name; int core; };
    std::vector<Row> rows;
    double total = 0;
    if (DIR* d = opendir("/proc/self/task")) {
        while (dirent* e = readdir(d)) {
            const int tid = std::atoi(e->d_name);
            if (tid <= 0) continue;
            char path[64];
            std::snprintf(path, sizeof path, "/proc/self/task/%d/stat", tid);
            FILE* f = std::fopen(path, "r");
            if (!f) continue;
            char buf[1024] = {};
            const size_t n = std::fread(buf, 1, sizeof buf - 1, f);
            std::fclose(f);
            buf[n] = 0;
            char* open = std::strchr(buf, '(');
            char* close = std::strrchr(buf, ')');
            if (!open || !close || close < open) continue;
            std::string name(open + 1, close);
            // After ") ": state is field 3; utime = field 14, stime = field 15, processor = field 39.
            unsigned long long ut = 0, st = 0;
            int core = -1;
            char* save = nullptr;
            int field = 3;
            for (char* tok = strtok_r(close + 2, " ", &save); tok; tok = strtok_r(nullptr, " ", &save), field++) {
                if (field == 14) ut = std::strtoull(tok, nullptr, 10);
                else if (field == 15) st = std::strtoull(tok, nullptr, 10);
                else if (field == 39) { core = std::atoi(tok); break; }
            }
            const unsigned long long ticks = ut + st;
            const auto it = last.find(tid);
            const double pct = (it == last.end() || elapsed <= 0) ? 0.0
                               : 100.0 * double(ticks - it->second) / double(hz) / elapsed;
            last[tid] = ticks;
            total += pct;
            if (pct >= 3.0) rows.push_back({pct, tid, name, core});
        }
        closedir(d);
    }
    std::sort(rows.begin(), rows.end(), [](const Row& a, const Row& b) { return a.pct > b.pct; });
    size_t at = 0;
    auto put = [&](const char* fmt, auto... v) {
        if (at + 1 >= cap) return;
        const int n = std::snprintf(out + at, cap - at, fmt, v...);
        if (n > 0) at = std::min(cap - 1, at + size_t(n));
    };
    put("process=%.0f%%", total);
    for (size_t i = 0; i < rows.size() && i < 6; i++) {
        // Core it last ran on / cores it may use (bit mask).
        cpu_set_t may;
        CPU_ZERO(&may);
        unsigned mask = 0;
        if (sched_getaffinity(rows[i].tid, sizeof may, &may) == 0)
            for (int c = 0; c < 32; c++) if (CPU_ISSET(c, &may)) mask |= 1u << c;
        put(" %s(%d)=%.0f%%@cpu%d/%x", rows[i].name.c_str(), rows[i].tid, rows[i].pct, rows[i].core, mask);
    }
    for (const char* which : {"cur", "max"}) {   // "max" below the chip's own limit = the system is holding the clock down
        put(" | MHz %s", which);
        for (int c = 0; c < 10; c++) {
            char path[96];
            std::snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%d/cpufreq/scaling_%s_freq", c, which);
            if (FILE* f = std::fopen(path, "r")) {
                long khz = 0;
                if (std::fscanf(f, "%ld", &khz) == 1) put(" %ld", khz / 1000);
                std::fclose(f);
            }
        }
    }
}


/* Preview profiler: samples the program counter of the two busiest threads (normally the guest PPU thread and the
 * render thread) with a real-time signal every 2 ms and every 30 s logs the hottest 64-byte code buckets as
 * "module+offset". Offsets inside libd2core.so resolve to lifted-function names with `nm -nC libd2core.so`.
 * D2_PROFILE_OFF=1 disables it. The handler only stores into a lock-free array. */
static constexpr int kProfSlots = 2, kProfRing = 16384;
static std::atomic<int> g_prof_tid[kProfSlots];
static std::atomic<unsigned> g_prof_n[kProfSlots];
static std::atomic<unsigned long long> g_prof_pc[kProfSlots][kProfRing];
static std::atomic<unsigned long long> g_prof_lr[kProfSlots][kProfRing];   // x30 at the sample: the caller of a leaf function

static void prof_handler(int, siginfo_t*, void* ctx) {
    const int tid = (int)syscall(SYS_gettid);
    for (int k = 0; k < kProfSlots; k++) {
        if (g_prof_tid[k].load(std::memory_order_relaxed) != tid) continue;
        const ucontext_t* uc = (const ucontext_t*)ctx;
#if defined(__aarch64__)
        const unsigned long long pc = uc->uc_mcontext.pc, lr = uc->uc_mcontext.regs[30];
#else
        const unsigned long long pc = 0, lr = 0; (void)uc;
#endif
        const unsigned i = g_prof_n[k].fetch_add(1, std::memory_order_relaxed);
        g_prof_pc[k][i % kProfRing].store(pc, std::memory_order_relaxed);
        g_prof_lr[k][i % kProfRing].store(lr, std::memory_order_relaxed);
        return;
    }
}

static int busiest_threads(int out[kProfSlots]) {
    // two threads with the most CPU time so far (utime+stime)
    unsigned long long best[kProfSlots] = {0, 0};
    for (int k = 0; k < kProfSlots; k++) out[k] = 0;
    if (DIR* d = opendir("/proc/self/task")) {
        while (dirent* e = readdir(d)) {
            const int tid = std::atoi(e->d_name);
            if (tid <= 0) continue;
            char path[64];
            std::snprintf(path, sizeof path, "/proc/self/task/%d/stat", tid);
            FILE* f = std::fopen(path, "r");
            if (!f) continue;
            char buf[1024] = {};
            const size_t n = std::fread(buf, 1, sizeof buf - 1, f);
            std::fclose(f);
            buf[n] = 0;
            char* close = std::strrchr(buf, ')');
            if (!close) continue;
            unsigned long long ut = 0, st = 0;
            int field = 3;
            for (char* tok = std::strtok(close + 2, " "); tok; tok = std::strtok(nullptr, " "), field++) {
                if (field == 14) ut = std::strtoull(tok, nullptr, 10);
                else if (field == 15) { st = std::strtoull(tok, nullptr, 10); break; }
            }
            const unsigned long long t = ut + st;
            for (int k = 0; k < kProfSlots; k++)
                if (t > best[k]) {
                    for (int j = kProfSlots - 1; j > k; j--) { best[j] = best[j - 1]; out[j] = out[j - 1]; }
                    best[k] = t; out[k] = tid; break;
                }
        }
        closedir(d);
    }
    return out[0];
}

static void profiler_thread() {
    const int sig = SIGRTMIN + 2;
    struct sigaction sa;
    std::memset(&sa, 0, sizeof sa);
    sa.sa_sigaction = prof_handler;
    sa.sa_flags = SA_SIGINFO | SA_RESTART;
    sigaction(sig, &sa, nullptr);
    Dl_info self{};
    dladdr((void*)&profiler_thread, &self);
    const unsigned long long base = (unsigned long long)(uintptr_t)self.dli_fbase;
    std::this_thread::sleep_for(std::chrono::seconds(20));      // let the game boot
    for (;;) {
        int tids[kProfSlots];
        busiest_threads(tids);
        for (int k = 0; k < kProfSlots; k++) { g_prof_tid[k] = tids[k]; g_prof_n[k] = 0; }
        for (int i = 0; i < 15000; i++) {                       // 30 s at one sample per 2 ms
            for (int k = 0; k < kProfSlots; k++)
                if (tids[k] > 0) syscall(SYS_tgkill, getpid(), tids[k], sig);
            std::this_thread::sleep_for(std::chrono::milliseconds(2));
        }
        for (int k = 0; k < kProfSlots; k++) {
            const unsigned total = std::min<unsigned>(g_prof_n[k].load(), kProfRing);
            std::map<unsigned long long, unsigned> buckets;
            for (unsigned i = 0; i < total; i++) buckets[g_prof_pc[k][i].load() & ~63ull]++;
            std::vector<std::pair<unsigned, unsigned long long>> top;
            for (auto& b : buckets) top.push_back({b.second, b.first});
            std::sort(top.rbegin(), top.rend());
            std::fprintf(stderr, "[profile] thread %d: %u samples (last %u kept), hottest 64-byte buckets (d2core offsets):\n",
                         tids[k], g_prof_n[k].load(), total);
            // What a non-d2core address is: nearest exported symbol, or the mapping it lies in (/proc/self/maps).
            auto describe = [&](unsigned long long pc, char* out, size_t n) {
                Dl_info di{};
                if (dladdr((void*)(uintptr_t)pc, &di) && di.dli_fname) {
                    const unsigned long long fb = (unsigned long long)(uintptr_t)di.dli_fbase;
                    if (di.dli_sname) { std::snprintf(out, n, "%s %s+0x%llx", std::strrchr(di.dli_fname, '/') ? std::strrchr(di.dli_fname, '/') + 1 : di.dli_fname, di.dli_sname, pc - (unsigned long long)(uintptr_t)di.dli_saddr); return; }
                    std::snprintf(out, n, "%s+0x%llx", std::strrchr(di.dli_fname, '/') ? std::strrchr(di.dli_fname, '/') + 1 : di.dli_fname, pc - fb);
                    return;
                }
                std::snprintf(out, n, "?");
                if (FILE* m = std::fopen("/proc/self/maps", "r")) {
                    char line[512];
                    while (std::fgets(line, sizeof line, m)) {
                        unsigned long long lo = 0, hi = 0; char perms[8] = {}; unsigned long long off = 0; char rest[400] = {};
                        if (std::sscanf(line, "%llx-%llx %7s %llx %*s %*s %399[^\n]", &lo, &hi, perms, &off, rest) >= 4 && pc >= lo && pc < hi) {
                            const char* name = rest; while (*name == ' ') name++;
                            std::snprintf(out, n, "map[%llx-%llx %s %s]+0x%llx", lo, hi, perms, *name ? name : "anon", pc - lo);
                            break;
                        }
                    }
                    std::fclose(m);
                }
            };
            int detailed = 0;
            for (size_t i = 0; i < top.size() && i < 60; i++) {
                Dl_info di{};
                dladdr((void*)(uintptr_t)top[i].second, &di);
                if (di.dli_fbase == self.dli_fbase) {
                    std::fprintf(stderr, "[profile]   %5.1f%%  d2core+0x%llx\n", 100.0 * top[i].first / total, top[i].second - base);
                    continue;
                }
                char what[600];
                describe(top[i].second, what, sizeof what);
                std::fprintf(stderr, "[profile]   %5.1f%%  %s  (pc 0x%llx)\n", 100.0 * top[i].first / total, what, top[i].second);
                if (detailed++ < 6) {   // who called it: the most common return addresses among this bucket's samples
                    std::map<unsigned long long, unsigned> callers;
                    for (unsigned j = 0; j < total; j++)
                        if ((g_prof_pc[k][j].load() & ~63ull) == top[i].second) callers[g_prof_lr[k][j].load() & ~63ull]++;
                    std::vector<std::pair<unsigned, unsigned long long>> c;
                    for (auto& e : callers) c.push_back({e.second, e.first});
                    std::sort(c.rbegin(), c.rend());
                    for (size_t q = 0; q < c.size() && q < 4; q++) {
                        Dl_info ci{}; dladdr((void*)(uintptr_t)c[q].second, &ci);
                        if (ci.dli_fbase == self.dli_fbase) std::fprintf(stderr, "[profile]        called from d2core+0x%llx (%u samples)\n", c[q].second - base, c[q].first);
                        else { char w2[300]; describe(c[q].second, w2, sizeof w2); std::fprintf(stderr, "[profile]        called from %s (%u samples)\n", w2, c[q].first); }
                    }
                }
            }
            g_prof_tid[k] = 0;
        }
    }
}

// Big.LITTLE: the game threads were seen drifting onto the 2.0 GHz little cores. Threads created from here inherit the
// mask, so restrict this worker (and everything it starts) to the cores whose maximum frequency is near the fastest.
static void pin_to_fast_cores() {
    if (std::getenv("D2_CPU_PIN_OFF")) return;
    const long n = sysconf(_SC_NPROCESSORS_CONF);
    if (n < 2 || n > 32) return;
    std::vector<long> fmax((size_t)n, 0);
    long best = 0;
    for (long i = 0; i < n; i++) {
        char path[96];
        std::snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%ld/cpufreq/cpuinfo_max_freq", i);
        if (FILE* f = std::fopen(path, "r")) { if (std::fscanf(f, "%ld", &fmax[(size_t)i]) != 1) fmax[(size_t)i] = 0; std::fclose(f); }
        best = std::max(best, fmax[(size_t)i]);
    }
    if (best <= 0) return;
    cpu_set_t set;
    CPU_ZERO(&set);
    int picked = 0;
    for (long i = 0; i < n; i++)
        if (fmax[(size_t)i] * 100 >= best * 80) { CPU_SET((int)i, &set); picked++; }   // within 80% of the fastest core
    if (picked < 2 || picked == n) return;
    const int rc = sched_setaffinity(0, sizeof set, &set);
    std::fprintf(stderr, "[cpu] pinned to %d fast cores (of %ld): %s\n", picked, n, rc == 0 ? "ok" : "failed");
}

static void load_env_file(const char* path) {
    FILE* f = std::fopen(path, "r");
    if (!f) return;
    char line[1024];
    while (std::fgets(line, sizeof line, f)) {
        line[std::strcspn(line, "\r\n")] = 0;
        char* eq = std::strchr(line, '=');
        if (!*line || *line == '#' || !eq || eq == line) continue;
        *eq = 0;
        setenv(line, eq + 1, 1);
    }
    std::fclose(f);
}

static bool cfg_flag_enabled(const char* path, const char* key, bool fallback) {
    FILE* f = std::fopen(path, "r");
    if (!f) return fallback;
    char line[128];
    bool val = fallback;
    const size_t klen = std::strlen(key);
    while (std::fgets(line, sizeof line, f)) {
        if (std::strncmp(line, key, klen) == 0 && line[klen] == '=') {
            val = std::atoi(line + klen + 1) != 0;
            break;
        }
    }
    std::fclose(f);
    return val;
}

extern "C" __attribute__((visibility("default")))
int d2_core_run(const char* eboot_path, const char* vfs_root, const char* log_path)
{
    /* One diagnostic report per test: everything the game prints goes to log_path. */
    if (log_path && *log_path) {
        if (FILE* empty = fopen(log_path, "w")) fclose(empty);
        FILE* out = freopen(log_path, "a", stdout);
        if (out) { setvbuf(stdout, nullptr, _IONBF, 0); }
        FILE* err = freopen(log_path, "a", stderr);
        if (err) { setvbuf(stderr, nullptr, _IONBF, 0); }
    }
    if (vfs_root && *vfs_root) setenv("PS3_VFS_ROOT", vfs_root, 1);

    /* The process starts in a read-only directory. Give the game a writable "disc" for saves and caches next to the log. */
    std::string base = ".";
    if (log_path && *log_path) {
        base = log_path;
        size_t slash = base.rfind('/');
        base = slash == std::string::npos ? "." : base.substr(0, slash);
        std::string hdd0 = base + "/dev_hdd0";
        std::string tmp = base + "/tmp";
        mkdir(hdd0.c_str(), 0775);
        mkdir(tmp.c_str(), 0775);
        setenv("PS3_HDD0_ROOT", hdd0.c_str(), 1);
        setenv("TMPDIR", tmp.c_str(), 1);
        if (chdir(base.c_str()) != 0) perror("chdir");
    }

    /* Quiet defaults for low overhead. The app passes its own settings directly (process environment + d2_android.cfg);
     * env.txt, which it used to rewrite on every start, is no longer read. With the diagnostic mode on, a debug.txt placed
     * next to the log by hand may add NAME=value lines for deeper traces (D2_PROFILE=1, D2_VULKAN_PACE_LOG=1...). */
    setenv("RECOMP_LOG", "0", 0);
    setenv("RECOMP_HITCH_LOG", "0", 0);
    const bool diag = cfg_flag_enabled("d2_android.cfg", "diag", false);
    if (diag) load_env_file("debug.txt");

    /* Enable lifted PPU inline load/store fast-paths (ppu_recomp.h's PPU_MM_SNAP / vm_*_mm).
     * ppu_loader.cpp's static VmInlineInit runs at dlopen() time before env.txt is loaded and
     * defaults both flags to 0; enable them here unless diagnostics or explicit =0 opt-out are set. */
    {
        static const char* const rdiag[] = {
            "PPU_RWATCH", "PPU_FORCE_READ_ADDR", "YDKJ_RWATCH", "PPU_RVAL", "PPU_RVAL64",
            "PPU_HOTMAP", "PPU_HOTREAD", "PPU_SPINBT", nullptr };
        const char* opt_ld = std::getenv("PPU_VM_INLINE");
        bool ld_ok = !(opt_ld && opt_ld[0] == '0');
        for (int i = 0; rdiag[i]; ++i) if (std::getenv(rdiag[i])) ld_ok = false;
        const char* opt_st = std::getenv("PPU_VM_INLINE_STORES");
        bool st_ok = ld_ok && !(opt_st && opt_st[0] == '0') &&
                     !std::getenv("PPU_WVAL") && !std::getenv("PPU_WWATCH") && !std::getenv("PT");
        vm_inline_ok = ld_ok ? 1 : 0;
        vm_inline_st_ok = st_ok ? 1 : 0;
        __android_log_print(ANDROID_LOG_INFO, "d2core", "vm_inline: load=%d store=%d", vm_inline_ok, vm_inline_st_ok);
    }

    if (!std::getenv("D2_MOVIE_SKIP") && cfg_flag_enabled("d2_android.cfg", "skipmovies", false))
        setenv("D2_MOVIE_SKIP", "1", 0);
    /* Native ARM64 NEON round-toward-zero/flush-to-zero for SPU single-precision math (~3x faster).
     * Automatically saves/restores caller FPCR around spu_run_with_halt. Opt-out via SPU_FLOAT_RZ=0. */
    setenv("SPU_FLOAT_RZ", "1", 0);

    /* PT-BR translation (overlay and menu texts) when it is next to the app files and the player wants it. */
    struct stat st{};
    const bool translated = cfg_flag_enabled("d2_android.cfg", "gametext", true);
    if (translated && !std::getenv("D2_MENU_TEXT")) {
        if (stat("traducao/menu.bin", &st) == 0 && S_ISREG(st.st_mode))
            setenv("D2_MENU_TEXT", (base + "/traducao/menu.bin").c_str(), 0);
        else if (stat("traducao/menu_pt.bin/menu.bin", &st) == 0 && S_ISREG(st.st_mode))
            setenv("D2_MENU_TEXT", (base + "/traducao/menu_pt.bin/menu.bin").c_str(), 0);
    }
    if (translated && stat("traducao/overlay", &st) == 0) {
        setenv("PS3_DISC_OVERLAY", (base + "/traducao/overlay").c_str(), 0);
        /* The game's disc cache keeps copies of what it read: the translated files need a cache of their own. */
        mkdir((base + "/traducao/overlay/cache").c_str(), 0775);
        setenv("PS3_HDD1_ROOT", (base + "/traducao/overlay/cache").c_str(), 0);
    }

    if (diag) setenv("AUDIO_RATE", "1", 0);
    if (std::getenv("D2_CPU_PIN")) pin_to_fast_cores();
    if (std::getenv("D2_PROFILE")) std::thread(profiler_thread).detach();
    __android_log_print(ANDROID_LOG_INFO, "d2core", "starting: eboot=%s vfs=%s", eboot_path ? eboot_path : "(null)",
                        vfs_root ? vfs_root : "(null)");
    char program[] = "d2core";
    char* argv[3] = { program, const_cast<char*>(eboot_path), nullptr };
    int rc = d2_game_main(2, argv);
    __android_log_print(ANDROID_LOG_INFO, "d2core", "game main returned %d", rc);
    fflush(stdout); fflush(stderr);
    return rc;
}

#ifdef D2_ANDROID_SPLIT
extern "C" __attribute__((visibility("default")))
int d2_core_run_game(const char* game_so_path, const char* eboot_path, const char* vfs_root, const char* log_path)
{
    if (!game_so_path || !*game_so_path) return -1;
    void* game = dlopen(game_so_path, RTLD_NOW | RTLD_GLOBAL);
    if (!game) {
        const char* err = dlerror();
        __android_log_print(ANDROID_LOG_ERROR, "d2core", "dlopen(%s) failed: %s", game_so_path, err ? err : "?");
        if (log_path && *log_path) {
            if (FILE* f = std::fopen(log_path, "w")) {
                std::fprintf(f, "dlopen(%s) failed: %s\n", game_so_path, err ? err : "?");
                std::fclose(f);
            }
        }
        return -2;
    }
    typedef const D2GameBridge* (*bridge_fn)(void);
    auto get_bridge = reinterpret_cast<bridge_fn>(dlsym(game, "d2_game_get_bridge"));
    const D2GameBridge* bridge = get_bridge ? get_bridge() : nullptr;
    if (!bridge || bridge->abi_version != 1u) {
        __android_log_print(ANDROID_LOG_ERROR, "d2core", "invalid d2_game_get_bridge in %s", game_so_path);
        return -3;
    }
    d2_split_register_game(bridge);
    return d2_core_run(eboot_path, vfs_root, log_path);
}
#endif

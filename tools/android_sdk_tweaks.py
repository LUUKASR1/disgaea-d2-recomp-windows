"""Android-only tweaks applied to a COPY of the ps3recomp SDK before the core is compiled.

The workspace SDK is pinned by patches/SDK-WINDOWS.lock (changing it would force every user to prepare the game
again), so Android-specific runtime changes are applied here, at build time, on a private copy. Every edit is an
exact-text replacement; if the text is not found the edit is skipped with a warning and the build goes on unchanged."""
from pathlib import Path

FAST_MARK = 's_vm_fast'

FLAG = r'''static const bool s_rwatch_enabled = getenv("PPU_RWATCH") != nullptr;
/* Fast guest-access paths (Android build tweak). Every accessor below carries diagnostics that are selected by
 * environment variables (function-local statics, each one a guard-variable load on every call). When none of them is
 * set -- the normal case -- the accessors take a short path with only the semantic work: bounds, null page, raw SPU
 * registers, the GCM ref register, the spin-poll detector, store invalidation and coherence. Disabled on Windows and by
 * PPU_VM_SLOW=1. False until initialised, i.e. the slow path. */
static const bool s_vm_fast = []() -> bool {
#ifdef _WIN32
    return false;
#else
    static const char* const diag[] = {"PPU_RWATCH", "YDKJ_RWATCH", "PPU_RVAL", "PPU_HOTMAP", "PPU_SPINBT",
        "PPU_FORCE_READ_ADDR", "PPU_WVAL", "PPU_WWATCH", "PT", "PPU_VM_SLOW", "PS3RECOMP_TRACE_HOTREAD", "PS3_VERBOSE"};
    for (const char* name : diag) if (getenv(name)) return false;
#ifdef VM_SAMPLE_READS
    return false;
#else
    return true;
#endif
#endif
}();
'''

EDITS = [
    ('static const bool s_rwatch_enabled = getenv("PPU_RWATCH") != nullptr;\n', FLAG),
    ('uint32_t vm_read32(uint64_t a) { if (vm_oob((uint32_t)a,4)) return 0;',
     '''uint32_t vm_read32(uint64_t a) {
    if (__builtin_expect(s_vm_fast, 1)) {
        const uint32_t ea = (uint32_t)a;
        if (__builtin_expect(ea >= 0x10000u && ea != (VM_HLE_INJECT_BASE + 0x2008u) && !spu_raw_is_reg(ea), 1) &&
            !vm_oob(ea, 4)) {
            uint32_t v; memcpy(&v, vm_base + ea, 4);
            ppu_poll_read(ea, &v, 4);
            return __builtin_bswap32(v);
        }
    }
    if (vm_oob((uint32_t)a,4)) return 0;'''),
    ('uint64_t vm_read64(uint64_t a) { if (vm_oob((uint32_t)a,8)) return 0;',
     '''uint64_t vm_read64(uint64_t a) {
    if (__builtin_expect(s_vm_fast, 1)) {
        const uint32_t ea = (uint32_t)a;
        if (__builtin_expect(ea >= 0x10000u, 1) && !vm_oob(ea, 8)) {
            uint64_t v; memcpy(&v, vm_base + ea, 8);
            ppu_poll_read(ea, &v, 8);
            return __builtin_bswap64(v);
        }
    }
    if (vm_oob((uint32_t)a,8)) return 0;'''),
    ('void vm_write32(uint64_t a, uint32_t v) { barrier_watch_hit(',
     '''void vm_write32(uint64_t a, uint32_t v) {
    if (__builtin_expect(s_vm_fast && !g_barrier_sync_watch && g_null_sweep_hi == 0, 1)) {
        const uint32_t ea = (uint32_t)a;
        if (__builtin_expect(ea >= 0x1000u, 1) && !vm_oob(ea, 4)) {
            uint32_t bv = __builtin_bswap32(v); VM_WRITE_COH(ea, &bv, 4);
            if (spu_raw_is_reg(ea)) spu_raw_reg_store(ea, v, 4);
            return;
        }
    }
    barrier_watch_hit('''),
    ('void vm_write64(uint64_t a, uint64_t v) {\n',
     '''void vm_write64(uint64_t a, uint64_t v) {
    if (__builtin_expect(s_vm_fast && !g_barrier_sync_watch && g_null_sweep_hi == 0, 1)) {
        const uint32_t ea = (uint32_t)a;
        if (__builtin_expect(ea >= 0x1000u, 1) && !vm_oob(ea, 8)) {
            uint64_t bv = __builtin_bswap64(v); VM_WRITE_COH(ea, &bv, 8);
            return;
        }
    }
'''),
    ('extern "C" int  spu_coh_is_reserved(uint32_t addr);\n',
     '#include "../spu/spu_coh_bitmap.h"\nextern "C" int  spu_coh_is_reserved(uint32_t addr);\n'),
    ('''static inline PpuPoll* ppu_poll_state()
{
    return &s_poll_state;
}''',
     '''#if defined(__ANDROID__) && defined(__aarch64__)
struct alignas(64) PpuPollSlot { uint64_t owner; PpuPoll state; };
static PpuPollSlot s_poll_slots[256] = {};
static inline __attribute__((always_inline)) PpuPoll* ppu_poll_state()
{
    uint64_t tp;
    __asm__("mrs %0, tpidr_el0" : "=r"(tp));
    PpuPollSlot& slot = s_poll_slots[((tp >> 4) ^ (tp >> 12)) & 255u];
    const uint64_t cur = __atomic_load_n(&slot.owner, __ATOMIC_RELAXED);
    if (__builtin_expect(cur == tp, 1))
        return &slot.state;
    uint64_t zero = 0;
    if (__atomic_compare_exchange_n(&slot.owner, &zero, tp, false, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {
        slot.state = {};
        return &slot.state;
    }
    return &s_poll_state;
}
#else
static inline PpuPoll* ppu_poll_state()
{
    return &s_poll_state;
}
#endif'''),
    ('        if (spu_coh_is_reserved((uint32_t)(a))) {                             \\',
     '        if (spu_coh_line_reserved((uint32_t)(a))) {                           \\'),
]


def apply_loader_tweaks(path):
    """Apply the edits to ppu_loader.cpp in place. All-or-nothing; returns a short status string."""
    text = path.read_text(encoding='utf-8', errors='surrogateescape')
    if FAST_MARK in text:
        return 'ja aplicado'
    for old, _ in EDITS:
        if text.count(old) != 1:
            return 'ignorado (trecho nao encontrado: ' + old.strip()[:50] + ')'
    for old, new in EDITS:
        text = text.replace(old, new, 1)
    path.write_text(text, encoding='utf-8', errors='surrogateescape')
    return 'aplicado'


CLOCK_DECL = """#ifdef __cplusplus
extern "C" {
#endif
unsigned long long d2_guest_ns(unsigned long long real_ns);
unsigned long long d2_scale_usleep(unsigned long long usec);
unsigned long long d2_scale_wait_ns(unsigned long long ns);
#ifdef __cplusplus
}
#endif
"""

# The guest clock stops while the app is in the background and scales smoothly with settings.speed_pct.
CLOCK_FILES = {
    'runtime/syscalls/sys_timer.c': [(
        """#else
    const uint64_t ns = host_monotonic_ns();
    return (ns / 1000000000ull) * PS3_TIMEBASE_FREQ +""",
        """#else
    const uint64_t ns = d2_guest_ns(host_monotonic_ns());
    return (ns / 1000000000ull) * PS3_TIMEBASE_FREQ +"""),
        ('    return (d / q) * 1000000ull + (d % q) * 1000000ull / q;\n#else\n    return host_monotonic_ns() / 1000ull;\n#endif',
         '    return (d / q) * 1000000ull + (d % q) * 1000000ull / q;\n#else\n    return d2_guest_ns(host_monotonic_ns()) / 1000ull;\n#endif'),
        ('    uint64_t usec = LV2_ARG_U64(ctx, 0);\n',
         '    uint64_t usec = d2_scale_usleep(LV2_ARG_U64(ctx, 0));\n'),
        ('uint64_t ppu_timebase_now(void)\n{', CLOCK_DECL + 'uint64_t ppu_timebase_now(void)\n{')],
    'runtime/ppu/ppu_sysprx.cpp': [(
        "    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);\n    ctx->gpr[3] = (uint64_t)ts.tv_sec * 1000000ull + (uint64_t)ts.tv_nsec / 1000ull;",
        "    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);\n    ctx->gpr[3] = d2_guest_ns((uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec) / 1000ull;"),
        ('static void sys_time_get_system_time(ppu_context* ctx)\n{', CLOCK_DECL + 'static void sys_time_get_system_time(ppu_context* ctx)\n{')],
    'libs/video/cellGcmSys.c': [(
        'static u64 get_timestamp_ns(void)\n{\n    struct timespec ts;\n    clock_gettime(CLOCK_MONOTONIC, &ts);\n    return (u64)ts.tv_sec * 1000000000ULL + (u64)ts.tv_nsec;\n}',
        CLOCK_DECL + 'static u64 get_timestamp_ns(void)\n{\n    struct timespec ts;\n    clock_gettime(CLOCK_MONOTONIC, &ts);\n    return (u64)d2_guest_ns((u64)ts.tv_sec * 1000000000ULL + (u64)ts.tv_nsec);\n}'),
        ('unsigned cellGcm_vblank_wait_ms(void)\n{\n    return (unsigned)((gcm_vblank_remaining_ns() + 999999) / 1000000);\n}',
         'unsigned cellGcm_vblank_wait_ms(void)\n{\n    return (unsigned)((d2_scale_wait_ns(gcm_vblank_remaining_ns()) + 999999) / 1000000);\n}')],
}


# In-game save slots: lets the app hold the savedata admission gate (the same single "operation running" flag the game's
# own save/load calls use) while it copies or swaps folders. The game gets CELL_SAVEDATA_ERROR_BUSY for those moments.
SAVE_FILES = {
    'libs/system/cellSaveData.c': [(
        'static s32 savedata_enter(void)\n{',
        'int d2_save_host_lock(void) { return savedata_try_begin(); }\n'
        'void d2_save_host_unlock(void) { atomic_fetch_and(&s_savedata_busy, ~1u); }\n\n'
        'static s32 savedata_enter(void)\n{')],
}

# Whether a late frame may be shown as soon as it is ready or has to wait for the vblank after the next one. The SDK reads
# that from D2_GCM_IMMEDIATE (off by default); on Android port/android/d2_android_options.cpp decides.
FLIP_FILES = {
    'libs/video/cellGcmSys.c': [(
        'static int d2_gcm_immediate(void)\n{\n    static int enabled=-1;',
        'extern int d2_flip_immediate_now(void);\n'
        'static int d2_gcm_immediate(void)\n{\n    return d2_flip_immediate_now();\n}\n'
        'static __attribute__((unused)) int d2_gcm_immediate_env(void)\n{\n    static int enabled=-1;')],
}

# Thread names in the diagnostic report: the SDK names its threads only on Windows. The kernel keeps 15 characters, so the
# prefixes that say nothing here are dropped.
NAME_FILES = {
    'include/ps3emu/thread_name.h': [(
        '#else\nstatic inline void ps3_thread_name(const char* fmt, ...) { (void)fmt; }',
        '#elif defined(__ANDROID__) /* d2_thread_names */\n'
        '#include <string.h>\n#include <sys/prctl.h>\n'
        'static inline void ps3_thread_name(const char* fmt, ...)\n{\n'
        '    char s[64];\n    va_list ap;\n    va_start(ap, fmt);\n    vsnprintf(s, sizeof s, fmt, ap);\n    va_end(ap);\n'
        '    const char* n = s;\n'
        '    if (!strncmp(n, "ppu ", 4) && strcmp(n, "ppu main")) n += 4;\n'
        '    if (!strncmp(n, "_sys_", 5)) n += 5;\n'
        '    prctl(PR_SET_NAME, n, 0, 0, 0);\n}\n'
        '#else\nstatic inline void ps3_thread_name(const char* fmt, ...) { (void)fmt; }')],
    # Threads the SDK names only in their Windows version; here they would inherit the name of whoever started them.
    'libs/audio/cellAudio.c': [(
        'static void* audio_mix_thread_func(void* arg)\n{\n    (void)arg;\n',
        'static void* audio_mix_thread_func(void* arg)\n{\n    (void)arg;\n    ps3_thread_name("audio out"); /* d2_thread_names */\n')],
    'runtime/spu/spu_workload.c': [(
        'static void* spu_async_thread(void* p) { spu_async_run(',
        'static void* spu_async_thread(void* p) { ps3_thread_name("spu job"); /* d2_thread_names */ spu_async_run(')],
}

AVC_FILES = {
    'libs/codec/avc_decoder.cpp': [(
        '#else\nstruct AvcDecoder {};',
        '#elif defined(__ANDROID__)\n#include "d2_android_avc.inc"\n#else\nstruct AvcDecoder {};')],
}

SPLIT_FILES = {
    'runtime/ppu/ppu_loader.cpp': [(
        '#include "ppu_recomp.h"\n',
        '#include "ppu_recomp.h"\n'
        '#ifdef D2_ANDROID_SPLIT\n'
        'extern "C" { extern const func_entry* d2_dyn_function_table; extern uint64_t d2_dyn_function_table_count; }\n'
        '#define function_table d2_dyn_function_table\n'
        '#define function_table_count d2_dyn_function_table_count\n'
        '#endif\n')],
}


def apply_clock_tweaks(destination, files=None, marker='d2_guest_ns'):
    done = []
    for rel, edits in (files or CLOCK_FILES).items():
        path = Path(destination) / rel
        if not path.is_file():
            done.append(rel + ': ausente')
            continue
        text = path.read_text(encoding='utf-8', errors='surrogateescape')
        if marker in text:
            done.append(rel + ': ja aplicado')
            continue
        if any(text.count(old) != 1 for old, _ in edits):
            done.append(rel + ': ignorado (trecho nao encontrado)')
            continue
        for old, new in edits:
            text = text.replace(old, new, 1)
        path.write_text(text, encoding='utf-8', errors='surrogateescape')
        done.append(rel + ': aplicado')
    return '; '.join(done)


def apply_pad_tweaks(destination):
    """Android has no SDLActivity, so SDL's controller subsystem can never start there (it only printed a scary
    'did you include SDL_main.h' error). Controllers reach the game through the app's Java input path instead."""
    path = Path(destination) / 'libs/input/cellPad.c'
    if not path.is_file():
        return 'ignorado (cellPad.c ausente)'
    text = path.read_text(encoding='utf-8')
    old = '    if (s_sdl_inited) return; /* system UI may initialize before guest libpad */\n'
    if 'd2: no SDL controller backend on Android' in text:
        return 'ja aplicado'
    if old not in text:
        return 'ignorado (trecho nao encontrado)'
    text = text.replace(old, old + '#ifdef __ANDROID__\n    return; /* d2: no SDL controller backend on Android; the app feeds pad state */\n#endif\n', 1)
    path.write_text(text, encoding='utf-8')
    return 'aplicado'


def apply(destination):
    """Tweak the private SDK copy made by build_android_core.prepare_sdk."""
    loader = Path(destination) / 'runtime/ppu/ppu_loader.cpp'
    status = apply_loader_tweaks(loader) if loader.is_file() else 'ignorado (ppu_loader.cpp ausente)'
    print('Ajustes Android do SDK (acesso rapido a memoria do jogo): ' + status, flush=True)
    print('Ajustes Android do SDK (relogio do jogo para em segundo plano): ' + apply_clock_tweaks(destination), flush=True)
    print('Ajustes Android do SDK (controle sem SDL): ' + apply_pad_tweaks(destination), flush=True)
    print('Ajustes Android do SDK (trava de saves para os slots): ' + apply_clock_tweaks(destination, SAVE_FILES, 'd2_save_host_lock'), flush=True)
    status = apply_clock_tweaks(destination, FLIP_FILES, 'd2_flip_immediate_now')
    if 'nao encontrado' in status:
        raise SystemExit('SDK mudou: ritmo dos quadros (d2_gcm_immediate) nao encontrado.')
    print('Ajustes Android do SDK (quadro atrasado nao espera um ciclo a mais): ' + status, flush=True)
    print('Ajustes Android do SDK (nomes das threads): ' + apply_clock_tweaks(destination, NAME_FILES, 'd2_thread_names'), flush=True)
    print('Ajustes Android do SDK (video MediaCodec): ' + apply_clock_tweaks(destination, AVC_FILES, 'd2_android_avc.inc'), flush=True)
    print('Ajustes Android do SDK (split runtime/game): ' + apply_clock_tweaks(destination, SPLIT_FILES, 'D2_ANDROID_SPLIT'), flush=True)

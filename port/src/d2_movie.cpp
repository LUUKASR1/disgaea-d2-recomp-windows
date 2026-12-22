/* The opening movie. Playback goes through the SDK (Media Foundation on Windows, VideoToolbox on macOS).
 * D2_MOVIE_SKIP=1, or a host without an H.264 decoder, takes the clean completion path instead. */
#include "ppu_recomp.h"
#include "avc_decoder.h"

#if D2_GAME_VERSION == 140
#define func_0015FD14 func_001686AC
#define func_0015F9F4 func_00168304
#define func_0015F680 func_00167FC8
#define d2_original_0015FD14 d2_original_001686AC
#define d2_original_0015F9F4 d2_original_00168304
#define d2_original_0015F680 d2_original_00167FC8
#elif D2_GAME_VERSION == 130
#define func_0015FD14 func_00166B9C
#define func_0015F9F4 func_001667F4
#define func_0015F680 func_001664B8
#define d2_original_0015FD14 d2_original_00166B9C
#define d2_original_0015F9F4 d2_original_001667F4
#define d2_original_0015F680 d2_original_001664B8
#endif
#include <cstdio>
#include <cstdlib>
#include <cstring>

void d2_original_0015FD14(ppu_context*);
void d2_original_0015F9F4(ppu_context*);
void d2_original_0015F680(ppu_context*);

static bool native_movie()
{
    static const bool enabled = [] {
        const char* value = std::getenv("D2_MOVIE_SKIP");
        if (value && std::strcmp(value, "1") == 0) return false;
        if (avc_decoder_available()) return true;
        std::printf("[D2 movie] this system has no H.264 decoder (Windows N needs the Media Feature Pack); skipping\n");
        return false;
    }();
    return enabled;
}

static uint32_t movie_state(ppu_context* ctx)
{
    #if D2_GAME_VERSION == 130
    return vm_read32(ctx->gpr[2] - 0x45C8);
#elif D2_GAME_VERSION == 140
    return vm_read32(ctx->gpr[2] - 0x4584);
#else
    return vm_read32(ctx->gpr[2] - 0x487C);
#endif
}

/* _NisMovie_Open: the original transitions idle (1) -> ready (2). */
void func_0015FD14(ppu_context* ctx)
{
    if (native_movie()) { d2_original_0015FD14(ctx); return; }
    uint32_t state = movie_state(ctx);
    if (vm_read8(state) != 1) { ctx->gpr[3] = 1; return; }
    vm_write8(state, 2);
    ctx->gpr[3] = 0;
    std::printf("[D2 movie] opened; movie skipped, using clean completion\n");
}

/* NisMovie_Play: success, followed by idle. NisMovie_IsPlaying (0015EFB0)
 * tests state == 3 || state == 4; callers therefore take their finished path.
 * No codec workers/resources were created, so Update remains a no-op. */
void func_0015F9F4(ppu_context* ctx)
{
    if (native_movie()) { d2_original_0015F9F4(ctx); return; }
    uint32_t state = movie_state(ctx);
    if (vm_read8(state) != 2) { ctx->gpr[3] = 1; return; }
    vm_write8(state, 1);
    ctx->gpr[3] = 0;
    std::printf("[D2 movie] finished cleanly (no decoded frames)\n");
}

/* NisMovie_Close: do not close codecs that the fallback never opened. */
void func_0015F680(ppu_context* ctx)
{
    if (native_movie()) { d2_original_0015F680(ctx); return; }
    vm_write8(movie_state(ctx), 1);
    ctx->gpr[3] = 0;
}

/* Glyph advance (1.40 func_00098B20, 1.00/EU func_000968A0: r3 character -> r3 pixels).
 * The game's table has no accented Latin letters and gives them a full 28-pixel
 * cell. A translated font draws them on the plain letters, so they advance like
 * those. The character is its UTF-8 bytes, either left-aligned in the word (the
 * drawing loop) or right-aligned (the measuring one); anything else is unchanged. */
#include "ppu_recomp.h"
#if D2_GAME_VERSION == 140
#define func_glyph_advance func_00098B20
#define d2_original_glyph_advance d2_original_00098B20
#else
#define func_glyph_advance func_000968A0
#define d2_original_glyph_advance d2_original_000968A0
#endif

void d2_original_glyph_advance(ppu_context*);

/* U+00C0..U+00FF (UTF-8 C3 80..BF) without the accent; 0 where there is no plain letter. */
static const char d2_plain_letter[65] =
    "AAAAAA\0CEEEEIIII\0NOOOOO\0OUUUUY\0\0aaaaaa\0ceeeeiiii\0nooooo\0ouuuuy\0y";

void func_glyph_advance(ppu_context* ctx)
{
    const uint32_t c = (uint32_t)ctx->gpr[3];
    const uint32_t code = (c & 0xFFFFu) ? c : c >> 16;
    if ((code & 0xFFFFFFC0u) == 0xC380u && d2_plain_letter[code & 0x3F])
        ctx->gpr[3] = (uint64_t)(uint8_t)d2_plain_letter[code & 0x3F] << 24;
    d2_original_glyph_advance(ctx);
}

/* Menu texts of a game translation. They live in the executable, not in the game's
 * archives, so the launcher prepares a list of writes from the player's own EBOOT
 * (windows/translation.py, patch_menu) and D2_MENU_TEXT names it. It is applied
 * after the image is loaded and before the guest starts. All or nothing: every
 * record carries a hash of what it replaces, and a list made for another
 * executable is ignored.
 *
 * File, big-endian: "D2M1", count, then per record: address, size, FNV-1a of the
 * current bytes, new bytes. */
#include "ppu_recomp.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

extern "C" uint8_t* vm_base;

namespace {
enum : uint32_t { FIRST = 0x10000, LAST = 0x600000, MAX_FILE = 4u << 20 };

uint32_t word(const uint8_t* p)
{
    return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
}

uint32_t fnv(const uint8_t* p, uint32_t n)
{
    uint32_t h = 2166136261u;
    while (n--) h = (h ^ *p++) * 16777619u;
    return h;
}
}

static int active = 0;
extern "C" int d2_menu_text_active(void) { return active; }

/* Returns the number of writes, or -1 when nothing was applied. */
extern "C" int d2_menu_text_apply(const uint8_t* data, size_t size)
{
    if (size < 8 || size > MAX_FILE || std::memcmp(data, "D2M1", 4)) return -1;
    const uint32_t count = word(data + 4);
    for (int write = 0; write < 2; write++) {
        size_t at = 8;
        for (uint32_t i = 0; i < count; i++) {
            if (size - at < 12) return -1;
            const uint32_t address = word(data + at), bytes = word(data + at + 4), old = word(data + at + 8);
            at += 12;
            if (address < FIRST || address >= LAST || bytes > LAST - address || bytes > size - at) return -1;
            if (write) std::memcpy(vm_base + address, data + at, bytes);
            else if (fnv(vm_base + address, bytes) != old) return -1;
            at += bytes;
        }
        if (at != size) return -1;
    }
    return (int)count;
}

extern "C" void d2_menu_text_load(void)
{
    const char* path = std::getenv("D2_MENU_TEXT");
    if (!path || !*path) return;
#ifdef _WIN32
    /* The environment block is UTF-16; the narrow copy loses names outside the ANSI code page. */
    const wchar_t* wide = _wgetenv(L"D2_MENU_TEXT");
    std::FILE* f = wide ? _wfopen(wide, L"rb") : nullptr;
#else
    std::FILE* f = std::fopen(path, "rb");
#endif
    std::vector<uint8_t> data;
    if (f) {
        data.resize(MAX_FILE + 1);
        data.resize(std::fread(data.data(), 1, data.size(), f));
        std::fclose(f);
    }
    const int n = d2_menu_text_apply(data.data(), data.size());
    if (n < 0) std::fprintf(stderr, "[d2] menu texts not applied; they stay in the original language\n");
    else active = 1, std::fprintf(stderr, "[d2] menu texts applied (%d writes)\n", n);
}

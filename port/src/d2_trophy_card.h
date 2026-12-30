/* The picture of the chosen trophy, beside the list of the Trophies page: the same card the Android app shows there.
 * The pictures are TROPnnn.PNG inside the player's own TROPHY.TRP; nothing is shipped. Windows only (WIC and GDI). */
#pragma once
#include <windows.h>
#include <wincodec.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

namespace d2card {

/* The card in the game's 1280x720: right of the list, above the box with the buttons. */
constexpr double X = 846, Y = 96, W = 344, H = 400, ICON = 188, ICON_Y = 20;

struct Card {
    std::wstring name, meta, detail, progress;
    int percent = 0;
    bool earned = false;
    uint32_t meta_color = 0x9EA6B5;
};

/* One file out of the archive, without reading the rest of it. */
inline std::vector<uint8_t> member(const std::filesystem::path& trp, const std::string& wanted)
{
    std::ifstream in(trp, std::ios::binary | std::ios::ate);
    if (!in) return {};
    const uint64_t length = (uint64_t)in.tellg();
    auto big = [](const uint8_t* p, int n) { uint64_t v = 0; for (int i = 0; i < n; i++) v = v << 8 | p[i]; return v; };
    auto read = [&](uint64_t at, void* out, size_t n) { in.seekg((std::streamoff)at); return (bool)in.read((char*)out, (std::streamsize)n); };
    uint8_t head[0x80];
    if (length < sizeof head || !read(0, head, sizeof head) || big(head, 4) != 0xDCA24D00) return {};
    const uint64_t count = big(head + 0x10, 4), row = big(head + 0x14, 4), start = head[0x40] ? 0x40 : 0x60;
    if (count > 2000 || row < 0x40 || row > 0x1000 || start + count * row > length) return {};
    std::vector<uint8_t> table((size_t)(count * row));
    if (table.empty() || !read(start, table.data(), table.size())) return {};
    for (uint64_t i = 0; i < count; i++) {
        const uint8_t* e = table.data() + i * row;
        char name[33] = {};
        std::memcpy(name, e, 32);
        const uint64_t at = big(e + 0x20, 8), size = big(e + 0x28, 8);
        if (wanted != name) continue;
        if (!size || size > (8u << 20) || at > length || size > length - at) return {};
        std::vector<uint8_t> data((size_t)size);
        return read(at, data.data(), data.size()) ? data : std::vector<uint8_t>();
    }
    return {};
}

/* A PNG as size x size pixels (B, G, R, A), or nothing when it cannot be read. */
inline std::vector<uint8_t> picture(std::vector<uint8_t> png, int size)
{
    static const GUID factory_class = {0xcacaf262, 0x9370, 0x4615, {0xa1, 0x3b, 0x9f, 0x55, 0x39, 0xda, 0x4c, 0x0a}};
    static const GUID factory_id = {0xec5ec8a9, 0xc395, 0x4314, {0x9c, 0x77, 0x54, 0xd7, 0xa9, 0x35, 0xff, 0x70}};
    static const GUID bgra = {0x6fddc324, 0x4e03, 0x4bfe, {0xb1, 0x85, 0x3d, 0x77, 0x76, 0x8d, 0xc9, 0x0f}};
    std::vector<uint8_t> out;
    if (png.empty() || size <= 0 || size > 4096) return out;
    const HRESULT com = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    IWICImagingFactory* factory = nullptr;
    IWICStream* stream = nullptr;
    IWICBitmapDecoder* decoder = nullptr;
    IWICBitmapFrameDecode* frame = nullptr;
    IWICFormatConverter* pixels = nullptr;
    IWICBitmapScaler* scaler = nullptr;
    UINT w = 0, h = 0;
    if (SUCCEEDED(CoCreateInstance(factory_class, nullptr, CLSCTX_INPROC_SERVER, factory_id, (void**)&factory)) &&
        SUCCEEDED(factory->CreateStream(&stream)) && SUCCEEDED(stream->InitializeFromMemory(png.data(), (DWORD)png.size())) &&
        SUCCEEDED(factory->CreateDecoderFromStream(stream, nullptr, WICDecodeMetadataCacheOnDemand, &decoder)) &&
        SUCCEEDED(decoder->GetFrame(0, &frame)) && SUCCEEDED(frame->GetSize(&w, &h)) && w && h && w <= 4096 && h <= 4096 &&
        SUCCEEDED(factory->CreateFormatConverter(&pixels)) &&
        SUCCEEDED(pixels->Initialize(frame, bgra, WICBitmapDitherTypeNone, nullptr, 0, WICBitmapPaletteTypeCustom)) &&
        SUCCEEDED(factory->CreateBitmapScaler(&scaler)) &&
        SUCCEEDED(scaler->Initialize(pixels, (UINT)size, (UINT)size, (UINT)size < w ? WICBitmapInterpolationModeFant : WICBitmapInterpolationModeCubic))) {
        out.resize((size_t)size * size * 4);
        if (FAILED(scaler->CopyPixels(nullptr, (UINT)size * 4, (UINT)out.size(), out.data()))) out.clear();
    }
    IUnknown* const all[] = {scaler, pixels, frame, decoder, stream, factory};
    for (IUnknown* p : all) if (p) p->Release();
    if (SUCCEEDED(com)) CoUninitialize();
    return out;
}

/* How much of the pixel at (x, y) is inside a rounded box. */
inline double inside(double x, double y, double left, double top, double w, double h, double radius)
{
    const double dx = std::max({left + radius - x, x - (left + w - radius), 0.0}), dy = std::max({top + radius - y, y - (top + h - radius), 0.0});
    return std::clamp(radius - std::sqrt(dx * dx + dy * dy) + 0.5, 0.0, 1.0);
}

/* Draws the card into `bits` (w x h, B G R A, premultiplied), the picture of the memory DC; `s` is the game's scale. */
inline void paint(HDC dc, uint8_t* bits, int w, int h, double s, const Card& card, const std::vector<uint8_t>& icon, int icon_px)
{
    auto blend = [&](int x, int y, uint32_t color, double a) {
        uint8_t* p = bits + ((size_t)y * w + x) * 4;
        for (int i = 0; i < 3; i++) p[i] = (uint8_t)(p[i] * (1 - a) + (color >> (8 * i) & 255) * a + 0.5);
    };
    auto box = [&](double left, double top, double bw, double bh, double radius, uint32_t color, double alpha, double line) {   // line 0: filled
        for (int y = std::max(0, (int)top - 1); y < std::min(h, (int)(top + bh) + 2); y++)
            for (int x = std::max(0, (int)left - 1); x < std::min(w, (int)(left + bw) + 2); x++) {
                double a = inside(x + 0.5, y + 0.5, left, top, bw, bh, radius);
                if (line > 0) a -= inside(x + 0.5, y + 0.5, left + line, top + line, bw - 2 * line, bh - 2 * line, std::max(radius - line, 0.5));
                if (a > 0) blend(x, y, color, a * alpha);
            }
    };
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            const double t = h > 1 ? (double)y / (h - 1) : 0;
            const int from[3] = {0x20, 0x16, 0x13}, to[3] = {0x12, 0x0C, 0x0A};
            uint8_t* p = bits + ((size_t)y * w + x) * 4;
            for (int i = 0; i < 3; i++) p[i] = (uint8_t)(from[i] + (to[i] - from[i]) * t + 0.5);
            p[3] = 0;
        }
    const double radius = 10 * s, edge = std::max(1.0, 1.5 * s);
    box(0, 0, w, h, radius, 0xB4BCC9, 1, edge);
    box(3 * s, 3 * s, w - 6 * s, h - 6 * s, radius - 3 * s, 0x3E4554, 0.6, std::max(1.0, s));
    for (int corner = 0; corner < 4; corner++) {   // the gold lozenges of the launcher's cards
        const double cx = corner & 1 ? w - 7 * s : 7 * s, cy = corner & 2 ? h - 7 * s : 7 * s, size = 4 * s;
        for (int y = std::max(0, (int)(cy - size) - 1); y < std::min(h, (int)(cy + size) + 2); y++)
            for (int x = std::max(0, (int)(cx - size) - 1); x < std::min(w, (int)(cx + size) + 2); x++) {
                const double a = std::clamp((size - std::fabs(x + 0.5 - cx) - std::fabs(y + 0.5 - cy)) * 0.7 + 0.5, 0.0, 1.0);
                if (a > 0) blend(x, y, 0xD9A648, a);
            }
    }
    const int ix = (w - icon_px) / 2, iy = (int)(ICON_Y * s + 0.5);
    const double pad = 4 * s;
    box(ix - pad, iy - pad, icon_px + 2 * pad, icon_px + 2 * pad, 8 * s, 0x0A0C12, 1, 0);
    if (icon.size() == (size_t)icon_px * icon_px * 4)
        for (int y = 0; y < icon_px && iy + y < h; y++)
            for (int x = 0; x < icon_px; x++) {
                if (ix + x < 0 || ix + x >= w) continue;
                const uint8_t* q = icon.data() + ((size_t)y * icon_px + x) * 4;
                uint32_t color = (uint32_t)(q[2] << 16 | q[1] << 8 | q[0]);
                double a = q[3] / 255.0;
                if (!card.earned) {
                    const uint32_t gray = (uint32_t)(0.213 * q[2] + 0.715 * q[1] + 0.072 * q[0] + 0.5);
                    color = gray << 16 | gray << 8 | gray;
                    a *= 0.55;
                }
                blend(ix + x, iy + y, color, a);
            }
    box(ix - pad, iy - pad, icon_px + 2 * pad, icon_px + 2 * pad, 8 * s, card.earned ? 0xD9A648 : 0x6C7484, 1, std::max(1.0, (card.earned ? 2 : 1.5) * s));
    const double track = ICON_Y + ICON + 92;
    box(20 * s, track * s, w - 40 * s, 6 * s, 3 * s, 0x252A36, 1, 0);
    if (card.percent > 0) box(20 * s, track * s, std::max((w - 40 * s) * std::min(card.percent, 100) / 100, 6 * s), 6 * s, 3 * s, 0xD9A648, 1, 0);

    GdiFlush();
    SetBkMode(dc, TRANSPARENT);
    auto text = [&](const std::wstring& t, double top, double height, double size, int weight, uint32_t color, UINT how) {
        HFONT font = CreateFontW(-(int)(size * s + 0.5), 0, 0, 0, weight, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                                 ANTIALIASED_QUALITY, DEFAULT_PITCH | FF_DONTCARE, L"Segoe UI");
        HGDIOBJ old = SelectObject(dc, font);
        SetTextColor(dc, RGB(color >> 16 & 255, color >> 8 & 255, color & 255));
        RECT r = {(LONG)(16 * s), (LONG)(top * s), (LONG)(w - 16 * s), (LONG)((top + height) * s)};
        if (how & DT_VCENTER && !(how & DT_SINGLELINE)) {   // one or two lines in the middle of their place
            RECT need = r;
            const int tall = std::min((int)DrawTextW(dc, t.c_str(), -1, &need, how | DT_CALCRECT), (int)(r.bottom - r.top));
            r.top += (r.bottom - r.top - tall) / 2;
        }
        DrawTextW(dc, t.c_str(), -1, &r, how | DT_CENTER | DT_NOPREFIX);
        SelectObject(dc, old);
        DeleteObject(font);
    };
    const double below = ICON_Y + ICON + 8;
    constexpr UINT wrap = DT_WORDBREAK | DT_EDITCONTROL | DT_END_ELLIPSIS;
    text(card.name, below, 50, 18, FW_BOLD, 0xF5F6FA, wrap | DT_VCENTER);
    text(card.meta, below + 54, 22, 14, FW_BOLD, card.meta_color, DT_SINGLELINE | DT_VCENTER | DT_END_ELLIPSIS);
    text(card.progress, below + 94, 20, 14, FW_BOLD, 0xD9A648, DT_SINGLELINE | DT_VCENTER);
    text(card.detail, below + 116, H - 12 - (below + 116), 13, FW_NORMAL, 0x9EA6B5, wrap);
    GdiFlush();
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {   // GDI leaves no alpha: the shape of the card is the alpha
            uint8_t* p = bits + ((size_t)y * w + x) * 4;
            const bool solid = x >= ix && x < ix + icon_px && y >= iy && y < iy + icon_px;
            const double a = inside(x + 0.5, y + 0.5, 0, 0, w, h, radius) * (solid ? 1.0 : 0.93);
            for (int i = 0; i < 3; i++) p[i] = (uint8_t)(p[i] * a + 0.5);
            p[3] = (uint8_t)(a * 255 + 0.5);
        }
}

/* A memory picture for paint(). */
struct Canvas {
    HDC dc = nullptr;
    HBITMAP bitmap = nullptr;
    HGDIOBJ old = nullptr;
    uint8_t* bits = nullptr;
    Canvas(int w, int h)
    {
        BITMAPINFO info = {};
        info.bmiHeader.biSize = sizeof info.bmiHeader;
        info.bmiHeader.biWidth = w;
        info.bmiHeader.biHeight = -h;
        info.bmiHeader.biPlanes = 1;
        info.bmiHeader.biBitCount = 32;
        dc = CreateCompatibleDC(nullptr);
        bitmap = CreateDIBSection(dc, &info, DIB_RGB_COLORS, (void**)&bits, nullptr, 0);
        if (bitmap) old = SelectObject(dc, bitmap); else bits = nullptr;
    }
    ~Canvas()
    {
        if (bitmap) { SelectObject(dc, old); DeleteObject(bitmap); }
        if (dc) DeleteDC(dc);
    }
    Canvas(const Canvas&) = delete;
    Canvas& operator=(const Canvas&) = delete;
};

/* Where the game's 1280x720 is in a window of cw x ch; fit: 0 whole picture, 1 stretched, 2 filled (see picture_fit). */
inline void place(int cw, int ch, unsigned fit, double& x, double& y, double& sx, double& sy)
{
    sx = cw / 1280.0;
    sy = ch / 720.0;
    if (fit != 1 && ch > 0 && std::fabs((double)cw / ch - 16.0 / 9.0) >= 0.02) sx = sy = fit == 2 ? std::max(sx, sy) : std::min(sx, sy);
    x = (cw - 1280 * sx) / 2;
    y = (ch - 720 * sy) / 2;
}
}

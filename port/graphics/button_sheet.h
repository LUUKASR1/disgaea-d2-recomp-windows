// The game's sheet of button icons (256x256, PlayStation symbols) with Xbox buttons or keyboard keys in their place.
//
// The sheet comes from the player's own copy at run time: this only recognises it, doubles its size and draws the
// port's icons over the symbols. Everything drawn here is code: circles, key caps and letters of an installed font.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <string>
#include <vector>

namespace d2btn {

enum Style { ORIGINAL = 0, XBOX = 1, KEYBOARD = 2 };
constexpr int SIDE = 256, BIG = 512, KEYS = 14;
constexpr uint64_t SHEET = 0x2715b34eadc5fdc3ull;   // d2tex::hash_bytes of the sheet as format 0x85

// Draws `text` white on black into w x h coverage bytes, centred, at most `px` tall; narrower letters if it does not fit.
using TextMask = void (*)(const std::wstring& text, int px, int w, int h, uint8_t* coverage);

struct Canvas {
  std::vector<float> p = std::vector<float>(size_t(BIG) * BIG * 4);   // premultiplied RGBA
  void over(int x, int y, const float c[3], float a) {
    if (a <= 0 || x < 0 || y < 0 || x >= BIG || y >= BIG) return;
    float *d = &p[(size_t(y) * BIG + x) * 4];
    for (int i = 0; i < 3; i++) d[i] = d[i] * (1 - a) + c[i] * a;
    d[3] = d[3] * (1 - a) + a;
  }
};

inline float cover(float d) { return std::clamp(0.5f - d, 0.f, 1.f); }   // d: signed distance in pixels

inline void label(Canvas &c, const std::wstring &t, float x, float y, float w, float h, float px, TextMask mask) {
  const int W = int(w * 2), H = int(h * 2), X = int(std::lround(x * 2)), Y = int(std::lround(y * 2));
  if (t.empty() || W <= 0 || H <= 0) return;
  std::vector<uint8_t> m(size_t(W) * H);
  mask(t, int(px * 2), W, H, m.data());
  const float white[3] = {1, 1, 1};
  for (int j = 0; j < H; j++) for (int i = 0; i < W; i++) c.over(X + i, Y + j, white, m[size_t(j) * W + i] / 255.f);
}

inline void round_button(Canvas &c, float cx, float cy, const std::wstring &t, const float rgb[3], TextMask mask) {
  const float r = 14.2f, ink[3] = {.06f, .06f, .12f};
  for (int y = int((cy - r - 1) * 2); y <= int((cy + r + 1) * 2); y++)
    for (int x = int((cx - r - 1) * 2); x <= int((cx + r + 1) * 2); x++) {
      const float X = (x + .5f) / 2, Y = (y + .5f) / 2, d = std::hypot(X - cx, Y - cy);
      c.over(x, y, ink, cover((d - r) * 2));
      const float k = std::clamp((Y - cy + r) / (2 * r), 0.f, 1.f);
      float body[3];
      for (int i = 0; i < 3; i++) body[i] = std::min(1.f, rgb[i] * 1.25f + .08f) * (1 - k) + rgb[i] * .62f * k;
      c.over(x, y, body, cover((d - (r - 1.6f)) * 2));
      const float white[3] = {1, 1, 1};   // a line of light along the top
      if (Y < cy - r * .3f) c.over(x, y, white, .45f * cover((std::fabs(d - (r - 2.4f)) - .5f) * 2));
    }
  label(c, t, cx - 12, cy - 12, 24, 24, 19, mask);
}

inline void key_cap(Canvas &c, float a, float b, float w, float h, const std::wstring &t, float px, TextMask mask) {
  auto box = [](float X, float Y, float x, float y, float bw, float bh, float r) {
    const float dx = std::fabs(X - x - bw / 2) - bw / 2 + r, dy = std::fabs(Y - y - bh / 2) - bh / 2 + r;
    return std::hypot(std::max(dx, 0.f), std::max(dy, 0.f)) + std::min(std::max(dx, dy), 0.f) - r;
  };
  const float ink[3] = {.06f, .06f, .12f}, edge[3] = {.36f, .37f, .42f};
  for (int y = int(b * 2) - 2; y <= int((b + h) * 2) + 2; y++)
    for (int x = int(a * 2) - 2; x <= int((a + w) * 2) + 2; x++) {
      const float X = (x + .5f) / 2, Y = (y + .5f) / 2, k = std::clamp((Y - b) / h, 0.f, 1.f);
      const float top[3] = {.30f - .13f * k, .31f - .13f * k, .36f - .14f * k};
      c.over(x, y, ink, cover(box(X, Y, a, b, w, h, 4.5f) * 2));
      c.over(x, y, edge, cover(box(X, Y, a + 1.3f, b + 1.3f, w - 2.6f, h - 2.6f, 3.6f) * 2));
      c.over(x, y, top, cover(box(X, Y, a + 2.6f, b + 2.2f, w - 5.2f, h - 6.4f, 2.8f) * 2));
    }
  label(c, t, a + 3.5f, b + 2, w - 7, h - 6, px, mask);
}

inline float cubic(float t) {   // Catmull-Rom
  t = std::fabs(t);
  return t < 1 ? 1 - 2.5f * t * t + 1.5f * t * t * t : t < 2 ? 2 - 4 * t + 2.5f * t * t - .5f * t * t * t : 0;
}

// names: labels in the order up, down, left, right, cross, circle, square, triangle, L1, R1, L2, R2, start, select.
// source: the sheet as the game keeps it (A R G B). Returns BIG x BIG RGBA from malloc.
inline uint8_t *draw(const uint8_t *source, int style, const std::wstring names[KEYS], TextMask mask) {
  static const float at[4][2] = {{20, 80}, {100, 16}, {20, 16}, {60, 16}};                        // cross, circle, square, triangle
  static const float boxes[5][5] = {{46, 69, 36, 24, 8}, {6, 33, 36, 24, 9}, {88, 69, 36, 24, 10}, {48, 33, 36, 24, 11}, {1, 99, 68, 20, 13}};
  std::vector<float> in(size_t(SIDE) * SIDE * 4);
  for (int i = 0; i < SIDE * SIDE; i++) {
    const float a = source[i * 4] / 255.f;
    for (int k = 0; k < 3; k++) in[size_t(i) * 4 + k] = source[i * 4 + 1 + k] / 255.f * a;
    in[size_t(i) * 4 + 3] = a;
  }
  auto clear = [&](int x0, int y0, int x1, int y1) {
    for (int y = std::max(y0, 0); y < std::min(y1, SIDE); y++) for (int x = std::max(x0, 0); x < std::min(x1, SIDE); x++) std::memset(&in[(size_t(y) * SIDE + x) * 4], 0, 16);
  };
  for (auto &q : at) clear(int(q[0]) - 16, int(q[1]) - 15, int(q[0]) + 16, int(q[1]) + 16);
  for (auto &q : boxes) clear(int(q[0]) - 1, int(q[1]) - 1, int(q[0] + q[2]) + 1, int(q[1] + q[3]) + 1);
  clear(10, 193, 43, 214);   // the symbols above SKIP and AUTO
  clear(67, 209, 98, 231);
  std::vector<float> big(size_t(BIG) * BIG * 4);
  for (int y = 0; y < BIG; y++) for (int x = 0; x < BIG; x++) {
    const float sx = (x + .5f) / 2 - .5f, sy = (y + .5f) / 2 - .5f;
    const int ix = int(std::floor(sx)), iy = int(std::floor(sy));
    float sum[4] = {};
    for (int j = -1; j <= 2; j++) for (int i = -1; i <= 2; i++) {
      const float k = cubic(sx - ix - i) * cubic(sy - iy - j);
      const float *s = &in[(size_t(std::clamp(iy + j, 0, SIDE - 1)) * SIDE + std::clamp(ix + i, 0, SIDE - 1)) * 4];
      for (int n = 0; n < 4; n++) sum[n] += s[n] * k;
    }
    for (int n = 0; n < 4; n++) big[(size_t(y) * BIG + x) * 4 + n] = std::clamp(sum[n], 0.f, 1.f);
  }
  Canvas c;
  c.p = big;
  static const float face[4][3] = {{.22f, .62f, .25f}, {.80f, .20f, .20f}, {.16f, .42f, .80f}, {.86f, .66f, .10f}};
  static const wchar_t *const xbox[KEYS] = {L"", L"", L"", L"", L"A", L"B", L"X", L"Y", L"LB", L"RB", L"LT", L"RT", L"MENU", L"BACK"};
  auto name = [&](int i) { return style == XBOX ? std::wstring(xbox[i]) : names[i]; };
  auto button = [&](int i, float x, float y) {
    if (style == XBOX) round_button(c, x, y, name(4 + i), face[i], mask);
    else key_cap(c, x - 14, y - 13.5f, 28, 27, name(4 + i), 17, mask);
  };
  for (int i = 0; i < 4; i++) button(i, at[i][0], at[i][1]);
  for (auto &q : boxes) key_cap(c, q[0], q[1], q[2], q[3], name(int(q[4])), 14, mask);
  button(3, 26, 205.5f);
  button(2, 82, 223);
  uint8_t *out = static_cast<uint8_t *>(std::malloc(size_t(BIG) * BIG * 4));
  if (!out) return nullptr;
  for (int y = 0; y < BIG; y++) for (int x = 0; x < BIG; x++) {
    float *d = &c.p[(size_t(y) * BIG + x) * 4];
    if ((y >= 428 && x < 110) || (y >= 462 && x < 220)) {   // the words SKIP and AUTO stay in front
      const float *s = &big[(size_t(y) * BIG + x) * 4];
      for (int n = 0; n < 4; n++) d[n] = s[n] + d[n] * (1 - s[3]);
    }
    const float a = std::clamp(d[3], 0.f, 1.f);
    uint8_t *o = out + (size_t(y) * BIG + x) * 4;
    for (int n = 0; n < 3; n++) o[n] = uint8_t(a > 1 / 512.f ? std::clamp(d[n] / a, 0.f, 1.f) * 255 + .5f : 0);
    o[3] = uint8_t(a * 255 + .5f);
  }
  return out;
}

} // namespace d2btn

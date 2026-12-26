/* Which square of the battle map is under a point of the picture. Squares are 12 units wide; the middle of square n is
 * at 12 n + 6. No game code here: tests/BB.tile-test.cpp runs it against a camera of its own. */
#pragma once
#include <cmath>

namespace d2tile {

struct Bounds { int x0, z0, x1, z1; };   // inclusive
struct Pick { bool found; int x, z; };

/* matrix: world to clip, row major. Screen: 1280x720. */
inline bool project(const float* m, float x, float y, float z, float* sx, float* sy, float* w)
{
    const float cx = m[0] * x + m[1] * y + m[2] * z + m[3], cy = m[4] * x + m[5] * y + m[6] * z + m[7];
    *w = m[12] * x + m[13] * y + m[14] * z + m[15];
    if (!(*w > 1e-3f)) return false;
    *sx = (cx / *w + 1) * 640;
    *sy = (1 - cy / *w) * 360;
    return std::isfinite(*sx) && std::isfinite(*sy);
}

/* height(x, z, &y): ground level at a point of the map; false where there is no ground. */
template <class Height> Pick pick(const float* m, Bounds b, float px, float py, Height height)
{
    Pick best = {false, 0, 0};
    float nearest = 1e9f, closest = 34 * 34;
    Pick beside = best;
    for (int z = b.z0; z <= b.z1; z++)
        for (int x = b.x0; x <= b.x1; x++) {
            const float cx = x * 12.f + 6, cz = z * 12.f + 6;
            float y, sx, sy, w;
            if (!height(cx, cz, &y) || !project(m, cx, y, cz, &sx, &sy, &w)) continue;
            const float far_off = (sx - px) * (sx - px) + (sy - py) * (sy - py);
            if (far_off > 220 * 220) continue;
            float qx[4], qy[4], qw;
            static const float corner[4][2] = {{-6, -6}, {6, -6}, {6, 6}, {-6, 6}};
            bool all = true, in = false;
            for (int i = 0; i < 4; i++) all = project(m, cx + corner[i][0], y, cz + corner[i][1], &qx[i], &qy[i], &qw) && all;
            for (int i = 0, j = 3; all && i < 4; j = i++)
                if ((qy[i] > py) != (qy[j] > py) && px < (qx[j] - qx[i]) * (py - qy[i]) / (qy[j] - qy[i]) + qx[i]) in = !in;
            if (in && w < nearest) { nearest = w; best = Pick{true, x, z}; }   // the one in front
            if (far_off < closest) { closest = far_off; beside = Pick{true, x, z}; }
        }
    return best.found ? best : beside;   // the side of a step belongs to the square next to it
}

} // namespace d2tile

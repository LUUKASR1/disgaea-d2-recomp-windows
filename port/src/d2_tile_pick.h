/* Which square of the battle map is under a point of the picture. Squares are 12 units wide; the middle of square n is
 * at 12 n + 6. No game code here: tests/BB.tile-test.cpp runs it against a camera of its own. */
#pragma once
#include <cmath>
#include <initializer_list>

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

/* Which of the characters standing on the map was clicked: the picture of one goes from its feet to about two squares up. */
class Nearest {
public:
    Nearest(float x, float y) : px(x), py(y) {}
    int found = -1;
    void see(const float* m, int who, float x, float y, float z)
    {
        float fx, fy, fw, hx, hy, hw;
        if (!project(m, x, y, z, &fx, &fy, &fw)) return;
        bool standing = false;
        for (float up : {TALL, -TALL})   // whichever way heights count, the head is above the feet in the picture
            if (project(m, x, y + up, z, &hx, &hy, &hw) && hy < fy) { standing = true; break; }
        if (!standing) return;
        const float dx = hx - fx, dy = hy - fy, length = dx * dx + dy * dy;
        float along = length > 0 ? ((px - fx) * dx + (py - fy) * dy) / length : 0;
        along = along < 0 ? 0 : along > 1 ? 1 : along;
        const float ox = px - (fx + dx * along), oy = py - (fy + dy * along), reach = std::sqrt(length) * 0.6f + 12;
        const float off = std::sqrt(ox * ox + oy * oy) / reach;
        if (off > 1) return;
        // One behind another: the head of the one in front would reach over the body of the other, so the nearer middle wins.
        const float mx = px - (fx + dx * MIDDLE), my = py - (fy + dy * MIDDLE), far_off = mx * mx + my * my;
        if (found >= 0 && far_off >= least) return;
        found = who;
        least = far_off;
    }
private:
    static constexpr float TALL = 22, MIDDLE = 0.55f;
    float px, py, least = 0;
};

} // namespace d2tile

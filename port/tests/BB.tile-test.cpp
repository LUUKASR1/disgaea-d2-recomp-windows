/* Squares of the battle map under the mouse (src/d2_tile_pick.h). Build: c++ -std=c++17 -I.. BB.tile-test.cpp */
#include "../src/d2_tile_pick.h"
#include <cstdio>
#include <initializer_list>
using namespace d2tile;

/* Camera above and behind `t`, turned by `yaw`, 45 degrees down. */
static void camera(const float t[3], float yaw, float distance, float m[16])
{
    const float p = 0.785398f, f[3] = {std::sin(yaw) * std::cos(p), -std::sin(p), std::cos(yaw) * std::cos(p)};
    const float r[3] = {std::cos(yaw), 0, -std::sin(yaw)};
    const float u[3] = {f[1] * r[2] - f[2] * r[1], f[2] * r[0] - f[0] * r[2], f[0] * r[1] - f[1] * r[0]};
    float e[3];
    for (int i = 0; i < 3; i++) e[i] = t[i] - f[i] * distance;
    const float k = 2.4f, a = 16 / 9.f;
    const float* v[3] = {r, u, f};
    const float s[3] = {k / a, k, 1};
    for (int i = 0; i < 3; i++) {
        for (int j = 0; j < 3; j++) m[i * 4 + j] = v[i][j] * s[i];
        m[i * 4 + 3] = -(v[i][0] * e[0] + v[i][1] * e[1] + v[i][2] * e[2]) * s[i];
    }
    for (int j = 0; j < 4; j++) m[12 + j] = m[8 + j];
}

int main()
{
    int failed = 0, tried = 0;
    auto ground = [](float x, float z, float* y) {
        const int i = (int)(x / 12), j = (int)(z / 12);
        if (i == 5 && j == 5) return false;                  // a hole
        *y = i >= 8 ? 12.f : 0.f;                            // a step
        return i >= 0 && j >= 0 && i < 14 && j < 14;
    };
    for (float yaw : {0.785f, 2.356f, 3.927f, 5.498f, 0.1f}) {
        const float t[3] = {84, 0, 84};
        float m[16];
        camera(t, yaw, 260, m);
        for (int z = 0; z < 14; z++) for (int x = 0; x < 14; x++) {
            float y, sx, sy, w;
            if (!ground(x * 12 + 6.f, z * 12 + 6.f, &y) || !project(m, x * 12 + 6.f, y, z * 12 + 6.f, &sx, &sy, &w)) continue;
            if (sx < 0 || sy < 0 || sx >= 1280 || sy >= 720) continue;
            const Pick p = pick(m, Bounds{0, 0, 13, 13}, sx, sy, ground);
            tried++;
            if (!p.found || p.x != x || p.z != z) {          // only right if a higher square hides it
                float hy, hx, hs, hw;
                ground(p.x * 12 + 6.f, p.z * 12 + 6.f, &hy);
                project(m, p.x * 12 + 6.f, hy, p.z * 12 + 6.f, &hx, &hs, &hw);
                if (!p.found || !(hy > y && hw < w)) { std::printf("yaw %.2f square %d,%d -> %d,%d\n", yaw, x, z, p.x, p.z); failed++; }
            }
        }
        if (pick(m, Bounds{0, 0, 13, 13}, 3, 3, [](float, float, float*) { return false; }).found) failed++;
    }
    if (tried < 300) failed++;
    // someone of a list of targets, by the feet, the body or the head; and the ground away from everyone
    for (float yaw : {0.785f, 2.356f, 3.927f, 5.498f}) for (float up : {22.f, -22.f}) {   // heights may count either way
        const float t[3] = {84, 0, 84}, who[3][3] = {{66, 0, 66}, {90, 0, 66}, {90, 0, 114}};
        float m[16], sx, sy, w;
        camera(t, yaw, 260, m);
        if (up < 0) for (int i = 0; i < 4; i++) m[i * 4 + 1] = -m[i * 4 + 1];
        auto at = [&](float px, float py) { Nearest n(px, py); for (int i = 0; i < 3; i++) n.see(m, i, who[i][0], who[i][1], who[i][2]); return n.found; };
        for (int i = 0; i < 3; i++) for (float part : {0.f, 0.5f, 0.9f}) {
            project(m, who[i][0], up * part, who[i][2], &sx, &sy, &w);
            if (at(sx, sy) != i) { std::printf("yaw %.2f target %d at %.1f -> %d\n", yaw, i, part, at(sx, sy)); failed++; }
        }
        project(m, 30, 0, 114, &sx, &sy, &w);
        if (at(sx, sy) != -1) { std::printf("yaw %.2f empty ground -> %d\n", yaw, at(sx, sy)); failed++; }
    }
    std::printf(failed ? "%d failures\n" : "tiles ok\n", failed);
    return failed != 0;
}

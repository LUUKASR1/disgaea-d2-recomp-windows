/* The camera of the battle map, for the mouse (included into the adapted rsx_d3d12_backend.c, before render_frame).
 *
 * The game says where its camera looks and from how far (d2_camera_ask). Every world draw carries a full
 * world-to-clip matrix; the terrain's has no object transform in it, and that is the one that puts the camera's target
 * in the middle of the picture at that distance. Nothing is given when no draw does. */
static void d2_camera_observe(u32 count)
{
    float target[4];
    if (!d2_camera_asked(target) || !s_d3d.vp_cb_mapped || count > MAX_DRAWS) return;
    float best[16], best_error = 1e9f;
    u32 seen = 0;
    float last[4] = {0};
    for (u32 d = 0; d < count && seen < 48; d++) {
        const D3D12DrawRecord* r = &s_d3d.draws[d];
        if (!r->is_vp || r->is_clear || r->rt_off || r->d2_capture_vs_hash != 0x99362655u || r->cb_slot >= MAX_DRAWS) continue;
        const float* bank = (const float*)((const char*)s_d3d.vp_cb_mapped + ((u64)s_d3d.vp_parity * MAX_DRAWS + r->cb_slot) * VP_CB_STRIDE);
        float rows[16], scale[4], offset[4];
        memcpy(rows, bank + 256 * 4, sizeof rows);
        if (seen && !memcmp(last, rows + 12, sizeof last)) continue;   /* same matrix as the draw before */
        memcpy(last, rows + 12, sizeof last);
        seen++;
        memcpy(scale, bank + 512 * 4, sizeof scale);
        memcpy(offset, bank + 513 * 4, sizeof offset);
        float m[16], c[4];
        for (int i = 0; i < 4; i++)
            for (int j = 0; j < 4; j++) m[i * 4 + j] = i == 3 ? rows[12 + j] : rows[i * 4 + j] * scale[i] + rows[12 + j] * offset[i];
        for (int i = 0; i < 4; i++) c[i] = m[i * 4] * target[0] + m[i * 4 + 1] * target[1] + m[i * 4 + 2] * target[2] + m[i * 4 + 3];
        if (!(c[3] > 1e-3f)) continue;
        const float depth = fabsf(c[3] / target[3] - 1), x = fabsf(c[0] / c[3]), y = fabsf(c[1] / c[3]);
        if (!(depth < 0.15f) || !(x < 0.3f) || !(y < 0.3f)) continue;
        if (x + y + depth < best_error) { best_error = x + y + depth; memcpy(best, m, sizeof best); }
    }
    if (best_error < 1e8f) d2_camera_give(best, best_error);
}

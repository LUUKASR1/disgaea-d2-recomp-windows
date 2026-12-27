/* Android AMediaCodec H.264 decoder for libs/codec/avc_decoder.cpp (included under #elif defined(__ANDROID__)).
 * Converts Annex-B AUs from cellVdec into tightly packed I420 AvcFrame buffers using NDK MediaCodec. */
#include <media/NdkMediaCodec.h>
#include <media/NdkMediaFormat.h>
#include <algorithm>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <map>
#include <mutex>
#include <vector>

struct AvcDecoder {
    AMediaCodec* mc = nullptr;
    std::vector<uint8_t> sps, pps, last_sps, last_pps;
    AvcSpsInfo info{};
    AvcClock clock;
    std::mutex mutex;
    std::deque<AvcFrame> frames;
    struct Tag { uint64_t pts, dts, user; AvcSpsInfo info; };
    std::map<int64_t, Tag> tags;
    int64_t next_in_us = 1000;
    int w = 0, h = 0, stride = 0, slice = 0, color = 0, cl = 0, ct = 0;
    int img = 0;
    struct { uint32_t off; int32_t col, row; } pl[3]{};
    bool started = false, waiting_idr = false;
    uint64_t au_count = 0;
    unsigned recoveries = 0, skipped = 0, format_changes = 0;
};

static constexpr int32_t kFlex420 = 0x7F420888;

static void make_annexb(const std::vector<uint8_t>& nal, std::vector<uint8_t>& out)
{
    out.resize(4 + nal.size());
    out[0] = 0; out[1] = 0; out[2] = 0; out[3] = 1;
    if (!nal.empty()) std::memcpy(out.data() + 4, nal.data(), nal.size());
}

static void read_out_format(AvcDecoder* d)
{
    AMediaFormat* f = AMediaCodec_getOutputFormat(d->mc);
    if (!f) return;
    int32_t v = 0;
    if (AMediaFormat_getInt32(f, AMEDIAFORMAT_KEY_WIDTH, &v)) d->w = v;
    if (AMediaFormat_getInt32(f, AMEDIAFORMAT_KEY_HEIGHT, &v)) d->h = v;
    if (AMediaFormat_getInt32(f, AMEDIAFORMAT_KEY_COLOR_FORMAT, &v)) d->color = v;
    d->stride = d->w; d->slice = d->h; d->cl = d->ct = 0;
    if (AMediaFormat_getInt32(f, AMEDIAFORMAT_KEY_STRIDE, &v)) d->stride = v;
    if (AMediaFormat_getInt32(f, "slice-height", &v)) d->slice = v;
    int32_t l = 0, t = 0, r = 0, b = 0;
    if (AMediaFormat_getRect(f, "crop", &l, &t, &r, &b) && r > l && b > t) {
        d->cl = l; d->ct = t; d->w = r - l + 1; d->h = b - t + 1;
    }
    if (d->stride < d->w) d->stride = d->w;
    if (d->slice < d->h) d->slice = d->h;
    void* im = nullptr; size_t in = 0; uint32_t m[21]{}; d->img = 0;
    if (AMediaFormat_getBuffer(f, "image-data", &im, &in) && im && in >= sizeof m) {
        std::memcpy(m, im, sizeof m);
        d->img = m[0] == 1 && m[1] >= 3 && m[4] == 8 && m[5] == 8;
        for (int i = 0; i < 3; i++) {
            const uint32_t* q = m + 6 + 5 * i;
            d->pl[i].off = q[0]; d->pl[i].col = (int32_t)q[1]; d->pl[i].row = (int32_t)q[2];
            if (d->pl[i].col < 1 || d->pl[i].row < 1 || q[3] != (i ? 2u : 1u) || q[4] != (i ? 2u : 1u)) d->img = 0;
        }
        if (d->pl[0].col != 1) d->img = 0;
    }
    AMediaFormat_delete(f);
}

static bool extract_i420(AvcDecoder* d, const uint8_t* p, size_t n, AvcFrame& out)
{
    const int w = d->w & ~1, h = d->h & ~1, cw = w / 2, ch = h / 2, s = d->stride;
    if (w <= 0 || h <= 0 || !p) return false;
    const int planar = d->color == 19;
    const size_t yo = (size_t)d->ct * s + d->cl, co = (size_t)d->slice * s, cs = planar ? s / 2 : s;
    size_t need = planar ? co + 2 * cs * (size_t)(d->slice / 2)
                         : co + cs * (size_t)(d->ct / 2 + ch - 1) + (size_t)d->cl + (size_t)w;
    size_t o[3] = {0};
    if (d->img) {
        need = 0;
        for (int i = 0; i < 3; i++) {
            const int x0 = i ? d->cl / 2 : d->cl, y0 = i ? d->ct / 2 : d->ct, rw = i ? cw : w, rh = i ? ch : h;
            o[i] = d->pl[i].off + (size_t)y0 * d->pl[i].row + (size_t)x0 * d->pl[i].col;
            const size_t e = o[i] + (size_t)(rh - 1) * d->pl[i].row + (size_t)(rw - 1) * d->pl[i].col + 1;
            if (e > need) need = e;
        }
    }
    if (n < need) return false;
    uint8_t* yuv = static_cast<uint8_t*>(std::malloc((size_t)w * h * 3 / 2));
    if (!yuv) return false;
    uint8_t* dst_y = yuv;
    uint8_t* dst_u = yuv + (size_t)w * h;
    uint8_t* dst_v = dst_u + (size_t)cw * ch;
    if (d->img) {
        for (int y = 0; y < h; y++) std::memcpy(dst_y + (size_t)y * w, p + o[0] + (size_t)y * d->pl[0].row, w);
        for (int i = 1; i < 3; i++) {
            uint8_t* dst = (i == 1) ? dst_u : dst_v;
            const uint8_t* src = p + o[i];
            if (d->pl[i].col == 1) {
                for (int y = 0; y < ch; y++) std::memcpy(dst + (size_t)y * cw, src + (size_t)y * d->pl[i].row, cw);
            } else {
                for (int y = 0; y < ch; y++) {
                    const uint8_t* row = src + (size_t)y * d->pl[i].row;
                    for (int x = 0; x < cw; x++) dst[(size_t)y * cw + x] = row[(size_t)x * d->pl[i].col];
                }
            }
        }
    } else if (planar) {
        const size_t uo = co + (size_t)(d->ct / 2) * cs + d->cl / 2;
        const size_t vo = co + cs * (size_t)(d->slice / 2) + (size_t)(d->ct / 2) * cs + d->cl / 2;
        for (int y = 0; y < h; y++) std::memcpy(dst_y + (size_t)y * w, p + yo + (size_t)y * s, w);
        for (int y = 0; y < ch; y++) {
            std::memcpy(dst_u + (size_t)y * cw, p + uo + (size_t)y * cs, cw);
            std::memcpy(dst_v + (size_t)y * cw, p + vo + (size_t)y * cs, cw);
        }
    } else {
        const size_t uvo = co + (size_t)(d->ct / 2) * cs + d->cl;
        for (int y = 0; y < h; y++) std::memcpy(dst_y + (size_t)y * w, p + yo + (size_t)y * s, w);
        for (int y = 0; y < ch; y++) {
            const uint8_t* row = p + uvo + (size_t)y * cs;
            for (int x = 0; x < cw; x++) { dst_u[(size_t)y * cw + x] = row[x * 2]; dst_v[(size_t)y * cw + x] = row[x * 2 + 1]; }
        }
    }
    out.width = (unsigned)w; out.height = (unsigned)h;
    out.yuv = yuv;
    return true;
}

static void drain_outputs(AvcDecoder* d, int64_t wait_us)
{
    if (!d->mc || !d->started) return;
    AMediaCodecBufferInfo bi{};
    for (;;) {
        const ssize_t idx = AMediaCodec_dequeueOutputBuffer(d->mc, &bi, wait_us);
        wait_us = 0;
        if (idx == AMEDIACODEC_INFO_OUTPUT_FORMAT_CHANGED) { read_out_format(d); continue; }
        if (idx == AMEDIACODEC_INFO_OUTPUT_BUFFERS_CHANGED) continue;
        if (idx < 0) break;
        if (!d->w || !d->h) read_out_format(d);
        size_t sz = 0;
        const uint8_t* buf = AMediaCodec_getOutputBuffer(d->mc, (size_t)idx, &sz);
        if (buf && bi.size > 0 && d->w > 0 && d->h > 0) {
            auto it = d->tags.find(bi.presentationTimeUs);
            AvcDecoder::Tag tag{};
            if (it != d->tags.end()) { tag = it->second; d->tags.erase(it); }
            else { tag.info = d->info; }
            AvcFrame f{0, 0, tag.info.frame_rate_code, tag.info.full_range, tag.info.matrix, tag.pts, tag.dts, tag.user, nullptr};
            if (extract_i420(d, buf + bi.offset, (size_t)bi.size, f)) {
                auto pos = std::upper_bound(d->frames.begin(), d->frames.end(), f.pts,
                    [](uint64_t pts, const AvcFrame& frame) { return pts < frame.pts; });
                d->frames.insert(pos, f);
            }
        }
        AMediaCodec_releaseOutputBuffer(d->mc, (size_t)idx, false);
    }
}

static void close_codec(AvcDecoder* d)
{
    if (!d->mc) return;
    if (d->started) AMediaCodec_stop(d->mc);
    AMediaCodec_delete(d->mc);
    d->mc = nullptr;
    d->started = false;
    d->tags.clear();
}

static int open_codec(AvcDecoder* d)
{
    close_codec(d);
    d->mc = AMediaCodec_createDecoderByType("video/avc");
    if (!d->mc) return -1;
    AMediaFormat* fmt = AMediaFormat_new();
    AMediaFormat_setString(fmt, AMEDIAFORMAT_KEY_MIME, "video/avc");
    AMediaFormat_setInt32(fmt, AMEDIAFORMAT_KEY_WIDTH, d->info.width ? (int32_t)d->info.width : 1280);
    AMediaFormat_setInt32(fmt, AMEDIAFORMAT_KEY_HEIGHT, d->info.height ? (int32_t)d->info.height : 720);
    AMediaFormat_setInt32(fmt, AMEDIAFORMAT_KEY_COLOR_FORMAT, kFlex420);
    AMediaFormat_setInt32(fmt, "low-latency", 1);
    std::vector<uint8_t> csd0, csd1;
    if (!d->sps.empty()) { make_annexb(d->sps, csd0); AMediaFormat_setBuffer(fmt, "csd-0", csd0.data(), csd0.size()); }
    if (!d->pps.empty()) { make_annexb(d->pps, csd1); AMediaFormat_setBuffer(fmt, "csd-1", csd1.data(), csd1.size()); }
    media_status_t r = AMediaCodec_configure(d->mc, fmt, nullptr, nullptr, 0);
    AMediaFormat_delete(fmt);
    if (r == AMEDIA_OK) r = AMediaCodec_start(d->mc);
    if (r != AMEDIA_OK) {
        std::fprintf(stderr, "[avc] AMediaCodec configure/start failed (%d)\n", (int)r);
        AMediaCodec_delete(d->mc); d->mc = nullptr;
        return -1;
    }
    d->started = true;
    d->last_sps = d->sps; d->last_pps = d->pps;
    d->w = (int)d->info.width; d->h = (int)d->info.height;
    d->stride = d->w; d->slice = d->h; d->cl = d->ct = d->img = 0;
    return 0;
}

extern "C" int avc_decoder_available(void)
{
    static const int avail = [] {
        AMediaCodec* c = AMediaCodec_createDecoderByType("video/avc");
        if (!c) return 0;
        AMediaCodec_delete(c);
        return 1;
    }();
    return avail;
}

extern "C" AvcDecoder* avc_decoder_create(void) { return new AvcDecoder; }

extern "C" int avc_decoder_flush(AvcDecoder* d)
{
    if (!d) return 0;
    std::lock_guard<std::mutex> lock(d->mutex);
    if (d->mc && d->started) {
        const ssize_t idx = AMediaCodec_dequeueInputBuffer(d->mc, 20000);
        if (idx >= 0) AMediaCodec_queueInputBuffer(d->mc, (size_t)idx, 0, 0, d->next_in_us, AMEDIACODEC_BUFFER_FLAG_END_OF_STREAM);
        for (int tries = 0; tries < 40; tries++) {
            const size_t before = d->frames.size();
            drain_outputs(d, 5000);
            if (d->tags.empty() && d->frames.size() == before) break;
        }
        AMediaCodec_flush(d->mc);
        d->tags.clear();
    }
    return 0;
}

extern "C" void avc_decoder_destroy(AvcDecoder* d)
{
    if (!d) return;
    avc_decoder_flush(d);
    close_codec(d);
    for (AvcFrame& f : d->frames) std::free(f.yuv);
    if (d->au_count)
        std::fprintf(stderr, "[avc] android mediacodec: AUs=%llu format_changes=%u recoveries=%u skipped=%u\n",
                     (unsigned long long)d->au_count, d->format_changes, d->recoveries, d->skipped);
    delete d;
}

extern "C" int avc_decoder_feed(AvcDecoder* d, const uint8_t* p, size_t n, uint64_t pts, uint64_t dts, uint64_t user)
{
    if (!d || !p || !n) return -1;
    std::lock_guard<std::mutex> lock(d->mutex);
    d->au_count++;
    AvcPacket pkt;
    if (avc_packet(p, n, d->sps, d->pps, d->info, pkt) || !pkt.picture) return -1;
    d->clock.stamp(d->info, pkt, pts, dts);
    if (d->waiting_idr && !pkt.idr) { d->skipped++; return 0; }
    if (!d->started || (pkt.idr && (d->sps != d->last_sps || d->pps != d->last_pps))) {
        if (d->started) { d->format_changes++; drain_outputs(d, 5000); }
        if (open_codec(d)) return -1;
    }
    d->waiting_idr = false;
    drain_outputs(d, 0);
    ssize_t idx = AMediaCodec_dequeueInputBuffer(d->mc, 20000);
    for (int r = 0; idx < 0 && r < 10; r++) { drain_outputs(d, 5000); idx = AMediaCodec_dequeueInputBuffer(d->mc, 5000); }
    if (idx < 0) { d->skipped++; return 0; }
    size_t cap = 0;
    uint8_t* dst = AMediaCodec_getInputBuffer(d->mc, (size_t)idx, &cap);
    if (!dst || cap < n) { AMediaCodec_queueInputBuffer(d->mc, (size_t)idx, 0, 0, 0, 0); return -1; }
    std::memcpy(dst, p, n);   // MediaCodec expects Annex-B start codes
    const int64_t ts = d->next_in_us;
    d->next_in_us += 1000;
    d->tags[ts] = AvcDecoder::Tag{pts, dts, user, d->info};
    const uint32_t flags = pkt.idr ? AMEDIACODEC_BUFFER_FLAG_KEY_FRAME : 0;
    if (AMediaCodec_queueInputBuffer(d->mc, (size_t)idx, 0, n, ts, flags) != AMEDIA_OK) {
        d->tags.erase(ts);
        d->waiting_idr = true; d->recoveries++;
        close_codec(d);
        return 0;
    }
    drain_outputs(d, 0);
    return 0;
}

extern "C" int avc_decoder_take(AvcDecoder* d, AvcFrame* f)
{
    if (!d || !f) return 0;
    std::lock_guard<std::mutex> lock(d->mutex);
    drain_outputs(d, 0);
    if (d->frames.empty()) return 0;
    *f = d->frames.front();
    d->frames.pop_front();
    return 1;
}

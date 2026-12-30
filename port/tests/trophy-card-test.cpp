/* The trophy card (src/d2_trophy_card.h) on real Windows, with an archive made here: the picture comes out in colour
 * when earned and grey when not, a missing picture gives nothing. `trophy-card-test out.bmp [TROPHY.TRP id]` also
 * saves what the card looks like. Built by .github/workflows/sdk-windows.yml. */
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include "src/d2_trophy_card.h"

static int failures = 0;
#define CHECK(x) do { if (!(x)) { printf("FAILED line %d: %s\n", __LINE__, #x); failures++; } } while (0)

static void put(std::vector<uint8_t>& v, uint64_t n, int bytes) { for (int i = bytes - 1; i >= 0; i--) v.push_back((uint8_t)(n >> (8 * i))); }

/* A PNG with stored (not compressed) data: all one colour. */
static std::vector<uint8_t> png(int size, uint8_t r, uint8_t g, uint8_t b)
{
    auto crc = [](const uint8_t* p, size_t n) { uint32_t c = ~0u; while (n--) { c ^= *p++; for (int k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320u ^ c >> 1 : c >> 1; } return ~c; };
    std::vector<uint8_t> raw, z = {0x78, 0x01}, out = {0x89, 'P', 'N', 'G', 13, 10, 26, 10};
    for (int y = 0; y < size; y++) { raw.push_back(0); for (int x = 0; x < size; x++) { raw.push_back(r); raw.push_back(g); raw.push_back(b); } }
    uint32_t a = 1, d = 0;
    for (uint8_t c : raw) { a = (a + c) % 65521; d = (d + a) % 65521; }
    for (size_t at = 0; at < raw.size();) {
        const size_t n = std::min<size_t>(raw.size() - at, 65535);
        z.push_back(at + n == raw.size());
        z.push_back((uint8_t)n); z.push_back((uint8_t)(n >> 8)); z.push_back((uint8_t)~n); z.push_back((uint8_t)(~n >> 8));
        z.insert(z.end(), raw.begin() + (std::ptrdiff_t)at, raw.begin() + (std::ptrdiff_t)(at + n));
        at += n;
    }
    put(z, d << 16 | a, 4);
    auto chunk = [&](const char* type, const std::vector<uint8_t>& data) {
        put(out, data.size(), 4);
        const size_t from = out.size();
        out.insert(out.end(), type, type + 4);
        out.insert(out.end(), data.begin(), data.end());
        put(out, crc(out.data() + from, out.size() - from), 4);
    };
    std::vector<uint8_t> head;
    put(head, (uint64_t)size, 4); put(head, (uint64_t)size, 4);
    head.insert(head.end(), {8, 2, 0, 0, 0});
    chunk("IHDR", head); chunk("IDAT", z); chunk("IEND", {});
    return out;
}

static std::vector<uint8_t> archive(const std::string& name, const std::vector<uint8_t>& data)
{
    std::vector<uint8_t> t;
    put(t, 0xDCA24D00, 4); put(t, 1, 4); put(t, 0x60 + 0x40 + data.size(), 8); put(t, 1, 4); put(t, 0x40, 4);
    t.resize(0x60);
    std::string field = name; field.resize(32);
    t.insert(t.end(), field.begin(), field.end());
    put(t, 0xA0, 8); put(t, data.size(), 8); put(t, 0, 8); put(t, 0, 8);
    t.insert(t.end(), data.begin(), data.end());
    return t;
}

int main(int argc, char** argv)
{
    const auto path = std::filesystem::temp_directory_path() / "d2-trophy-card-test.trp";
    const std::vector<uint8_t> file = archive("TROP001.PNG", png(240, 220, 40, 30));
    { std::ofstream out(path, std::ios::binary); out.write((const char*)file.data(), (std::streamsize)file.size()); }
    CHECK(d2card::member(path, "TROP001.PNG").size() == file.size() - 0xA0);
    CHECK(d2card::member(path, "TROP002.PNG").empty());
    CHECK(d2card::member(path.string() + ".none", "TROP001.PNG").empty());
    { std::ofstream out(path, std::ios::binary); out.write((const char*)file.data(), 0xC0); }   // cut short
    CHECK(d2card::member(path, "TROP001.PNG").empty());
    CHECK(d2card::picture({1, 2, 3}, 100).empty());
    std::filesystem::remove(path);

    d2card::Card card;
    card.name = L"A Fairly Long Trophy Name That Needs Two Lines";
    card.detail = L"What has to be done to earn this one, told in a sentence or two that go around to the next line.";
    card.progress = L"12 / 74  •  9%";
    card.percent = 9;
    for (double s : {1.0, 1.5, 3.0})
        for (int earned = 0; earned < 2; earned++) {
            const int w = (int)(d2card::W * s), h = (int)(d2card::H * s), px = (int)(d2card::ICON * s);
            const auto icon = d2card::picture(png(240, 220, 40, 30), px);
            CHECK(icon.size() == (size_t)px * px * 4);
            card.earned = earned != 0;
            card.meta = earned ? L"★ Gold  •  Earned" : L"☆ Gold  •  Locked";
            d2card::Canvas canvas(w, h);
            CHECK(canvas.bits != nullptr);
            if (!canvas.bits) continue;
            d2card::paint(canvas.dc, canvas.bits, w, h, s, card, icon, px);
            const uint8_t* middle = canvas.bits + ((size_t)((d2card::ICON_Y + d2card::ICON / 2) * s) * w + w / 2) * 4;
            CHECK(middle[3] == 255);
            if (earned) CHECK(middle[2] > 210 && middle[1] < 50 && middle[0] < 40);
            else CHECK(middle[2] < 90 && std::abs(middle[2] - middle[0]) < 12);
            CHECK(canvas.bits[3] == 0);                                              // round corner
            int text = 0;
            for (int y = (int)((d2card::ICON_Y + d2card::ICON + 8) * s); y < h - 8 * s; y++)
                for (int x = (int)(20 * s); x < w - 20 * s; x++) text += canvas.bits[((size_t)y * w + x) * 4 + 1] > 150;
            CHECK(text > 300);
        }
    double x, y, sx, sy;
    d2card::place(1920, 1080, 0, x, y, sx, sy); CHECK(x == 0 && y == 0 && sx == 1.5 && sy == 1.5);
    d2card::place(3440, 1440, 0, x, y, sx, sy); CHECK(x == 440 && sx == 2 && sy == 2);
    d2card::place(1600, 1200, 1, x, y, sx, sy); CHECK(x == 0 && sx == 1.25 && sy > 1.6);

    if (argc > 1) {   // earned and not, side by side, over a plain blue
        const double s = 1.5;
        const int w = (int)(d2card::W * s), h = (int)(d2card::H * s), px = (int)(d2card::ICON * s);
        char name[24];
        snprintf(name, sizeof name, "TROP%03d.PNG", argc > 3 ? atoi(argv[3]) : 0);
        const auto icon = d2card::picture(argc > 3 ? d2card::member(argv[2], name) : png(240, 220, 40, 30), px);
        std::vector<uint8_t> out((size_t)w * 2 * h * 4);
        for (int earned = 0; earned < 2; earned++) {
            card.earned = earned != 0;
            card.meta = earned ? L"★ Gold  •  Earned" : L"☆ Gold  •  Locked";
            card.meta_color = earned ? 0xF0C35E : 0x9EA6B5;
            d2card::Canvas canvas(w, h);
            d2card::paint(canvas.dc, canvas.bits, w, h, s, card, icon, px);
            const int blue[3] = {110, 60, 40};
            for (int yy = 0; yy < h; yy++) for (int xx = 0; xx < w; xx++) for (int i = 0; i < 3; i++) {
                const uint8_t* p = canvas.bits + ((size_t)yy * w + xx) * 4;
                out[((size_t)yy * w * 2 + xx + earned * w) * 4 + i] = (uint8_t)(p[i] + blue[i] * (255 - p[3]) / 255);
            }
        }
        BITMAPFILEHEADER f = {0x4D42, (DWORD)(54 + out.size()), 0, 0, 54};
        BITMAPINFOHEADER b = {40, w * 2, -h, 1, 32, 0, 0, 0, 0, 0, 0};
        std::ofstream to(argv[1], std::ios::binary);
        to.write((const char*)&f, sizeof f); to.write((const char*)&b, sizeof b); to.write((const char*)out.data(), (std::streamsize)out.size());
    }
    printf(failures ? "trophy card test: %d FAILED\n" : "trophy card test: OK\n", failures);
    return failures != 0;
}

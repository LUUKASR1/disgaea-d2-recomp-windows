// The path that ends on a screen, on a headless surface: two frames in flight, textures replaced on every frame, the final
// image pass (fit / stretch / fill, filters, FSR upscale) and resizes. Pixels are read back with the screenshot copy.
// Needs glslangValidator on PATH. Exit code 77 = no Vulkan driver with VK_EXT_headless_surface.
#include "../post_shaders.h"
#include "../vulkan_renderer.h"
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>
using namespace d2::vulkan;
static void require(bool value, const std::string &reason) {
  if (!value) throw std::runtime_error(reason);
}
static std::string swap(std::string s, const std::string &a, const std::string &b) {
  for (size_t i = 0; (i = s.find(a, i)) != std::string::npos; i += b.size()) s.replace(i, a.size(), b);
  return s;
}
static std::vector<uint32_t> compile(std::string hlsl, bool fragment) {
  for (int n = 0; n < 2; n++)   // the same register spaces and locations shader/compiler.cpp gives the game's shaders
    for (const char *k : {"b", "t", "s"})
      hlsl = swap(hlsl, std::string("register(") + k + std::to_string(n) + ")",
                  std::string("register(") + k + std::to_string(n) + (fragment ? ", space1)" : ", space0)"));
  hlsl = swap(hlsl, "float4 uv : TEXCOORD0", "[[vk::location(3)]] float4 uv : TEXCOORD0");
  const std::string base = "present-test-shader";
  std::ofstream(base + ".hlsl") << hlsl;
  const std::string command = "glslangValidator -D -V --target-env vulkan1.1 -e main -S " + std::string(fragment ? "frag" : "vert") +
      " --invert-y --shift-texture-binding 32 --shift-sampler-binding 64 -o " + base + ".spv " + base + ".hlsl > " + base + ".log";
  if (std::system(command.c_str())) {
    std::ifstream log(base + ".log");
    throw std::runtime_error("shader: " + std::string(std::istreambuf_iterator<char>(log), {}));
  }
  std::ifstream in(base + ".spv", std::ios::binary);
  const std::string bytes(std::istreambuf_iterator<char>(in), {});
  std::vector<uint32_t> words(bytes.size() / 4);
  std::memcpy(words.data(), bytes.data(), words.size() * 4);
  return words;
}
static const char *scene_vs =
    "cbuffer V : register(b0) { float4 vc[514]; };\n"
    "struct O { float4 pos : SV_Position; float4 uv : TEXCOORD0; };\n"
    "O main([[vk::location(0)]] float4 p : ATTR0, [[vk::location(8)]] float4 t : ATTR8) {\n"
    "    O o; o.pos = float4(p.xy + vc[0].xy, 0.5, 1.0); o.uv = t; return o; }\n";
static const char *scene_fs =
    "cbuffer P : register(b1) { float4 pc[69]; };\n"
    "Texture2D image[16] : register(t0);\n"
    "SamplerState smp[16] : register(s0);\n"
    "struct I { float4 pos : SV_Position; float4 uv : TEXCOORD0; };\n"
    "float4 main(I i) : SV_Target { return image[0].Sample(smp[0], i.uv.xy) * pc[0]; }\n";

struct Shot {
  std::vector<uint8_t> px;
  uint32_t w = 0, h = 0;
  std::array<int, 3> at(uint32_t x, uint32_t y) const { const uint8_t *p = &px[(size_t(y) * w + x) * 4]; return {p[0], p[1], p[2]}; }
};
struct Bench {
  Renderer r;
  uint32_t texture = 0, serial = 0;
  std::array<uint8_t, 3> colour(uint32_t n) const { return {uint8_t(40 + n * 37 % 200), uint8_t(40 + n * 91 % 200), uint8_t(40 + n * 53 % 200)}; }
  // One frame: a new texture and new constants every time, as the worst case of reusing what the previous frame still reads.
  bool frame(uint32_t w, uint32_t h, bool pattern, Shot *shot = nullptr) {
    r.setGpuTiming(true);
    if (r.needsResize()) r.resize(w, h, true);
    const uint32_t size = pattern ? 96 : 8;
    std::vector<uint8_t> image(size * size * 4);
    const auto c = colour(++serial);
    for (uint32_t y = 0; y < size; y++)
      for (uint32_t x = 0; x < size; x++) {
        uint8_t *p = &image[(y * size + x) * 4];
        if (pattern) {
          const float d = std::hypot(float(x) - 48.f, float(y) - 48.f);
          const bool on = std::fmod(d, 12.f) < 6.f;
          p[0] = on ? 230 : 30; p[1] = uint8_t(x * 2); p[2] = uint8_t(y * 2);
        } else {   // one colour per frame, darker in three corners: top right 75%, bottom left 50%, bottom right 25%
          const int part = 4 - (x >= size / 2 ? 1 : 0) - (y >= size / 2 ? 2 : 0);
          for (int k = 0; k < 3; k++) p[k] = uint8_t(c[k] * part / 4);
        }
        p[3] = 255;
      }
    if (texture) r.destroyTexture(texture);
    texture = r.createTexture(size, size, 0, 0 | 1 << 3 | 2 << 6 | 3 << 9, image, false, false);
    std::vector<std::array<float, 4>> vs(514), fs(69);
    fs[0] = {1, 1, 1, 1};
    DrawCommand d;
    d.count = 6; d.indexed = true; d.depth = DepthMode::read_write; d.blend = false;
    d.vs_block = r.frameVsConstants(vs);
    d.fp_block = r.frameFpConstants(fs);
    d.textures[0] = texture;
    const std::array<float, 4> v[] = {{-1, 1, 0, 1}, {0, 0, 0, 0}, {1, 1, 0, 1}, {1, 0, 0, 0}, {1, -1, 0, 1}, {1, 1, 0, 0}, {-1, -1, 0, 1}, {0, 1, 0, 0}};
    const uint32_t idx[] = {0, 1, 2, 0, 2, 3};
    r.setRsxGeometryCompact(v, idx);
    if (shot) r.requestScreenshot();
    const bool ok = r.draw(std::span<const DrawCommand>(&d, 1));
    if (shot) {
      bool bgra = false;
      require(r.takeScreenshot(shot->px, shot->w, shot->h, bgra), "no screenshot");
      if (bgra) for (size_t i = 0; i < shot->px.size(); i += 4) std::swap(shot->px[i], shot->px[i + 2]);
    }
    return ok;
  }
};
static bool near(std::array<int, 3> a, std::array<int, 3> b, int tolerance) {
  for (int i = 0; i < 3; i++) if (std::abs(a[i] - b[i]) > tolerance) return false;
  return true;
}
int main(int argc, char **argv) {
  std::string save;
  bool validation = false;
  for (int i = 1; i < argc; i++) {
    if (!std::strcmp(argv[i], "--validation")) validation = true;
    else save = argv[i];   // folder for the images
  }
  try {
    Bench b;
    try { b.r.start(reinterpret_cast<void *>(1), validation); }
    catch (const Unavailable &e) { std::printf("SKIP: %s\n", e.what()); return 77; }
    b.r.setCompactVertices(true);
    b.r.setRsxProgram(compile(scene_vs, false), compile(scene_fs, true));
    b.r.setPostProgram(compile(post::vertex_hlsl(), false), compile(post::fragment_hlsl(), true));
    b.r.setUpscaleProgram(compile(post::easu_fragment_hlsl(), true));
    const std::array<float, 8> plain{0, 0, 0, 0, 1, 1, 0, 0}, hd{0, 0, 0, 0, 1, 1, 0, 0.5f};
    int frames = 0;
    auto run = [&](const char *name, uint32_t w, uint32_t h, float scale, uint32_t fit, const std::array<float, 8> &params, bool active,
                   std::array<uint32_t, 4> picture) {
      b.r.setRenderScale(scale);
      b.r.setPresentationMode(false, fit);
      b.r.setPostParams(params, active);
      require(b.r.resize(w, h, true), "resize failed");
      for (int k = 0; k < 24; k++, frames++) require(b.frame(w, h, false), std::string(name) + ": frame not drawn");
      Shot s;
      require(b.frame(w, h, false, &s), "frame not drawn");
      require(s.w == w && s.h == h, std::string(name) + ": size");
      const auto c = b.colour(b.serial);
      const auto [x0, y0, x1, y1] = picture;
      const uint32_t qx = (x1 - x0) / 4, qy = (y1 - y0) / 4;
      const std::array<std::array<uint32_t, 2>, 4> spots{{{x0 + qx, y0 + qy}, {x1 - qx, y0 + qy}, {x0 + qx, y1 - qy}, {x1 - qx, y1 - qy}}};
      for (int part = 4; part > 0; part--) {
        const auto [x, y] = spots[4 - part];
        const std::array<int, 3> want{c[0] * part / 4, c[1] * part / 4, c[2] * part / 4};
        require(near(s.at(x, y), want, 2), std::string(name) + ": the picture is from another frame, out of place or flipped");
      }
      const std::array<int, 3> first{c[0], c[1], c[2]};
      if (fit != 2) require(near(s.at(x0 + 2, y0 + 2), first, 2), std::string(name) + ": the picture does not reach its corner");
      if (x0 > 2) require(near(s.at(x0 - 3, h / 2), {0, 0, 0}, 1) && near(s.at(x1 + 2, h / 2), {0, 0, 0}, 1), std::string(name) + ": side bars are not black");
      if (y0 > 2) require(near(s.at(w / 2, y0 - 3), {0, 0, 0}, 1) && near(s.at(w / 2, y1 + 2), {0, 0, 0}, 1), std::string(name) + ": top/bottom bars are not black");
      if (!save.empty()) {
        Shot p;
        b.frame(w, h, true, &p);
        std::ofstream out(save + "/" + name + ".ppm", std::ios::binary);
        out << "P6\n" << p.w << " " << p.h << "\n255\n";
        for (size_t i = 0; i < p.px.size(); i += 4) out.write(reinterpret_cast<const char *>(&p.px[i]), 3);
      }
      std::printf("ok  %s\n", name);
    };
    run("16x9-direct", 640, 360, 1.f, 0, plain, false, {0, 0, 640, 360});
    run("16x9-hd-100", 640, 360, 1.f, 0, hd, true, {0, 0, 640, 360});
    run("16x9-hd-50", 640, 360, .5f, 0, hd, true, {0, 0, 640, 360});
    run("20x9-fit", 800, 360, 1.f, 0, plain, false, {80, 0, 720, 360});
    run("20x9-fit-hd-67", 800, 360, .67f, 0, hd, true, {80, 0, 720, 360});
    run("20x9-stretch", 800, 360, 1.f, 1, plain, false, {0, 0, 800, 360});
    run("20x9-fill-hd-50", 800, 360, .5f, 2, hd, true, {0, 0, 800, 360});
    run("4x3-fit", 640, 480, 1.f, 0, plain, false, {0, 60, 640, 420});
    run("4x3-fit-hd-75", 640, 480, .75f, 0, hd, true, {0, 60, 640, 420});
    run("4x3-stretch", 640, 480, 1.f, 1, plain, false, {0, 0, 640, 480});
    require(b.r.info().validation_errors == 0, "Vulkan validation errors: " + std::to_string(b.r.info().validation_errors));
    std::printf("PASS: %d frames, two in flight, no validation errors%s\n", frames, validation ? "" : " (validation off)");
    return 0;
  } catch (const std::exception &e) {
    std::fprintf(stderr, "FAIL: %s\n", e.what());
    return 1;
  }
}

// The Android renderer compiles its shaders from text written by the SDK, so an SDK update can break it without any
// build error: with v0.20 the first shader was refused and the game ran with no picture. This runs the same steps here.
// Optional argument: a folder with vertex (.vp) and fragment (.fp) programs taken from the player's own game.
#include "compiler.h"
#include "fixtures.h"
#include "rsx_contract.h"
#include "rsx_fp_decompiler.h"
#include "rsx_fragment_text.h"
#include "rsx_vp_decompiler.h"
#include <algorithm>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <set>
using namespace d2::vulkan;
static int failed = 0, passed = 0;
static shader::Compiler compiler;
static RsxContract build(const std::string &hlsl, bool fragment) {
  const auto module = compiler.compile(hlsl, fragment ? shader::Stage::fragment : shader::Stage::vertex);
  return validateRsxModule(module.words, fragment);
}
template <class F> static void check(const std::string &name, F run) {
  try { run(); passed++; } catch (const std::exception &e) { failed++; std::printf("FAILED %s: %.900s\n", name.c_str(), e.what()); }
}
static void need(bool ok, const char *what) { if (!ok) throw std::runtime_error(what); }
int main(int argc, char **argv) {
  static char hlsl[262144];
  RsxContract vs;
  check("vertex fixture", [&] { vs = build(shader::fixtures::vertex(), false); need(vs.uniform_bytes == 8224, "vertex constants"); });
  auto linked = [&](const RsxContract &fs) {
    for (uint32_t in : fs.inputs) need(std::count(vs.outputs.begin(), vs.outputs.end(), in) == 1, "varying missing from the vertex program");
  };
  for (bool texture : {false, true}) check("fragment fixture", [&] { linked(build(shader::fixtures::fragment(texture), true)); });
  if (argc > 1) for (const auto &entry : std::filesystem::directory_iterator(argv[1])) {
    const std::string name = entry.path().filename().string();
    std::ifstream in(entry.path(), std::ios::binary);
    std::vector<uint8_t> code((std::istreambuf_iterator<char>(in)), {});
    if (entry.path().extension() == ".vp") {
      for (size_t i = 0; i + 3 < code.size(); i += 4) std::reverse(code.begin() + i, code.begin() + i + 4);
      check(name, [&] {
        need(rsx_vp_decompile(code.data(), uint32_t(code.size()), hlsl, sizeof hlsl) > 0, "decompile");
        need(build(hlsl, false).outputs == vs.outputs, "outputs");
      });
      check(name + " (narrow)", [&] {
        rsx_vp_input_analysis a{};
        if (rsx_vp_analyze_inputs(code.data(), uint32_t(code.size()), &a) < 0 || !a.exact || !(a.input_mask & 0xFFFFu)) return;
        need(rsx_vp_decompile_compact_ex(code.data(), uint32_t(code.size()), 0u, 0xFFFFu, hlsl, sizeof hlsl) > 0, "decompile");
        build(hlsl, false);
      });
    } else if (entry.path().extension() == ".fp") {
      const size_t size = code.size();
      code.resize(std::max<size_t>(size, 4096) + 16);
      check(name, [&] {
        u32 constants = 0;
        need(rsx_fp_decompile_buffered_ex(code.data(), 4096, RSX_FP_CTRL_AUTO, 0u, hlsl, 32768, &constants) > 0 && constants <= 64, "decompile");
        const std::string text = fragment_text(hlsl, constants);
        for (const char *part : {"_rsx_wpos(", "_rsx_inv_w(", "input.tc8", "input.tc9", "_rsx_front"})
          if (text.find(part) != std::string::npos) std::printf("%s uses %s\n", name.c_str(), part);
        linked(build(text, true));
      });
    }
  }
  std::printf("%d ok, %d failed\n", passed, failed);
  return failed != 0;
}

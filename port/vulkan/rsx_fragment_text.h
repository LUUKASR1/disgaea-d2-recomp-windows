#pragma once
// The fragment program as the SDK's decompiler writes it, turned into the one this renderer binds: its own constant
// block (texture scale, alpha test, program constants) and the alpha test itself. Kept apart from the game glue so the
// check in tools/check_android_shaders.py runs the same code on the PC.
#include <cstdio>
#include <stdexcept>
#include <string>
namespace d2::vulkan {
inline std::string fragment_replace_all(std::string s, const std::string &from, const std::string &to) {
  for (size_t p = 0; (p = s.find(from, p)) != std::string::npos; p += to.size()) s.replace(p, from.size(), to);
  return s;
}
inline std::string fragment_text(std::string h, unsigned nconst) {
  char oldb[192], newb[320];
  std::snprintf(oldb, sizeof oldb,
                "cbuffer PSConstants : register(b1) {\n"
                "    float4 fp_constants[%u];\n"
                "    float4 fp_alpha;\n"
                "};\n", nconst ? nconst : 1u);
  std::snprintf(newb, sizeof newb,
                "cbuffer PSConstants : register(b1) {\n"
                "    float4 rsx_texscale[4] : packoffset(c0);\n"
                "    float4 fp_alpha : packoffset(c4);\n"
                "    float4 fp_constants[%u] : packoffset(c5);\n"
                "};\n", nconst ? nconst : 1u);
  if (h.find(oldb) == std::string::npos) throw std::runtime_error("unexpected constant declaration");
  h = fragment_replace_all(h, oldb, newb);
  // SDK v0.20 reads the window height and the pixel center from fp_alpha.yz; here those are the alpha test's reference
  // and function, so the fragment position stays the host's, as before.
  if (const size_t at = h.find("#define _rsx_wpos(p)"); at != std::string::npos)
    h.replace(at, h.find('\n', at) - at, "#define _rsx_wpos(p) (p)");
  const std::string alpha =
      "if (fp_alpha.x > 0.5) {\n"
      " float d2_a = D2_ALPHA; int d2_f = (int)fp_alpha.z;\n"
      " bool d2_pass = d2_f == 7 || (d2_f == 1 && d2_a < fp_alpha.y)\n"
      " || (d2_f == 2 && d2_a == fp_alpha.y) || (d2_f == 3 && d2_a <= fp_alpha.y)\n"
      " || (d2_f == 4 && d2_a > fp_alpha.y) || (d2_f == 5 && d2_a != fp_alpha.y)\n"
      " || (d2_f == 6 && d2_a >= fp_alpha.y); if (!d2_pass) discard; }\n";
  if (h.find("return _out;") != std::string::npos)
    h = fragment_replace_all(h, "return _out;", fragment_replace_all(alpha + "return _out;", "D2_ALPHA", "_out.t0.a"));
  else if (h.find("return (_o == _o)") != std::string::npos)
    h = fragment_replace_all(h, "return (_o == _o)", fragment_replace_all(alpha + "return (_o == _o)", "D2_ALPHA", "_o.a"));
  else throw std::runtime_error("unexpected end of the program");
  return h;
}
} // namespace d2::vulkan

# Disgaea D2 Recomp 1.0.66 — Android Mali GPU Fix (v1.0.1)

> **No copyrighted game files, updates, firmware, keys, saves, or compiled game binaries are included in this release.** You must provide your own legal copy of Disgaea D2.

---

## 🇺🇸 English

### 📱 Android (`v1.0.1`, `versionCode 29`)
- **Fixed missing/corrupted textures and ~20 FPS drop on Mali / non-BC GPUs** (such as **Mali-G615 MC6** on the **Anbernic RG477M**).
  - Previously, GPUs reporting `textureCompressionBC = VK_FALSE` threw `BC texture compression unavailable` on every DXT1/DXT3/DXT5 texture draw.
  - Added a software **BC1/BC2/BC3 → RGBA8** CPU decoder fallback in `port/vulkan/vulkan_renderer.cpp` when `bc_supported == false` (zero overhead on GPUs with native hardware BC compression such as Adreno on Odin 2 Portal).
  - Verified live on **Anbernic RG477M** (`MT6897` / Mali-G615 MC6, US `BLUS31313 1.40`):
    - Opening movie (`dis3_0.dat`, `1280×720` H.264 `AMediaCodec`): **60 FPS**, `AUs=2155`, `recoveries=0`, `skipped=0`
    - Title screen: **60 FPS**
    - Main Hall & Battle 1-1: **58–60 FPS**, `uploads=2002`, `unsupported=0`, `skipped=0`, `geometry upload 0.08 ms`, `draw+present 0.44 ms`
- `tools/build_android_apk.py` now reads `versionCode` and `versionName` directly from `android/app/build.gradle` so APK metadata stays in sync automatically.
- Added `1.0.1` entry to `android/novidades.json`.

### 💻 Windows (DirectX 12)
- Unchanged from **v1.0.65** (includes the `d2_d3d12_options.inc` compile hotfix and DX12 `Picture Fit` with 16:10 & 21:9 presets) — re-attached here so `Latest` includes all platforms.
- **Interactive Comparison Sliders (Windows & Android):** https://luukasr1.github.io/disgaea-d2-recomp-windows/compare.html

### 🔐 Release Checksums (SHA-256)
```
DisgaeaD2-Android-arm64.apk  (v1.0.1, code 29)       F1A952EA6960F1FB314471A1D1671F3797D17301FE6BAE20E6C0C7FF4E62724A
DisgaeaD2Launcher-Setup-Windows-x64.exe  (v1.0.65)   4493B60CEBD35823B48404813847685121C061581364326FCA1FEF3D793AEC29
DisgaeaD2Launcher-Windows-x64.zip  (v1.0.65)         C978C5FB2F0EB66D76141804E9CEBF1799FD502A8C565993AFBDF43AE99E08B2
```

---

## 🇧🇷 Português (resumo)
- **Android `1.0.1` (`versionCode 29`):** adicionado decodificador em software **BC1/BC2/BC3 → RGBA8** para GPUs sem compressão BC em hardware (como **Mali-G615** no **Anbernic RG477M**).
  - Corrige texturas ausentes/corrompidas e a queda para ~20 FPS no Hall do Castelo.
  - Validado ao vivo no **RG477M**: abertura em **60 FPS**, tela inicial em **60 FPS**, Hall e batalha 1-1 cravados em **58–60 FPS** (`unsupported=0`, `skipped=0`, zero erros de BC).
  - Zero impacto em GPUs com BC nativo (como Adreno no **Odin 2 Portal**).
- **Windows:** mesmos binários da **`v1.0.65`** (hotfix de compilação + `Picture Fit` no DX12), reanexados aqui para manter tudo reunido em `Latest`.

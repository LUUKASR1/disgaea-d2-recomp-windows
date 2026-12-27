# Disgaea D2 Recomp 1.0.65 — Windows Hotfix + Picture Fit

> **No copyrighted game files, updates, firmware, keys, saves, or compiled game binaries are included in this release.** You must provide your own legal copy of Disgaea D2.

---

## 🇺🇸 English

### 🔧 Windows Hotfix
- **Fixed compile error (exit code 1) during `Build Windows game`** in `port/d2_d3d12_options.inc` (`cannot jump from switch statement to this case label` caused by `const int up = effective_upscaler();` inside `case T_SCREEN:` without braces).

### ✨ New on Windows (DirectX 12)
- **Picture Fit (`Fit 16:9 / Stretch / Fill (Crop)`)**: live UV-transform aspect ratio control in `d2_graphics_present` (works after Bilinear, Pixel Perfect, and AMD FSR 1.0 — zero extra textures).
- Added **16:10 & 21:9 output presets**: `1920×1200`, `2560×1080`, `2560×1600`, `3440×1440`.
- Added `Picture Fit` to both the **F1 → System** tab and the **native PS3 Video** tab (`fit=` in `settings.ini`).
- Verified with D3D12 WARP GPU tests (`1280×800` letterbox/stretch/fill and `pixel` nearest).
- **Interactive Comparison Sliders (Windows & Android):** https://luukasr1.github.io/disgaea-d2-recomp-windows/compare.html

### 📱 Android
- Unchanged from **Android 1.0 Stable** (`DisgaeaD2-Android-arm64.apk`, `v1.0.0`, `versionCode 28`) — re-attached here so `Latest` includes all platforms.

### 🔐 Release Checksums (SHA-256)
```
DisgaeaD2Launcher-Setup-Windows-x64.exe              4493B60CEBD35823B48404813847685121C061581364326FCA1FEF3D793AEC29
DisgaeaD2Launcher-Windows-x64.zip                    C978C5FB2F0EB66D76141804E9CEBF1799FD502A8C565993AFBDF43AE99E08B2
DisgaeaD2-Android-arm64.apk  (v1.0.0, code 28)       51FE2581A8A40801F5CBC170B2D2482C99F308541F01FDC8F14FA716754E42F6
```

---

## 🇧🇷 Português (resumo)
- **Hotfix crítico no Windows:** corrigido o erro de compilação (código `1`) em `port/d2_d3d12_options.inc` (`case T_SCREEN:`).
- **Novo no Windows (DirectX 12):** **`Picture Fit` (`Ajustar 16:9 / Esticar / Preencher`)** ao vivo no menu **F1 → System** e no menu nativo, além das resoluções **16:10 e 21:9** (`1920×1200`, `2560×1080`, `2560×1600`, `3440×1440`).
- **Android:** mantém o mesmo APK **1.0.0 Stable** (anexado aqui para facilitar o download em `Latest`).

# Disgaea D2 Recomp 1.0.64 — Windows + Android 1.0 Stable

> **No copyrighted game files, updates, firmware, keys, saves, or compiled game binaries are included in this release.** You must provide your own legal copy of Disgaea D2.

---

## 🇺🇸 English

### Visual Comparisons

#### 1. Android Launcher (v1.0.63 → Android 1.0 Stable)
![Launcher Before vs After wipe comparison](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/compare-launcher.gif)

| Before (v1.0.63) | After (Android 1.0 Stable) |
|:---:|:---:|
| ![Before](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/launcher-settings-before.jpg) | ![After](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/launcher-settings-after.jpg) |

#### 2. Native In-Game Trophies Tab (4 FPS → 59 FPS + Live Preview Card)
![Trophies Before vs After wipe comparison](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/compare-trophies.gif)

| Before (4 FPS, text-only) | After (59 FPS + live icon card) |
|:---:|:---:|
| ![Trophies Before](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/native-trophies-before.jpg) | ![Trophies After](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/native-trophies-after.jpg) |

*(Interactive draggable comparison slider: [luukasr1.github.io/disgaea-d2-recomp-windows/compare.html](https://luukasr1.github.io/disgaea-d2-recomp-windows/compare.html))*

### 🚀 Android 1.0 Stable Highlights (versionCode 28)
- **Performance (AYN Odin 2 Portal, US BLUS31313 1.40):**
  - Enabled `vm_inline_ok` & `vm_inline_st_ok` (previously defaulted to `0` before `env.txt` loaded) → **Main Hall locked at 60 FPS** (`600/600` frames ≤ 17 ms).
  - Enabled ARM64 NEON round-toward-zero SPU float math (`SPU_FLOAT_RZ=1`) → Hall total CPU dropped **41.5 ms → 28.8 ms (-30.6%)**; Battle `599/600` frames ≤ 17 ms.
  - Mothman pollen skill minimum FPS rose from **23 → 49 FPS**.
  - Gated per-draw `Clock::now()` calls in `game_translate.inc` behind timing logs.
- **Disgaea D2-Themed Launcher:**
  - Loads player's own `PS3_GAME/ICON0.PNG` and `PS3_GAME/PIC1.PNG` at runtime (zero game assets bundled in the APK).
  - Gothic obsidian & brushed-silver cards with antique gold corner diamonds and Laharl-scarf crimson action buttons.
  - `Home` showcase with edition badge and clickable 5-icon trophy strip.
- **Full Gamepad Navigation in Launcher:**
  - D-pad, HAT (`AXIS_HAT_X/Y`), and left analog stick (`AXIS_X/Y`) with smooth repeat and cross-column jumps.
  - `L1`/`R1` switch sidebar tabs, `A`/`Enter` confirms, `B` returns to Home/game, `START` plays/resumes.
  - Immediate gold focus highlight on launch.
- **Unified Native PS3 Options Menu (`Settings → □`):**
  - Replaced the duplicate Android in-game overlay (`Back` / `L3+R3` / `≡` now toggle straight to the launcher with **Back to the game**).
  - 7 tabs: **Video**, **Image**, **Controls**, **System**, **Cheats**, **Character**, **Trophies**.
  - Added External Resolution (`Screen / 1080p / 720p / 540p`), 3-mode Scale (`Original / HD FSR 1.0 / Pixel Perfect`), Picture Fit (`Fit 16:9 / Stretch / Fill`), Frame Limit (`Screen / 30 / 60 / 120 FPS`), Skip Movies, Game Text (`PT-BR / Original`), On-Screen Controls (`Auto/Always/Off`, size, opacity, haptics, stick toggles), Manage Saves, Open Launcher, and two-step Quit Game.
  - Bidirectional sync via `d2_android.cfg` and `d2_core_ui_event`.
- **Trophy Gallery & Live Preview Card:**
  - Full Trophy Gallery in the launcher (`All / Earned / Missing`, `Order / Grade / Date`, platinum progress, `P/G/S/B` counts, hidden trophy tap-to-reveal).
  - **Live right-side Trophy Preview Card** inside the native in-game Trophies tab (color + gold border for earned, grayscale for locked; fixed grade label formatting).
  - Fixed `TROPHY.TRP` auto-discovery, `0x40`/`0x60` header detection, magic `0xDCA24D00`, linear XML parser, and fast single-buffer reading + metadata caching (**4 → 59 FPS** on Trophies tab).

### 🖥️ Windows Highlights (v1.0.64)
- **Pixel Perfect (Nearest)** scaling mode added alongside Bilinear and AMD FSR 1.0 in DirectX 12 (`d3_fsr=2` / `D2_UPSCALER=pixel`).
- **Frame Limit (`Display / 30 / 60 / 120 FPS`)** added to both the **F1** System tab and the native PS3 Video tab (`fpscap=`).
- Shared fast single-buffer `TROPHY.TRP` reading in `port/src/d2_trophy_list.cpp`.
- Shared Vulkan improvements in `vulkan_renderer.cpp` / `game_translate.inc` (when running Vulkan on Windows).

### 📱 Screenshots (AYN Odin 2 Portal)
| Home v1.0.0 | Trophy Gallery | Main Hall 60 FPS |
|:---:|:---:|:---:|
| ![Home](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/launcher-home.jpg) | ![Trophies](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/launcher-trophies.jpg) | ![Hall](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/hall-60fps.jpg) |

| Native Video Tab | Native Controls Tab | Native System Tab |
|:---:|:---:|:---:|
| ![Video](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/native-video.jpg) | ![Controls](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/native-controls.jpg) | ![System](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/native-system.jpg) |

### 🔐 Release Checksums (SHA-256)
```
DisgaeaD2-Android-arm64.apk           (v1.0.0, code 28)  51FE2581A8A40801F5CBC170B2D2482C99F308541F01FDC8F14FA716754E42F6
DisgaeaD2Launcher-Setup-Windows-x64.exe  (55.8 MB)       093949097C45ABEF4B89842632E8C8BE162D4D81D2381F985231F37B723C3DFE
DisgaeaD2Launcher-Windows-x64.zip        (63.9 MB)       5CAFA9A327B3137A8D6A08A92CBFBEF8985F26158792FBC5BC6385C36C859194
```

---

## 🇧🇷 Português (resumo)
- **Android 1.0 Stable (código 28):** Hall cravado em **60 FPS** no Odin 2 Portal (VM inline + SPU float NEON, -30,6% CPU), pólen do Mothman **23 → 49 FPS**, novo launcher temático Disgaea D2 (usando suas próprias imagens `ICON0.PNG`/`PIC1.PNG`), navegação completa por controle no launcher, **menu nativo unificado** (sem menu Android duplicado ingame) com Resolução Externa, Pixel Perfeito, Picture Fit, Trava de FPS (`30/60/120/Tela`) e aba Controles, galeria de troféus com filtros e **cartão de prévia com ícone à direita** na tela nativa de Troféus (**4 → 59 FPS** com cache rápido de `TROPHY.TRP`).
- **Windows (DirectX 12):** novo modo **Pixel Perfeito (Nearest)**, **Trava de FPS (`Tela / 30 / 60 / 120`)** nos menus F1 e nativo, e leitura rápida de `TROPHY.TRP`.

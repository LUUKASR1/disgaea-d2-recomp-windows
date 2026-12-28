# Disgaea D2 Recomp 1.0.68 — RecompLauncher SDK + Android v1.0.2 Audio Fix

> **No copyrighted game files, updates, firmware, keys, saves, or compiled game binaries are included in this release.** You must provide your own legal copy of Disgaea D2.

---

## 🇺🇸 English

### 🖥️ Windows Launcher (`DisgaeaD2Launcher-Setup-Windows-x64.exe` & Portable ZIP)
- **RecompLauncher SDK integration (`recomplauncher.json`):**
  - Bundles `recomplauncher.json` (`format: 1`) directly alongside `DisgaeaD2Launcher.exe` in both the installer and portable ZIP.
  - Exposes 10 launcher settings, log directory (`{data}/logs`), config path (`{data}/launcher-settings.json`), and save path (`{data}/hdd0/home/00000001/savedata`).
  - `windows/launcher.py` now honors the `RECOMPLAUNCHER_DATA` environment variable when launched via RecompLauncher (zero behavioral change when run standalone).
- Includes everything from **v1.0.67**: Gothic Obsidian Windows Launcher matching Android, DirectX 12 **`Picture Fit` (`Fit 16:9 / Stretch / Fill`)**, **16:10 & 21:9 presets**, **Pixel Perfect (Nearest)**, **AMD FSR 1.0**, and **Frame Limit (Display / 30 / 60 / 120 FPS)**.
- **Interactive Before / After Comparison Sliders:** https://luukasr1.github.io/disgaea-d2-recomp-windows/compare.html

### 📱 Android (`v1.0.2`, `versionCode 30`)
- **Mali / MediaTek `AAudio` crackling, popping, and clipping fix:**
  - Switched from `AAUDIO_PERFORMANCE_MODE_LOW_LATENCY` to `AAUDIO_PERFORMANCE_MODE_NONE` so devices with larger audio bursts (e.g., **Mali-G615** / **MediaTek Dimensity**) avoid buffer starvation (verified on RG477M: `burst 3075`, `device buffer 6150`, `ring target 6662` frames).
  - Scaled device buffer to `max(burst * 4, 2048)` (capped to stream capacity) and ring target to `max(burst * 2 + 512, 4096)`.
  - Replaced hard silence cut on underrun with a smooth **64-sample micro fade-out**.
  - Added `isfinite` guard and smooth continuous **`tanhf(s * 0.90f)`** soft-limiter to eliminate digital clipping / DRC distortion.
  - Elevated the Android mixer thread priority (`setpriority(..., -16)`).
- Includes everything from **v1.0.1**: software **BC1/BC2/BC3 → RGBA8** texture decoder for Mali / non-BC GPUs (locked **58–60 FPS** on Anbernic RG477M with zero skipped BC draws).
- Thanks to **Jonathas Sousa** for sending the `Mali-G615 MC2` log that pinpointed the audio issue!

### 🔐 Release Checksums (SHA-256)
```
DisgaeaD2Launcher-Setup-Windows-x64.exe              D68E606773C59F53CA2B1D7829C120D0151FDB502F0CEE62AFC70266E7E72980
DisgaeaD2Launcher-Windows-x64.zip                    E33166C9964EA842F0F1B77DEED4428C42109E596E41975FF4789C1BA25F6749
DisgaeaD2-Android-arm64.apk  (v1.0.2, code 30)       E63F9EB8A28575862604BA9411BFD55B50E75AA8DDAB7015BD026E102C4931EE
```

---

## 🇧🇷 Português (resumo)
- **Windows Launcher:** agora inclui o manifesto **`recomplauncher.json`** ao lado do `DisgaeaD2Launcher.exe` (no instalador e no ZIP portátil), suporte a `RECOMPLAUNCHER_DATA` para dados/logs/saves no RecompLauncher e 10 opções expostas — mantendo o tema **Gothic Obsidian** e as melhorias DX12 da **`v1.0.67`**.
- **Android `v1.0.2` (`versionCode 30`):** correção de áudio estourado/pipocando em GPUs **Mali / MediaTek** (`AAUDIO_PERFORMANCE_MODE_NONE`, buffer e ring maiores, fade-out suave de 64 amostras em underrun, limitador suave contínuo `tanhf(s * 0.90f)` e prioridade `-16` na thread do mixer). Testado no **RG477M** e no **Odin 2 Portal**. Obrigado ao **Jonathas Sousa** pelo log!
- Mantém o decodificador **BC1/BC2/BC3 → RGBA8** em software da `v1.0.1` (**58–60 FPS** no RG477M).
- **Sliders interativos Antes → Depois:** https://luukasr1.github.io/disgaea-d2-recomp-windows/compare.html

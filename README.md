<p align="center"><img alt="Disgaea D2 Win + Android Recomp" src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/6e124d3ac0a64a9a0bb720d54ff1793993027659/docs/images/banner-win-android.png" width="720"></p>

<h1 align="center">Disgaea D2: A Brighter Darkness — Recomp</h1>
<p align="center"><b>Windows &amp; Android 1.0 Stable</b> · play your own PS3 disc, recompiled to run natively.<br>
<a href="#-english">English</a> · <a href="#-português">Português</a></p>

<p align="center">
<a href="https://github.com/LUUKASR1/disgaea-d2-recomp-windows/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/LUUKASR1/disgaea-d2-recomp-windows?style=for-the-badge&color=e0314f&label=release"></a>
<img alt="Windows" src="https://img.shields.io/badge/Windows-x64%20%C2%B7%20DirectX%2012-0078D4?style=for-the-badge&logo=windows">
<img alt="Android" src="https://img.shields.io/badge/Android-1.0%20Stable%20%C2%B7%20Vulkan-3DDC84?style=for-the-badge&logo=android&logoColor=white">
<br>
<img alt="US" src="https://img.shields.io/badge/US-BLUS31313%201.40-2554C7?style=flat-square">
<img alt="Europe" src="https://img.shields.io/badge/EU-BLES01939%201.00-2554C7?style=flat-square">
<img alt="Japan" src="https://img.shields.io/badge/JP-BLJS10206%201.30%20(experimental)-b45f00?style=flat-square">
<img alt="Windows Launcher" src="https://img.shields.io/badge/launcher-EN%20%C2%B7%20PT%20%C2%B7%20ES-6a3fd6?style=flat-square">
<img alt="Android App" src="https://img.shields.io/badge/Android%20app-EN%20%C2%B7%20PT%20%C2%B7%20JA%20%C2%B7%20ES-6a3fd6?style=flat-square">
<a href="https://github.com/LUUKASR1/disgaea-d2-recomp-windows/issues"><img alt="Contributions welcome" src="https://img.shields.io/badge/help-welcome-ff5e73?style=flat-square"></a>
</p>

<p align="center">
<a href="https://github.com/LUUKASR1/disgaea-d2-recomp-windows/releases/latest"><b>⬇️ Download Latest</b></a> ·
<a href="#-gallery--before--after">🖼️ Gallery &amp; Comparison</a> ·
<a href="#-compatibility">🎮 Compatibility</a> ·
<a href="https://github.com/LUUKASR1/disgaea-d2-recomp-windows/issues">🐞 Report an Issue</a>
</p>

<p align="center">
<a href="https://buymeacoffee.com/LUUKASR"><img alt="Buy Me a Coffee" src="https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=black"></a>
</p>

---

## 🇺🇸 English

> **Code signing:** see the [code signing policy](CODE_SIGNING_POLICY.md). Some antivirus engines may flag packaged Python executables by mistake; SHA-256 hashes for every release are included in the release notes.

> **Community project in continuous development. Any help is welcome:** device tests, bug reports with logs, screenshots, translations, and pull requests.
> **No game files, updates, firmware, keys, saves, or compiled game binaries are distributed.** You must supply your own legal copy. Independent project, not affiliated with the rights holders.

### ✨ Highlights (v1.0.64 — Android 1.0 Stable)

- 🖥️ **Windows (DirectX 12):** glass launcher (light/dark themes), intro movie, US/EU/JP profiles, **Pixel Perfect (Nearest)** + **AMD FSR 1.0** + **Bilinear** scaling, **Picture Fit (`Fit 16:9 / Stretch / Fill` for 16:10 &amp; 21:9)**, **Frame Limit (Display / 30 / 60 / 120 FPS)**, save slots, cheats, character editor, and full trophy gallery.
- 📱 **Android 1.0 Stable (Vulkan, AYN Odin 2 Portal):** **locked 60 FPS** in the main hall (inline VM + ARM64 NEON SPU float math), Mothman pollen effect boosted from **23 → 49 FPS**, on-device `libd2game.so` build, Disgaea D2 gothic obsidian launcher using your own disc's `ICON0.PNG`/`PIC1.PNG`, **full gamepad launcher navigation**, and a **unified native PS3 options menu** (`Settings → □`, 7 tabs) with External Resolution, Pixel Perfect, Picture Fit (`Fit / Stretch / Fill`), Frame Limit, touch Controls tab, Save Manager, and Quit.
- 🏆 **Trophy Gallery &amp; Live Preview Card:** full trophy browser with platinum progress, grade counts (`P/G/S/B`), filters, hidden-trophy reveal, fast cached `TROPHY.TRP` loading (**4 → 59 FPS**), and a **live right-side Trophy Preview Card** inside the native in-game Trophies tab.
- 🌍 Windows launcher in **English, Portuguese &amp; Spanish**; Android app in **English, Portuguese, Japanese &amp; Spanish**.

### 🎮 Compatibility

| Game Version | Windows | Android 1.0 |
|---|:---:|:---:|
| **US** · BLUS31313 1.40 | ✅ Works | ✅ Works (60 FPS on Odin 2 Portal) |
| **Europe** · BLES01939 1.00 | ✅ Works | ✅ Works |
| **Japan** · BLJS10206 1.30 | 🧪 Tested up to 1st map | ⚪ Untested |

✅ tested · 🧪 experimental · ⚪ untested (reports welcome)

### 📥 Quick Start

<table>
<tr><td width="50%" valign="top">

**🖥️ Windows**
1. Download `DisgaeaD2Launcher-Setup-Windows-x64.exe` or the portable ZIP from [Releases](https://github.com/LUUKASR1/disgaea-d2-recomp-windows/releases/latest).
2. Open the launcher and select **your** ISO or game folder (US also needs the 1.40 update PKG).
3. Wait for the first-time build on your PC.
4. Click **PLAY**.

</td><td width="50%" valign="top">

**📱 Android 1.0 Stable**
1. Install `DisgaeaD2-Android-arm64.apk` from [Releases](https://github.com/LUUKASR1/disgaea-d2-recomp-windows/releases/latest).
2. Copy your decrypted ISO or `PS3_GAME` folder (plus update PKG for US/JP) to the device.
3. Open **Game data** in the app, import your game, and build `libd2game.so` **directly on the device** (or import a core `.zip` prepared on PC).
4. Once **Ready to play**, press **PLAY** (or `START` on your controller).

</td></tr>
</table>

Windows saves and settings live in `%LOCALAPPDATA%\DisgaeaD2Recomp-Graphics-Preview` (keep this folder when updating). Guides: [Windows launcher](https://github.com/LUUKASR1/disgaea-d2-recomp-windows/blob/eu-preview/docs/LAUNCHER-WINDOWS.md) · [controls](https://github.com/LUUKASR1/disgaea-d2-recomp-windows/blob/eu-preview/docs/CONTROLS.md) · [graphics](https://github.com/LUUKASR1/disgaea-d2-recomp-windows/blob/eu-preview/docs/GRAPHICS.md) · [Japanese build](https://github.com/LUUKASR1/disgaea-d2-recomp-windows/blob/eu-preview/docs/JAPANESE.md).

### 🖼️ Gallery &amp; Before / After

**Animated Comparison 1 — Android Launcher (v1.0.63 → Android 1.0 Stable)**

<p align="center"><img alt="Launcher Before vs After animated comparison" src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/compare-launcher.gif" width="760"><br><sub>Auto-playing wipe comparison · <a href="https://luukasr1.github.io/disgaea-d2-recomp-windows/compare.html">Open interactive draggable slider →</a></sub></p>

| Before (v1.0.63) | After (Android 1.0 Stable) |
|:---:|:---:|
| <img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/launcher-settings-before.jpg" width="420"><br><sub>Plain sidebar launcher</sub> | <img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/launcher-settings-after.jpg" width="420"><br><sub>Disgaea D2 gothic theme + new display options</sub> |

**Animated Comparison 2 — Native In-Game Trophies Tab (4 FPS → 59 FPS + Preview Card)**

<p align="center"><img alt="Trophies Tab Before vs After animated comparison" src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/compare-trophies.gif" width="760"></p>

| Before (4 FPS, text-only) | After (59 FPS + live icon card) |
|:---:|:---:|
| <img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/native-trophies-before.jpg" width="420"> | <img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/native-trophies-after.jpg" width="420"> |

**Animated Comparison 3 — Windows Launcher (Light ↔ Dark Theme)**

<p align="center"><img alt="Windows Launcher Light vs Dark animated comparison" src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/325ad2b/docs/images/1.0.64/compare-win-launcher.gif" width="760"><br><sub><a href="https://luukasr1.github.io/disgaea-d2-recomp-windows/compare.html">Interactive sliders for Windows &amp; Android →</a></sub></p>

**📱 Android 1.0 Stable Showcase (AYN Odin 2 Portal)**

<table>
<tr>
<td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/launcher-home.jpg" width="300"><br><sub>Home v1.0.0 · trophy strip &amp; gold focus</sub></td>
<td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/launcher-trophies.jpg" width="300"><br><sub>Trophy Gallery · progress, grades &amp; filters</sub></td>
<td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/hall-60fps.jpg" width="300"><br><sub>Main Hall locked at 60 FPS (16.6 ms)</sub></td>
</tr>
<tr>
<td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/native-video.jpg" width="300"><br><sub>Native Video tab (Pixel Perfect, Fit, 60 FPS cap)</sub></td>
<td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/native-controls.jpg" width="300"><br><sub>Native Controls tab (touch button settings)</sub></td>
<td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/v1.0.64/docs/images/1.0.64/native-system.jpg" width="300"><br><sub>Native System tab (Saves, Launcher, Quit)</sub></td>
</tr>
</table>

<details>
<summary><b>Earlier screenshots (Windows 1.0.61 &amp; Android 1.0.63)</b></summary>
<br>
<table>
<tr><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/cefd03080a3f3d147a67cb179a2933f9e8ef006b/docs/images/1.0.63/android-home.jpg" width="340"><br><sub>Android 1.0.63 home</sub></td><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/cefd03080a3f3d147a67cb179a2933f9e8ef006b/docs/images/1.0.63/android-60fps.jpg" width="340"><br><sub>Android 1.0.63 · 60 fps</sub></td></tr>
<tr><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/ac7c58845bf15ee89bc6dcb933a6a6ffc6039630/docs/images/1.0.61/opcoes-tela.jpg" width="340"><br><sub>Windows · In-game options</sub></td><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/ac7c58845bf15ee89bc6dcb933a6a6ffc6039630/docs/images/1.0.61/launcher-trofeus.png" width="340"><br><sub>Windows · Trophies tab</sub></td></tr>
<tr><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/03146694be21e4c2a3b1980aa553e72b33c69688/docs/images/jogo-batalha-ataque.jpg" width="340"><br><sub>Windows · Battle</sub></td><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/1456f655531939874957a5b19a9d829df404b30d/docs/images/launcher-inicio.png" width="340"><br><sub>Windows · Dark launcher</sub></td></tr>
</table>
</details>

### 🧩 Feature Matrix

| | 🖥️ Windows | 📱 Android 1.0 Stable |
|---|---|---|
| Graphics | DirectX 12, Bilinear / **AMD FSR 1.0** / **Pixel Perfect**, **Picture Fit**, filters, HDR | Vulkan, Bilinear / **AMD FSR 1.0** / **Pixel Perfect**, **Picture Fit**, filters |
| Frame Pacing | VSync + **Frame Limit (Display / 30 / 60 / 120 FPS)** | Mailbox VSync + **Frame Limit (Display / 30 / 60 / 120 FPS)** |
| Controls | Keyboard, gamepad, button icon themes, mouse | Gamepad (**incl. full launcher nav**) + customizable touch controls |
| Saves | Multi-slot backup &amp; restore | Multi-slot backup/restore/import + Disgaea D2-styled native save dialog |
| In-Game Menu | `Settings → □` or **F1** | Unified native `Settings → □` (7 tabs); `Back`/`L3+R3` opens launcher |
| Cheats | Cheats &amp; Character pages (`Settings → □` or **F1**) | Cheats &amp; Character pages (`Settings → □`) |
| Trophies | Pop-up, gallery with icons, platinum progress, lock | Pop-up, gallery with icons, filters, **live preview card**, lock |
| Languages | English · Português · Español | English · Português · 日本語 · Español |

### 🤝 Contributing &amp; Credits

Open an [issue](https://github.com/LUUKASR1/disgaea-d2-recomp-windows/issues) with your log (`preparacao.log` on Windows; **Share log** on Android) and a screenshot. Pull requests are welcome!

☕ Optional support: [Buy Me a Coffee](https://buymeacoffee.com/LUUKASR). The project is completely free; support does not unlock games or extra features.

Built on [Sean13128/disgaea-d2-recomp](https://github.com/Sean13128/disgaea-d2-recomp) and [ps3recomp](https://github.com/sp00nznet/ps3recomp); Japanese support contributed by DesertDoggy. Full credits in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [LICENSE](LICENSE).

---

## 🇧🇷 Português

> **Nenhum arquivo do jogo, atualização, firmware, chave, save ou binário compilado é distribuído.** Você precisa da sua própria cópia legal.

### ✨ Novidades da v1.0.64 (Android 1.0 Stable)
- **Windows (DirectX 12):** novo modo **Pixel Perfeito (Nearest)** junto de Bilinear e AMD FSR 1.0, **Trava de FPS (Tela / 30 / 60 / 120)** no menu F1 e no menu nativo, e leitura rápida de `TROPHY.TRP`.
- **Android 1.0 Stable (Vulkan):**
  - **Hall cravado em 60 FPS** no Odin 2 Portal (VM inline + SPU float round-toward-zero em ARM64 NEON); golpe de pólen do Mothman subiu de **23 → 49 FPS**.
  - **Novo launcher temático Disgaea D2** carregando `ICON0.PNG` e `PIC1.PNG` do seu próprio disco, com vitrine de troféus no Início.
  - **Navegação completa por controle no launcher** (`D-pad`, `HAT`, analógico esquerdo, `L1`/`R1`, `A`, `B`, `START`) com destaque dourado.
  - **Menu nativo unificado** (`Settings → □`, 7 abas), sem menu Android duplicado ingame: Resolução Externa, Pixel Perfeito, Picture Fit (`Ajustar / Esticar / Preencher`), Trava de Frames, aba Controles (toque), Tradução, Gerenciar Saves, Voltar ao Launcher e Sair.
  - **Galeria de troféus** com progresso de platina, contadores `P/G/S/B` e filtros + **cartão de prévia com ícone à direita** na aba nativa `Troféus` (**4 → 59 FPS** com leitura rápida e cache de `TROPHY.TRP`).

### 🤝 Como ajudar
Abra uma [issue](https://github.com/LUUKASR1/disgaea-d2-recomp-windows/issues) com o log e capturas de tela. Todo apoio é opcional via [Buy Me a Coffee](https://buymeacoffee.com/LUUKASR).

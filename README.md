<p align="center"><img alt="Disgaea D2 Win + Android Recomp" src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/8f27692cedec62501bd9287abcdcf41049da9325/docs/images/banner-win-android.png" width="720"></p>

<h1 align="center">Disgaea D2: A Brighter Darkness — Recomp</h1>
<p align="center"><b>Windows (DX12) &amp; Android v1.0.7 (Vulkan)</b> · play your own PS3 disc, recompiled to run natively.<br>
<a href="#-english">English</a> · <a href="#-português">Português</a></p>

<p align="center">
<a href="https://github.com/LUUKASR1/disgaea-d2-recomp-windows/releases/latest"><img alt="Latest release" src="docs/badges/release.svg"></a>
<img alt="Windows" src="docs/badges/windows.svg">
<img alt="Android" src="docs/badges/android.svg">
<br>
<img alt="US" src="docs/badges/us.svg">
<img alt="Europe" src="docs/badges/eu.svg">
<img alt="Japan" src="docs/badges/jp.svg">
<img alt="Windows Launcher" src="docs/badges/win-lang.svg">
<img alt="Android App" src="docs/badges/and-lang.svg">
<a href="https://github.com/LUUKASR1/disgaea-d2-recomp-windows/issues"><img alt="Contributions welcome" src="docs/badges/help.svg"></a>
</p>

<p align="center">
<a href="https://github.com/LUUKASR1/disgaea-d2-recomp-windows/releases/latest"><b>⬇️ Download Latest (v1.0.74)</b></a> ·
<a href="https://luukasr1.github.io/disgaea-d2-recomp-windows/compare.html"><b>🎚️ Interactive Comparison Sliders</b></a> ·
<a href="#before--after--gallery">Gallery</a> ·
<a href="#-compatibility">🎮 Compatibility</a> ·
<a href="https://github.com/LUUKASR1/disgaea-d2-recomp-windows/issues">🐞 Report an Issue</a>
</p>

<p align="center">
<a href="https://buymeacoffee.com/LUUKASR"><img alt="Buy Me a Coffee" src="docs/badges/coffee.svg"></a>
</p>
<p align="center"><a href="https://recomplauncher.com/game/disgaea-d2-recomp-windows"><picture><source media="(prefers-color-scheme: dark)" srcset="https://recomplauncher.com/assets/press/launcher/badge-light.svg"><img alt="Get it on RecompLauncher" src="https://recomplauncher.com/assets/press/launcher/badge-dark.svg" height="48"></picture></a></p>


---

## 🇺🇸 English

> **Code signing:** see the [code signing policy](CODE_SIGNING_POLICY.md). Some antivirus engines may flag packaged Python executables by mistake; SHA-256 hashes for every release are included in the release notes.
>
> **No game files, updates, firmware, keys, saves, or compiled game binaries are distributed.** You must supply your own legal copy. Independent community project, not affiliated with the rights holders.

### ✨ Latest Updates (v1.0.74 — Quit button, trophy pictures)

- 🖥️ **Windows (`v1.0.74`):** a **Quit Game** button in the game's menu, on the System page (press it twice), and the **trophy picture** beside the trophy list inside the game. On the first Play, the game is built again. Still **only as a ZIP**: an antivirus flagged the installer of 1.0.73, which looks like a false positive.
- 📱 **Android `v1.0.7` (`versionCode 35`):** **Restore Defaults**, on the Video page, no longer turns the opening video back on. The game you already built keeps working.
- 🖥️ **Windows (`v1.0.73`):** the launcher now looks like the Android app and shows **progress bars**; **quick install** of the game, update and DLC, from ISO, folder or PKG; full screen at the Windows resolution with a **sharper picture** (FSR 1); optional **HD textures**; less stutter. The opening movie is now off by default.
- 📱 **Android `v1.0.6` (`versionCode 34`):** the **opening video is now off by default**, because on some phones the screen stayed black with only the sound. Turn it on in the options. The game you already built keeps working.
- 🚀 **Android `v1.0.5` (`versionCode 33`):** much faster on phones. HD image mode did five times more work than needed, and the processor and the graphics chip waited for each other: on a POCO X6 Pro, the hall went from **24 to about 59 FPS**. New **Diagnostic Mode** for performance reports. The game you already built keeps working.
- 🔊 **Windows (`v1.0.72`) and Android `v1.0.4` (`versionCode 32`):** on slower or busy devices the music and the effects could disappear during the game, for example in a battle, until it was closed. Fixed. On Android, the game you already built keeps working.
- 📱 **Android `v1.0.3` (`versionCode 31`, Vulkan):** devices with a MediaTek chip, such as the **Anbernic RG477M**, no longer restart when pressing Play; **DLC and updates** (`.pkg`) are installed as soon as you pick them, several at once; choosing the game again never loses the new copy. The game you already built keeps working.
- 🖥️ **Windows (`v1.0.71`):** a new icon for the shortcut, the launcher and the game, whose window had none until now.
- 🖥️ **Windows (`v1.0.70`):** fixed contour lines and stains in the title screen and menus on cards such as the **GTX 1660**; less work for the processor (Main Hall from **45 to 60 FPS** on an i5-10400F + GTX 1660); the launcher remembers the last ISO; new home page with the game logo from your own copy, pictures and what each version brought.
- 🖥️ **Windows (`v1.0.69`):** back to the official **DirectX 12** package. `v1.0.64`–`v1.0.68` were published by mistake with the launcher's test package (experimental Vulkan, another data folder, no ISO). On start, the launcher offers to bring the saves made with those versions.
- 🖥️ **Windows Launcher (`v1.0.68`):** now bundles **`recomplauncher.json`** alongside `DisgaeaD2Launcher.exe` (installer &amp; portable ZIP) and honors `RECOMPLAUNCHER_DATA` when launched via [RecompLauncher](https://recomplauncher.com/game/disgaea-d2-recomp-windows), exposing 10 launcher settings.
- 🖥️ **Windows Launcher redesigned to match Android (`v1.0.67`):** full **Disgaea D2 Gothic Obsidian** theme with crimson/gold `PLAY` button, obsidian steel controls, crescent-moon gothic fallback artwork (zero copyrighted files shipped), player-supplied `PIC1.PNG` overlay, top-right region/title badge (`US • BLUS31313` / `EU • BLES01939` / `JP • BLJS10206` / `DX12 • WINDOWS`), status dot, and bottom trophy preview strip. Light theme updated to match.
- 🖥️ **Windows DirectX 12 (`v1.0.65` / `v1.0.66`):** fixed the `d2_d3d12_options.inc` compile error (`case T_SCREEN:`), added **Picture Fit (`Fit 16:9 / Stretch / Fill`)** with **16:10 &amp; 21:9 presets** (`1920×1200`, `2560×1080`, `2560×1600`, `3440×1440`), **Pixel Perfect (Nearest)** + **AMD FSR 1.0** + **Bilinear**, and **Frame Limit (Display / 30 / 60 / 120 FPS)**.
- 📱 **Android `v1.0.2` (`versionCode 30`, Vulkan):** fixed **Mali / MediaTek `AAudio`** crackling, popping, and clipping (`AAUDIO_PERFORMANCE_MODE_NONE`, scaled device/ring buffers, smooth 64-sample underrun fade-out, continuous `tanhf(s * 0.90f)` soft-limiter, and mixer thread priority `-16`; verified on Anbernic RG477M &amp; Odin 2 Portal). Special thanks to **Jonathas Sousa** for the `Mali-G615 MC2` log!
- 📱 **Android `v1.0.1` (`versionCode 29`, Vulkan):** added a software **BC1/BC2/BC3 → RGBA8** texture decoder fallback for GPUs without hardware BC compression (such as **Mali-G615 MC6** on the **Anbernic RG477M**).
  - Verified live on **RG477M** (US `BLUS31313 1.40`): opening movie **60 FPS** (`AMediaCodec`, `recoveries=0`, `skipped=0`), title **60 FPS**, Main Hall &amp; Battle 1-1 **58–60 FPS** (`uploads=2002`, `unsupported=0`, `skipped=0`, zero BC errors).
  - Zero overhead on GPUs with native hardware BC compression (**AYN Odin 2 Portal** locked at **60 FPS** in the Main Hall, Mothman pollen **23 → 49 FPS**).
- 🏆 **Trophies &amp; Native Menu:** full Trophy Gallery with platinum progress, grade counts (`P/G/S/B`), filters, fast cached `TROPHY.TRP` loading (**4 → 59 FPS**), live right-side **Trophy Preview Card** inside the native in-game Trophies tab, full **gamepad navigation in the Android launcher**, and a unified native PS3 options menu (`Settings → □`, 7 tabs).
- 🌍 Windows launcher in **English, Portuguese &amp; Spanish**; Android app in **English, Portuguese, Japanese &amp; Spanish**.

### 🎮 Compatibility

| Game Version | Windows (DX12) | Android (`v1.0.7` / Vulkan) |
|---|:---:|:---:|
| **US** · BLUS31313 1.40 | ✅ Works | ✅ Works (**60 FPS** Odin 2 Portal · **58–60 FPS** RG477M Mali) |
| **Europe** · BLES01939 1.00 | ✅ Works | ✅ Works |
| **Japan** · BLJS10206 1.30 | 🧪 Tested up to 1st map | ⚪ Untested |

✅ tested · 🧪 experimental · ⚪ untested (reports welcome)

### 📥 Quick Start

<table>
<tr><td width="50%" valign="top">

**🖥️ Windows**
1. Download `DisgaeaD2Launcher-1.0.74-Windows-x64.zip` from [Releases](https://github.com/LUUKASR1/disgaea-d2-recomp-windows/releases/latest), extract the whole folder and open `DisgaeaD2Launcher.exe`. There is no installer in this version.
2. Point the launcher at your own PS3 disc / ISO + update PKG (`1.40` US, `1.00` EU, or `1.30` JP).
3. Click **Play** — the first run compiles your native Windows build.

</td><td width="50%" valign="top">

**📱 Android (`arm64-v8a`)**
1. Download `DisgaeaD2-Android-arm64.apk` (`v1.0.7`) from [Releases](https://github.com/LUUKASR1/disgaea-d2-recomp-windows/releases/latest).
2. Open the app, import your own game folder / ISO (+ `1.40` PKG for US), and tap **Build game** — it compiles `libd2game.so` right on the device.
3. Tap **Play**. Press `Back` or `L3+R3` to jump back to the launcher.

</td></tr>
</table>

Docs: [controls](https://github.com/LUUKASR1/disgaea-d2-recomp-windows/blob/eu-preview/docs/CONTROLS.md) · [graphics](https://github.com/LUUKASR1/disgaea-d2-recomp-windows/blob/eu-preview/docs/GRAPHICS.md) · [Japanese build](https://github.com/LUUKASR1/disgaea-d2-recomp-windows/blob/eu-preview/docs/JAPANESE.md).

### 🔋 Playing on a phone? Check the battery mode

Phones often hold the processor back to save battery and heat. In this game that can show up as **stutter, frame drops or uneven speed**, even on a powerful phone. Before you play:

- Turn **Battery saver** off.
- **POCO / Xiaomi / Redmi:** `Settings > Battery > Current mode` → **Performance mode** (some models call it Ultimate mode).
- **Motorola:** with the game open, swipe the game toolkit in from the side → **High performance**. If it does not appear, add Disgaea D2 in the **Games** app.
- **Samsung:** `Gaming Hub > Game Booster > Game optimization` → **Performance**.
- In our app, keep **Maximum performance** on.

The phone will get warmer and use more battery, so switch back when you finish. Menu names change between models. Still slow? Open an [issue](https://github.com/LUUKASR1/disgaea-d2-recomp-windows/issues) with **Share log** and your phone model.

<sub>Measured with a test build: two devices with the same chip (Dimensity 8300) in the same scene. The Anbernic RG477M kept its main cores at about 3.2 GHz and stayed at 60 FPS. A POCO X6 Pro ran them at about 2.3 GHz and moved between 53 and 60 FPS. We have not measured the POCO with Performance mode on yet.</sub>

### Before / After &amp; Gallery

<p align="center"><b><a href="https://luukasr1.github.io/disgaea-d2-recomp-windows/compare.html">🎚️ Open Interactive Draggable Sliders (Windows &amp; Android) →</a></b></p>

**1 — Windows colors (v1.0.69 → v1.0.70, GTX 1660)**

<p align="center"><img alt="Windows Colors Before vs After" src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/fad65be5ba06adcbc0ff35ac7a90c1d3bf574126/docs/images/1.0.71/compare-win-colors.gif" width="760"></p>

**2 — Windows Launcher home page (v1.0.69 → v1.0.70)**

<p align="center"><img alt="Windows Launcher Before vs After" src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/fad65be5ba06adcbc0ff35ac7a90c1d3bf574126/docs/images/1.0.71/compare-win-launcher.gif" width="760"></p>

**3 — Windows Trophy Gallery (Old Glass → New Gothic Obsidian)**

<p align="center"><img alt="Windows Trophy Gallery Before vs After" src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/8f27692cedec62501bd9287abcdcf41049da9325/docs/images/1.0.66/compare-win-trophies.gif" width="760"></p>

**4 — Android Launcher (v1.0.63 → Gothic Obsidian)**

<p align="center"><img alt="Android Launcher Before vs After" src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/8f27692cedec62501bd9287abcdcf41049da9325/docs/images/1.0.66/compare-android-launcher.gif" width="760"></p>

**5 — Android Native In-Game Trophies Tab (4 FPS → 59 FPS + Live Card)**

<p align="center"><img alt="Android Trophies Before vs After" src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/8f27692cedec62501bd9287abcdcf41049da9325/docs/images/1.0.66/compare-android-trophies.gif" width="760"></p>

**🖥️ Windows Showcase (Gothic Obsidian)**

<table>
<tr>
<td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/8f27692cedec62501bd9287abcdcf41049da9325/docs/images/1.0.66/win-launcher-empty.jpg" width="300"><br><sub>Default Gothic Obsidian (no game art bundled)</sub></td>
<td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/8f27692cedec62501bd9287abcdcf41049da9325/docs/images/1.0.66/win-launcher-light.jpg" width="300"><br><sub>Light theme · crimson &amp; gold accents</sub></td>
<td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/8f27692cedec62501bd9287abcdcf41049da9325/docs/images/1.0.66/win-trophies-after.jpg" width="300"><br><sub>Trophy Gallery · Gothic Obsidian</sub></td>
</tr>
</table>

**📱 Android Showcase (Odin 2 Portal &amp; Anbernic RG477M)**

<table>
<tr>
<td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/8f27692cedec62501bd9287abcdcf41049da9325/docs/images/1.0.66/android-launcher-home.jpg" width="300"><br><sub>Android Home · trophy strip &amp; gold focus</sub></td>
<td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/8f27692cedec62501bd9287abcdcf41049da9325/docs/images/1.0.66/android-rg477m-60fps.jpg" width="300"><br><sub>RG477M (Mali-G615) · 60 FPS with SW BC decode</sub></td>
<td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/8f27692cedec62501bd9287abcdcf41049da9325/docs/images/1.0.66/android-hall-60fps.jpg" width="300"><br><sub>Odin 2 Portal · Main Hall locked at 60 FPS</sub></td>
</tr>
<tr>
<td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/8f27692cedec62501bd9287abcdcf41049da9325/docs/images/1.0.66/android-native-video.jpg" width="300"><br><sub>Native Video tab (Pixel Perfect, Fit, FPS cap)</sub></td>
<td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/8f27692cedec62501bd9287abcdcf41049da9325/docs/images/1.0.66/android-native-controls.jpg" width="300"><br><sub>Native Controls tab (touch buttons)</sub></td>
<td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/8f27692cedec62501bd9287abcdcf41049da9325/docs/images/1.0.66/android-native-system.jpg" width="300"><br><sub>Native System tab (Saves, Launcher, Quit)</sub></td>
</tr>
</table>

### 🧩 Feature Matrix

| | 🖥️ Windows (DX12) | 📱 Android (`v1.0.7` / Vulkan) |
|---|---|---|
| Launcher | **Gothic Obsidian** (matches Android), Light/Dark, player `PIC1.PNG`, trophy strip | **Gothic Obsidian**, player `ICON0`/`PIC1`, trophy strip, **full gamepad nav** |
| Graphics | DirectX 12, Bilinear / **AMD FSR 1.0** / **Pixel Perfect**, **Picture Fit (16:10 / 21:9)** | Vulkan, Bilinear / **AMD FSR 1.0** / **Pixel Perfect**, **Picture Fit**, **SW BC1/2/3 decode (Mali)** |
| Frame Pacing | VSync + **Frame Limit (Display / 30 / 60 / 120 FPS)** | Mailbox VSync + **Frame Limit (Display / 30 / 60 / 120 FPS)** |
| Controls | Keyboard, gamepad, button icon themes, mouse | Gamepad (**incl. launcher**) + customizable touch controls |
| Saves | Multi-slot backup &amp; restore | Multi-slot backup/restore/import + Disgaea D2-styled native save dialog |
| In-Game Menu | `Settings → □` or **F1** | Unified native `Settings → □` (7 tabs); `Back`/`L3+R3` opens launcher |
| Trophies | Pop-up, gallery with icons, platinum progress, lock | Pop-up, gallery with icons, filters, **live preview card**, lock |
| Languages | English · Português · Español | English · Português · 日本語 · Español |

### 🤝 Contributing &amp; Credits

Open an [issue](https://github.com/LUUKASR1/disgaea-d2-recomp-windows/issues) with your log (`preparacao.log` on Windows; **Share log** on Android) and a screenshot. Pull requests are welcome!

☕ Optional support: [Buy Me a Coffee](https://buymeacoffee.com/LUUKASR). The project is completely free; support does not unlock games or extra features.

Built on [Sean13128/disgaea-d2-recomp](https://github.com/Sean13128/disgaea-d2-recomp) and [ps3recomp](https://github.com/sp00nznet/ps3recomp). Full credits in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [LICENSE](LICENSE).

**Special thanks &amp; community contributors:**
- **jhonatankiller1987** (Discord) / **u/MacaroonRich265** (Reddit) — constant testing, feedback, and sending logs.
- **GitHub Issues &amp; PR contributors** — thank you to everyone reporting bugs, sharing logs, and sending pull requests, including **DesertDoggy** (Japanese `BLJS10206 1.30`, DLC flags, Win32 cheats window) and **sailormoon** (Steam Deck/Proton optimizations &amp; `16:10 Vert+`).

---

## 🇧🇷 Português

> **Nenhum arquivo do jogo, atualização, firmware, chave, save ou binário compilado é distribuído.** Você precisa da sua própria cópia legal.

### ✨ Novidades (`v1.0.74` — Botão de sair e imagens dos troféus)
- **Windows (`v1.0.74`):** botão **Sair do Jogo** no menu do jogo, na página Sistema (aperte duas vezes), e a **imagem do troféu** ao lado da lista de troféus dentro do jogo. No primeiro Jogar, o jogo é compilado de novo. Continua **só em ZIP**: um antivírus acusou o instalador da 1.0.73, o que parece falso positivo.
- **Android `v1.0.7` (`versionCode 35`):** **Restaurar Padrões**, na página Vídeo, não liga mais o vídeo de abertura. O jogo já montado continua valendo.
- **Windows (`v1.0.73`):** o launcher ficou com a aparência do app de Android e mostra **barras de progresso**; **instalação rápida** do jogo, da atualização e das DLCs, por ISO, pasta ou PKG; tela cheia na resolução do Windows com **imagem mais nítida** (FSR 1); **texturas em HD** opcionais; menos engasgos. O vídeo de abertura agora vem desligado.
- **Android `v1.0.6` (`versionCode 34`):** o **vídeo de abertura agora vem desligado**, porque em alguns celulares a tela ficava preta, só com o som. Dá para ligar nas opções. O jogo já montado continua valendo.
- **Android `v1.0.5` (`versionCode 33`):** bem mais rápido no celular. O modo de imagem HD fazia cinco vezes mais trabalho que o necessário, e o processador e a placa gráfica esperavam um pelo outro: num POCO X6 Pro, o Hall foi de **24 para cerca de 59 FPS**. **Modo Diagnóstico** novo, para relatórios de desempenho. O jogo já montado continua valendo.
- **Windows (`v1.0.72`) e Android `v1.0.4` (`versionCode 32`):** em aparelhos mais lentos ou ocupados, a música e os efeitos podiam sumir no meio do jogo, por exemplo numa batalha, até fechar o jogo. Corrigido. No Android, o jogo já montado continua valendo.
- **Android `v1.0.3` (`versionCode 31`, Vulkan):** aparelhos com chip MediaTek, como o **Anbernic RG477M**, não reiniciam mais ao apertar Jogar; **DLC e atualização** (`.pkg`) são instaladas assim que você escolhe os arquivos, vários de uma vez; escolher o jogo de novo não perde mais a cópia nova. O jogo já montado continua valendo.
- **Windows (`v1.0.71`):** ícone novo no atalho, no launcher e no jogo, cuja janela não tinha ícone até agora.
- **Windows (`v1.0.70`):** corrigidos os contornos e manchas na tela de título e nos menus em placas como a **GTX 1660**; menos trabalho para o processador (Hall de **45 para 60 FPS** num i5-10400F com GTX 1660); o launcher lembra a última ISO; tela inicial nova com o logo da sua própria cópia, imagens e as novidades de cada versão.
- **Windows (`v1.0.69`):** volta ao pacote oficial, só com **DirectX 12**. As versões `v1.0.64` a `v1.0.68` saíram por engano com o pacote de testes do launcher (Vulkan experimental, outra pasta de dados, sem ISO). Ao abrir, o launcher oferece trazer os saves dessas versões.
- **Windows Launcher (`v1.0.68`):** agora inclui o manifesto **`recomplauncher.json`** ao lado do `DisgaeaD2Launcher.exe` e suporte a `RECOMPLAUNCHER_DATA` para o [RecompLauncher](https://recomplauncher.com/game/disgaea-d2-recomp-windows).
- **Windows Launcher igual ao Android (`v1.0.67`):** visual **Disgaea D2 Gothic Obsidian** com botão `PLAY` carmesim e dourado, botões em aço escuro, cenário gótico padrão (sem assets do jogo), overlay com `PIC1.PNG` do próprio disco, badge de região/ID no canto superior direito, indicador de status e faixa de troféus no rodapé. Tema claro atualizado para combinar.
- **Windows DirectX 12 (`v1.0.65` / `v1.0.66`):** hotfix do erro de compilação em `d2_d3d12_options.inc`, **`Picture Fit` (`Ajustar 16:9 / Esticar / Preencher`)** com presets **16:10 e 21:9**, **Pixel Perfeito (Nearest)**, **AMD FSR 1.0**, **Trava de FPS (Tela / 30 / 60 / 120)**.
- **Android `v1.0.2` (`versionCode 30`, Vulkan):** correção de áudio estourado/pipocando em GPUs **Mali / MediaTek** (`AAUDIO_PERFORMANCE_MODE_NONE`, buffer/ring maiores, fade-out suave em underrun, limitador contínuo `tanhf(s * 0.90f)` e prioridade `-16` na thread do mixer). Obrigado ao **Jonathas Sousa** pelo log!
- **Android `v1.0.1` (`versionCode 29`, Vulkan):** decodificador em software **BC1/BC2/BC3 → RGBA8** para GPUs sem compressão BC em hardware (**Mali-G615 MC6** no **Anbernic RG477M**).
  - Validado ao vivo no **RG477M** (US `BLUS31313 1.40`): abertura em **60 FPS**, tela inicial em **60 FPS**, Hall e batalha 1-1 cravados em **58–60 FPS** (`unsupported=0`, `skipped=0`, zero erros de BC).
  - Zero impacto no **Odin 2 Portal** (Adreno): Hall cravado em **60 FPS** e pólen do Mothman de **23 → 49 FPS**.
- **Comparação interativa (sliders arrastáveis):** https://luukasr1.github.io/disgaea-d2-recomp-windows/compare.html
- Imagens antigas (`1.0.61`–`1.0.64`) removidas; apenas as capturas e comparações novas permanecem.

### 🔋 Joga no celular? Confira o modo da bateria

Para economizar bateria e esquentar menos, o celular costuma segurar o processador. Neste jogo, isso pode aparecer como **engasgos, queda de FPS ou velocidade irregular**, mesmo num aparelho potente. Antes de jogar:

- Desligue a **economia de bateria**.
- **POCO / Xiaomi / Redmi:** `Configurações > Bateria > Modo atual` → **Modo de desempenho** (em alguns modelos, "Ultimate mode").
- **Motorola:** com o jogo aberto, puxe a barra de jogos pela lateral → **Alto desempenho**. Se ela não aparecer, adicione o Disgaea D2 no app **Jogos**.
- **Samsung:** `Gaming Hub > Game Booster > Otimização de jogos` → **Desempenho**.
- No nosso app, deixe o **Desempenho máximo** ligado.

O celular vai esquentar mais e gastar mais bateria, então volte ao modo normal quando terminar. Os nomes dos menus mudam de um modelo para outro. Continua lento? Abra uma [issue](https://github.com/LUUKASR1/disgaea-d2-recomp-windows/issues) com o **Compartilhar log** e o modelo do celular.

<sub>Medido com uma versão de teste: dois aparelhos com o mesmo chip (Dimensity 8300), na mesma cena. O Anbernic RG477M manteve os núcleos principais em cerca de 3,2 GHz e ficou em 60 FPS. Um POCO X6 Pro ficou em cerca de 2,3 GHz e variou entre 53 e 60 FPS. Ainda não medimos o POCO com o modo de desempenho ligado.</sub>

### 🤝 Agradecimentos e como ajudar
Agradecimento especial a **jhonatankiller1987** (Discord) / **u/MacaroonRich265** (Reddit), que está sempre testando e enviando logs, e a todos os usuários que contribuem pelas **Issues** e **Pull Requests** no GitHub com relatos, testes e melhorias — incluindo **DesertDoggy** (suporte japonês `BLJS10206 1.30`, DLCs e janela Win32 de trapaças) e **sailormoon** (otimizações Steam Deck/Proton e `16:10 Vert+`).

Abra uma [issue](https://github.com/LUUKASR1/disgaea-d2-recomp-windows/issues) com o log e capturas de tela. Todo apoio é opcional via [Buy Me a Coffee](https://buymeacoffee.com/LUUKASR).

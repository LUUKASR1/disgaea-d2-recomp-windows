# Disgaea D2 Recomp 1.0.55 — Windows e Android

Lançamento oficial do projeto comunitário que roda **Disgaea D2: A Brighter Darkness (PS3)** recompilado, agora no **Windows** (DirectX 12) **e no Android** (Vulkan). É uma **adição** ao que já existia: tudo da [1.0.0](RELEASE-1.0.0.md) e da [1.0.2](RELEASE-1.0.2.md) continua valendo, e o launcher atualiza por cima da instalação atual sem apagar saves nem configurações.

![Launcher do Windows](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/03146694be21e4c2a3b1980aa553e72b33c69688/docs/images/launcher-inicio.png)
![App Android](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/03146694be21e4c2a3b1980aa553e72b33c69688/docs/images/android/00-tela-inicial.jpg)

> **Projeto em melhoria contínua.** Ainda estamos melhorando o jogo, o launcher e o app Android todos os dias. **Qualquer ajuda é bem-vinda**: testes em outros aparelhos e versões do jogo, relatórios de erro (com o log), capturas de tela, tradução e código. Abra uma *issue* ou um *pull request* neste repositório.

**Nenhum arquivo do jogo, atualização, firmware, chave, save ou código compilado do jogo é distribuído.** Você precisa da sua própria cópia do jogo. Projeto independente, sem vínculo com os detentores dos direitos.

## Novidades da 1.0.55 (Windows)

- **SDK atualizado:** o ps3recomp passou da base de setembro para a **v0.13.0 e além** (base `0fe7dbf5`), com todas as adaptações do Disgaea D2 mantidas. Traz correções do projeto original no PPU, SPU, GCM/RSX, sistema de arquivos e codecs.
- **Atualização automática ao jogar:** quem já preparou o jogo **não precisa preparar de novo nem escolher arquivos**. No primeiro **Jogar** depois de atualizar, o launcher gera e compila o jogo de novo a partir da sua preparação (alguns minutos) e copia os troféus. Os saves continuam onde estão.
- **Preparação mais robusta:** a conferência do SDK usa um git isolado em todos os passos (sem depender da configuração do git do PC) e mostra o erro no log se algo falhar.
- Testado no PC nas versões europeia e americana: carregar saves feitos na 1.0.54, salvar/sobrescrever, voltar ao título e batalha.

## Novidades da 1.0.54 (Windows)

- **Save corrigido:** apertar confirmar várias vezes não escolhe mais o slot nem sobrescreve o save antes de o menu aparecer. O menu do sistema ignora os botões no primeiro meio segundo e a pergunta "Sobrescrever?" (e "Apagar?") começa em **Não**. Saves já preparados recebem a correção sem preparar o jogo de novo.
- **Preparação mais robusta:** a conferência do SDK não depende mais da configuração do git instalado no PC, e a versão americana pode ser preparada pela ISO mesmo com o perfil europeu ativo.
- **Presets de qualidade gráfica** na aba Vídeo do launcher: **Nativo**, **Nítido — supersampling 2x** (o jogo desenha em 2x a resolução e reduz para a tela, com bordas mais lisas) e **FSR 1 Qualidade / Equilibrado / Desempenho** (desenha em menos pixels e amplia, para PCs mais fracos). **Personalizado** mantém as opções manuais de antes.
- O supersampling se limita ao máximo de 4096 px do renderer e não é oferecido quando o ganho seria pequeno (por exemplo, tela de 4K).
- Não é DLSS nem geração de quadros: são técnicas espaciais. O DLSS e o FSR temporal dependem de vetores de movimento que o jogo ainda não fornece e continuam em estudo.
- O botão **Preparar núcleo Android** voltou em Arquivos e suporte (tinha sido removido por engano na 1.0.53).
- Os presets são aplicados na próxima abertura do jogo.
- **Diagnóstico de engasgos:** aba Vídeo → "Gravar tempo dos quadros". Grava `frame-times.log` (pasta `logs` do launcher) com cada engasgo e se veio do jogo (CPU/carregamento) ou da apresentação (VSync/GPU), mais um resumo a cada 5 s. Não muda o desempenho.
- **Menos engasgos ao entrar em cenas novas:** os shaders e pipelines que o jogo compila na hora agora ficam num **cache em disco** (`shader-cache` na pasta do launcher). Só a primeira vez que cada cena aparece pode engasgar; nas próximas, o jogo lê do cache. A aba Vídeo tem **Limpar cache de shaders**. O registro de quadros mostra quantos shaders foram lidos do disco e quantos foram compilados.

## Versões do jogo e plataformas

| Versão do jogo | Windows | Android |
|---|---|---|
| **EUA** BLUS31313 1.40 | Funciona (base do projeto desde a 1.0) | Ainda não testada no aparelho |
| **Europa** BLES01939 1.00 | Funciona (testada) | Funciona (testada no AYN Odin 2 Portal, do título às batalhas) |
| **Japão** BLJS10206 1.30 | Suporte contribuído por DesertDoggy; testado até o primeiro mapa, o resto da campanha não foi validado | Compila pelo launcher, ainda não testada no aparelho |

## Windows

- Launcher em vidro com tema claro, perfis separados para **EUA, Europa e Japão** (**Arquivos e suporte**), saves e slots, cheats, filtros de imagem e FSR.
- **Instalação:** baixe `DisgaeaD2Launcher-Setup-Windows-x64.exe` (ou o ZIP portátil / o `.exe` avulso), abra o launcher e escolha **a sua** ISO ou pasta do jogo. A primeira preparação compila o jogo no seu PC (precisa de internet e pode demorar).
- **Atualizar a partir da 1.0.x:** feche o jogo, execute o instalador por cima. Saves e configurações ficam em `%LOCALAPPDATA%\DisgaeaD2Recomp-Graphics-Preview`.
- Versão europeia: escolha a pasta do jogo (PS3_GAME) ou a ISO e o EBOOT.elf descriptografado. Versão japonesa: pasta do disco e as três atualizações (1.10, 1.20 e 1.30).

## Android

![Batalha a 60 fps](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/03146694be21e4c2a3b1980aa553e72b33c69688/docs/images/android/08-batalha-60fps.jpg)

- App para **ARM64 com Vulkan**, testado no **AYN Odin 2 Portal** (Adreno 740), normalmente entre 30 e 60 fps. Idiomas do app: **English (padrão), Português, 日本語 e Español**, escolhidos na tela inicial.
- **Como instalar:** (1) no launcher do Windows, em **Arquivos e suporte → Preparar núcleo Android**, gere o `libd2core.so` a partir do **seu** jogo (baixa o NDK na primeira vez); (2) instale o APK `Disgaea D2-Android-0.10.1.apk`; (3) copie a pasta do jogo (com `PS3_GAME`) para `Android/data/org.disgaead2.port/files/game`; (4) no app, **Escolher núcleo** e selecione o `libd2core.so`; (5) **JOGAR**.
- Menu do jogo (**L3 + R3** ou botão Voltar) com abas Vídeo, Filtros, Controles, Saves, Cheats e Sistema; controles na tela; saves e slots (importa saves do PC); cheats e editor de personagens; aviso de troféu no estilo PlayStation com nome e ícone originais, resetar e travar troféus.

![Menu do jogo](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/03146694be21e4c2a3b1980aa553e72b33c69688/docs/images/android/menu-video.jpg)
![Cheats](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/03146694be21e4c2a3b1980aa553e72b33c69688/docs/images/android/menu-cheats.jpg)

## Limitações conhecidas

- O Android foi validado em **um** aparelho e na versão europeia; outros aparelhos, a versão americana e a japonesa podem ter problemas.
- A japonesa foi testada só até o primeiro mapa. A preparação é demorada porque o jogo é compilado no seu computador.
- No Android, os nomes dos troféus aparecem em inglês.

## Verificação

Os hashes SHA-256 estão em `SHA256SUMS.txt` (Windows) e `SHA256SUMS-Android.txt` (APK).

---

# Disgaea D2 Recomp 1.0.55 — Windows and Android

Official release of the community project that runs a recompiled **Disgaea D2: A Brighter Darkness (PS3)** on **Windows** (DirectX 12) **and Android** (Vulkan). It is an **addition** to what already exists: everything in [1.0.0](RELEASE-1.0.0.md) and [1.0.2](RELEASE-1.0.2.md) still applies, and the launcher updates over your current install keeping saves and settings.

> **Work in progress.** We keep improving the game, the launcher and the Android app. **Any help is welcome**: testing on other devices and game versions, bug reports (with logs), screenshots, translations and code. Open an issue or a pull request in this repository.

**No game files, updates, firmware, keys, saves or compiled game code are distributed.** You need your own copy of the game. Independent project, not affiliated with the rights holders.

## What's new in 1.0.55 (Windows)

- **Updated SDK:** ps3recomp moved from the September base to **v0.13.0 and later** (base `0fe7dbf5`), keeping every Disgaea D2 adaptation. Brings upstream fixes in PPU, SPU, GCM/RSX, filesystem and codecs.
- **Automatic update on Play:** already prepared games **don't need to be prepared again or pick any files**. On the first **Play** after updating, the launcher regenerates and compiles the game from your existing preparation (a few minutes) and carries the trophies over. Saves stay where they are.
- **Sturdier preparation:** the SDK check uses an isolated git in every step (independent from the PC's git settings) and logs git's error if anything fails.
- Tested on PC with the European and US versions: loading saves made on 1.0.54, saving/overwriting, returning to title and a battle.

## What's new in 1.0.54 (Windows)

- **Save fix:** pressing confirm repeatedly no longer picks a slot and overwrites your save before the menu shows up. The system menu ignores buttons for the first half second and the "Overwrite?" (and "Delete?") question starts on **No**. Already prepared games get the fix without preparing again.
- **Sturdier preparation:** the SDK check no longer depends on the PC's own git settings, and the US version can be prepared from the ISO while the European profile is active.
- **Graphics quality presets** in the launcher Video tab: **Native**, **Sharp — 2x supersampling** (the game draws at 2x the resolution and scales down to the screen, for smoother edges) and **FSR 1 Quality / Balanced / Performance** (draws fewer pixels and scales up, for weaker PCs). **Custom** keeps the manual options.
- Supersampling is capped at the renderer's 4096 px limit and is not offered when the gain would be small (for example on a 4K screen).
- This is not DLSS or frame generation: both are spatial techniques. DLSS and temporal FSR need motion vectors the game does not provide yet and remain under study.
- **Stutter diagnostics:** Video tab → "Record frame times". Writes `frame-times.log` (launcher `logs` folder) with each hitch and whether it came from the game (CPU/loading) or from presentation (VSync/GPU), plus a summary every 5 s. It does not change performance.
- **Fewer hitches when entering new scenes:** the shaders and pipelines the game compiles on the fly are now kept in an **on-disk cache** (`shader-cache` in the launcher folder). Only the first time a scene appears can hitch; afterwards the game reads them back. The Video tab has **Clear shader cache**. The frame log reports how many shaders were read from disk vs compiled.
- The **Prepare Android core** button is back in Files and support (it was removed by mistake in 1.0.53).

## Game versions and platforms

| Game version | Windows | Android |
|---|---|---|
| **US** BLUS31313 1.40 | Works (the project's base since 1.0) | Not tested on a device yet |
| **Europe** BLES01939 1.00 | Works (tested) | Works (tested on the AYN Odin 2 Portal, title screen to battles) |
| **Japan** BLJS10206 1.30 | Contributed by DesertDoggy; tested up to the first map, the rest of the campaign is not validated | Builds through the launcher, not tested on a device yet |

## Windows

Run `DisgaeaD2Launcher-Setup-Windows-x64.exe` (or use the portable ZIP / single `.exe`), open the launcher and pick **your** ISO or game folder; the first preparation builds the game on your PC (internet required, can take a while). The launcher keeps separate US, European and Japanese profiles under **Files and support**.

## Android

ARM64 + Vulkan, tested on the AYN Odin 2 Portal. App languages: **English (default), Português, 日本語, Español**, chosen on the home screen. Steps: build `libd2core.so` from your own game with the Windows launcher (**Files and support → Prepare Android core**), install `Disgaea D2-Android-0.10.1.apk`, copy your game folder (with `PS3_GAME`) to `Android/data/org.disgaead2.port/files/game`, pick the core in the app and press PLAY. Includes an in-game menu (L3 + R3), on-screen controls, save slots, cheats, and PlayStation-style trophy banners.

## Known limitations

Android is validated on one device and on the European version only; the US and Japanese versions on Android may have problems. The Japanese version was tested only up to the first map. Trophy names are shown in English on Android.

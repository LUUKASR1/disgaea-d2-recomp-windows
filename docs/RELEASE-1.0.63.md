# Disgaea D2 Recomp 1.0.63 — Windows e Android

Lançamento oficial do projeto comunitário que roda **Disgaea D2: A Brighter Darkness (PS3)** recompilado, agora no **Windows** (DirectX 12) **e no Android** (Vulkan). É uma **adição** ao que já existia: tudo da [1.0.0](RELEASE-1.0.0.md) e da [1.0.2](RELEASE-1.0.2.md) continua valendo, e o launcher atualiza por cima da instalação atual sem apagar saves nem configurações.

![Launcher do Windows](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/1456f655531939874957a5b19a9d829df404b30d/docs/images/launcher-inicio.png)
![App Android](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/03146694be21e4c2a3b1980aa553e72b33c69688/docs/images/android/00-tela-inicial.jpg)

> **Projeto em melhoria contínua.** Ainda estamos melhorando o jogo, o launcher e o app Android todos os dias. **Qualquer ajuda é bem-vinda**: testes em outros aparelhos e versões do jogo, relatórios de erro (com o log), capturas de tela, tradução e código. Abra uma *issue* ou um *pull request* neste repositório.

**Nenhum arquivo do jogo, atualização, firmware, chave, save ou código compilado do jogo é distribuído.** Você precisa da sua própria cópia do jogo. Projeto independente, sem vínculo com os detentores dos direitos.

## Imagens da 1.0.63

<table>
<tr><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/cefd03080a3f3d147a67cb179a2933f9e8ef006b/docs/images/1.0.63/android-home.jpg" width="420"><br><sub>App 0.10.3: Escolher jogo (ISO ou pasta)</sub></td><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/cefd03080a3f3d147a67cb179a2933f9e8ef006b/docs/images/1.0.63/android-60fps.jpg" width="420"><br><sub>Versão europeia a 60 fps no AYN Odin 2 Portal</sub></td></tr>
</table>

## Novidades da 1.0.63 (Android)

- **Tela azul corrigida:** os núcleos Android gerados pelos launchers 1.0.56 a 1.0.62 rodavam com som, mas **sem imagem**. **Se o seu é um deles, gere de novo** em **Preparar núcleo Android**; o NDK não é baixado outra vez.
- **Escolher jogo no app, por ISO ou pasta:** deixe a sua ISO descriptografada ou a pasta do jogo em **Download** e escolha no app, que copia tudo para o lugar certo. Copiar pelo USB para `Android/data`, como o guia dizia, falha em aparelhos onde o Android não deixa o app ler essa pasta ("EBOOT.elf não encontrado").
- **Um arquivo só do launcher:** **Preparar núcleo Android** agora gera também um `.zip` com o núcleo, o `EBOOT.elf` e a atualização do jogo. No app, use **Escolher núcleo** com esse `.zip`. Ele é feito da sua cópia do jogo: não compartilhe.
- **Instale o app 0.10.3** por cima do atual, sem desinstalar, para manter os saves. O jogo e o núcleo que você já tinha no app continuam lá.
- O log do app mostra o motivo quando a imagem não inicia; antes essa parte se perdia.
- Testado num AYN Odin 2 Portal com a versão europeia: núcleo gerado no Windows, jogo escolhido pela pasta e rodando com imagem. Ainda não testado num aparelho: a escolha por ISO (testada só no PC, com ISOs de teste) e as versões americana e japonesa.
- **Windows:** o jogo não muda nesta versão. O launcher pode compilar de novo no primeiro **Jogar** (alguns minutos); os saves continuam onde estão.

## Novidades da 1.0.62 (Windows e núcleo Android)

- **Platina para quem já tem tudo:** se você já conquistou os 55 troféus que ela exige, a platina chega sozinha ao abrir o jogo.
- **Escolher o alvo com um clique:** ao atacar, clique no inimigo no mapa. Clicar no nome dele na lista continua valendo.
- **Lista de personagens com o mouse:** ela não seguia o ponteiro na 1.0.61. Corrigido.
- **Versão europeia (BLES01939):** agora tem as opções dentro do jogo (menu → **Settings** → **□ Tela e Controles**) e o mouse nos menus e no mapa, como a americana.
- **Versão japonesa (BLJS10206 1.30), experimental:** ao compilar, o launcher procura esses menus no seu executável. Se achar todos, eles são ligados; se não, o jogo continua como antes, com o **F1**. Eu não tenho essa versão para testar: se você joga nela, conte numa *issue* o que apareceu e mande o log.
- **Para quem já joga:** não precisa escolher arquivos de novo. No primeiro **Jogar**, o launcher compila o jogo outra vez (alguns minutos). Os saves continuam onde estão.
- Testado no PC na versão americana: mouse nos menus, opções dentro do jogo e ataque clicando no inimigo no mapa. Esse teste mostrou dois defeitos: a lista de personagens não seguia o mouse e, com um inimigo atrás do outro, o clique podia escolher o da frente. Os dois foram corrigidos depois e só conferidos em testes fora do jogo.
- Ainda não testado dentro do jogo: os menus novos e o mouse na europeia (ela compila e passa nos testes fora do jogo), a platina para quem já tinha os 55 troféus e a versão japonesa.

**Android:**

- **Preparar núcleo Android corrigido:** na 1.0.61 ele parava com `UnicodeDecodeError: 'utf-8' codec can't decode byte 0x97`, logo depois de compilar o SDL2.
- **Se você viu esse erro:** atualize o launcher e clique em **Preparar núcleo Android** de novo. O NDK não é baixado outra vez.
- **Platina:** também vale no Android; para tê-la, gere o `libd2core.so` de novo.
- O `libd2core.so` americano foi gerado por completo com essa correção, num computador Linux e com o código no formato que o Windows grava. Ainda não foi gerado no Windows nem testado num aparelho. O app é o mesmo.

## Imagens da 1.0.62

<table>
<tr><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/bbdd68473eba5f4075b7886b0be7a8826ac02b85/docs/images/1.0.62/alvo-no-mapa.jpg" width="420"><br><sub>Escolha do alvo: clique no inimigo no mapa</sub></td><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/bbdd68473eba5f4075b7886b0be7a8826ac02b85/docs/images/1.0.62/alvo-dois-inimigos.jpg" width="420"><br><sub>Com mais de um alvo, vale o mapa ou a lista</sub></td></tr>
</table>

## Imagens da 1.0.61

<table>
<tr><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/ac7c58845bf15ee89bc6dcb933a6a6ffc6039630/docs/images/1.0.61/opcoes-tela.jpg" width="420"><br><sub>Opções dentro do jogo: Tela</sub></td><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/ac7c58845bf15ee89bc6dcb933a6a6ffc6039630/docs/images/1.0.61/opcoes-controles.jpg" width="420"><br><sub>Controles: teclas, mouse e ícones</sub></td></tr>
<tr><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/ac7c58845bf15ee89bc6dcb933a6a6ffc6039630/docs/images/1.0.61/batalha-comandos.jpg" width="420"><br><sub>Comandos da batalha com o mouse</sub></td><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/ac7c58845bf15ee89bc6dcb933a6a6ffc6039630/docs/images/1.0.61/batalha-personagens.jpg" width="420"><br><sub>Escolha de personagens com o mouse</sub></td></tr>
<tr><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/ac7c58845bf15ee89bc6dcb933a6a6ffc6039630/docs/images/1.0.61/opcoes-trofeus.jpg" width="420"><br><sub>Troféus dentro do jogo</sub></td><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/ac7c58845bf15ee89bc6dcb933a6a6ffc6039630/docs/images/1.0.61/launcher-trofeus.png" width="420"><br><sub>Aba Troféus do launcher</sub></td></tr>
</table>

<sub>As imagens usam a tradução em português, que é opcional.</sub>

## Novidades da 1.0.61 (Windows e núcleo Android)

**Na versão americana (BLUS31313 1.40):**

- **Opções dentro do jogo:** menu → **Settings** → **□ Tela e Controles**. São sete páginas: Tela, Imagem, Controles, Sistema, Trapaças, Personagem e Troféus. O **F1** não é mais necessário.
- **Mouse no jogo:** aponte, clique para confirmar e use o botão direito para voltar. No mapa de batalha, o clique leva o cursor ao quadrado, a roda aproxima a câmera e arrastar de lado com o botão direito gira um quarto de volta. A seta substitui a mãozinha, que volta quando você usa o teclado ou o controle. Para escolher o alvo de um ataque, clique no nome dele na lista à direita; clicar no inimigo no mapa ainda não funciona.
- **Ícones dos botões:** mostram o aparelho em uso (PlayStation, Xbox ou as suas teclas), ou sempre o que você escolher.

**Em todas as versões:**

- **Aba Troféus no launcher:** nomes, ícones, bronze/prata/ouro e o progresso até a platina. Os dados vêm da sua cópia do jogo.
- **Platina:** agora é entregue quando você conquista o último dos 55 troféus que ela exige. Quem já tinha os 55 antes desta versão ainda não a recebe na hora; vamos corrigir.
- **Contador de FPS novo:** simples ou detalhado, em qualquer canto da tela.
- **Para quem já joga:** não precisa escolher arquivos de novo. No primeiro **Jogar**, o launcher compila o jogo outra vez (alguns minutos). Os saves continuam onde estão.
- **Europa e Japão:** as opções continuam no **F1**. Os menus novos e o mouse chegam a essas versões depois.
- Testado no PC na versão americana: opções, mouse nos menus e no mapa, câmera, aba Troféus, **Reiniciar Agora** e um turno de batalha só com o mouse (mover, atacar e executar). Na europeia: abrir, carregar um save e entrar no mapa. Os golpes especiais com o mouse ainda não foram testados. A japonesa não foi compilada nem testada com esta versão.

**Android (versão americana):**

- **Preparar núcleo Android** parava em `d2_ppu_recomp_003.cpp` com `clang frontend command failed` (`Exception Code: 0xC0000005`). Era uma falha do compilador do Android numa única função do jogo, que agora é compilada de outro jeito. Ela só roda na abertura, então o desempenho não muda.
- **Se você viu esse erro:** atualize o launcher e clique em **Preparar núcleo Android** de novo. O NDK não é baixado outra vez.
- O `libd2core.so` americano e o europeu foram gerados por completo com esta versão, mas ainda não foram testados num aparelho. O app é o mesmo.

## Novidades da 1.0.60 (núcleo Android)

- **Preparar núcleo Android corrigido no Windows:** parava em "Extraindo o NDK" com `No such file or directory` e, na tentativa seguinte, com `CMAKE_C_COMPILER is not a full path to an existing compiler tool`. Um arquivo do NDK passava do limite de 260 caracteres do Windows com quase qualquer nome de usuário.
- **Se você viu esse erro:** atualize o launcher e clique em **Preparar núcleo Android** de novo. A pasta incompleta é refeita sozinha, sem baixar o NDK outra vez.
- Testado no Windows com esse limite ligado: extração do NDK, SDL2, runtime e backend Vulkan. O `libd2core.so` completo ainda não foi gerado com esta versão.
- Nada muda para quem joga no Windows nem no app Android, que continua o mesmo.

## Novidades da 1.0.59 (Windows e Android)

- **Versão europeia (BLES01939) voltou a compilar.** Na 1.0.58, preparar o jogo ou o núcleo Android dela parava no último passo com `undefined symbol: d2_menu_text_load`. As versões americana 1.40 e japonesa não tinham o problema.
- **Se você viu esse erro:** atualize o launcher e repita **Preparar versão europeia** ou **Preparar núcleo Android**.
- Nada muda para quem já joga sem erro.

## Novidades da 1.0.58 (Windows)

- **Jogo em português do Brasil:** agora com a história inteira (episódios, finais, pós-jogo e personagens convidados), conversas da base, guias, tutoriais e falas de batalha, além dos menus e das descrições de itens, golpes, personagens e pautas da Assembleia.
- **Como ligar:** **Vídeo → Idioma do jogo → Português do Brasil**. Vem desligado e vale para as versões americana e europeia. A tradução é feita sobre a sua cópia, em arquivos separados: a ISO ou a pasta do jogo não muda.
- **Continuam no original, de propósito:** nomes de itens, golpes, magias, classes e Evilities, os bordões e o "dood" dos Prinnies. As vozes também.
- **Ainda em inglês:** textos que são imagem, como os botões do título, os ícones do menu e a narração da abertura. Em saves antigos, o título do episódio aparece em inglês.
- **Para quem já joga:** não precisa escolher arquivos de novo. No primeiro **Jogar**, o launcher recompila uma parte do jogo. Os saves continuam onde estão.
- Testado no PC na versão americana: menus, conversas da base, seleção de mapas, comandos de batalha e tutoriais. A tradução ainda não foi testada no jogo nas lojas, na Assembleia, no fim da batalha, ao salvar nem na versão europeia. Achou um erro de texto? Abra uma *issue* com uma captura de tela.
- **Android:** nada muda nesta versão; a tradução ainda é só do Windows.

## Novidades da 1.0.57 (Windows e Android)

- **Falas mudas corrigidas:** quase todas as falas com menos de uns 8 segundos ficavam sem som, em todas as versões até a 1.0.56. Só as longas tocavam, como partes da narração. Agora as curtas também tocam.
- **No Windows:** não precisa escolher arquivos de novo. No primeiro **Jogar**, o launcher compila o jogo outra vez (alguns minutos). Os saves continuam onde estão.
- **No Android:** o app é o mesmo. Para ter a correção, gere o `libd2core.so` de novo em **Arquivos e suporte → Preparar núcleo Android** e escolha o arquivo novo no app.
- **Jogo em português do Brasil (prévia, só no Windows):** os diálogos dos Episódios 1 a 4 já podem ser lidos em português. Vem desligado; ligue em **Vídeo → Idioma do jogo**. Menus, itens e o resto da história ainda aparecem em inglês.
- Testado no PC na versão americana: narração, primeira cena e a tradução. As falas ainda não foram testadas na versão europeia, na japonesa nem no Android. A tradução ainda não foi testada na europeia, em batalha nem com saves.

## Novidades da 1.0.56 (Windows)

- **Launcher com visual novo:** efeito de vidro, tema **claro e escuro** (segue o Windows até você escolher), menu lateral com ícones e páginas mais organizadas.
- **Vídeo de abertura no Windows:** a abertura do jogo agora toca, com som, usando o decodificador do próprio Windows. **START** pula, e dá para desligar na aba Vídeo. Nas edições N do Windows sem o Media Feature Pack ela é pulada, como antes. No Android continua pulada.
- **Aba Novidades e aviso de atualização:** o launcher mostra o que mudou e avisa quando há versão nova. A instalação continua manual.
- **SDK v0.20:** o ps3recomp foi da v0.15 para a **v0.20.0**, com as adaptações do Disgaea D2 mantidas. Quem já preparou o jogo **não escolhe arquivos de novo**: no primeiro **Jogar**, o launcher compila outra vez a partir da sua preparação (alguns minutos). Os saves continuam onde estão.
- **Primeira preparação mais rápida:** usa mais núcleos do processador.
- **Preparação corrigida em pastas longas:** quem tinha nome de usuário do Windows ou pasta com nome longo via "No such file or directory" logo no começo.
- **Sem janelas pretas durante a compilação.** Fechar uma delas interrompia a preparação.
- **Troféus preservados ao preparar de novo**, e botão **Liberar espaço** (Arquivos e suporte) para apagar builds antigas que nenhum perfil usa. Os saves não são tocados.
- **Launcher em espanhol**, e textos que apareciam em português para quem usa inglês foram traduzidos.
- Testado no PC nas versões americana e europeia: preparar do zero, vídeo de abertura, salvar, sobrescrever, carregar e voltar ao título. A batalha foi testada na americana.

### Próximo projeto: Disgaea 3

- Depois destas atualizações, começa o trabalho em **Disgaea 3: Absence of Detention** (PS Vita, PCSB00098). Ainda não há data nem versão para testar.

## Novidades da 1.0.55 (Windows)

- **SDK atualizado:** o ps3recomp passou da base de setembro para a **v0.13.0 e além** (base `0fe7dbf5`), com todas as adaptações do Disgaea D2 mantidas. Traz correções do projeto original no PPU, SPU, GCM/RSX, sistema de arquivos e codecs.
- **Atualização automática ao jogar:** quem já preparou o jogo **não precisa preparar de novo nem escolher arquivos**. No primeiro **Jogar** depois de atualizar, o launcher gera e compila o jogo de novo a partir da sua preparação (alguns minutos) e copia os troféus. Os saves continuam onde estão.
- **Preparação mais robusta:** a conferência do SDK usa um git isolado em todos os passos (sem depender da configuração do git do PC) e mostra o erro no log se algo falhar.
- Testado no PC nas versões europeia e americana: carregar saves feitos na 1.0.54, salvar/sobrescrever, voltar ao título e batalha.

## Versões do jogo e plataformas

| Versão do jogo | Windows | Android |
|---|---|---|
| **EUA** BLUS31313 1.40 | Funciona (base do projeto desde a 1.0) | Ainda não testada no aparelho |
| **Europa** BLES01939 1.00 | Funciona (testada até a 1.0.61; menus novos e mouse ainda não testados no jogo) | Funciona (testada no AYN Odin 2 Portal, do título às batalhas) |
| **Japão** BLJS10206 1.30 | Suporte contribuído por DesertDoggy; testado até o primeiro mapa, o resto da campanha não foi validado | Compila pelo launcher, ainda não testada no aparelho |

## Windows

- Launcher em vidro com tema claro e escuro, perfis separados para **EUA, Europa e Japão** (**Arquivos e suporte**), saves e slots, cheats, filtros de imagem e FSR.
- **Instalação:** baixe `DisgaeaD2Launcher-Setup-Windows-x64.exe` (ou o ZIP portátil / o `.exe` avulso), abra o launcher e escolha **a sua** ISO ou pasta do jogo. A primeira preparação compila o jogo no seu PC (precisa de internet e pode demorar).
- **Atualizar a partir da 1.0.x:** feche o jogo, execute o instalador por cima. Saves e configurações ficam em `%LOCALAPPDATA%\DisgaeaD2Recomp-Graphics-Preview`.
- Versão europeia: escolha a pasta do jogo (PS3_GAME) ou a ISO e o EBOOT.elf descriptografado. Versão japonesa: pasta do disco e as três atualizações (1.10, 1.20 e 1.30).

## Android

![Batalha a 60 fps](https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/03146694be21e4c2a3b1980aa553e72b33c69688/docs/images/android/08-batalha-60fps.jpg)

- App para **ARM64 com Vulkan**, testado no **AYN Odin 2 Portal** (Adreno 740), normalmente entre 30 e 60 fps. Idiomas do app: **English (padrão), Português, 日本語 e Español**, escolhidos na tela inicial.
- **Como instalar:** (1) no launcher do Windows, em **Arquivos e suporte → Preparar núcleo Android**, gere o `.zip` a partir do **seu** jogo (baixa o NDK na primeira vez); (2) instale o APK `Disgaea D2-Android-0.10.3.apk`; (3) copie para **Download** no aparelho o `.zip` e a sua ISO descriptografada ou a pasta do jogo; (4) no app, **Escolher núcleo** com o `.zip` e **Escolher jogo** com a ISO ou a pasta; (5) quando aparecer **Jogo: pronto**, **JOGAR**.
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

# Disgaea D2 Recomp 1.0.63 — Windows and Android

Official release of the community project that runs a recompiled **Disgaea D2: A Brighter Darkness (PS3)** on **Windows** (DirectX 12) **and Android** (Vulkan). It is an **addition** to what already exists: everything in [1.0.0](RELEASE-1.0.0.md) and [1.0.2](RELEASE-1.0.2.md) still applies, and the launcher updates over your current install keeping saves and settings.

> **Work in progress.** We keep improving the game, the launcher and the Android app. **Any help is welcome**: testing on other devices and game versions, bug reports (with logs), screenshots, translations and code. Open an issue or a pull request in this repository.

**No game files, updates, firmware, keys, saves or compiled game code are distributed.** You need your own copy of the game. Independent project, not affiliated with the rights holders.

## Pictures of 1.0.63

<table>
<tr><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/cefd03080a3f3d147a67cb179a2933f9e8ef006b/docs/images/1.0.63/android-home.jpg" width="420"><br><sub>App 0.10.3: Choose game (ISO or folder)</sub></td><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/cefd03080a3f3d147a67cb179a2933f9e8ef006b/docs/images/1.0.63/android-60fps.jpg" width="420"><br><sub>European version at 60 fps on the AYN Odin 2 Portal</sub></td></tr>
</table>

## What's new in 1.0.63 (Android)

- **Blue screen fixed:** Android cores built by launchers 1.0.56 to 1.0.62 ran with sound but **no picture**. **If yours is one of them, build it again** with **Prepare Android core**; the NDK is not downloaded again.
- **Choose game in the app, from an ISO or a folder:** leave your decrypted ISO or game folder in **Download** and choose it in the app, which copies everything to the right place. Copying over USB to `Android/data`, as the guide said, fails on devices where Android does not let the app read that folder ("EBOOT.elf not found").
- **One file from the launcher:** **Prepare Android core** now also makes a `.zip` with the core, `EBOOT.elf` and the game's update. In the app, use **Choose core** with that `.zip`. It is made from your copy of the game: do not share it.
- **Install app 0.10.3** over the current one, without uninstalling, to keep your saves. The game and the core you already had in the app stay there.
- The app's log now shows the reason when the picture does not start; that part used to be lost.
- Tested on an AYN Odin 2 Portal with the European version: core built on Windows, game chosen from a folder and running with a picture. Not tested on a device yet: choosing an ISO (only tested on a PC, with test ISOs) and the US and Japanese versions.
- **Windows:** the game does not change in this version. The launcher may compile it again on the first **Play** (a few minutes); saves stay where they are.

## What's new in 1.0.62 (Windows and Android core)

- **Platinum for those who already have everything:** if you have already earned the 55 trophies it requires, the platinum arrives by itself when you start the game.
- **Choose the target with a click:** when attacking, click the enemy on the map. Clicking its name in the list still works.
- **Character list with the mouse:** it did not follow the pointer in 1.0.61. Fixed.
- **European version (BLES01939):** it now has the options inside the game (menu → **Settings** → **□ Display and Controls**) and the mouse in menus and on the map, like the US one.
- **Japanese version (BLJS10206 1.30), experimental:** while compiling, the launcher looks for these menus in your executable. If it finds them all they are turned on; if not, the game stays as before, with **F1**. I don't have this version to test: if you play it, open an *issue* saying what you got and attach the log.
- **If you already play:** you don't pick any files again. On the first **Play**, the launcher compiles the game once more (a few minutes). Saves stay where they are.
- Tested on PC with the US version: mouse in menus, options inside the game and attacking by clicking the enemy on the map. That test showed two defects: the character list did not follow the mouse and, with one enemy behind another, the click could choose the one in front. Both were fixed afterwards and only checked in tests outside the game.
- Not tested in the game yet: the new menus and the mouse on the European version (it compiles and passes the tests outside the game), the platinum for those who already had the 55 trophies, and the Japanese version.

**Android:**

- **Prepare Android core fixed:** in 1.0.61 it stopped with `UnicodeDecodeError: 'utf-8' codec can't decode byte 0x97`, right after building SDL2.
- **If you saw this error:** update the launcher and click **Prepare Android core** again. The NDK is not downloaded again.
- **Platinum:** it works on Android too; to get it, build `libd2core.so` again.
- The US `libd2core.so` was fully built with this fix, on a Linux computer and with the code in the format Windows writes. It has not been built on Windows or tested on a device yet. The app is the same.

## Pictures of 1.0.62

<table>
<tr><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/bbdd68473eba5f4075b7886b0be7a8826ac02b85/docs/images/1.0.62/alvo-no-mapa.jpg" width="420"><br><sub>Choosing the target: click the enemy on the map</sub></td><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/bbdd68473eba5f4075b7886b0be7a8826ac02b85/docs/images/1.0.62/alvo-dois-inimigos.jpg" width="420"><br><sub>With more than one target, use the map or the list</sub></td></tr>
</table>

## Pictures of 1.0.61

<table>
<tr><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/ac7c58845bf15ee89bc6dcb933a6a6ffc6039630/docs/images/1.0.61/opcoes-tela.jpg" width="420"><br><sub>Options inside the game: Display</sub></td><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/ac7c58845bf15ee89bc6dcb933a6a6ffc6039630/docs/images/1.0.61/opcoes-controles.jpg" width="420"><br><sub>Controls: keys, mouse and icons</sub></td></tr>
<tr><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/ac7c58845bf15ee89bc6dcb933a6a6ffc6039630/docs/images/1.0.61/batalha-comandos.jpg" width="420"><br><sub>Battle commands with the mouse</sub></td><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/ac7c58845bf15ee89bc6dcb933a6a6ffc6039630/docs/images/1.0.61/batalha-personagens.jpg" width="420"><br><sub>Choosing characters with the mouse</sub></td></tr>
<tr><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/ac7c58845bf15ee89bc6dcb933a6a6ffc6039630/docs/images/1.0.61/opcoes-trofeus.jpg" width="420"><br><sub>Trophies inside the game</sub></td><td align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/ac7c58845bf15ee89bc6dcb933a6a6ffc6039630/docs/images/1.0.61/launcher-trofeus.png" width="420"><br><sub>Trophies tab in the launcher</sub></td></tr>
</table>

<sub>The pictures use the optional Brazilian Portuguese translation; the options are also in English.</sub>

## What's new in 1.0.61 (Windows and Android core)

**On the US version (BLUS31313 1.40):**

- **Options inside the game:** menu → **Settings** → **□ Display and Controls**. There are seven pages: Display, Image, Controls, System, Cheats, Character and Trophies. **F1** is no longer needed.
- **Mouse in game:** point, click to confirm and right-click to go back. On the battle map a click takes the cursor to that square, the wheel zooms, and dragging sideways with the right button turns the camera a quarter turn. The arrow replaces the hand, which returns when you use the keyboard or a controller. To choose the target of an attack, click its name in the list on the right; clicking the enemy on the map does not work yet.
- **Button icons:** they show the device in use (PlayStation, Xbox or your own keys), or always the one you choose.

**On every version:**

- **Trophies tab in the launcher:** names, icons, bronze/silver/gold and the progress to platinum. The data comes from your copy of the game.
- **Platinum:** it is now awarded when you earn the last of the 55 trophies it requires. If you already had all 55 before this version you don't get it right away yet; we will fix that.
- **New FPS counter:** simple or detailed, in any corner of the screen.
- **If you already play:** you don't pick any files again. On the first **Play**, the launcher compiles the game once more (a few minutes). Saves stay where they are.
- **Europe and Japan:** the options stay in the **F1** panel. The new menus and the mouse come to these versions later.
- Tested on PC with the US version: options, mouse in menus and on the map, camera, Trophies tab, **Restart Now** and one battle turn with the mouse only (move, attack and execute). On the European version: starting, loading a save and entering the map. Special skills with the mouse have not been tested yet. The Japanese version has not been built or tested with this release.

**Android (US version):**

- **Prepare Android core** stopped at `d2_ppu_recomp_003.cpp` with `clang frontend command failed` (`Exception Code: 0xC0000005`). The Android compiler crashed on a single function of the game, which is now compiled another way. It only runs at start, so performance does not change.
- **If you saw this error:** update the launcher and click **Prepare Android core** again. The NDK is not downloaded again.
- The complete US and European `libd2core.so` were built with this version, but they have not been tested on a device yet. The app is the same.

## What's new in 1.0.60 (Android core)

- **Prepare Android core fixed on Windows:** it stopped while extracting the NDK with `No such file or directory` and, on the next try, with `CMAKE_C_COMPILER is not a full path to an existing compiler tool`. One NDK file crossed the Windows 260-character path limit under almost any user name.
- **If you saw this error:** update the launcher and click **Prepare Android core** again. The incomplete folder is redone by itself, without downloading the NDK again.
- Tested on Windows with that limit on: NDK extraction, SDL2, runtime and Vulkan backend. The complete `libd2core.so` has not been built with this version yet.
- Nothing changes if you play on Windows, and the Android app is the same.

## What's new in 1.0.59 (Windows and Android)

- **The European version (BLES01939) builds again.** In 1.0.58, preparing the game or its Android core stopped at the last step with `undefined symbol: d2_menu_text_load`. The American 1.40 and Japanese versions were not affected.
- **If you saw this error:** update the launcher and prepare the European version or the Android core again.
- Nothing changes if your game already runs without errors.

## What's new in 1.0.58 (Windows)

- **Game in Brazilian Portuguese:** now with the whole story (episodes, endings, post-game and guest characters), base conversations, guides, tutorials and battle lines, plus the menus and the descriptions of items, skills, characters and Assembly bills.
- **How to turn it on:** in the Video tab, set the game language to Português do Brasil. It is off by default and works with the US and European versions. It is applied to separate files made from your copy: your ISO or game folder is not changed.
- **Kept in the original on purpose:** names of items, skills, spells, classes and Evilities, the catchphrases and the Prinnies' "dood". The voices too.
- **Still in English:** text that is part of an image, such as the title buttons, the menu icons and the opening narration. Older saves show the episode title in English.
- **If you already play:** you don't pick any files again. On the first **Play**, the launcher recompiles part of the game. Saves stay where they are.
- Tested on PC with the US version: menus, base conversations, map selection, battle commands and tutorials. The translation has not been tested in game yet in the shops, in the Assembly, at the end of a battle, when saving or on the European version. Found a text error? Open an issue with a screenshot.
- **Android:** nothing changes in this version; the translation is Windows only.

## What's new in 1.0.57 (Windows and Android)

- **Silent voice lines fixed:** almost every line shorter than about 8 seconds had no sound, in every version up to 1.0.56. Only the long ones played, such as parts of the narration. The short ones now play too.
- **On Windows:** you don't pick any files again. On the first **Play**, the launcher compiles the game once more (a few minutes). Saves stay where they are.
- **On Android:** the app is the same. To get the fix, build `libd2core.so` again with **Files and support → Prepare Android core** and pick the new file in the app.
- **Game in Brazilian Portuguese (preview, Windows only):** the dialogue of Episodes 1 to 4 can be read in Portuguese. It is off by default; turn it on in the Video tab. Menus, items and the rest of the story are still in English.
- Tested on PC with the US version: narration, first scene and the translation. The voices have not been tested yet on the European or Japanese versions, or on Android. The translation has not been tested on the European version, in battle or with saves.

## What's new in 1.0.56 (Windows)

- **New launcher look:** glass effect, **light and dark** themes (follows Windows until you choose), sidebar with icons and tidier pages.
- **Opening movie on Windows:** the game's opening now plays, with sound, using the decoder built into Windows. **START** skips it, and it can be turned off in the Video tab. On Windows N editions without the Media Feature Pack it is skipped as before. It is still skipped on Android.
- **News tab and update notice:** the launcher shows what changed and tells you when a new version is out. Installing is still manual.
- **SDK v0.20:** ps3recomp moved from v0.15 to **v0.20.0**, keeping the Disgaea D2 adaptations. If your game is already prepared you **don't pick any files again**: on the first **Play**, the launcher compiles it once more from your preparation (a few minutes). Saves stay where they are.
- **Faster first preparation:** it uses more processor cores.
- **Preparation fixed for long folders:** a long Windows user name or folder name used to stop it right away with "No such file or directory".
- **No more black windows while compiling.** Closing one of them used to stop the preparation.
- **Trophies are kept when you prepare again**, and a **Free up space** button (Files and support) removes old builds no profile uses. Saves are not touched.
- **Launcher in Spanish**, and texts that showed in Portuguese for English players are now translated.
- Tested on PC with the US and European versions: preparing from scratch, opening movie, saving, overwriting, loading and returning to title. A battle was tested on the US version.

### Next project: Disgaea 3

- After these updates, work starts on **Disgaea 3: Absence of Detention** (PS Vita, PCSB00098). There is no date or test build yet.

## What's new in 1.0.55 (Windows)

- **Updated SDK:** ps3recomp moved from the September base to **v0.13.0 and later** (base `0fe7dbf5`), keeping every Disgaea D2 adaptation. Brings upstream fixes in PPU, SPU, GCM/RSX, filesystem and codecs.
- **Automatic update on Play:** already prepared games **don't need to be prepared again or pick any files**. On the first **Play** after updating, the launcher regenerates and compiles the game from your existing preparation (a few minutes) and carries the trophies over. Saves stay where they are.
- **Sturdier preparation:** the SDK check uses an isolated git in every step (independent from the PC's git settings) and logs git's error if anything fails.
- Tested on PC with the European and US versions: loading saves made on 1.0.54, saving/overwriting, returning to title and a battle.

## Game versions and platforms

| Game version | Windows | Android |
|---|---|---|
| **US** BLUS31313 1.40 | Works (the project's base since 1.0) | Not tested on a device yet |
| **Europe** BLES01939 1.00 | Works (tested up to 1.0.61; new menus and mouse not tested in the game yet) | Works (tested on the AYN Odin 2 Portal, title screen to battles) |
| **Japan** BLJS10206 1.30 | Contributed by DesertDoggy; tested up to the first map, the rest of the campaign is not validated | Builds through the launcher, not tested on a device yet |

## Windows

Run `DisgaeaD2Launcher-Setup-Windows-x64.exe` (or use the portable ZIP / single `.exe`), open the launcher and pick **your** ISO or game folder; the first preparation builds the game on your PC (internet required, can take a while). The launcher keeps separate US, European and Japanese profiles under **Files and support**.

## Android

ARM64 + Vulkan, tested on the AYN Odin 2 Portal. App languages: **English (default), Português, 日本語, Español**, chosen on the home screen. Steps: build the core `.zip` from your own game with the Windows launcher (**Files and support → Prepare Android core**), install `Disgaea D2-Android-0.10.3.apk`, copy that `.zip` and your decrypted ISO or game folder to **Download** on the device, then in the app use **Choose core** (the `.zip`), **Choose game** (the ISO or the folder) and press **PLAY**. Includes an in-game menu (L3 + R3), on-screen controls, save slots, cheats, and PlayStation-style trophy banners.

## Known limitations

Android is validated on one device and on the European version only; the US and Japanese versions on Android may have problems. The Android core built with SDK v0.20 has not been tested on a device yet. The Japanese version was tested only up to the first map. Trophy names are shown in English on Android.

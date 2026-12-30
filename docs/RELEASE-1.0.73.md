# Disgaea D2 Recomp 1.0.73 — Windows e Android

**Nenhum arquivo do jogo, atualização, firmware, chave, save ou código compilado do jogo é distribuído.** Você precisa da sua própria cópia do jogo. Projeto independente, sem vínculo com os detentores dos direitos.

## Imagens da 1.0.73

<p align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/04d688bf8712c3611815eef261c5c7208ce8eb52/docs/images/1.0.73/poco-fps.png" width="720"><br><sub>FPS num POCO X6 Pro, antes e depois das correções do app 1.0.5</sub></p>

## Novidades da 1.0.73

### Android

App **1.0.6** (código 34). Instale por cima: o jogo, o save e o programa já montado continuam valendo, sem montar de novo.

- **Vídeo de abertura desligado (novo na 1.0.6):** em alguns celulares a tela ficava preta, só com o som. O jogo agora vai direto, também para quem já usava o app. Para ver o vídeo, use **Vídeo de abertura** nas opções.

Também inclui as novidades da 1.0.5:

- **Bem mais rápido no celular:** o modo de imagem HD fazia cinco vezes mais trabalho que o necessário, e o processador e a placa gráfica esperavam um pelo outro. Num POCO X6 Pro, o Hall foi de 24 para cerca de 59 FPS.
- **Menos engasgos:** um quadro atrasado não espera mais uma atualização extra da tela.
- **Proporção certa da imagem** em telas que não são 16:9.
- **O arquivo `env.txt` não é mais usado.** O app apaga o que ficou da versão anterior.
- **Modo Diagnóstico** (aba Sistema): grava no log um relatório de desempenho. Com ele ligado, **Testar Desempenho** compara cinco ajustes em 3 minutos.

**Joga no celular? Confira a bateria.** Para economizar energia, o celular costuma segurar o processador, e isso pode causar engasgos e queda de FPS. Desligue a economia de bateria e use o modo de desempenho do aparelho. O passo a passo por marca está no [README](https://github.com/LUUKASR1/disgaea-d2-recomp-windows#readme).

### Windows

**No Windows, esta versão sai só em ZIP.** Baixe `DisgaeaD2Launcher-1.0.73-Windows-x64.zip`, extraia a pasta inteira e abra `DisgaeaD2Launcher.exe`. Na nossa checagem, a Microsoft marcou o instalador como `Wacatac.B!ml`. Tudo indica falso positivo, mas ele fica de fora até isso se resolver. No VirusTotal, nenhum antivírus marcou o ZIP; o `DisgaeaD2Launcher.exe` de dentro dele foi marcado só pelo APEX, 1 de 74. Quem usou o instalador antes pode passar para o ZIP: o jogo preparado, os saves e as configurações são os mesmos.

- **Mesma aparência do app de Android:** barra lateral com o estado do jogo e o botão JOGAR, menus com os mesmos nomes e a arte do jogo na tela inicial inteira. A tela inicial agora mostra uma imagem só, com o que mudou em cada versão.
- **Barra de progresso:** downloads, importação de PKG, descriptografia da ISO, conversão e compilação mostram a porcentagem e quanto falta. Quando não dá para saber o total, a barra fica em movimento.
- **Instalação rápida:** selecione tudo de uma vez: ISO, pasta ou PKG do jogo, atualização, DLCs e, para ISO criptografada, a chave do seu disco (`.dkey`). O launcher reconhece cada arquivo e explica o que não serve.
- **Atualização baixada pelo launcher:** a atualização oficial do jogo pode vir direto do servidor da Sony, com conferência do arquivo. O jogo e as DLCs continuam vindo da sua cópia.
- **Tela cheia na resolução do Windows:** o jogo abre no tamanho da sua área de trabalho. F11 ou Alt+Enter troca para janela, e a escolha fica guardada.
- **Imagem mais nítida:** o jogo era desenhado em 1280 × 720 e esticado, o que borrava as letras. O modo Automático, novo padrão, amplia com o FSR 1 até o tamanho da tela.
- **Texturas em HD (opcional, desligadas):** em Configurações, escolha só as letras ou letras, menus e cenários. São feitas no seu PC, a partir da sua cópia. Os personagens continuam com a arte original.
- **Menos engasgos:** o jogo jogava fora texturas que usaria no quadro seguinte e as criava de novo. Agora guarda mais e descarta a mais antiga. Um quadro que ficava pronto logo depois da virada dos 60 Hz também não espera mais a virada seguinte.
- **Pré-carregamento:** os shaders e efeitos das partidas anteriores são preparados quando o jogo abre, fora da thread que desenha. Um efeito visto pela primeira vez ainda pode causar uma pausa curta.
- **Vídeo de abertura desligado:** em alguns computadores ele não aparecia direito. O jogo agora vai direto para a tela inicial, também para quem já usava o launcher. Para ver o vídeo, ligue **Tocar o vídeo de abertura** nas configurações.
- **Tela cheia fora de 16:9:** o jogo não some mais da barra de tarefas nem abre numa janela sem bordas no meio da tela.
- **Inglês e espanhol:** as mensagens da instalação e da preparação que ainda apareciam em português foram traduzidas.
- **Launcher em pasta comum:** ele deixou de ser um arquivo único empacotado e usa o Python oficial. No ZIP, extraia a pasta inteira.
- **Uma compilação nova:** no primeiro Jogar, o jogo é compilado de novo (alguns minutos). Os saves continuam onde estão.

**Sobre o antivírus:** o launcher é um programa novo e ainda sem assinatura digital, e alguns antivírus desconfiam disso. Já enviamos uma versão anterior dele à Microsoft como falso positivo. Baixe só por esta página e confira o `SHA256SUMS.txt`.

## O que foi testado

- **Android 1.0.6:** no RG477M, a instalação por cima da 1.0.5 manteve os saves e o jogo já montado, e o jogo abriu sem o vídeo. Foi um teste curto. Não testamos nos celulares em que a tela ficava preta.
- **Android 1.0.5:** no RG477M, a instalação por cima da 1.0.4 manteve os saves, e o jogo ficou em 60 FPS no Hall por cerca de 3 minutos, sem reiniciar o aparelho. A batalha foi testada só no POCO X6 Pro, com versões de teste anteriores, e teve quedas curtas para 50 a 57 FPS. A posição do toque em telas que não são 16:9 ainda não foi conferida num aparelho. Não testamos em aparelhos com Mali-G615 MC2.
- **Windows:** num PC com Windows 11, o jogo compilou, abriu em tela cheia e em janela, trocou com Alt+Tab e ficou perto de 60 FPS no Hall. Não testamos batalha nem som nesta versão. Num segundo teste curto, de cerca de 4 minutos, o jogo abriu em tela cheia a 2560 × 1440 e ainda tinha engasgos pequenos. A correção para eles, a dos 60 Hz, veio depois e só passou por testes automáticos: ainda não foi medida no jogo. O FSR 1 automático, as texturas em HD e a instalação rápida também só passaram por testes automáticos, sem os arquivos do jogo.

# Disgaea D2 Recomp 1.0.73 — Windows and Android

**No game files, updates, firmware, keys, saves or compiled game code are distributed.** You need your own copy of the game. Independent project, not affiliated with the rights holders.

## Images of 1.0.73

<p align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/04d688bf8712c3611815eef261c5c7208ce8eb52/docs/images/1.0.73/poco-fps.png" width="720"><br><sub>FPS on a POCO X6 Pro, before and after the fixes in app 1.0.5</sub></p>

## What's new in 1.0.73

### Android

App **1.0.6** (code 34). Install it over the old one: your game, your save and the game program you already built stay valid, with no new build.

- **Opening video off (new in 1.0.6):** on some phones the screen stayed black, with only the sound. The game now goes straight in, also for those who already used the app. To see the video, use **Opening video** in the options.

It also includes the news of 1.0.5:

- **Much faster on phones:** the HD image mode did five times more work than needed, and the processor and the graphics chip waited for each other. On a POCO X6 Pro, the hall went from 24 to about 59 FPS.
- **Less stutter:** a late frame no longer waits for an extra screen refresh.
- **Correct picture shape** on displays that are not 16:9.
- **The `env.txt` file is no longer used.** The app deletes the one left by the previous version.
- **Diagnostic Mode** (System tab): writes a performance report to the log. With it on, **Performance Test** compares five setups in 3 minutes.

**Playing on a phone? Check the battery mode.** To save power, phones often hold the processor back, which can cause stutter and frame drops. Turn battery saver off and use the phone's performance mode. The steps for each brand are in the [README](https://github.com/LUUKASR1/disgaea-d2-recomp-windows#readme).

### Windows

**On Windows, this version comes only as a ZIP.** Download `DisgaeaD2Launcher-1.0.73-Windows-x64.zip`, extract the whole folder and open `DisgaeaD2Launcher.exe`. In our check, Microsoft flagged the installer as `Wacatac.B!ml`. It looks like a false positive, but the installer stays out until that is settled. On VirusTotal, no antivirus flagged the ZIP; the `DisgaeaD2Launcher.exe` inside it was flagged only by APEX, 1 of 74. If you used the installer before, you can move to the ZIP: the prepared game, the saves and the settings are the same.

- **Same look as the Android app:** side bar with the state of the game and the PLAY button, menus with the same names, and the game's art over the whole home page. The home page now shows a single picture, with what changed in each version.
- **Progress bar:** downloads, PKG import, ISO decryption, conversion and compilation show the percentage and how much is left. When the total cannot be known, the bar keeps moving.
- **Quick install:** select everything at once: ISO, folder or PKG of the game, update, DLC and, for an encrypted ISO, the key of your disc (`.dkey`). The launcher recognizes each file and explains what cannot be used.
- **Update downloaded by the launcher:** the game's official update can come straight from Sony's server, and the file is checked. The game and the DLC still come from your own copy.
- **Full screen at the Windows resolution:** the game opens at the size of your desktop. F11 or Alt+Enter switches to a window, and the choice is remembered.
- **Sharper picture:** the game was drawn at 1280 × 720 and stretched, which blurred the letters. The Automatic mode, the new default, enlarges with FSR 1 up to the size of the screen.
- **HD textures (optional, off):** in Settings, choose only the letters, or letters, menus and scenery. They are made on your PC from your own copy. The characters keep the original art.
- **Less stutter:** the game threw away textures it needed in the next frame and created them again. It now keeps more of them and drops the oldest. A frame that was ready just after the 60 Hz tick also no longer waits for the next one.
- **Preloading:** the shaders and effects of earlier sessions are prepared when the game opens, away from the thread that draws. An effect seen for the first time can still cause a short pause.
- **Opening movie off:** on some computers it did not show properly. The game now goes straight to the title screen, also for those who already used the launcher. To see the movie, turn on **Play the opening movie** in the settings.
- **Full screen on displays that are not 16:9:** the game no longer leaves the taskbar or opens as a borderless window in the middle of the screen.
- **English and Spanish:** installation and preparation messages that still appeared in Portuguese were translated.
- **Launcher as a plain folder:** it is no longer a single packed file, and it uses the official Python. With the ZIP, extract the whole folder.
- **One new build:** on the first Play, the game is built again (a few minutes). Your saves stay where they are.

**About antivirus programs:** the launcher is a new program without a digital signature yet, and some antivirus engines distrust that. We reported an earlier build of it to Microsoft as a false positive. Download it only from this page and check `SHA256SUMS.txt`.

## What was tested

- **Android 1.0.6:** on the RG477M, installing over 1.0.5 kept the saves and the game already built, and the game opened without the video. It was a short test. Not tested on the phones where the screen stayed black.
- **Android 1.0.5:** on the RG477M, installing over 1.0.4 kept the saves, and the game held 60 FPS in the hall for about 3 minutes without restarting the device. Battle was tested only on the POCO X6 Pro, with earlier test builds, and had short drops to 50 to 57 FPS. The touch position on displays that are not 16:9 has not been checked on a device yet. Not tested on devices with a Mali-G615 MC2.
- **Windows:** on a Windows 11 PC, the game compiled, opened in full screen and in a window, switched with Alt+Tab and stayed near 60 FPS in the hall. Battle and sound were not tested in this version. In a second, short test of about 4 minutes, the game opened in full screen at 2560 × 1440 and still had small stutters. The fix for them, the 60 Hz one, came later and has only passed automated tests: it has not been measured in the game yet. Automatic FSR 1, HD textures and quick install have also only passed automated tests, without the game's files.

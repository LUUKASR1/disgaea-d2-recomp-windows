# Disgaea D2 Recomp 1.0.72 — Windows e Android

**Nenhum arquivo do jogo, atualização, firmware, chave, save ou código compilado do jogo é distribuído.** Você precisa da sua própria cópia do jogo. Projeto independente, sem vínculo com os detentores dos direitos.

## Novidades do Android 1.0.5

**O Windows continua na 1.0.72, com os mesmos arquivos.** Só o app do Android mudou. O APK 1.0.4 segue nesta página como `DisgaeaD2-Android-1.0.4-arm64.apk`.

<p align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/04d688bf8712c3611815eef261c5c7208ce8eb52/docs/images/1.0.73/poco-fps.png" width="720"><br><sub>FPS num POCO X6 Pro, antes e depois das correções do app 1.0.5</sub></p>

App **1.0.5** (código 33). Instale por cima: o jogo, o save e o programa já montado continuam valendo, sem montar de novo.

- **Bem mais rápido no celular:** o modo de imagem HD fazia cinco vezes mais trabalho que o necessário, e o processador e a placa gráfica esperavam um pelo outro. Num POCO X6 Pro, o Hall foi de 24 para cerca de 59 FPS.
- **Menos engasgos:** um quadro atrasado não espera mais uma atualização extra da tela.
- **Proporção certa da imagem** em telas que não são 16:9.
- **O arquivo `env.txt` não é mais usado.** O app apaga o que ficou da versão anterior.
- **Modo Diagnóstico** (aba Sistema): grava no log um relatório de desempenho. Com ele ligado, **Testar Desempenho** compara cinco ajustes em 3 minutos.

**Joga no celular? Confira a bateria.** Para economizar energia, o celular costuma segurar o processador, e isso pode causar engasgos e queda de FPS. Desligue a economia de bateria e use o modo de desempenho do aparelho. O passo a passo por marca está no [README](https://github.com/LUUKASR1/disgaea-d2-recomp-windows#readme).

Testado: no RG477M, a instalação por cima da 1.0.4 manteve os saves, e o jogo ficou em 60 FPS no Hall por cerca de 3 minutos, sem reiniciar o aparelho. A batalha foi testada só no POCO X6 Pro, com versões de teste anteriores, e teve quedas curtas para 50 a 57 FPS. O app final muda em relação ao testado no RG477M apenas no texto das novidades. A posição do toque em telas que não são 16:9 ainda não foi conferida num aparelho. Não testamos em aparelhos com Mali-G615 MC2.

## Imagens da 1.0.72

<p align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/1c20f5c7977a6c4f0a3cdd75ea231a78a13fd653/docs/images/1.0.72/mixer-test.png" width="720"><br><sub>Teste do misturador de som, antes e depois</sub></p>

## Novidades da 1.0.72

### Windows e Android

- **O som não para mais no meio do jogo:** em aparelhos mais lentos ou ocupados, a música e os efeitos podiam sumir, por exemplo numa batalha, e só voltavam ao fechar e abrir o jogo. Com o som travado, o jogo também podia ficar mais lento.

### Windows

- No primeiro **Jogar**, o jogo é compilado de novo (alguns minutos). Os saves continuam onde estão.

### Android

App **1.0.4** (código 32), já incluído na 1.0.5. Instale por cima: o jogo, o save e o programa já montado continuam valendo, sem montar de novo.

Testado: a troca entre as threads do som foi repetida milhares de vezes com interrupções provocadas, no Windows e no Linux. Antes, o som parava em todas as rodadas; agora, em nenhuma. No RG477M, numa sessão curta com o app 1.0.4, a falha ia acontecer 3 vezes e a correção segurou as três. No celular onde o problema apareceu, uma sessão de mais de 12 minutos, com batalha, não mostrou sinal de som parado no log enviado (parte dele veio resumida).

# Disgaea D2 Recomp 1.0.72 — Windows and Android

**No game files, updates, firmware, keys, saves or compiled game code are distributed.** You need your own copy of the game. Independent project, not affiliated with the rights holders.

## What's new in Android 1.0.5

**Windows stays at 1.0.72, with the same files.** Only the Android app changed. APK 1.0.4 is still on this page as `DisgaeaD2-Android-1.0.4-arm64.apk`.

<p align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/04d688bf8712c3611815eef261c5c7208ce8eb52/docs/images/1.0.73/poco-fps.png" width="720"><br><sub>FPS on a POCO X6 Pro, before and after the fixes in app 1.0.5</sub></p>

App **1.0.5** (code 33). Install it over the old one: your game, your save and the game program you already built stay valid, with no new build.

- **Much faster on phones:** the HD image mode did five times more work than needed, and the processor and the graphics chip waited for each other. On a POCO X6 Pro, the hall went from 24 to about 59 FPS.
- **Less stutter:** a late frame no longer waits for an extra screen refresh.
- **Correct picture shape** on displays that are not 16:9.
- **The `env.txt` file is no longer used.** The app deletes the one left by the previous version.
- **Diagnostic Mode** (System tab): writes a performance report to the log. With it on, **Performance Test** compares five setups in 3 minutes.

**Playing on a phone? Check the battery mode.** To save power, phones often hold the processor back, which can cause stutter and frame drops. Turn battery saver off and use the phone's performance mode. The steps for each brand are in the [README](https://github.com/LUUKASR1/disgaea-d2-recomp-windows#readme).

Tested: on the RG477M, installing over 1.0.4 kept the saves, and the game held 60 FPS in the hall for about 3 minutes without restarting the device. Battle was tested only on the POCO X6 Pro, with earlier test builds, and had short drops to 50 to 57 FPS. The final app differs from the one tested on the RG477M only in the news text. The touch position on displays that are not 16:9 has not been checked on a device yet. Not tested on devices with a Mali-G615 MC2.

## Images of 1.0.72

<p align="center"><img src="https://raw.githubusercontent.com/LUUKASR1/disgaea-d2-recomp-windows/1c20f5c7977a6c4f0a3cdd75ea231a78a13fd653/docs/images/1.0.72/mixer-test.png" width="720"><br><sub>Sound mixer test, before and after</sub></p>

## What's new in 1.0.72

### Windows and Android

- **The sound no longer stops during the game:** on slower or busy devices, the music and the effects could disappear, for example in a battle, and only came back after closing and opening the game. With the sound stuck, the game could also get slower.

### Windows

- On the first **Play**, the game is built again (a few minutes). Your saves stay where they are.

### Android

App **1.0.4** (code 32), already part of 1.0.5. Install it over the old one: your game, your save and the game program you already built stay valid, with no new build.

Tested: the hand-over between the sound threads was repeated thousands of times with forced interruptions, on Windows and Linux. Before, the sound stopped in every run; now, in none. On the RG477M, in a short session with app 1.0.4, the fault was about to happen 3 times and the fix caught all three. On the phone where the problem appeared, a session of more than 12 minutes, with a battle, showed no sign of the sound stopping in the log we received (part of it was shortened).

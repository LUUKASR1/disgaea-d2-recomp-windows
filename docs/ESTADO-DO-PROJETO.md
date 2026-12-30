# Estado do projeto

Resumo para retomar o trabalho sem refazer nada. Atualize ao publicar uma versão. Última atualização: 30/12/2026.

**Versão oficial:** 1.0.74 no Windows (só em ZIP) e app Android 1.0.7, na mesma página (v1.0.74). O instalador está fora desde a 1.0.73: a Microsoft marcou o daquela versão como Wacatac.B!ml no VirusTotal. O dono preferiu não enviar esse arquivo à Microsoft. **Desenvolvimento:** branch `eu-preview`. **Página inicial:** README da branch `main`.

`docs/RETOMADA.md` é o registro de uma pausa de outubro de 2026, só histórico.

## Regras do dono do projeto

- Responder em português, direto ao ponto, sem repetir.
- Gastar pouco: testar só o que mudou, uma vez; juntar correções num único launcher de teste; juntar mudanças em menos versões. Erro que impede alguém de jogar sai logo.
- Testes e prints em **inglês**, no jogo e no launcher. Português só quando a mudança for na tradução.
- Toda versão publicada leva imagens nas notas.
- Publicar só com um "sim" explícito.
- Antes de colocar ou trocar um arquivo no PC dele, dizer nome, origem e tamanho e pedir o "sim". Não mexer nos saves nem nas pastas de outros projetos.
- Nunca distribuir arquivos, textos, artes ou código compilado do jogo. Prints com o visual original.
- Tradução PT-BR: traduzir falas, guias, descrições e menus. Manter no original itens, golpes, magias, classes, Evilities, bordões e o "dood".
- As notas dizem o que foi testado e o que não foi.

## O que ainda não foi testado

- **Europa (BLES01939):** opções dentro do jogo e mouse. Compila e passa nos testes fora do jogo. **É o próximo teste.**
- **EUA (BLUS31313 1.40):** na 1.0.62, a lista de personagens seguindo o mouse e o clique com um inimigo atrás do outro; golpes especiais com o mouse.
- **Platina** para quem já tinha os 55 troféus: testada só com o módulo de troféus.
- **Japão (BLJS10206 1.30):** menus novos. Depende de um jogador com essa versão.
- **Android:** a europeia roda com imagem no AYN Odin 2 Portal (núcleo da 1.0.63, SDK v0.20). Os núcleos das versões 1.0.56 a 1.0.62 rodam sem imagem. Falta num aparelho: jogo por ISO, versão americana e japonesa.
- **PT-BR:** lojas, Assembleia, fim de batalha, ao salvar e na versão europeia.

- **1.0.70, no Windows:** testada com i5-10400F e GTX 1660 (Hall de 45 para 60 FPS). Falta uma sessão longa com PPU_VM_INLINE e o frame-times.log.

- **1.0.71 / Android 1.0.3:** no RG477M, 10 partidas seguidas sem reiniciar (antes: kernel_panic do driver da MediaTek). Falta: Odin 2 Portal, outros aparelhos MediaTek, instalar uma DLC de verdade pela tela nova, e o ícone do jogo na barra de tarefas de um PC.
- **Android 1.0.5:** RG477M (Hall em 60 FPS, sem reiniciar, saves mantidos) e POCO X6 Pro (versões de teste). Falta: batalha no RG477M, toque fora de 16:9, Mali-G615 MC2 (Motorola) e o POCO com o modo de desempenho do sistema. O dono preferiu deixar os testes em celulares com os usuários; o README explica o modo da bateria.
- **1.0.73, no Windows:** falta medir no jogo a correção dos 60 Hz, e testar batalha, som, FSR 1 automático, texturas em HD e instalação rápida com arquivos de verdade.
- **Android 1.0.6:** RG477M (por cima do 1.0.5: saves e jogo montado mantidos, vídeo pulado; teste curto). Falta: celulares em que o vídeo ficava preto (issue #61) e montar o jogo do zero com o importador de PKG novo.
- **1.0.74, no Windows:** botão de sair e cartão dos troféus testados na tela de título (versão americana, janela, teclado). Falta: tela cheia, menus em português, controle, mouse, durante uma partida e sair no meio da gravação de um save.
- **Android 1.0.7:** RG477M (por cima do 1.0.6: save, opções e jogo montado mantidos, título a 60 FPS sem o vídeo). Falta: usar Restaurar Padrões no aparelho.
- **Chaves do jogo no Android:** se as ferramentas do APK mudarem, a chave publicada antes vai em game_keys, em android/release-apk.json. A montagem falha se faltar.
- **Lançar só o Android:** `official-release-eu-preview.yml` com publish, official e android_release. Troca o APK da versão estável atual e deixa o Windows igual. O texto sai de docs/RELEASE-<versão do Windows>.md, e android/novidades.json também precisa ir para a `main` (é lá que o app procura).
- **1.0.72 / Android 1.0.4 (som que parava de vez):** no RG477M a correção segurou a falha 3 vezes numa sessão curta; num Motorola com Mali-G615 MC2, onde o problema apareceu, mais de 12 minutos sem sinal dela. Falta: jogar no Windows com a correção (lá só o teste das travas rodou, em `sdk-windows.yml`) e medir os FPS desse Motorola em batalha (46 no 1.0.2, com o som já parado).

## APK do Android

O APK completo sai do job `full-apk` de `android-port.yml`, sem depender do PC do dono. Teste esse arquivo num aparelho e fixe em `android/release-apk.json` o número da execução (`from_run`) e o hash; a publicação oficial usa exatamente ele. O compilador do aparelho vem do APK indicado em `toolkit`.

## Próximos passos

1. Testar a europeia e corrigir o que aparecer.
2. Golpes especiais com o mouse e menus em grade.
3. Fonte em alta resolução.
4. Integração com o RecompLauncher (por último neste jogo).
5. Disgaea 3: Absence of Detention (PS Vita, PCSB00098).

Pendente de avaliação: pull request #7 (Steam Deck/Proton, 16:10 e desempenho).

## Onde fica cada coisa

| Assunto | Arquivo |
|---|---|
| Opções dentro do jogo e escolha de alvo | `port/src/d2_native_options.cpp` |
| Endereços das funções por versão | `port/src/d2_ui_map.h` |
| Busca das funções na versão japonesa | `port/src/d2_ui_find.py`, `port/src/d2_ui_140.json` |
| Mouse nos menus | `port/d2_mouse.h` |
| Mouse no mapa e alvo mais próximo | `port/src/d2_tile_pick.h` |
| Janela, entrada e painel F1 | `port/d2_d3d12_options.inc` |
| Troféus e platina | `port/src/d2_trophy_lock.cpp` |
| Núcleo Android | `tools/build_android_core.py` |
| Cópia do jogo no app Android | `android/app/src/main/java/org/disgaead2/port/GameImport.java` |
| Tradução | `windows/translations/pt-BR/` |

## Testar

- Testes do launcher e nativos: `python -m unittest discover -s windows -p "test_*.py"` (no Linux, com `xvfb-run -a`).
- Shaders do Android: `python tools/check_android_shaders.py --sdk <ps3recomp> --work <pasta>`; rode a cada atualização do SDK (o CI também roda).
- Launcher de teste: `gh workflow run sdk-windows.yml --ref <branch>` e baixar o artefato `DisgaeaD2Launcher-Teste-SDK`. O primeiro **Jogar** compila por uns 4 minutos.
- Antes de testar, feche os jogos já abertos: um jogo antigo aberto por trás já causou um diagnóstico errado.
- O jogo pausa quando a janela perde o foco. 0 FPS nesse caso não é travamento.
- F12 captura a tela em `Imagens\Disgaea D2`.

## Publicar

1. Atualizar `VERSION`, `docs/CHANGELOG-WINDOWS.md` e `docs/RELEASE-X.Y.Z.md` (português e inglês). Imagens com link fixo num commit, numa seção própria antes de "Novidades".
2. Pull request para `eu-preview`, esperar o CI, pedir o "sim" e juntar.
3. `gh workflow run official-release-eu-preview.yml --ref eu-preview -f publish=true -f official=true`
   - Nunca subir à mão os artefatos de `windows-launcher.yml` (`TESTE-NAO-PUBLICAR`): são o pacote de testes, com Vulkan experimental e outra pasta de dados. Foi o que saiu da 1.0.64 à 1.0.68.
   - Com `-f zip_only=true`, o instalador fica fora da página (na 1.0.73, a Microsoft o marcou como Wacatac.B!ml no VirusTotal). O ZIP continua passando pelas mesmas checagens. Diga nas notas.
   - App Android novo: gerar com `tools/build_android_apk.py`, anexar a uma release e atualizar `android/release-apk.json`.
   - Para testar antes de juntar: o mesmo comando com `--ref <branch>` e sem `publish`.
4. Baixar os arquivos pelo link público e conferir os hashes e as imagens.
5. Levar o README para a `main` com um pull request pequeno, feito a partir da `main`.
6. Atualizar este arquivo.

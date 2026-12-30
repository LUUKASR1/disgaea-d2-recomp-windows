# 1.0.74 — Botão de sair e imagens dos troféus (com o app Android 1.0.7)

- Botão Sair do Jogo: última linha de Configurações → □ Tela e Controles → Sistema. No painel F1, que só abre quando o jogo não tem essa página (algumas versões japonesas), fica na aba Sistema. O primeiro aperto pede confirmação por 6 segundos; o segundo fecha pelo mesmo caminho do Alt+F4, que espera um save em andamento terminar. O app de Android já tinha.
- Página Troféus do menu do jogo: à direita da lista, um cartão com a imagem do troféu escolhido, como no app de Android (colorida se conquistado, cinza se bloqueado). As imagens saem do TROPHY.TRP da cópia do jogador; sem esse arquivo, a lista fica como antes. O cartão não aparece nas capturas feitas com F12.
- Android: Restaurar Padrões, na página de vídeo do menu do jogo, volta a deixar o vídeo de abertura desligado, como no padrão do app 1.0.6.

# 1.0.73 — Instalação rápida e a mesma aparência do Android

- Aparência do app de Android no launcher: barra lateral com logo, estado e o botão JOGAR / INSTALAR JOGO; menus com os mesmos nomes e ordem; cartões de obsidiana com borda prateada e losangos dourados; botões chanfrados; arte do jogo na tela inicial inteira. Cores e formas vêm de MainActivity.java (gothicCard, chunkyLayers, paneTitle) e ficam em tools/make_glass_art.py e windows/glass_ui.py. O tema claro continua, com as mesmas formas. O seletor de ISO usa as mesmas cores.
- Página Saves nova; o resumo de vídeo foi para Configurações. Os atalhos da tela inicial antiga estão nos menus.
- windows/art_scale.py: escala suave da arte só com a biblioteca padrão (o Tk repete ou descarta pontos inteiros).
- Faixa de troféus da tela inicial: percent() era chamada com os argumentos errados e a exceção era ignorada; mostrava sempre 0/74 e nenhum ícone.
- windows/game_files.py: reconhece pelo conteúdo o jogo (ISO, pasta, PKG digital NPUB31321), a atualização, as DLCs, a chave do disco e o executável. O botão Instalação rápida (e o primeiro Jogar) recebe tudo de uma vez e lista os arquivos que não servem, com o motivo.
- ISO criptografada: com a chave do disco do próprio jogador (.dkey, 32 dígitos hexadecimais, ou .key, 16 bytes), o launcher grava uma cópia descriptografada em iso-descriptografada/. O original só é lido, a chave não vai para o log e nenhuma chave acompanha o launcher. A cópia que nenhum perfil usa entra em "Liberar espaço".
- Atualização oficial (USA 1.40; Japão 1.10, 1.20 e 1.30): pode ser baixada do servidor da Sony. A lista vem por conexão verificada com o certificado da própria Sony (SCEI DNAS Root 05, fixado no código). O SHA-1 anunciado é conferido, e o importador ainda confere título, versão e o SHA-256 do executável. O jogo e as DLCs não são baixados: são sempre do jogador.
- Versão europeia: não pede mais o EBOOT.elf. O EBOOT.BIN sai da pasta ou da ISO e é descriptografado pelo RPCS3 oficial, baixado só nesse caso; o resultado precisa ter o hash da versão suportada.
- PKG do jogo digital (NPUB31321), experimental: os dados são extraídos em jogo-pkg/ no formato do disco, e o executável usado é o da atualização 1.40 do disco. Dados presos a uma licença da PSN são recusados.
- Pasta do jogo: aceita também USRDIR e uma pasta com um único jogo dentro; se só houver uma ISO, o aviso diz isso. A pasta escolhida vai para o preparacao.log, e uma pasta errada é pedida de novo em vez de repetir o erro.
- O perfil oficial aceita a pasta extraída do jogo americano, não só a ISO.
- Barra de progresso: windows/stage_progress.py lê o que as ferramentas já escrevem no log (ninja, git, conversão) e Backend.progress leva os números à barra (glass_ui.ProgressTrack), com o degradê do app de Android.
- Início: uma imagem só (a arte do título da cópia do jogador) e a parte Windows das notas da versão (update_checker.news_items). windows/home_slides.py saiu; docs/launcher continua porque os launchers até a 1.0.72 ainda leem de lá.
- windows/display_settings.py: padrão em tela cheia e predefinição 'auto' (interna = tela ÷ 1,5, entre 1280x720 e 1920x1080, com FSR 1). Quem nunca mudou os padrões antigos passa para os novos; escolhas próprias ficam. O launcher só escreve fullscreen= no settings.ini quando a escolha dele muda.
- windows/hd_textures.py: letras em 2x a partir do font.lzs dos START*.dat (e da tradução), com nome = hash que o jogo já usa; as outras texturas são salvas pelo jogo (D2_TEXTURE_DUMP) e ampliadas ao fechar com o Real-ESRGAN oficial, baixado e conferido por SHA-256 só nessa opção. Texturas de paleta (personagens) não são trocadas.
- port/graphics: 256 espaços de textura com descarte da menos usada (eram 96, com a primeira livre do quadro), 512 shaders de vértice e 2048 pipelines, como no SDK v0.20. O espaço 31 em diante escrevia a referência por cima da de outro desenho: faixa própria no heap.
- port/graphics/graphics.cpp: cache de shaders lido por uma thread na abertura e gravado por outra; arquivos lib- guardam a descrição inteira do pipeline, e uma thread os recria antes de o jogo pedir. Teste: port/graphics/tests/loading_tests.cpp, com três processos seguidos.
- port/graphics/texture_pack.h: PNG lido e salvo fora da thread que desenha; no máximo 16 MB de trocas por quadro.
- Inglês e espanhol: nomes das etapas de preparação, motivos de recusa de um PKG e o aviso de troféus movidos apareciam em português. test_i18n_coverage.py agora confere também esses textos.
- Publicação só com o ZIP (zip_only em official-release-eu-preview.yml), porque a Microsoft marcou o instalador como Wacatac.B!ml no VirusTotal. O limite da checagem não mudou.
- Vídeo de abertura desligado por padrão (intro_movie, configurações versão 3), inclusive para quem já tinha configurações salvas, uma vez só.
- Ritmo dos quadros: D2_GCM_READY_WAKE=1 no perfil. Quando a FIFO termina depois da virada dos 60 Hz, o quadro já pode ser apresentado, mas ninguém sinaliza o laço, que dormia até a virada seguinte (33 ms em vez de 17). No registro de um PC com RTX 5070, 217 de 243 engasgos duraram dois quadros. O teste da função real de espera (ready_wait_tests) voltou da branch feature/native-graphics para o CI. Falta medir no jogo.

# 1.0.73 — Pacote sem PyInstaller, tela cheia na barra de tarefas

- tools/package_folder.py e windows/host: o launcher é uma pasta comum. DisgaeaD2Launcher.exe é o WinMain.c do pythonw.exe mais o caminho de _internal/start.py; python312.dll e os .pyd são os arquivos assinados do python.org; a biblioteca padrão, os pacotes e os scripts ficam em _internal. O executável feito pelo PyInstaller, sozinho, levava 10 de 70 no VirusTotal (1.0.68).
- O executável novo ainda não tem assinatura. A Microsoft marca Wacatac!ml em algumas compilações do mesmo código e em outras não: é palpite sobre programa novo e sem assinatura. Trata-se com aviso de falso positivo e assinatura, não com outra compilação. Compilado com /Brepro e sem número de versão: o arquivo só muda quando o código dele muda.
- Todos os arquivos do pacote têm a mesma data antiga (2020). O ZIP e o Inno Setup guardam a hora da máquina do GitHub (UTC) sem fuso; no Brasil, por algumas horas, os arquivos ficavam no futuro e o Ninja reconfigurava o jogo sem parar.
- O arquivo único DisgaeaD2Launcher.exe deixa de ser publicado; ficam o ZIP e o instalador.
- official-release-eu-preview.yml: antes de publicar, confere a assinatura do Python e pergunta ao VirusTotal (tools/virustotal_check.py, segredo VT_API_KEY) sobre ZIP, instalador e executável. Falha se um antivírus grande marcar, ou mais de um pequeno. O Defender do runner fica sem a nuvem e não pega nem os arquivos que o VirusTotal marcou: não serve de prova.
- port/d2_d3d12_options.inc: fora de 16:9, a tela cheia usava uma janela preta como dona do jogo, e o Windows tira da barra de tarefas toda janela com dona (#53). WS_EX_APPWINDOW não bastou num Windows 11 de verdade. Agora a janela preta não é dona: ela segue o jogo por trás (WM_WINDOWPOSCHANGED).
- windows/display_settings.py: se o jogo já abriu em tela cheia, o launcher não aplica mais o tamanho de janela por cima; ficava uma janela sem bordas no meio da tela.

- Android 1.0.5 (código 33): FSR em dois passos (o EASU era refeito 5 vezes por pixel), dois quadros em voo, quadro atrasado sem esperar um ciclo a mais, imagem com a proporção certa fora de 16:9, env.txt sem uso, Modo Diagnóstico e teste comparativo. Detalhes e medições em docs/AUDITORIA-ANDROID-1.0.5.md.
- tools/virustotal_check.py pede uma análise nova quando a última tem mais de 6 horas: o veredito de um arquivo muda quando o fabricante corrige.

# 1.0.72 — O som não para mais no meio do jogo

- port/src/d2_mixer_wait.cpp: o misturador da Sony (libmixer) entrega o trabalho a duas threads, _sys_mixerSurBusReq e _sys_MixerChStripMain, que esperam numa condição sem conferir nada antes. Se uma delas é interrompida entre avisar que terminou e voltar a esperar, o próximo sinal se perde e as duas partes esperam uma pela outra para sempre: o som inteiro para. Com o misturador preso, cada som novo ainda faz a thread do jogo dormir até 64 vezes 100 µs. Agora os sinais são contados, e só essas duas threads conferem a conta antes de esperar: nenhum se perde e nenhum vale duas vezes. Vale para Windows e Android.
- port/tests/BD.mixer-test.cpp: a troca com as travas de verdade do SDK e uma interrupção provocada. Antes, travava em menos de 25 blocos; agora, 20.000 sem parar.
- Visto num celular com Mali-G615 MC2 (1.0.2): "[cellAtrac] WARNING ... no Decode for 32.00s".

# 1.0.71 — Ícone novo no atalho, no launcher e no jogo

- tools/make_icon.py desenha o ícone (arte própria; letras New Rocker, OFL). Abaixo de 48 px fica só o "D2". Até 64 px o .ico guarda bitmap, não PNG: com PNG, a barra de título do launcher (Tk) mostrava um ícone genérico.
- O jogo nunca teve ícone nas versões públicas: port/app.rc não estava no repositório (.gitignore), e o CMake pulava essa parte em silêncio. Agora port/app_icon.cmake compila app.rc e app.ico na configuração, com caminhos relativos (pasta com acento ou espaço), e, se falhar, o jogo é compilado sem ícone. O --toolchain-test confere o ícone num executável de verdade.
- docs/compare.html: cores na GTX 1660, tela inicial 1.0.69 x 1.0.70 e ícones.
- Android 1.0.3: a sessão de desempenho (ADPF) leva no máximo 16 threads, a que apresenta o quadro e as mais ocupadas. O driver powerhal_cpu_ctrl da MediaTek (visto no MT6897) copia a lista para 32 posições sem conferir o tamanho: com as ~46 threads do jogo, escrevia por cima do kernel e o aparelho reiniciava (kernel_panic em adpf_notify_callback).
- Android: GameImport renomeia a cópia antiga antes de trocar, em vez de apagar; pasta criada pelo USB não aceita ser apagada, e a cópia nova era perdida.
- Android: montar.py --only-packages instala os .pkg na hora; import_owned_pkg.install() junta várias DLCs do mesmo título e, no Android, põe de lado uma pasta sem recibo.
- CI: android-port.yml (job full-apk) monta o APK completo com o compilador do APK publicado (tools/android_tools_from_release.py); assets/jogo.txt diz quais programas já montados continuam valendo. android/release-apk.json aponta o APK testado pelo número da execução (from_run).

# 1.0.70 — Cores na GTX 1660, menos CPU, ISO lembrada e tela inicial nova

- D2_PALETTE_INDEX_V1 (graphics/adapt_graphics.py e vulkan/game_translate.inc): o programa 72ECBE66 calcula a entrada da paleta com floor((v - v/256) * 256), que dá um inteiro exato; uma GPU que arredonda um bit para baixo lê a cor anterior (GTX 1660). O índice volta ao inteiro mais um quarto. Um erro de 1 ulp trocava 255 das 256 entradas; agora nenhuma.
- perfil.json: PPU_VM_INLINE e PPU_VM_INLINE_STORES ligados no Windows, como no Android desde a 1.0.64.
- Escolher ISO: Backend.play_iso() grava a escolha antes de abrir o jogo e usa a edição da ISO (player_art.iso_profile lê o PARAM.SFO).
- Início: windows/home_slides.py. Imagens e novidades vêm de docs/launcher (branch eu-preview), conferidas por hash e guardadas em launcher-slides; o logo e a arte do título vêm da cópia do jogador (ICON0/PIC1). tools/make_launcher_slides.py gera a lista.

# 1.0.69 — Windows volta ao pacote oficial (DirectX 12)

- 1.0.64 a 1.0.68 foram publicadas com o pacote de testes (windows-launcher.yml), não com o oficial. Nele o jogo é compilado com o backend Vulkan experimental (D2_VULKAN_GAME_BACKEND=auto), os dados ficam em DisgaeaD2Recomp e a preparação pede a pasta extraída. A 1.0.69 sai de official-release-eu-preview.yml, como a 1.0.63.
- Saves: save_slots.bring_folder_preview_saves() copia os da pasta DisgaeaD2Recomp que faltam ou são mais novos, só com um "sim" do jogador e com backup antes.
- windows/profile_home.py: com RECOMPLAUNCHER_DATA o perfil não depende mais do nome da pasta.
- CI: o APK completo do Android é fixado em android/release-apk.json (hash, assinatura e versão conferidos); o Gradle sozinho gera um APK sem o compilador. Os artefatos de windows-launcher.yml agora se chamam TESTE-NAO-PUBLICAR.

# 1.0.63 — Android: imagem de volta, jogo por ISO ou pasta

- Vulkan do Android: desde o SDK v0.20 (1.0.56) o shader de vértices traz um trecho opcional com `vk::builtin`, que prepare_rsx_hlsl() recusava; o renderizador não iniciava e o jogo seguia no backend nulo (tela azul, com som). O trecho é retirado, TEXCOORD8/9 têm lugar e FragCoord.w é lido como 1/w.
- tools/check_android_shaders.py compila no PC os shaders do renderizador com o SDK fixado; roda no CI quando patches/ ou port/vulkan mudam.
- d2core.log: stdout e stderr gravavam em posições diferentes do mesmo arquivo e um apagava o outro.
- App 0.10.3: "Escolher jogo" copia a ISO (ISO 9660/Joliet) ou a pasta para o armazenamento do app; "Escolher núcleo" aceita o .zip do launcher (libd2core.so, EBOOT.elf e dev_hdd0/game).
- Launcher: Preparar núcleo Android gera também DisgaeaD2-Android-<perfil>.zip.

# 1.0.62 — Platina, alvo por clique e menus novos na Europa e no Japão

- Platina: sceNpTrophyRegisterContext também passa pelo port; quem já tinha os 55 troféus do grupo base a recebe ao abrir o jogo.
- Alvo por clique: as duas listas de alvos (func_0023F1C8 e func_0024CFDC) aceitam o clique no próprio personagem, no mapa; a linha dele é escolhida e confirmada.
- Europa (D2_GAME_VERSION 100): opções dentro do jogo e mouse. port/src/d2_ui_map.h diz onde fica cada função; o executável foi gerado com outras opções de compilação e foi mapeado por ordem, conteúdo e chamadas.
- Japão 1.30: port/src/d2_ui_find.py procura as mesmas funções no executável do jogador durante a configuração do CMake (d2_ui_140.json tem só tamanhos e hashes). Sem correspondência completa, o jogo é compilado como antes, com o painel F1. O log mostra "Menus inside the game".
- Lista de personagens: o quadro do retrato era tomado como a janela do menu e a lista não seguia o mouse.
- Núcleo Android: static_initializers() (1.0.61) lia o código gerado como UTF-8, mas no Windows o lifter grava na codificação do sistema (`UnicodeDecodeError: 'utf-8' codec can't decode byte 0x97`). Agora lê byte a byte (latin-1).
- Testes nativos (mouse, mapa, platina) agora rodam no CI: windows/test_native_units.py.

# 1.0.61 — Opções e mouse dentro do jogo, aba Troféus

- EUA 1.40: port/src/d2_native_options.cpp desenha sete páginas de opções no menu Settings com as funções do próprio jogo e trata o mouse (menus, mapa, zoom e giro da câmera). O painel F1 continua nas versões 100 e 130.
- Mouse: a linha apontada usa a barra das listas do jogo (func_00198A78), na profundidade da janela quando o texto é escrito depois da mão.
- Mouse na batalha: os menus que desenham sem camadas (comandos, personagens, golpes) têm a própria mão (func_0018FD64 e func_0018FCF0), agora acompanhada também. A janela do menu define onde o clique vale.
- Ícones de botão por aparelho (port/graphics/button_sheet.h), contador de FPS novo, seta própria.
- Núcleo Android, EUA 1.40: o clang 19 do NDK r28c trava ("Register Coalescer") em func_0009F8A8, a inicialização dos globais do jogo. build_android_core.py acha essa função pelo formato e o CMake a compila com optnone (D2_UNOPTIMIZED_FUNCTIONS).
- Troféus: página no launcher (windows/trophy_page.py) e no jogo, lidos do TROPHY.TRP do jogador; a platina é concedida ao gravar o último troféu do grupo base. Quem já tinha todos antes só a recebe quando outro troféu for gravado.

# 1.0.60 — Núcleo Android: extração do NDK no Windows

- build_android_core.py: sources/third_party do NDK não é mais extraído (um arquivo passava de 260 caracteres) e o resto usa caminho estendido. A pasta só vale como pronta depois da extração completa; a incompleta é refeita a partir do ZIP já baixado.
- CI: android-core-windows monta NDK, SDL2, runtime e backend Vulkan no Windows com LongPathsEnabled=0.

# 1.0.59 — Versão europeia volta a compilar

- BLES01939 (D2_GAME_VERSION 100), Windows e Android: `undefined symbol: d2_menu_text_load`. port/src/d2_menu.cpp só entrava nas edições com D2_NATIVE_OVERRIDES (130 e 140), mas stubs.cpp o chama em todas; agora ele está em D2_GAME_SOURCES.

# 1.0.58 — Tradução PT-BR completa: diálogos, menus e descrições

- Diálogos: as 9.519 caixas do talk.dat (EUA e Europa). Descrições: cerca de 3.800 textos das tabelas de START*.dat (translation.TABLES).
- Menus: cerca de 1.670 textos do EBOOT. O launcher gera as trocas a partir do EBOOT do jogador e port/src/d2_menu.cpp aplica antes de o jogo começar (D2_MENU_TEXT). O runtime é recompilado no primeiro Jogar.
- Nomes de itens, golpes, magias, classes e Evilities e os bordões ficam no original; textos em imagem continuam em inglês.

# 1.0.57 — Falas mudas corrigidas e prévia em PT-BR

- **Vozes curtas mudas (todas as versões até a 1.0.56, Windows e Android):** o jogo entrega sempre 102.400 bytes ao cellAtrac, qualquer que seja o tamanho da fala, e o SDK recusava as menores que isso. Só tocavam falas com mais de uns 8 segundos, como a narração. Num pacote de vozes americano, 3.176 de 3.261 falas eram recusadas; agora as 3.261 decodificam. Quem usa o Android precisa gerar o núcleo de novo.
- Tradução PT-BR (prévia): textos aplicados sobre a cópia do jogador em tempo de execução (windows/translation.py), Episódios 1 a 4; opção game_language na aba Vídeo, desligada por padrão.

# 1.0.56 — SDK v0.20, launcher em vidro com tema escuro e aba Novidades

- SDK: 0fe7dbf5 (v0.15) → d81c393e (v0.20.0); testes não aplicáveis ao D2 em patches/SDK-TESTS-SKIP.txt, os demais rodam no CI do Windows. test_d2_spu_event_port cobre a trava dupla que parava o jogo na primeira tela.
- Launcher: visual de vidro claro/escuro, aba Novidades com aviso de atualização, espanhol, Liberar espaço, troféus levados para a build nova.
- Vídeo de abertura no Windows: libs/codec/avc_decoder.cpp ganhou um backend Media Foundation carregado em tempo de execução; opção intro_movie (D2_MOVIE_SKIP) na aba Vídeo.
- Preparação: lifter em paralelo no executável empacotado, extração das ferramentas sem o limite de 260 caracteres, compiladores sem janela e com saída no log.
- sdk_upgrade: mudança nos testes do próprio SDK (tools/test_*) também é aplicada no lugar.
- Próximo projeto anunciado nas notas: Disgaea 3: Absence of Detention (PS Vita, PCSB00098).

# 1.0.55 — SDK ps3recomp 0fe7dbf5 (v0.13.0+)

- SDK atualizado em duas etapas (5244db92 v0.13.0, depois 0fe7dbf5); patch D2 reaplicado, 15 testes do upstream incompatíveis com as substituições do D2 listados em patches/SDK-TESTS-SKIP.txt.
- Launcher: SDK com outra base regera e compila o jogo a partir da preparação ativa no Jogar (sem escolher arquivos), copiando gamedata/troféus.
- Adaptadores do port (renderer D3D12, GCM, VFS da ISO) fixados no SDK novo e conferidos no CI (sdk-windows).
- Conferência do SDK com git isolado em build_windows, build_iso_preview e sdk_upgrade.

# 1.0.54 — Presets de qualidade gráfica

- Save: menu do sistema ignora os botões por 600 ms (PS3_OVERLAY_INPUT_GUARD_MS) e só aceita depois de soltar; sobrescrever/apagar abrem em Não. Corrige o relato de save sobrescrito sem o menu aparecer.
- Preparação: verificação do SDK (build_windows/sdk_upgrade) isolada da configuração git do PC, sem stdin/janela e com uma nova tentativa em 0xC000013A; ISO USA prepara mesmo com perfil europeu/japonês ativo.
- Launcher: aba Vídeo ganhou "Qualidade gráfica" (Nativo, Nítido 2x com supersampling, FSR 1 Qualidade/Equilibrado/Desempenho, Personalizado). Os presets só escolhem a resolução interna e o upscaler a partir da resolução de saída; mexer nas opções manuais volta para Personalizado.
- Diagnóstico: opção "Gravar tempo dos quadros" (D2_FRAME_LOG) registra cada engasgo, separando tempo do jogo e tempo dentro do Present, e um resumo a cada 5 s. Cada engasgo também traz o tempo de CPU da thread do jogo e do processo, para separar "calculando" de "esperando" (GPU, disco, trava).
- Cache em disco de shaders (DXBC) e pipelines (blob do driver) compilados durante o jogo: D2_SHADER_CACHE_DIR. Qualquer falha (arquivo ausente/corrompido, driver novo) recompila como antes. Botão "Limpar cache de shaders" na aba Vídeo.
- Testes: tamanhos gerados respeitam os limites do renderer (320–4096 px) e o FSR nunca recebe resolução interna maior que a saída.

# 1.0.53 — Menu do jogo (F1) e aviso de troféu no Windows

- Janela de cheats/personagens/troféus com F1 e aviso de troféu no estilo PlayStation, desenhados pelo launcher sobre o jogo; trava de troféus opcional.

# 1.0.52 — Lançamento oficial Windows + Android

- Primeira release oficial com **Windows e Android juntos** (APK 0.10.1 anexado). Rótulos de "prévia" removidos da versão europeia e do núcleo Android no launcher (a japonesa continua marcada como experimental).
- Android 0.10.1: idiomas English (padrão), Português, 日本語 e Español, com seletor na tela inicial.

# 1.0.51 — Prévia europeia + núcleo Android (prévia)

- **Android: aviso de troféu no estilo PlayStation, com o nome do troféu.** Cada troféu registrado faz um banner descer do topo da tela, com a taça do tipo (bronze, prata, ouro ou platina), o nome do troféu e o ícone original do jogo quando disponível. Com a trava ligada, um troféu bloqueado mostra o aviso em vermelho. Os 74 nomes vêm embutidos no app; escolhendo a ISO do jogo (tela inicial ou **Cheats → Escolher ISO do jogo ou TROPHY.TRP**) o app também pega os ícones originais. Em **Cheats**: **Testar o aviso de troféu** e **Resetar troféus**.
- **Android: menu, abas e pop-ups com o visual da tela inicial** (painel claro e botões 3D brilhantes). Atalho L3 + R3 abre o menu do jogo.
- Esta versão do Android vem no APK 0.9.3; o núcleo é o mesmo da 1.0.50.

# 1.0.50 — Prévia europeia + núcleo Android (prévia)

- **Android: aviso de troféu na tela, no estilo PlayStation.** Cada troféu registrado faz um banner descer do topo da tela por alguns segundos ("Troféu desbloqueado!"); com a trava ligada, um troféu bloqueado mostra um banner vermelho ("Troféu não registrado"). No menu do jogo → **Cheats** há o botão **Testar o aviso de troféu**. Precisa do núcleo desta versão.
- **Android: resetar troféus.** Novo botão em **Cheats → Resetar troféus** (mostra quantos estão registrados): apaga os troféus deste aparelho, sem mexer nos saves; com o jogo aberto, ele é fechado com segurança (sem gravação em andamento) e na próxima vez começa sem troféus.

# 1.0.49 — Prévia europeia + núcleo Android (prévia)

- **Versão japonesa (BLJS10206 1.30), experimental.** Suporte contribuído por DesertDoggy (PR #4): o executável japonês é mapeado para o código da 1.40 por correspondência de assinaturas, com perfil de cheats próprio. Na página **Arquivos e suporte → Versão japonesa**, escolha a pasta do disco japonês e as **três atualizações do disco (1.10, 1.20 e 1.30, todas obrigatórias)**; o launcher instala as atualizações, prepara o executável e compila o jogo no seu PC (nada do jogo é distribuído). Testado pelo autor até o primeiro mapa; o restante da campanha ainda não foi validado. Os perfis americano e europeu não mudam. No Android, o núcleo japonês compila pelo launcher, mas ainda não foi testado no aparelho.
- **Trava de troféus opcional (Android).** No menu do jogo → **Cheats**, a opção "Bloquear troféus ao usar cheats" (desligada por padrão) faz o jogo deixar de registrar novos troféus depois que você usar qualquer cheat na sessão. Com a opção desligada nada muda. Para o Windows, a opção virá junto com a janela de cheats; o núcleo já a aceita pela variável `D2_TROPHY_LOCK=1`. Precisa do núcleo desta versão.
- **Android: controles na tela** (direcional ou analógico, ✕ ○ □ △, L1/L2/R1/R2, Start/Select, analógico direito opcional e botão de menu), com opções de tamanho, opacidade e vibração na aba **Controles**; somem sozinhos quando um controle físico está conectado. **Editor de personagens** nos Cheats e correção do chão com textura trocada depois de minimizar, entrar num mapa e sair.

# 1.0.48 — Prévia europeia + núcleo Android (prévia)

- **Android: teste contra o chão errado depois de minimizar, entrar num mapa e sair.** Depois que o app volta do segundo plano, o núcleo passa a conferir todas as palavras de cada textura (antes amostrava cerca de 1024), para não reaproveitar a textura antiga do mapa no lugar da do hub. Experimental; se o chão ainda sair errado, envie captura e log. Precisa do núcleo desta versão.

# 1.0.47 — Prévia europeia + núcleo Android (prévia)

- Android: **saves e slots** (salvar o save atual num slot, importar saves do Windows/PC por pasta ou .zip, carregar, exportar e apagar slots), também **dentro do jogo** (aba Saves do menu); backup automático antes de cada JOGAR. O relógio do jogo agora para quando o app vai para segundo plano. Precisa do núcleo desta versão.

# 1.0.46 — Prévia europeia + núcleo Android (prévia)

- Android: o áudio é pausado quando o app vai para segundo plano (antes o último trecho ficava tocando em loop); voltar ao app pelo ícone retorna direto ao jogo (sem cair no launcher); "Compartilhar log" mantém as linhas importantes do meio do log. Precisa do núcleo desta versão.

# 1.0.45 — Prévia europeia + núcleo Android (prévia)

- Android: menu do jogo refeito em estilo "vidro" (translúcido, com desfoque no Android 12+), com abas **Vídeo / Filtros / Sistema**, rolagem e botão Continuar sempre visível. Tela inicial refeita no estilo do launcher do Windows (JOGAR, Escolher ISO, Configurações). Correção provável das texturas trocadas depois de minimizar e voltar.

# 1.0.44 — Prévia europeia + núcleo Android (prévia)

- Android: menu dentro do jogo (Voltar ou L3+R3) com resolução interna, contador de FPS, liberação antecipada e **Sair do jogo** (salva e fecha); filtros de imagem (nitidez, scanlines, CRT, vinheta, cores vivas, FXAA); ícone próprio do app.

# 1.0.43 — Prévia europeia + núcleo Android (prévia)

- Android: o perfilador identifica os endereços fora do jogo (função da libc ou mapeamento) e quem os chama.

# 1.0.42 — Prévia europeia + núcleo Android (prévia)

- Android: o caminho rápido de acesso à memória do jogo (anunciado na 1.0.41, que não o continha por engano) agora é aplicado pela geração do núcleo, numa cópia do SDK.

# 1.0.41 — Prévia europeia + núcleo Android (prévia)

- Runtime (Android e Linux): caminho rápido para leituras/escritas de memória do jogo (vm_read32/64, vm_write32/64) quando nenhum diagnóstico está ativo.

# 1.0.40 — Prévia europeia + núcleo Android (prévia)

- Android: perfilador de amostragem das duas threads mais ocupadas (log `[profile]` a cada 30 s) para achar o que consome a thread do jogo.

# 1.0.39 — Prévia europeia + núcleo Android (prévia)

- Android: o código traduzido do PS3 é compilado com -O2 (antes -O1) para acelerar a thread do jogo; a geração do núcleo demora mais.

# 1.0.38 — Prévia europeia + núcleo Android (prévia)

- Vulkan: vertex shaders declaram só os atributos lidos (vértices de ~3-4 slots em vez de 16).

# 1.0.37 — Prévia europeia + núcleo Android (prévia)

- Vulkan: diagnóstico das esperas do host (fences, acquire, present) no log de pacing.

# 1.0.36 — Prévia europeia + núcleo Android (prévia)

- Android: botão para ligar/desligar a liberação antecipada do quadro (comparação de desempenho e imagem).

# 1.0.35 — Prévia europeia + núcleo Android (prévia)

- Android: o jogo é liberado no flip logo após a cópia dos vértices, sobrepondo desenho/apresentação ao quadro seguinte; resolução interna refeita via buffer da superfície.

# 1.0.34 — Prévia europeia + núcleo Android (prévia)

- Android: botões de resolução interna (50–100 %) e contador de FPS no painel do app.

# 1.0.33 — Prévia europeia + núcleo Android (prévia)

- Vulkan: leitura de vértices em paralelo nos núcleos ociosos.

# 1.0.32 — Prévia europeia + núcleo Android (prévia)

- Vulkan: vértices compactos (só os atributos lidos pelo shader) e prefetch dos dados do jogo.

# 1.0.31 — Prévia europeia + núcleo Android (prévia)

- Vulkan: a leitura de vértices grava só os atributos que o shader lê.

# 1.0.30 — Prévia europeia + núcleo Android (prévia)

- Vulkan: leitura de vértices mais rápida (plano de decodificação por desenho).

# 1.0.29 — Prévia europeia + núcleo Android (prévia)

- Núcleo Android: renderizador Vulkan compilado com -O2 e processo restrito aos núcleos rápidos da CPU (mapa pesado).

# 1.0.28 — Prévia europeia + núcleo Android (prévia)

- Núcleo Android: relatório de CPU por thread e frequência dos núcleos a cada 5 s (diagnóstico).

# 1.0.27 — Prévia europeia + núcleo Android (prévia)

- Núcleo Android: diagnóstico de CPU por quadro (thread de renderização e processo) e composição dos desenhos a cada 600 quadros.

# 1.0.26 — Prévia europeia + núcleo Android (prévia)

- Vulkan: reaproveitamento de vértices em desenhos indexados, sem varredura redundante de vértices; log da composição dos desenhos.

# 1.0.25 — Prévia europeia + núcleo Android (prévia)

- Vulkan: desenhos indexados (quad = 4 vértices) e uma cópia a menos por vértice; menos custo por quadro em cenas pesadas.

# 1.0.24 — Prévia europeia + núcleo Android (prévia)

- Núcleo Android: minimizar/voltar recria a superfície Vulkan (sem tela preta); o jogo pausa em segundo plano.

# 1.0.23 — Prévia europeia + núcleo Android (prévia)

- Núcleo Android: áudio AAudio em modo callback com buffer circular + monitor de saúde a cada 5 s.

# 1.0.22 — Prévia europeia + núcleo Android (prévia)

- Núcleo Android: relatório de saúde do áudio (AAudio) a cada 5 s para diagnosticar som baixo/chiado.

# 1.0.21 — Prévia europeia + núcleo Android (prévia)

- Áudio EU: corrida do SurMixer na inicialização (fila de eventos com chave 0) corrigida.

# 1.0.20 — Prévia europeia + núcleo Android (prévia)

- Núcleo Android: áudio pelo AAudio; menos cópias de vértices por desenho.

# 1.0.19 — Prévia europeia + núcleo Android (prévia)

- Vulkan: buffer de geometria persistente e checagem vetorizada dos vértices (menos tempo por quadro em cenas pesadas).

# 1.0.18 — Prévia europeia + núcleo Android (prévia)

- Núcleo Android: cache de pipelines Vulkan salvo em disco (menos travadas ao carregar cenas novas).

# 1.0.17 — Prévia europeia + núcleo Android (prévia)

- Núcleo Android: controle (botões, direcional e analógicos) entra no jogo pelo cellPad; o app esconde o painel quando o jogo inicia.

# 1.0.16 — Prévia europeia + núcleo Android (prévia)

- Núcleo Android: o buffer da tela do jogo passa a ter o tamanho real da tela deitada; antes a imagem ficava achatada numa faixa do aplicativo.

# 1.0.15 — Prévia europeia + núcleo Android (prévia)

- Núcleo Android: a imagem sai na orientação do app (deitada) em aparelhos com a tela montada em pé; o Android faz a rotação e o aviso permanente de "subótimo" deixou de recriar a cadeia de imagens.

# 1.0.14 — Prévia europeia + núcleo Android (prévia)

- Núcleo Android: os vídeos de abertura são pulados (ainda não há decodificador H.264 no Android), para o jogo seguir até a tela de título.

# 1.0.13 — Prévia europeia + núcleo Android (prévia)

- Núcleo Android com gráficos: backend Vulkan na tela do app (traduz os desenhos do jogo) e compilador de shaders glslang no lugar do DXC. O núcleo é gerado de novo pelo botão "Preparar núcleo Android" e baixa o glslang (pequeno) na primeira vez.

# 1.0.12 — Prévia europeia + núcleo Android (prévia)

- Núcleo Android: saves, cache e pasta de trabalho do jogo vão para o armazenamento do app (antes o jogo tentava gravar numa pasta somente leitura e parava na recuperação de saves).

# 1.0.11 — Prévia europeia + núcleo Android (prévia)

- Núcleo Android: o código só do Windows em `main.cpp` (troca de API gráfica) deixou de ser compilado no Android; cancelamento de threads sem suporte no Android virou no-op; o compilador mostra todos os erros de uma vez.

# 1.0.10 — Prévia europeia + núcleo Android (prévia)

- A compilação Android recomeça limpa quando o launcher é aberto de outra pasta temporária (o CMake recusava a pasta de build antiga).

# 1.0.9 — Prévia europeia + núcleo Android (prévia)

- O log da compilação Android agora mostra as mensagens do compilador (antes ficavam de fora).

# 1.0.8 — Prévia europeia + núcleo Android (prévia)

- Corrige "Preparar núcleo Android": usa a ferramenta do launcher atual (a pasta de preparação antiga não a tinha) e avisa quando a preparação do jogo é de uma versão incompatível.

# 1.0.7 — Prévia europeia + núcleo Android (prévia)

- Novo botão em Configurações: "Preparar núcleo Android (prévia)" compila, neste PC, o jogo já preparado para ARM64 (Odin 2). Baixa o NDK uma vez (~750 MB). Nada do jogo é distribuído.

# 1.0.6 — Prévia europeia (BLES01939)

- Corrige o botão Jogar no perfil europeu: abre o jogo já compilado em vez de pedir ISO e PKGs americanos.

# 1.0.5 — Prévia europeia (BLES01939)

- Corrige a compilação europeia: o passo SSE4.1 dos SPU não reconhecia a pasta `spu-eu`.

# 1.0.4 — Prévia europeia (BLES01939)

- Perfil europeu experimental (pasta do jogo ou ISO BLES01939 + EBOOT.elf descriptografado), separado do americano. Pré-lançamento.

# 1.0.2 — Stable / DirectX 12

- Launcher com tema claro em vidro, menu lateral cartoon (amarelo/vermelho), novo logo Win Port e carrossel de 5 capturas de gameplay. O jogo não mudou.

# 1.0.1 — Stable / DirectX 12

- Nova tela inicial do launcher: banner com capturas do jogo, título, botão JOGAR grande e atalhos em blocos. O jogo não mudou.

# 1.0.0 — Stable / DirectX 12

- Menu de opções dentro do jogo (F1): Vídeo, Filtros, Controles e Sistema; lembra a última aba; salva em `settings.ini`.
- Filtros: nitidez, scanlines, máscara CRT, vinheta, cores vivas, FXAA, contorno nos personagens e HDR.
- Captura de tela (F12), avisos estilo Steam, pausa ao perder o foco, slots de save no jogo, ícone e DPI por monitor.
- Pacote de texturas (dump em PNG e substituição) e ferramenta de ampliação (Lanczos / Real-ESRGAN experimental).
- Launcher: novo seletor de ISO em vidro (`windows/glass_picker.py`).
- Mouse como controle fica fora da 1.0 (branch `mouse-experimental`). Detalhes: `docs/RELEASE-1.0.0.md`.

# Launcher 0.1.7-preview

- Check presence and nonzero size of 18 startup files in the extracted US game
  before preparation, cached build reuse and launching. Report missing/empty paths.
- Include the missing SndPakBgm_0.pak that blocked loading on the second PC.
- Log file validation failures without changing game files, cached build configuration or saves.
- Twenty-one tests pass locally, including blocked preparation/launch and save preservation.
- Record second-PC compilation with Clang 19.1.5 and the user's successful
  run/save/load/DLC/close confirmation after restoring the audio folder.
- This is a startup presence/size check, not whole-game integrity validation.
  No runtime or graphical profile changes.

# Launcher 0.1.6-preview

- Find all complete C++ Visual Studio installations, ordered newest first,
  and select one with an available clang-cl instead of always using the latest.
- Fix the observed 2026-without-LLVM / 2022-with-LLVM detection failure on the
  second user's PC. Support standalone LLVM in its standard Program Files folder.
- Fall back when an instance lacks vcvarsall/clang-cl or cannot initialize its environment.
- Record the selected Visual Studio and resolved tool paths, or the exact detection
  failure, in preparacao.log without logging the full environment.
- Seventeen preparation/detection tests pass locally; real second-PC compilation
  with this selection fix remains pending. No runtime or profile changes.

# Launcher 0.1.5-preview

- Recover helper exit 3221226505 after a fresh success log for the same
  NPUB31321/01.00 flag package and a complete installed file inventory.
- Require PARAM.SFO and at least one known flag EDAT; reject missing/empty files,
  unexpected payloads, paths outside the content folder, stale logs and other failures.
- Keep the ELF SHA-256 gate, original return code and warning; reuse compatible builds.
- Record save/load and DLC recognition confirmed in the isolated 0.1.4 build.
- Twelve preparation tests passed on Windows CI; a real 0.1.5 retest confirmed
  automatic DLC reimport, ELF validation, existing build reuse and game exit code 0.
- No runtime, graphical profile, game asset or license changes.

# Launcher 0.1.4-preview

- Recover the observed helper exit 3221226505 only after a fresh firmware
  success log and installed modules, or an exact US 1.40 package success log
  and installed update files. Preserve the original return code and a warning.
- Keep the supported ELF SHA-256 check mandatory after package recovery.
- Reject stale success logs, other packages/versions, missing outputs, other
  failures and timeouts. DLC installation failures are not covered by this workaround.
- Record the user's successful isolated 0.1.3 compilation and two game exits
  with code 0. A subsequent fresh 0.1.4 test confirmed automatic firmware/update
  recovery, 199/199 build completion and a brief game run/exit with code 0.
  It reused installed compilers; individual DLCs and a toolchain-free PC remain untested.
- No native runtime, graphical profile or game code changes.

# Windows candidate 0.1

Unpublished development candidate based on original project commit
`340cbed43cf8427005bcfcbf537e65190161ead8` and SDK base
`a679051ef304555291de2eb3ec8a3dbf64a761a8`.

- Windows build integration, Direct3D 12 renderer and WASAPI audio.
- Texture/font upload, pitch and palette corrections.
- Depth/stencil state correction for attack selection and effects.
- Save transaction replacement/commit correction on Windows.
- Graphics SPU idle handling, constant caches and adjacent particle grouping.
- Optional SSE4.1 for existing lifted SPU helper implementations.
- Host diagnostics and lightweight frame sampling for local investigation.
- Windows close handling through savedata admission/quiescence, verified on the user’s Windows PC (exit code 0). Ends the host process after savedata completes;
  does not yet implement cooperative guest worker stop/join.
- Consolidated Windows SDK patch, separate pinned lock, Windows bootstrap,
  fresh-build command and normal launcher.

No new performance result is claimed for the close correction. Remaining
Mothman attack drops are documented in STATUS-WINDOWS.md.
Android/Odin 2 Portal support is future work.

Save/reopen/load confirmed manually by LUUKASR1 after the close correction.
A clean build from the consolidated source-only candidate is still pending.

## Launcher 0.1.8-preview

- Interface personalizada em Tk: abas Início, Vídeo, Preparação e Arquivos e suporte.
- Resolução de exibição em janela, tela cheia sem bordas e VSync no launcher.
- Preferências validadas e persistidas separadamente; opção de restaurar padrão.
- Ajuste de janela limitado ao PID iniciado e à classe ps3recomp_d3d12.
- A imagem é ampliada; resolução interna e runtime permanecem iguais. Sem nova compilação para builds compatíveis.
- Testes de persistência, geometria, ambiente, processo, GUI e Win32 sem dados do jogo. Validação real dos novos modos permanece pendente.

## Launcher 0.1.9-preview

- Logo WIN PORT fornecida pelo usuário na tela inicial, com transparência e proporção preservadas.
- Imagem quadrada fornecida pelo usuário na barra lateral e como ícone da janela, executável, instalador e atalhos.
- Paleta vermelha, violeta e laranja alinhada à arte; barra de rolagem escura.
- Configurações de vídeo, runtime, builds e saves preservados. Sem necessidade de recompilar uma build compatível.

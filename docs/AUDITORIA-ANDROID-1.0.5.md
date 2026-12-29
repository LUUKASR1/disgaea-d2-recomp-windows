# Auditoria de desempenho do Android (1.0.5)

Origem: dois registros do mesmo celular (Motorola, Mali-G615 MC2, 4 núcleos rápidos + 4 lentos), um "com `env.txt`" e outro "sem".

## O que os registros mostram

- As duas partidas leram um `env.txt`: o cache aparece em `traducao/overlay/cache`, caminho que só esse arquivo definia. O app gravava o arquivo de novo a cada início, por isso apagar não adiantava.
- O que mudou foram os ajustes. A primeira abriu com VSync ligado, 540p e limite de 60, e passou por 2712x1220, 1080p, 720p e filtros. A segunda abriu com VSync desligado, 720p, sem limite e sem filtros.
- Nenhum dos dois registros do Motorola traz FPS nem o tempo da GPU. As colunas "0.00 ms" não eram medições.

## Corrigido

| Problema | Efeito | Onde |
|---|---|---|
| Quadro atrasado esperava um ciclo a mais, exceto se o jogo abrisse com VSync desligado | Pelo modelo, 17 ms de trabalho davam 37 FPS em vez de 59; 20 ms davam 30 em vez de 50 | `d2_flip_immediate_now` |
| `env.txt` regravado a cada início | Diagnóstico manual era apagado; confundia o jogador | `MainActivity`, `d2_core_entry.cpp` |
| "Desempenho máximo" não direcionava nada em chips com dois grupos de núcleos (4+4) | As threads principais podiam cair nos núcleos lentos | `perf::steer_loop` |
| Dica de desempenho ao Android criada no primeiro quadro, com as threads erradas | O sistema demorava a subir o clock | `perf::hint_frame` |
| Profundidade copiada para a RAM em todo quadro | Memória gasta à toa em GPU de celular | `vulkan_renderer.cpp` |
| Imagem deformada em telas que não são 16:9 | 20:9: proporção 1,42 em vez de 1,78; 4:3: 2,37 | `Renderer::resize` |
| Saída fixa (1080p, 720p, 540p) esticada pelo sistema | Imagem deformada fora de 16:9 | `applyBufferSize` |
| Toque sem contar as faixas pretas | Clique fora do lugar | `gamePoint` |
| "Texto original" ainda carregava a tradução | A opção não valia | `d2_core_entry.cpp` |

## Medição no POCO X6 Pro (Dimensity 8300, Mali-G615 MC6), 2712x1220, padrões do app

| Cena | FPS | GPU | Espera do renderizador pela GPU | Processador |
|---|---|---|---|---|
| Título (2 desenhos) | 37 | 23 ms | 21 ms | folgado |
| Início (90 desenhos), HD ligado | 32 | 25 ms | 23 ms | folgado |
| Mesma cena, Pixel Perfeito (sem FSR) | 42 na média da troca | **9 ms** | 7 ms | folgado |
| Hall (570 desenhos, 88 mil vértices) | 24 | 26 ms | 24 ms | cerca de 17 ms |

O limite era a GPU. Duas causas, corrigidas depois desta medição:

- **O modo HD (FSR), ligado de fábrica, ampliava a imagem 5 vezes por pixel.** O RCAS lê 5 pixels e cada leitura refazia o EASU inteiro (60 leituras por pixel), até com a resolução interna em 100%. Agora o EASU é um passo separado, feito uma vez, e só existe quando há o que ampliar.
- **GPU e processador trabalhavam em fila.** O renderizador esperava a GPU terminar para começar o quadro seguinte, e os tempos se somavam. Agora são dois quadros em voo.

`port/vulkan/tests/present_tests.cpp` cobre os dois com o validador do Vulkan (sincronização incluída): 240 quadros, texturas trocadas a cada quadro, três encaixes de tela e resoluções reduzidas. Diferença de imagem em relação ao FSR antigo: no máximo 4 em 255 com resolução reduzida; em 100%, 0,13% dos pixels de um padrão de teste.

### Depois das duas correções (mesmo aparelho, mesmos ajustes, segundo APK de teste)

| Cena | FPS antes | FPS depois | GPU antes | GPU depois |
|---|---|---|---|---|
| Título | 37 | 59 | 23 ms | 3 ms |
| Hall (587 desenhos, 89 mil vértices) | 24 | 58 a 60 | 26 ms | 8 ms |
| Batalha do episódio 1 | 28 | 52 a 60 | 25 ms | 8 ms |

A espera do renderizador pela GPU caiu de 24 ms para 0,1 ms. Temperatura: folga de 0,64 a 0,74 (antes chegava a 0,94, com 1,0 no limite). A lista do ADPF foi renovada aos 16 s e aos 76 s sem reiniciar o aparelho (mesmo chip MT6897 do RG477M).

**O que sobrou:** quedas na batalha para 50 a 57 FPS com a GPU em 8 ms. O jogo (`ppu main`) e o renderizador esperam um pelo outro dentro de cada quadro; a terceira thread pesada é o sintetizador de som (`spu _synth2`, cerca de 30% de um núcleo o tempo todo).

**Tentativa que não deu certo (terceiro APK):** manter as três threads nos núcleos rápidos e refazer a escolha quando o sistema a desfaz. Medido no mesmo aparelho: Hall 55 FPS em média (antes 59), batalha igual (58). O jogador também notou. Desfeito: a distribuição voltou a ser a do segundo APK. A queda na batalha não vinha do núcleo lento.

**Teste comparativo:** com o modo diagnóstico ligado, Sistema > "Testar Desempenho" mede cinco ajustes na mesma cena, 15 s cada, ida e volta (sem escolher núcleos; duas threads, o padrão; três threads; duas no mesmo grupo de núcleos; padrão com pedido de clock maior). O resultado sai em `[diag] compare result`. A próxima mudança nos núcleos só entra com esse resultado.

### RG477M (Dimensity 8300, Mali-G615 MC6, Android 14, tela 4:3), quarto APK de teste

- Instalado por cima da 1.0.4: saves idênticos, `env.txt` removido, jogo sem remontar.
- **Sem reinício:** 5 aberturas de 45 s e uma sessão de quase 10 minutos com o ADPF renovado várias vezes; mesmo `boot_id` do começo ao fim. Na 1.0.2 este aparelho reiniciava.
- Hall: 60 FPS, 95% dos quadros abaixo de 18 ms, GPU em 1,7 ms (VSync desligado, sem FSR, 1920x1080).
- Teste comparativo: os cinco ajustes deram 59,9 a 60,0 FPS. O aparelho sobra nesta cena, então o teste não separa os ajustes aqui; quem decide é o POCO, onde o sistema segura mais o clock.

## Modo diagnóstico

Opções > Modo diagnóstico, ou Sistema no menu do jogo. A cada 5 segundos grava `[diag]`: FPS, tempo da GPU, tempo do renderizador, espera pela GPU, tempo do jogo, threads mais ocupadas, clock de cada núcleo e temperatura. Desligado, o registro ganha só uma linha `[fps]` a cada 1800 quadros e uma `[config]` a cada mudança de ajuste.

`debug.txt`, ao lado do registro, só é lido com o modo ligado e aceita linhas `NOME=valor` (`D2_PROFILE=1`, `D2_VULKAN_PACE_LOG=1`, `D2_GCM_IMMEDIATE=0`).

## Falta medir antes de mexer

1. **Texturas:** todos os bytes de cada textura usada são conferidos a cada quadro (`textures`).
2. **Vértices:** cada atributo ocupa 16 bytes, até 92 mil vértices por quadro; dá para compactar.
3. **Texturas sem compressão na Mali:** BC vira RGBA8, 4 a 8 vezes maior.
4. **Rotação da tela:** o sistema gira a imagem a cada quadro (`transform=0x2`).
5. **Padrão pesado:** o app abre na resolução da tela.

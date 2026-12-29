# Auditoria de desempenho do Android (1.0.5)

Origem: dois registros do mesmo celular (Motorola, Mali-G615 MC2, 4 núcleos rápidos + 4 lentos), um "com `env.txt`" e outro "sem".

## O que os registros mostram

- As duas partidas leram um `env.txt`: o cache aparece em `traducao/overlay/cache`, caminho que só esse arquivo definia. O app gravava o arquivo de novo a cada início, por isso apagar não adiantava.
- O que mudou foram os ajustes. A primeira abriu com VSync ligado, 540p e limite de 60, e passou por 2712x1220, 1080p, 720p e filtros. A segunda abriu com VSync desligado, 720p, sem limite e sem filtros.
- Nenhum dos dois registros traz FPS nem o tempo da GPU. As colunas "0.00 ms" não eram medições.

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

## Modo diagnóstico

Opções > Modo diagnóstico, ou Sistema no menu do jogo. A cada 5 segundos grava `[diag]`: FPS, tempo da GPU, tempo do renderizador, espera pela GPU, tempo do jogo, threads mais ocupadas, clock de cada núcleo e temperatura. Desligado, o registro ganha só uma linha `[fps]` a cada 1800 quadros e uma `[config]` a cada mudança de ajuste.

`debug.txt`, ao lado do registro, só é lido com o modo ligado e aceita linhas `NOME=valor` (`D2_PROFILE=1`, `D2_VULKAN_PACE_LOG=1`, `D2_GCM_IMMEDIATE=0`).

## Falta medir antes de mexer

1. **Um só quadro em voo:** o renderizador espera a GPU terminar para começar o próximo (`waiting for gpu` no `[diag]`).
2. **Texturas:** todos os bytes de cada textura usada são conferidos a cada quadro (`textures`).
3. **Vértices:** cada atributo ocupa 16 bytes, até 92 mil vértices por quadro; dá para compactar.
4. **Texturas sem compressão na Mali:** BC vira RGBA8, 4 a 8 vezes maior.
5. **Rotação da tela:** o sistema gira a imagem a cada quadro (`transform=0x2`).
6. **Padrão pesado:** o app abre na resolução da tela e com HD (FSR) ligado.

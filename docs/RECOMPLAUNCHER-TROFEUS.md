# Troféus no RecompLauncher (Recomp Achievements)

Este projeto integra o SDK **Recomp Achievements** (`port/third_party/rl_achievements`) no Windows e no Android usando **IDs nativos de PS3** (`rl_ach_native`), sem distribuir nenhum texto ou imagem do jogo no repositório.

## Como funciona no código

- **Inicialização (`port/src/d2_recomp_ach.cpp`):** chama `rl_ach_set_info("disgaea-d2-recomp-windows", D2_RELEASE_VERSION)` e `rl_ach_init("ps3", nullptr, nullptr)`. Fora do RecompLauncher (sem `RL_SESSION`), todas as chamadas não fazem nada.
- **Troféus (`port/src/d2_trophy_lock.cpp`):**
  - Ao registrar o contexto (`sceNpTrophyRegisterContext`), os troféus já conquistados em `gamedata/trophies/*.json` são enviados com `rl_ach_native_earlier(id)`.
  - Ao desbloquear um troféu (`sceNpTrophyUnlockTrophy`), o jogo envia `rl_ach_native(id)`.
  - A **Platina (`id = 0`)** não é enviada como conquista separada: pela especificação do RecompLauncher para PS3, completar todos os troféus da lista concede **Mastered**.
  - Quando o RecompLauncher envia `{"t": "quiet"}`, o aviso local do launcher do Disgaea D2 é suprimido para não duplicar o pop-up na tela (avisos de troféu bloqueado pela trava de cheats continuam aparecendo).
- **Antitrapaça e saves:**
  - Usar cheats marca a sessão como *Casual* (`rl_ach_casual("cheats")`).
  - Carregamentos via `cellSaveData*Load*` sinalizam `rl_ach_save_loaded()`.
- **Windows e Android:**
  - No Windows, `DisgaeaD2Launcher.exe` repassa `RL_SESSION` do processo pai ao `DisgaeaD2Recomp.exe`, e `windows/player_config.py` garante que `RL_SESSION`, `RECOMPLAUNCHER` e `RECOMPLAUNCHER_DATA` nunca fiquem gravados em `DisgaeaD2.ini`.
  - No Android, `MainActivity.passCoreEnvironment()` lê os extras `RL_SESSION` e `RECOMPLAUNCHER` do `Intent` e os exporta via `Os.setenv` antes de iniciar `libd2core.so` / `libd2runtime.so`.

## Como gerar e subir a lista para o RecompLauncher

Como o projeto não distribui nomes nem ícones originais do jogo, gere o JSON e os PNGs localmente a partir do seu próprio `TROPHY.TRP` (ou da sua ISO/pasta do jogo):

```bash
python tools/export_recomplauncher_trophies.py \
  --input "C:\caminho\para\TROPHY.TRP" \
  --out disgaea-d2-recomp-windows.json \
  --icons-dir trophy-icons
```

O script:
- lê os nomes e descrições em inglês do seu `TROPHY.TRP` (`TROP_01.SFM` / `TROP.SFM`);
- gera o JSON no formato nativo de PS3 (`"console": "ps3"`, `"source": "native"`, `"game": "disgaea-d2-recomp-windows"`);
- remove o troféu `0` (Platina), converte os graus (`B → 10`, `S → 25`, `G → 50`) e marca troféus de DLC (`gid > 0`) com `"bonus": true`;
- salva os ícones `<id>.png` em `trophy-icons/` (opcional).

### Testar localmente antes de publicar no site

1. Instale/adicione o jogo no RecompLauncher com uma conta de testador e localize a pasta de dados do RecompLauncher.
2. Copie o arquivo gerado `disgaea-d2-recomp-windows.json` para `achievements/dev-lists/disgaea-d2-recomp-windows.json` dentro da pasta de dados do RecompLauncher.
3. Abra o jogo pelo RecompLauncher: os troféus já conquistados e novos desbloqueios aparecerão na aba **Achievements**.
4. Ao terminar os testes, remova o arquivo de `dev-lists/`.

> Para depurar sem o RecompLauncher, execute o jogo com `RL_ACH_TEST=1` (ou `RL_ACH_TEST=disgaea-d2-recomp-windows.json`) e confira `rl_achievements_test.log`.

### Enviar para o RecompLauncher (ao vivo para todos os jogadores)

1. Acesse o **List Builder** em https://recomplauncher.com/achievements/make (ou o fórum `achievement-sets` no Discord do RecompLauncher) e crie/envie o conjunto de **PS3 (`source: "native"`, `console: "ps3"`)** para `disgaea-d2-recomp-windows` usando os dados e ícones exportados pelo seu `TROPHY.TRP`.
2. Se quiser marcar troféus de história (`"type": "progression"`), o troféu final (`"type": "win"`) ou perdíveis (`"type": "missable"`), faça essa classificação no List Builder antes do envio para revisão da equipe do RecompLauncher.
3. Não adicione o arquivo gerado nem os ícones ao Git.

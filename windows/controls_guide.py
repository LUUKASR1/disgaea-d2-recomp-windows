"""Read-only guide for the keyboard fallback in the pinned Windows runtime."""
import tkinter as tk


# These are pad equivalents, not hard-coded actions: the game decides what
# each PS3 button does in the current menu or battle state.
KEY_BINDINGS = (
    ('↑  ↓  ←  →', 'Direcional / analógico esquerdo'),
    ('Z', 'Cruz (×) — confirmar'),
    ('X', 'Círculo (○) — voltar / cancelar'),
    ('A', 'Quadrado (□)'),
    ('S', 'Triângulo (△)'),
    ('Q / W', 'L1 / R1'),
    ('1 / 2', 'L2 / R2'),
    ('Enter', 'START'),
    ('Tab', 'SELECT'),
)


def build_controls_guide(page, label, card):
    """Fill the page with the launcher's own `label` and `card` helpers, which bring the theme and the translation."""
    label(page, 'COMANDOS DO JOGADOR', 10, 'GOLD', True).pack_configure(pady=(4, 2))
    label(page, 'Guia de comandos', 26, bold=True).pack_configure(pady=(0, 4))
    label(page, 'Use o teclado com a janela do jogo em foco e sem controle conectado. '
                'Um controle conectado tem prioridade sobre o teclado.', color='MUTED')
    table = card(page)
    for row, (key, action) in enumerate((('TECLA', 'BOTÃO / FUNÇÃO'),) + KEY_BINDINGS):
        line = tk.Frame(table)
        line.pack(fill='x', pady=(0, 9))
        # fixed first column: the keys never wrap, whatever the language
        cell = tk.Frame(line, width=150, height=22)
        cell.pack_propagate(False)
        cell.pack(side='left')
        label(cell, key, 11 if row else 10, 'GOLD', True).pack_configure(pady=0)
        label(line, action, 11 if row else 10, 'TEXT' if row else 'GOLD', not row, wrap=480).pack_configure(side='left', pady=0)
    label(page, 'As funções dos botões podem variar conforme o menu e a situação da batalha. '
                'Este guia mostra o mapeamento atual; não altera os comandos.', 10, 'MUTED')
    mouse = card(page)
    label(mouse, 'MOUSE', 12, 'GOLD', True)
    label(mouse, 'No launcher: clique nos botões e nas opções normalmente.')
    label(mouse, 'Dentro do jogo: seleção direta de menus, personagens e casas pelo ponteiro '
                 'ainda não está disponível. Use o teclado ou um controle.', color='MUTED')
    tip = card(page)
    label(tip, 'DICA DO PRINNY', 12, 'GOLD', True)
    label(tip, 'O teclado não respondeu? Desconecte o controle e clique na janela do jogo '
               'para devolver o foco a ela. Ao trocar de janela, o jogo deixa de receber as teclas.', color='MUTED')

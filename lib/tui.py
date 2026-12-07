#!/usr/bin/env python3
"""Portable full-screen terminal interface for NOC Tools."""

from __future__ import annotations

import curses
import subprocess
import sys
import textwrap
from pathlib import Path


ACTIONS = [
    ("Visão geral", "home", "Resumo e últimos testes"),
    ("Ping", "ping", "Alcance ICMP e perda de pacotes"),
    ("DNS", "dns", "Consulta A ou PTR reverso"),
    ("Rota", "route", "Caminho até o destino"),
    ("Monitor RX/TX", "monitor", "Tráfego real por interface, ao vivo"),
    ("Meu IP", "ip", "Endereços locais e públicos"),
    ("Histórico", "list", "Consultar testes armazenados"),
    ("Mostrar teste", "show", "Abrir evidência e resultado"),
    ("Comparar testes", "compare", "Ver diferenças entre execuções"),
    ("Excluir teste", "delete", "Remover um registro específico do histórico"),
    ("Limpar histórico", "clear", "Apagar todos os registros salvos"),
    ("Exportar backup", "export", "Levar histórico para outro computador"),
    ("Importar backup", "import", "Adicionar histórico de um arquivo"),
    ("Dependências", "doctor", "Conferir dependências instaladas"),
    ("Sobre / versão", "about", "Informações do projeto"),
    ("Sair", "exit", "Fechar a interface"),
]


def content_origin(columns: int) -> int:
    return max(21, min(26, columns // 3)) + 3


def safe_add(window: curses.window, y: int, x: int, text: str, width: int, attr: int = 0) -> None:
    height, columns = window.getmaxyx()
    if 0 <= y < height and 0 <= x < columns and width > 0:
        try:
            window.addnstr(y, x, text, min(width, columns - x - 1), attr)
        except curses.error:
            pass


def initialize_colors() -> dict[str, int]:
    curses.start_color()
    try:
        curses.use_default_colors()
    except curses.error:
        pass
    if curses.COLORS >= 256:
        colors = {
            "navy": 17, "cyan": 45, "blue": 33, "orange": 214,
            "red": 203, "muted": 245, "base_bg": 236, "panel_bg": 238,
        }
    else:
        colors = {
            "navy": curses.COLOR_BLUE,
            "cyan": curses.COLOR_CYAN,
            "blue": curses.COLOR_BLUE,
            "orange": curses.COLOR_YELLOW,
            "red": curses.COLOR_RED,
            "muted": curses.COLOR_WHITE,
            "base_bg": curses.COLOR_BLACK,
            "panel_bg": curses.COLOR_BLUE,
        }
    background = colors["base_bg"]
    panel_background = colors["panel_bg"]
    pairs = {
        1: (curses.COLOR_WHITE, colors["navy"]),
        2: (curses.COLOR_BLACK, colors["cyan"]),
        3: (colors["cyan"], background),
        4: (colors["blue"], background),
        5: (colors["orange"], background),
        6: (colors["red"], background),
        7: (colors["muted"], background),
        8: (curses.COLOR_WHITE, background),
        9: (curses.COLOR_WHITE, panel_background),
        10: (colors["muted"], panel_background),
        11: (colors["cyan"], panel_background),
        12: (colors["blue"], panel_background),
        13: (colors["orange"], panel_background),
        14: (curses.COLOR_WHITE, panel_background),
    }
    for pair, (foreground, background) in pairs.items():
        try:
            curses.init_pair(pair, foreground, background)
        except curses.error:
            curses.init_pair(pair, curses.COLOR_WHITE, curses.COLOR_BLACK)
    return {"header": curses.color_pair(1), "selected": curses.color_pair(2) | curses.A_BOLD,
            "cyan": curses.color_pair(3), "blue": curses.color_pair(4),
            "orange": curses.color_pair(5), "red": curses.color_pair(6),
            "muted": curses.color_pair(7), "panel": curses.color_pair(9),
            "panel_muted": curses.color_pair(10), "panel_cyan": curses.color_pair(11),
            "panel_blue": curses.color_pair(12), "panel_orange": curses.color_pair(13),
            "input": curses.color_pair(14)}


def recent_tests(cli: str) -> list[str]:
    try:
        result = subprocess.run([cli, "test", "list"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return []
    lines = [line.rstrip() for line in result.stdout.splitlines() if line.strip()]
    if len(lines) > 1 and lines[0].lstrip().startswith("ID"):
        return lines[1:5]
    return []


def draw_screen(stdscr: curses.window, selected: int, colors: dict[str, int], cli: str) -> None:
    try:
        stdscr.bkgd(" ", curses.color_pair(8))
    except curses.error:
        pass
    stdscr.erase()
    rows, columns = stdscr.getmaxyx()
    if rows < 23 or columns < 64:
        safe_add(stdscr, 0, 0, "NOC Tools precisa de uma janela de pelo menos 64x23.", columns, colors["orange"])
        safe_add(stdscr, 2, 0, "Aumente o terminal ou pressione q para sair.", columns, colors["muted"])
        stdscr.refresh()
        return

    title = "  NOC TOOLS   ·   DIAGNÓSTICO DE REDE"
    safe_add(stdscr, 0, 0, " " * (columns - 1), columns, colors["header"])
    safe_add(stdscr, 0, 1, title, columns - 2, colors["header"] | curses.A_BOLD)
    safe_add(stdscr, 1, 1, "READ-ONLY  /  LOCAL  /  PORTÁTIL", columns - 2, colors["muted"])
    side_width = max(21, min(26, columns // 3))
    try:
        for y in range(2, rows - 2):
            stdscr.addch(y, side_width, curses.ACS_VLINE, colors["muted"])
    except curses.error:
        pass

    safe_add(stdscr, 3, 2, "MENU", side_width - 4, colors["muted"] | curses.A_BOLD)
    for index, (label, _, _) in enumerate(ACTIONS):
        y = 4 + index
        if y >= rows - 3:
            break
        marker = "›" if index == selected else " "
        text = f" {marker} {index + 1:02d}  {label}"
        action = ACTIONS[index][1]
        if index == selected:
            attr = colors["selected"]
        elif action in {"ping", "dns", "route", "monitor", "ip"}:
            attr = colors["blue"]
        elif action in {"exit", "clear"}:
            attr = colors["red"]
        elif action == "delete":
            attr = colors["orange"]
        elif action in {"doctor", "about"}:
            attr = colors["orange"]
        else:
            attr = curses.A_NORMAL
        safe_add(stdscr, y, 1, text, side_width - 2, attr)

    safe_add(stdscr, rows - 3, 1, "↑↓ navegar  Enter abrir", side_width - 2, colors["muted"])
    safe_add(stdscr, rows - 2, 1, "q sair", side_width - 2, colors["muted"])

    content_x = side_width + 3
    content_width = columns - content_x - 2
    label, action, description = ACTIONS[selected]
    safe_add(stdscr, 3, content_x, "NOC  /  " + label.upper(), content_width, colors["cyan"] | curses.A_BOLD)
    safe_add(stdscr, 5, content_x, label, content_width, curses.A_BOLD)
    safe_add(stdscr, 6, content_x, description, content_width, colors["muted"])
    safe_add(stdscr, 8, content_x, "─" * max(1, content_width), content_width, colors["muted"])
    panel_bottom = min(rows - 4, 21)
    for y in range(9, panel_bottom):
        try:
            stdscr.addstr(y, content_x, " " * content_width, colors["panel"])
        except curses.error:
            pass

    if action == "home":
        safe_add(stdscr, 10, content_x + 2, "FLUXO DO DIAGNÓSTICO", content_width - 2, colors["panel_muted"] | curses.A_BOLD)
        safe_add(stdscr, 12, content_x + 2, "COLETAR  →  VALIDAR  →  ARMAZENAR  →  COMPARAR", content_width - 2, colors["panel_cyan"])
        safe_add(stdscr, 13, content_x + 2, "Salvar é opcional · histórico local · destinos escolhidos por você", content_width - 2, colors["panel_muted"])
        safe_add(stdscr, 16, content_x + 2, "TESTES RECENTES", content_width - 2, colors["panel_orange"] | curses.A_BOLD)
        recent = recent_tests(cli)
        if recent:
            for offset, line in enumerate(recent):
                safe_add(stdscr, 17 + offset, content_x + 2, line, content_width - 2, colors["panel"])
        else:
            safe_add(stdscr, 17, content_x + 2, "Ainda não há testes salvos.", content_width - 2, colors["panel_muted"])
    else:
        safe_add(stdscr, 10, content_x + 2, "AÇÃO", content_width - 2, colors["panel_orange"] | curses.A_BOLD)
        details = {
            "ping": ["Informe o IP ou hostname que deseja testar.", "Quantidade padrão: 3 pacotes · ajustável de 1 a 100."],
            "dns": ["Domínio consulta A · endereço IP consulta PTR.", "Usa o resolvedor de nomes configurado neste Linux."],
            "route": ["Informe o IP ou hostname de destino.", "Até 30 saltos · observa o caminho sem alterar rotas."],
            "monitor": ["RX/TX lidos dos contadores reais da interface.", "Ao vivo · somente leitura · sem captura de pacotes."],
            "ip": ["Mostra os endereços locais desta máquina.", "A consulta de IP público pode contatar um serviço externo."],
            "list": ["Consulte os testes armazenados localmente.", "Abra um registro para ver evidências e parâmetros."],
            "show": ["Informe o ID numérico do teste salvo.", "Exibe resultado normalizado e evidência coletada."],
            "compare": ["Informe os dois IDs que deseja comparar.", "Compara status e métricas disponíveis nos registros."],
            "delete": ["Informe o ID do registro a remover.", "A exclusão pede confirmação antes de alterar o histórico."],
            "clear": ["Remove todos os testes salvos neste computador.", "Será necessário digitar APAGAR para confirmar."],
            "export": ["Escolha onde criar o arquivo de backup.", "Leve o arquivo para restaurar o histórico em outro PC."],
            "import": ["Informe o caminho do arquivo JSON de backup.", "A importação preserva registros existentes."],
            "doctor": ["Verifica as ferramentas disponíveis neste sistema.", "Não instala pacotes nem altera configurações."],
            "about": ["NOC Tools · diagnóstico de rede para Linux.", "CLI portátil · histórico opcional · modo somente leitura."],
        }
        for offset, line in enumerate(details.get(action, ["Pressione Enter para continuar."])):
            safe_add(stdscr, 12 + offset, content_x + 2, line, content_width - 2,
                     colors["panel"] if offset == 0 else colors["panel_muted"])
        if action in {"ping", "dns", "route"}:
            safe_add(stdscr, 16, content_x + 2, "DESTINO  ·  sempre informado por você; nenhum IP predefinido", content_width - 2, colors["panel_orange"])
        elif action == "monitor":
            safe_add(stdscr, 16, content_x + 2, "CONTROLES  ·  ←/→ interface   Espaço pausar   q voltar", content_width - 2, colors["panel_orange"])

    safe_add(stdscr, rows - 2, content_x, "Enter abrir  ·  ↑↓ navegar  ·  q sair", content_width, colors["muted"])
    stdscr.refresh()


def prompt(stdscr: curses.window, colors: dict[str, int], message: str) -> str:
    _, columns = stdscr.getmaxyx()
    content_x = content_origin(columns)
    content_width = columns - content_x - 2
    for y in range(9, 20):
        try:
            stdscr.addstr(y, content_x, " " * content_width, colors["panel"])
        except curses.error:
            pass
    safe_add(stdscr, 10, content_x, "ENTRADA", content_width, colors["panel_muted"] | curses.A_BOLD)
    safe_add(stdscr, 12, content_x, message, content_width, colors["panel_cyan"] | curses.A_BOLD)
    safe_add(stdscr, 14, content_x, "▏" + " " * max(1, content_width - 2) + "▕", content_width, colors["panel_cyan"])
    safe_add(stdscr, 16, content_x, "Digite e pressione Enter · campo vazio usa o padrão indicado", content_width, colors["panel_muted"])
    field_x = content_x + 2
    field_width = max(1, content_width - 4)
    value = ""
    try:
        try:
            curses.curs_set(1)
        except curses.error:
            pass
        while True:
            shown = value[-max(1, field_width - 1):]
            safe_add(stdscr, 14, field_x, " " + shown.ljust(max(0, field_width - 1)), field_width, colors["input"])
            try:
                stdscr.move(14, min(field_x + 1 + len(shown), field_x + field_width - 1))
            except curses.error:
                pass
            stdscr.refresh()
            try:
                key = stdscr.get_wch()
            except curses.error:
                continue
            if key in ("\n", "\r", curses.KEY_ENTER):
                return value.strip()
            if key in ("\x1b",):
                return ""
            if key in (curses.KEY_BACKSPACE, "\b", "\x7f", 8, 127):
                value = value[:-1]
            elif isinstance(key, str) and key.isprintable() and len(value) < 256:
                value += key
    finally:
        try:
            curses.curs_set(0)
        except curses.error:
            pass


def confirm_save(stdscr: curses.window, colors: dict[str, int]) -> bool:
    answer = prompt(stdscr, colors, "Salvar resultado no histórico? [s/N]:")
    return answer.casefold() in {"s", "sim", "y", "yes"}


def show_output(stdscr: curses.window, colors: dict[str, int], title: str, output: str, status: int) -> None:
    rows, columns = stdscr.getmaxyx()
    pane_x = content_origin(columns)
    pane_width = columns - pane_x - 2
    card_width = min(pane_width, 110)
    card_x = pane_x + max(0, (pane_width - card_width) // 2)
    card_height = min(rows - 4, max(14, len(output.splitlines()) + 10))
    card_top = max(2, (rows - card_height) // 2 - 1)
    card_bottom = min(rows - 3, card_top + card_height)
    content_width = card_width - 4
    raw_lines = output.splitlines() or ["O comando terminou sem saída."]
    lines = [part for line in raw_lines for part in (textwrap.wrap(line, content_width) or [""])]
    offset = 0
    page_height = max(1, card_bottom - card_top - 9)
    while True:
        try:
            stdscr.bkgd(" ", curses.color_pair(8))
        except curses.error:
            pass
        stdscr.erase()
        safe_add(stdscr, 0, 0, " " * (columns - 1), columns, colors["header"])
        safe_add(stdscr, 0, 1, "  NOC TOOLS   ·   RESULTADO", columns - 2, colors["header"] | curses.A_BOLD)
        for y in range(card_top, card_bottom):
            try:
                stdscr.addstr(y, card_x, " " * card_width, colors["panel"])
            except curses.error:
                pass
        safe_add(stdscr, card_top + 1, card_x + 2, title.upper(), content_width, colors["panel_cyan"] | curses.A_BOLD)
        safe_add(stdscr, card_top + 3, card_x + 2, "STATUS: " + ("CONCLUÍDO" if status == 0 else f"CÓDIGO {status}"), content_width,
                 colors["panel_cyan"] if status == 0 else colors["panel_orange"])
        for index, line in enumerate(lines[offset:offset + page_height]):
            safe_add(stdscr, card_top + 5 + index, card_x + 2, line, content_width, colors["panel"])
        safe_add(stdscr, rows - 2, pane_x, "↑/↓ rolar  ·  PgUp/PgDn página  ·  Enter voltar", pane_width, colors["muted"])
        stdscr.refresh()
        key = stdscr.getch()
        if key in (10, 13, ord("q"), 27):
            return
        if key in (curses.KEY_DOWN, ord("j")):
            offset = min(max(0, len(lines) - page_height), offset + 1)
        elif key in (curses.KEY_UP, ord("k")):
            offset = max(0, offset - 1)
        elif key == curses.KEY_NPAGE:
            offset = min(max(0, len(lines) - page_height), offset + page_height)
        elif key == curses.KEY_PPAGE:
            offset = max(0, offset - page_height)


def execute(stdscr: curses.window, cli: str, command: list[str], colors: dict[str, int]) -> None:
    if command[0] == "monitor":
        curses.def_prog_mode()
        curses.endwin()
        try:
            subprocess.run([cli, *command], check=False)
        except OSError as error:
            print(f"Não foi possível abrir o monitor: {error}", file=sys.stderr)
        curses.reset_prog_mode()
        stdscr.clear()
        stdscr.refresh()
        return

    rows, columns = stdscr.getmaxyx()
    content_x = content_origin(columns)
    safe_add(stdscr, rows - 4, content_x, "Executando diagnóstico…", columns - content_x - 2, curses.A_BOLD)
    stdscr.refresh()
    try:
        result = subprocess.run([cli, *command], capture_output=True, text=True, check=False)
        output = result.stdout
        if result.stderr:
            output = f"{output}\n{result.stderr}" if output else result.stderr
        show_output(stdscr, colors, " ".join(command[:2]), output, result.returncode)
    except OSError as error:
        show_output(stdscr, colors, "Falha ao executar", str(error), 1)


def action_command(stdscr: curses.window, colors: dict[str, int], action: str) -> list[str] | None:
    if action in {"ping", "dns", "route"}:
        if action == "ping":
            target = prompt(stdscr, colors, "IP ou hostname para ping:")
            if not target:
                return None
            packet_count = prompt(stdscr, colors, "Quantidade de pacotes [3] (1–100):") or "3"
            if not packet_count.isdecimal() or not 1 <= int(packet_count) <= 100:
                _, columns = stdscr.getmaxyx()
                content_x = content_origin(columns)
                safe_add(stdscr, 18, content_x, "Use um número inteiro entre 1 e 100.", columns - content_x - 2, colors["red"])
                stdscr.refresh()
                stdscr.getch()
                return None
            command = ["ping", target, "--count", str(int(packet_count))]
        elif action == "dns":
            target = prompt(stdscr, colors, "Domínio (A) ou endereço IP (PTR):")
            command = [action, target] if target else []
        else:
            target = prompt(stdscr, colors, "IP ou hostname para rota:")
            command = [action, target] if target else []
        if not command:
            return None
        if confirm_save(stdscr, colors):
            command.append("--save")
        return command
    if action == "ip":
        command = ["ip"]
        if confirm_save(stdscr, colors):
            command.append("--save")
        return command
    if action == "monitor":
        return ["monitor"]
    if action == "list":
        return ["test", "list"]
    if action == "show":
        test_id = prompt(stdscr, colors, "ID do teste:")
        return ["test", "show", test_id] if test_id else None
    if action == "compare":
        first = prompt(stdscr, colors, "Primeiro ID:")
        second = prompt(stdscr, colors, "Segundo ID:")
        return ["test", "compare", first, second] if first and second else None
    if action == "delete":
        test_id = prompt(stdscr, colors, "ID do teste que deseja excluir:")
        if not test_id:
            return None
        answer = prompt(stdscr, colors, f"Digite SIM para excluir o teste #{test_id}:")
        return ["test", "delete", test_id, "--yes"] if answer == "SIM" else None
    if action == "clear":
        answer = prompt(stdscr, colors, "Digite APAGAR para remover todo o histórico:")
        return ["test", "clear", "--confirm", "APAGAR"] if answer == "APAGAR" else None
    if action in {"export", "import"}:
        path = prompt(stdscr, colors, "Caminho do arquivo:")
        verb = "export" if action == "export" else "import"
        return ["backup", verb, path] if path else None
    if action in {"doctor", "about"}:
        return [action]
    return None


def main(stdscr: curses.window, cli: str) -> int:
    curses.curs_set(0)
    stdscr.keypad(True)
    colors = initialize_colors()
    selected = 0
    while True:
        draw_screen(stdscr, selected, colors, cli)
        key = stdscr.getch()
        if key in (curses.KEY_UP, ord("k")):
            selected = (selected - 1) % len(ACTIONS)
        elif key in (curses.KEY_DOWN, ord("j")):
            selected = (selected + 1) % len(ACTIONS)
        elif key in (ord("q"), ord("Q"), 27):
            return 0
        elif key in (curses.KEY_ENTER, 10, 13):
            action = ACTIONS[selected][1]
            if action == "exit":
                return 0
            command = action_command(stdscr, colors, action)
            if command:
                execute(stdscr, cli, command, colors)
        elif ord("1") <= key <= ord("9"):
            selected = (key - ord("1")) % len(ACTIONS)


def run() -> int:
    if len(sys.argv) != 2:
        print("Uso interno: tui.py <caminho-para-noc.sh>", file=sys.stderr)
        return 2
    cli = str(Path(sys.argv[1]).resolve())
    try:
        curses.wrapper(main, cli)
    except curses.error as error:
        print(f"Interface de terminal indisponível: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(run())

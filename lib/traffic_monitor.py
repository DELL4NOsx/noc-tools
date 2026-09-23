#!/usr/bin/env python3
"""Read-only live interface traffic monitor using Linux interface counters."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

try:
    import curses
except ImportError:
    curses = None

CURSES_ERRORS = (curses.error,) if curses is not None else ()


SYS_CLASS_NET = Path("/sys/class/net")
PROC_NET_ROUTE = Path("/proc/net/route")
PROC_NET_IPV6_ROUTE = Path("/proc/net/ipv6_route")
LEVELS = "▁▂▃▄▅▆▇█"


def list_interfaces(root: Path = SYS_CLASS_NET) -> list[str]:
    try:
        return sorted(entry.name for entry in root.iterdir() if entry.is_dir())
    except OSError:
        return []


def read_counters(interface: str, root: Path = SYS_CLASS_NET) -> dict[str, int]:
    if not interface or interface in {".", ".."} or "/" in interface or "\0" in interface:
        raise ValueError("Nome de interface inválido.")
    stats = root / interface / "statistics"
    names = (
        "rx_bytes", "tx_bytes", "rx_packets", "tx_packets",
        "rx_errors", "tx_errors", "rx_dropped", "tx_dropped",
    )
    try:
        return {name: int((stats / name).read_text(encoding="ascii").strip()) for name in names}
    except FileNotFoundError as error:
        raise OSError(f"Contadores indisponíveis para a interface {interface}.") from error
    except ValueError as error:
        raise OSError(f"Contador inválido na interface {interface}.") from error


def default_interface(route_file: Path = PROC_NET_ROUTE,
                      ipv6_route_file: Path = PROC_NET_IPV6_ROUTE) -> str | None:
    try:
        lines = route_file.read_text(encoding="ascii").splitlines()[1:]
    except OSError:
        return None
    candidates: list[tuple[int, str]] = []
    for line in lines:
        fields = line.split()
        if len(fields) < 8 or fields[1] != "00000000":
            continue
        try:
            flags, metric = int(fields[3], 16), int(fields[6])
        except ValueError:
            continue
        if flags & 1:
            candidates.append((metric, fields[0]))
    if candidates:
        return min(candidates)[1]
    try:
        ipv6_lines = ipv6_route_file.read_text(encoding="ascii").splitlines()
    except OSError:
        return None
    ipv6_candidates: list[tuple[int, str]] = []
    for line in ipv6_lines:
        fields = line.split()
        if len(fields) < 10 or fields[0] != "0" * 32 or fields[1] != "00":
            continue
        try:
            metric, flags = int(fields[5], 16), int(fields[8], 16)
        except ValueError:
            continue
        if flags & 1:
            ipv6_candidates.append((metric, fields[9]))
    return min(ipv6_candidates)[1] if ipv6_candidates else None


def initial_interface(interfaces: list[str], route_file: Path = PROC_NET_ROUTE) -> str | None:
    preferred = default_interface(route_file)
    if preferred in interfaces:
        return preferred
    non_loopback = [name for name in interfaces if name != "lo"]
    return non_loopback[0] if non_loopback else (interfaces[0] if interfaces else None)


def rates(previous: dict[str, int], current: dict[str, int], elapsed: float) -> dict[str, float]:
    if elapsed <= 0:
        return {key: 0.0 for key in ("rx_bytes", "tx_bytes", "rx_packets", "tx_packets")}
    result: dict[str, float] = {}
    for key in ("rx_bytes", "tx_bytes", "rx_packets", "tx_packets"):
        delta = current[key] - previous[key]
        result[key] = max(0, delta) / elapsed
    return result


def format_rate(value: float) -> str:
    amount = max(0.0, value)
    for unit in ("B/s", "KiB/s", "MiB/s", "GiB/s"):
        if amount < 1024 or unit == "GiB/s":
            return f"{amount:,.1f} {unit}"
        amount /= 1024
    return "0.0 B/s"


def format_bytes(value: int) -> str:
    amount = max(0, value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if amount < 1024 or unit == "TiB":
            return f"{amount:,.1f} {unit}"
        amount /= 1024
    return "0.0 B"


def sparkline(values: list[float], width: int) -> str:
    if width <= 0:
        return ""
    points = values[-width:]
    points = [0.0] * max(0, width - len(points)) + points
    peak = max(points, default=0.0)
    if peak <= 0:
        return "·" * width
    return "".join(LEVELS[min(len(LEVELS) - 1, int(value / peak * (len(LEVELS) - 1)))] for value in points)


def _colors(curses) -> dict[str, int]:
    curses.start_color()
    try:
        curses.use_default_colors()
    except curses.error:
        pass
    if curses.COLORS >= 256:
        palette = {
            "navy": 17, "cyan": 45, "blue": 33, "orange": 214,
            "red": 203, "muted": 245, "background": 236, "panel": 238,
        }
    else:
        palette = {"navy": curses.COLOR_BLUE, "cyan": curses.COLOR_CYAN,
                   "blue": curses.COLOR_BLUE, "orange": curses.COLOR_YELLOW,
                   "red": curses.COLOR_RED, "muted": curses.COLOR_WHITE,
                   "background": curses.COLOR_BLACK, "panel": curses.COLOR_BLUE}
    background = palette["background"]
    panel = palette["panel"]
    pairs = {
        1: (curses.COLOR_WHITE, palette["navy"]),
        2: (palette["cyan"], background),
        3: (palette["blue"], background),
        4: (palette["orange"], background),
        5: (palette["red"], background),
        6: (curses.COLOR_WHITE, background),
        7: (palette["muted"], background),
        8: (curses.COLOR_WHITE, panel),
        9: (palette["cyan"], panel),
        10: (palette["blue"], panel),
        11: (palette["orange"], panel),
        12: (palette["muted"], panel),
        13: (palette["red"], panel),
    }
    for index, (foreground, back) in pairs.items():
        try:
            curses.init_pair(index, foreground, back)
        except curses.error:
            curses.init_pair(index, curses.COLOR_WHITE, curses.COLOR_BLACK)
    return {"header": curses.color_pair(1) | curses.A_BOLD,
            "cyan": curses.color_pair(2), "blue": curses.color_pair(3),
            "orange": curses.color_pair(4), "red": curses.color_pair(5),
            "bg": curses.color_pair(6), "muted": curses.color_pair(7) | curses.A_DIM,
            "panel": curses.color_pair(8), "panel_cyan": curses.color_pair(9),
            "panel_blue": curses.color_pair(10), "panel_orange": curses.color_pair(11),
            "panel_muted": curses.color_pair(12) | curses.A_DIM,
            "panel_red": curses.color_pair(13)}


def _add(window, y: int, x: int, text: str, width: int, attr: int = 0) -> None:
    height, columns = window.getmaxyx()
    if 0 <= y < height and 0 <= x < columns and width > 0:
        try:
            window.addnstr(y, x, text, min(width, columns - x - 1), attr)
        except CURSES_ERRORS:  # redraw may race with a terminal resize
            pass


def _draw(stdscr, colors: dict[str, int], interfaces: list[str], selected: int,
          paused: bool, rx_rate: float, tx_rate: float, rx_packets: float,
          tx_packets: float, current: dict[str, int], rx_history: list[float],
          tx_history: list[float], default_if: str | None, error: str | None) -> None:
    import curses

    stdscr.bkgd(" ", colors["bg"])
    stdscr.erase()
    rows, columns = stdscr.getmaxyx()
    if rows < 21 or columns < 68:
        _add(stdscr, 0, 1, "Monitor de tráfego: aumente o terminal para pelo menos 68x21.", columns - 2, colors["orange"])
        _add(stdscr, 2, 1, "q sair", columns - 2, colors["muted"])
        stdscr.refresh()
        return

    _add(stdscr, 0, 0, " " * (columns - 1), columns, colors["header"])
    _add(stdscr, 0, 1, "NOC TOOLS   /   MONITOR DE TRÁFEGO   ·   SOMENTE LEITURA", columns - 2, colors["header"])
    for y, x, width in (
        (2, 1, columns - 2), (4, 1, columns - 2),
        *((line, 2, (columns - 6) // 2) for line in range(6, 11)),
        *((line, (columns - 6) // 2 + 4, (columns - 6) // 2) for line in range(6, 11)),
        *((line, 2, columns - 4) for line in range(11, 15)),
        *((line, 2, columns - 4) for line in range(15, 20)),
    ):
        try:
            stdscr.addstr(y, x, " " * width, colors["panel"])
        except curses.error:
            pass
    selected_if = interfaces[selected] if interfaces else "indisponível"
    state = "PAUSADO" if paused else "AO VIVO · 1 s"
    _add(stdscr, 2, 2, f"INTERFACE  {selected_if}", columns - 22, colors["panel_cyan"] | curses.A_BOLD)
    _add(stdscr, 2, columns - 16, state, 14, colors["panel_orange"] if paused else colors["panel_cyan"])
    if selected_if == default_if:
        _add(stdscr, 3, 2, "ROTA PADRÃO", 16, colors["panel_orange"])

    tab_y = 4
    tab_text = "  " + "     ".join(
        f"[{name}]" if idx == selected else name for idx, name in enumerate(interfaces)
    )
    _add(stdscr, tab_y, 2, tab_text, columns - 4, colors["panel_cyan"])
    try:
        stdscr.hline(5, 1, curses.ACS_HLINE, columns - 3)
    except curses.error:
        pass

    half = (columns - 6) // 2
    _add(stdscr, 7, 3, "↓  RECEBIDO (RX)", half, colors["panel_blue"] | curses.A_BOLD)
    _add(stdscr, 7, half + 5, "↑  ENVIADO (TX)", half, colors["panel_orange"] | curses.A_BOLD)
    _add(stdscr, 9, 3, format_rate(rx_rate), half, colors["panel_blue"] | curses.A_BOLD)
    _add(stdscr, 9, half + 5, format_rate(tx_rate), half, colors["panel_orange"] | curses.A_BOLD)
    _add(stdscr, 10, 3, f"{rx_packets:.1f} pacotes/s", half, colors["panel_muted"])
    _add(stdscr, 10, half + 5, f"{tx_packets:.1f} pacotes/s", half, colors["panel_muted"])

    graph_width = max(8, min(columns - 8, 160))
    _add(stdscr, 12, 3, "RX  " + sparkline(rx_history, graph_width), columns - 5, colors["panel_blue"])
    _add(stdscr, 13, 3, "TX  " + sparkline(tx_history, graph_width), columns - 5, colors["panel_orange"])
    _add(stdscr, 15, 3, "TOTAL DESDE A ATIVAÇÃO DA INTERFACE", columns - 6, colors["panel_muted"] | curses.A_BOLD)
    _add(stdscr, 16, 3,
         f"RX {format_bytes(current.get('rx_bytes', 0))}   ·   "
         f"TX {format_bytes(current.get('tx_bytes', 0))}", columns - 6, colors["panel"])
    _add(stdscr, 18, 3,
         f"Erros RX/TX: {current.get('rx_errors', 0)}/{current.get('tx_errors', 0)}"
         f"   ·   Descartes RX/TX: {current.get('rx_dropped', 0)}/{current.get('tx_dropped', 0)}",
         columns - 6, colors["panel_muted"])
    if error:
        _add(stdscr, rows - 4, 2, error, columns - 4, colors["panel_red"])
    _add(stdscr, rows - 2, 2, "←/→ interface   Espaço pausar/retomar   r zerar gráfico   q sair", columns - 4, colors["muted"])
    stdscr.refresh()


def _curses_main(stdscr, interface: str | None) -> int:
    import curses

    try:
        curses.curs_set(0)
    except curses.error:
        pass
    stdscr.keypad(True)
    colors = _colors(curses)
    interfaces = list_interfaces()
    if interface and interface not in interfaces:
        raise ValueError(f"Interface não encontrada: {interface}")
    default_if = initial_interface(interfaces)
    selected = interfaces.index(interface) if interface else (interfaces.index(default_if) if default_if else 0)
    previous = read_counters(interfaces[selected]) if interfaces else {}
    last_sample = time.monotonic()
    rx_rate = tx_rate = rx_packets = tx_packets = 0.0
    rx_history: list[float] = []
    tx_history: list[float] = []
    paused = False
    error = None
    stdscr.timeout(1000)

    while True:
        current = previous
        if interfaces:
            try:
                current = read_counters(interfaces[selected])
                if not paused and time.monotonic() - last_sample >= 1.0:
                    elapsed = time.monotonic() - last_sample
                    measured = rates(previous, current, elapsed)
                    rx_rate, tx_rate = measured["rx_bytes"], measured["tx_bytes"]
                    rx_packets, tx_packets = measured["rx_packets"], measured["tx_packets"]
                    rx_history.append(rx_rate)
                    tx_history.append(tx_rate)
                    rx_history, tx_history = rx_history[-72:], tx_history[-72:]
                    previous, last_sample = current, time.monotonic()
                error = None
            except (OSError, ValueError) as failure:
                error = str(failure)
        else:
            error = "Nenhuma interface de rede foi encontrada em /sys/class/net."

        _draw(stdscr, colors, interfaces, selected, paused, rx_rate, tx_rate,
              rx_packets, tx_packets, current, rx_history, tx_history, default_if, error)
        key = stdscr.getch()
        if key in (ord("q"), ord("Q"), 27):
            return 0
        if interfaces and key in (curses.KEY_LEFT, curses.KEY_RIGHT):
            step = -1 if key == curses.KEY_LEFT else 1
            selected = (selected + step) % len(interfaces)
            previous = read_counters(interfaces[selected])
            last_sample = time.monotonic()
            rx_rate = tx_rate = rx_packets = tx_packets = 0.0
            rx_history.clear()
            tx_history.clear()
            error = None
        elif key == ord(" "):
            paused = not paused
            previous = read_counters(interfaces[selected]) if interfaces else {}
            last_sample = time.monotonic()
        elif key in (ord("r"), ord("R")):
            rx_history.clear()
            tx_history.clear()


def text_monitor(interface: str | None) -> int:
    interfaces = list_interfaces()
    if interface and interface not in interfaces:
        print(f"Interface não encontrada: {interface}", file=sys.stderr)
        return 2
    selected = interface or initial_interface(interfaces)
    if not selected:
        print("Nenhuma interface de rede foi encontrada.", file=sys.stderr)
        return 1
    previous = read_counters(selected)
    previous_time = time.monotonic()
    print(f"Monitor RX/TX: {selected} · Ctrl+C para sair · somente leitura")
    try:
        while True:
            time.sleep(1)
            current = read_counters(selected)
            now = time.monotonic()
            measured = rates(previous, current, now - previous_time)
            print(f"\rRX {format_rate(measured['rx_bytes'])}  "
                  f"TX {format_rate(measured['tx_bytes'])}  ", end="", flush=True)
            previous, previous_time = current, now
    except KeyboardInterrupt:
        print("\nMonitor encerrado.")
    return 0


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Monitor somente leitura de tráfego RX/TX por interface.")
    parser.add_argument("interface", nargs="?", help="interface a monitorar; padrão: interface da rota padrão")
    args = parser.parse_args(argv)
    try:
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            print("O monitor precisa de um terminal interativo.", file=sys.stderr)
            return 2
    except (OSError, ValueError) as error:
        print(f"Falha ao iniciar monitor: {error}", file=sys.stderr)
        return 1
    if curses is None:
        return text_monitor(args.interface)
    try:
        curses.wrapper(_curses_main, args.interface)
    except (curses.error, OSError, ValueError) as error:
        print(f"Falha ao iniciar monitor: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(run())

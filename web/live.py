"""Incremental measurements for the local web interface."""

from collections import defaultdict
import ipaddress
import os
import re
import selectors
import signal
from statistics import fmean, pstdev
import subprocess
from time import monotonic

from diagnostics import finish_result, prepare, route_hops, start_result


LIVE_TOOLS = ("ping", "series", "route", "mtr")
PING_LIMIT = 300
MTR_LIMIT = 60
MAX_OUTPUT = 512 * 1024
PING_REPLY = re.compile(r"icmp_seq=(\d+).*?time[=<]([\d.]+)\s*ms")
PING_SEQUENCE = re.compile(r"icmp_seq[= ](\d+)")
PING_TOTAL = re.compile(r"(\d+) packets transmitted, (\d+) (?:packets )?received")
TRACE_DESTINATION = re.compile(r"^traceroute to .*\(([0-9a-fA-F:.]+)\)")


def prepare_live(request):
    if not isinstance(request, dict) or request.get("diagnostic") not in LIVE_TOOLS:
        raise ValueError("Selecione Ping, Série ICMP, Traceroute ou MTR.")
    continuous = request.get("continuous", False)
    tool = request["diagnostic"]
    if type(continuous) is not bool or (continuous and tool not in ("ping", "mtr")):
        raise ValueError("Modo contínuo disponível somente para Ping e MTR.")
    _, _, parameters, target, limitation = prepare(request)
    if tool in ("ping", "series"):
        limit = PING_LIMIT if continuous else parameters["Pacotes"]
        command = ["ping", "-n", "-O", "-c", str(limit), "-W", "2", "--", target]
        timeout = limit + 15
        if continuous:
            parameters = {"Modo": "Contínuo", "Limite de pacotes": limit}
        return command, target, parameters, limitation, limit, timeout
    if tool == "route":
        return (["traceroute", "-n", "-m", "30", "-w", "1", "-q", "1", "--", target],
                target, parameters, limitation, None, 40)
    limit = MTR_LIMIT if continuous else parameters["Ciclos"]
    command = ["mtr", "-n", "--raw", "--report-cycles", str(limit), "--max-ttl", "20", "--", target]
    parameters = {**parameters, "Ciclos": limit}
    if continuous:
        parameters["Modo"] = "Contínuo"
    return command, target, parameters, limitation, None, limit + 20


class LiveMeasurements:
    def __init__(self, tool, target):
        self.tool = tool
        self.destination = target
        self.answers = {}
        self.missing = set()
        self.total = None
        self.route = {}
        self.addresses = {}
        self.sent = defaultdict(set)
        self.received = defaultdict(dict)
        self.last_note = ""

    def observe(self, line):
        if self.tool in ("ping", "series"):
            if match := PING_REPLY.search(line):
                sequence, time = match.groups()
                self.answers[int(sequence)] = float(time)
                self.missing.discard(int(sequence))
            elif match := PING_TOTAL.search(line):
                self.total = int(match[1])
            elif match := PING_SEQUENCE.search(line):
                sequence = int(match[1])
                if sequence not in self.answers:
                    self.missing.add(sequence)
                if not line.startswith("no answer yet"):
                    self.last_note = line[:240]
            elif line.startswith("ping:"):
                self.last_note = line[:240]
            return
        if self.tool == "route":
            if match := TRACE_DESTINATION.match(line):
                self.destination = match[1]
            for hop in route_hops(line):
                self.route[hop["number"]] = hop
            if line.startswith("traceroute:"):
                self.last_note = line[:240]
            return

        parts = line.split()
        if len(parts) < 3 or not parts[1].isdecimal():
            if line.startswith(("mtr:", "mtr-packet:")):
                self.last_note = line[:240]
            return
        kind, index, value = parts[:3]
        hop = int(index) + 1
        if not 1 <= hop <= 20:
            return
        if kind == "h":
            self.addresses[hop] = value
        elif kind == "x" and value.isdecimal():
            self.sent[hop].add(int(value))
        elif kind == "p" and value.isdecimal():
            answers = self.received[hop]
            sequence = int(parts[3]) if len(parts) > 3 and parts[3].isdecimal() else len(answers)
            answers[sequence] = int(value) / 1000

    def progress(self, final=False):
        if self.tool in ("ping", "series"):
            seen = self.answers.keys() | self.missing
            confirmed = len(self.answers) + len(self.missing)
            sent = self.total if self.total is not None else max(seen, default=0)
            measured = sent if final and self.total is not None else confirmed
            lost = measured - len(self.answers)
            times = list(self.answers.values())
            metrics = {
                "packets_sent": sent,
                "packets_received": len(times),
                "packets_lost": lost,
                "packet_loss_percent": round(lost * 100 / measured, 1) if measured else None,
                "Última latência": f"{times[-1]:.2f} ms" if times else None,
                "Média": f"{fmean(times):.2f} ms" if times else None,
                "Mínima": f"{min(times):.2f} ms" if times else None,
                "Máxima": f"{max(times):.2f} ms" if times else None,
            }
            return {"metrics": metrics, "sent": sent, "recent": [
                {"sequence": seq, "ms": self.answers.get(seq),
                 "lost": seq in self.missing or (final and self.total is not None and seq not in self.answers)}
                for seq in range(max(1, sent - 47), sent + 1)
            ], "note": self.last_note}

        if self.tool == "route":
            hops = [self.route[key] for key in sorted(self.route)]
            answered = sum(bool(hop["address"]) for hop in hops)
            return {"hops": hops, "note": self.last_note, "metrics": {
                "Saltos observados": len(hops), "Com resposta": answered, "Sem resposta": len(hops) - answered,
            }}

        rows = []
        for hop in sorted(self.addresses.keys() | self.sent.keys() | self.received.keys()):
            times = list(self.received[hop].values())
            sent = len(self.sent[hop]) or None
            received = len(times)
            unresolved = max(0, sent - received) if sent is not None else None
            rows.append({
                "number": hop, "address": self.addresses.get(hop), "sent": sent, "received": received,
                "unanswered": unresolved,
                "loss_percent": round(100 * unresolved / sent, 1) if final and sent else None,
                "last_ms": round(times[-1], 2) if times else None,
                "avg_ms": round(fmean(times), 2) if times else None,
                "best_ms": round(min(times), 2) if times else None,
                "worst_ms": round(max(times), 2) if times else None,
                "stdev_ms": round(pstdev(times), 2) if len(times) > 1 else None,
                "jitter_ms": round(abs(times[-1] - times[-2]), 2) if len(times) > 1 else None,
            })
        return {"hops": rows, "note": self.last_note, "metrics": {
            "Saltos observados": len(rows), "Com resposta": sum(bool(row["received"]) for row in rows),
        }}

    def outcome(self, code, stopped, timed_out):
        complete = not stopped and not timed_out
        snapshot = self.progress(final=complete)
        hops = snapshot.get("hops", [])
        metrics = snapshot["metrics"]
        result = {"metrics": metrics}
        if self.tool in ("ping", "series"):
            sent = snapshot["sent"]
            valid = self.total is not None or (stopped and bool(self.answers or self.missing))
            status = "ERROR"
            if valid and (code in (0, 1) or stopped):
                status = "FAIL" if metrics["packets_lost"] else "PASS"
            interpretation = "A coleta ICMP registrou respostas e perdas conforme as contagens acima."
            if not valid:
                interpretation = "O Ping não produziu medições interpretáveis."
            if sent:
                result["samples"] = [self.answers.get(seq) for seq in range(1, sent + 1)]
                if not complete:
                    observed = self.answers.keys() | self.missing
                    result["pending_samples"] = [seq for seq in range(1, sent + 1) if seq not in observed]
        elif self.tool == "route":
            try:
                destination = ipaddress.ip_address(self.destination)
            except ValueError:
                destination = None
            reached = destination is not None and any(
                hop["address"] and hop["address"].split("%", 1)[0] == str(destination) for hop in hops
            )
            status = "PASS" if reached else "FAIL" if code == 0 else "ERROR"
            interpretation = "O destino respondeu ao rastreamento." if reached else (
                "O destino não foi observado na rota." if code == 0 else "Falha ao concluir o rastreamento.")
        else:
            status = "PASS" if code == 0 and hops else "ERROR"
            interpretation = "Use a tabela para verificar respostas por salto." if status == "PASS" else (
                "O MTR não produziu um relatório completo.")
            if "Permission denied" in self.last_note or "Operation not permitted" in self.last_note:
                interpretation = "O MTR não conseguiu abrir os sockets necessários neste PC."
        if stopped:
            interpretation = "Teste interrompido pelo operador. O relatório contém somente as observações coletadas."
        elif timed_out:
            status = "ERROR"
            interpretation = "O coletor excedeu o tempo limite. As medições exibidas são parciais."
        if hops:
            result["hops"] = hops
        return {**result, "status": status, "interpretation": interpretation, "partial": not complete}


def signal_process(process, sig):
    try:
        os.killpg(process.pid, sig)
    except ProcessLookupError:
        pass


def live_events(tool, plan, stop):
    command, target, parameters, limitation, limit, timeout = plan
    collect = LiveMeasurements(tool, target)
    started = monotonic()
    result = start_result(tool, parameters, target, limitation)
    evidence = []
    timed_out = False
    stopped_at = None
    output_size = 0
    yield {"type": "begin", "target": target, "limit": limit, "origin": result["origin"]["hostname"]}
    try:
        with subprocess.Popen(["stdbuf", "-oL", *command], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL, start_new_session=True,
                              env={**os.environ, "LC_ALL": "C"}) as process:
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ)
                    remaining = b""
                    last_emit = 0
                    while True:
                        now = monotonic()
                        if stopped_at is None and (stop.is_set() or now - started > timeout):
                            timed_out = not stop.is_set()
                            stopped_at = now
                            signal_process(process, signal.SIGINT)
                        if stopped_at is not None and now - stopped_at > 2:
                            signal_process(process, signal.SIGKILL)
                        if selector.select(timeout=0.25):
                            chunk = os.read(process.stdout.fileno(), 8192)
                            output_size += len(chunk)
                            if output_size > MAX_OUTPUT:
                                raise ValueError("A saída excedeu o limite de evidência da coleta ao vivo.")
                            lines = (remaining + chunk).split(b"\n")
                            remaining = lines.pop() if chunk else b""
                            for raw in lines:
                                line = raw.decode("utf-8", errors="replace").strip()
                                if line:
                                    evidence.append(line)
                                    collect.observe(line)
                            if not chunk:
                                break
                        if now - last_emit >= 0.65:
                            yield {"type": "progress", **collect.progress()}
                            last_emit = now
                code = process.wait(timeout=2)
            finally:
                if process.poll() is None:
                    signal_process(process, signal.SIGKILL)
                process.wait()
        result.update(collect.outcome(code, stopped_at is not None and not timed_out, timed_out))
        result["evidence"] = "\n".join(evidence)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        result.update(status="ERROR", partial=bool(evidence), evidence="\n".join(evidence) or str(error),
                      interpretation=str(error) if isinstance(error, ValueError)
                      else "Não foi possível concluir a coleta neste PC.")
    yield {"type": "result", "result": finish_result(result, started)}

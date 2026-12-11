"""Read-only diagnostics for the single-host NOC Tools interface."""

import ipaddress
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import uuid
from datetime import datetime
from threading import Lock
from time import monotonic
from urllib.parse import urlencode

import looking_glass

CLI = Path(__file__).resolve().parent.parent / "noc.sh"
HOSTNAME = re.compile(
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\.?"
)
RECORDS = ("A", "AAAA", "PTR", "CNAME", "MX", "NS", "SOA", "TXT")
RETURN_STATUS = {0: "PASS", 3: "FAIL"}
_identity_lock = Lock()
_identity_cache = (0, None)


def target_for(request):
    target = request.get("target", "")
    if not isinstance(target, str) or not 0 < len(target) <= 254 or "%" in target:
        raise ValueError("Informe um IPv4, IPv6 ou hostname válido.")
    try:
        return str(ipaddress.ip_address(target))
    except ValueError:
        if HOSTNAME.fullmatch(target):
            return target
        raise ValueError("Informe um IPv4, IPv6 ou hostname válido.") from None


def collect(plan, parser, parameters=None, target=None, limitation=None):
    return plan, parser, parameters or {}, target, limitation


def prepare(request, bgp_source=None, bgp_sudo=False):
    if not isinstance(request, dict):
        raise ValueError("Envie os parâmetros do diagnóstico.")
    tool = request.get("diagnostic")
    if tool not in ("ping", "series", "route", "mtr", "mtu", "dns", "dns-compare", "http", "tcp", "udp", "ip", "cidr", "extract", "bgp"):
        raise ValueError("Selecione um diagnóstico disponível.")
    bash = ["bash", str(CLI)]
    if tool == "ip":
        mode = request.get("mode", "local")
        if mode not in ("local", "public", "identity"):
            raise ValueError("Selecione consulta local ou pública.")
        if mode == "identity":
            return collect(bash + ["ip"], "network-identity", {"Consulta": "IPs públicos e rede de origem"},
                           "PC servidor", "Dados de saída pública consultados via ipify e RIPEstat.")
        if mode == "public":
            return collect(bash + ["ip"], "ip-cli", {"Consulta": "IP público e local"}, "PC servidor",
                           "A consulta pública tenta IPv4 e IPv6 por meio dos serviços ipify.")
        return collect(bash + ["ip", "--no-public"], "ip-cli", {"Consulta": "IP local"}, "PC servidor")
    if tool == "extract":
        source = request.get("source")
        if not isinstance(source, str) or not source.strip() or len(source) > 12000:
            raise ValueError("Cole um texto de até 12.000 caracteres.")
        return collect(source, "extract", target="Texto informado")
    if tool == "cidr":
        return prepare_cidr(request)
    if tool == "bgp":
        mode = request.get("mode", "lab")
        if mode == "capture":
            target, result = looking_glass.parse_arelion(request.get("capture"))
            return collect(result, "bgp-capture", target=target)
        if mode == "live":
            if not bgp_source:
                raise ValueError("Configure uma fonte FRRouting no servidor para consultar BGP.")
            network = looking_glass.validate_prefix(request.get("target"))
            return collect((network, bgp_source, bgp_sudo), "bgp-live", target=str(network))
        if mode != "lab":
            raise ValueError("Selecione um modo válido do Looking Glass.")
        source = request.get("source")
        network = looking_glass.validate(request.get("target"), source)
        return collect((network, source), "bgp-lab", target=str(network))

    target = target_for(request)
    if tool == "dns-compare":
        resolvers = request.get("resolvers")
        if not isinstance(resolvers, list) or not 2 <= len(resolvers) <= 4:
            raise ValueError("Informe de dois a quatro resolvedores.")
        normalized = []
        for resolver in resolvers:
            if resolver == "sistema":
                normalized.append(resolver)
            elif isinstance(resolver, str) and "%" not in resolver and is_ip(resolver):
                normalized.append(str(ipaddress.ip_address(resolver)))
            else:
                raise ValueError("Use somente endereços IP ou a palavra sistema na lista de resolvedores.")
        if len(set(normalized)) != len(normalized):
            raise ValueError("Informe resolvedores diferentes.")
        record = request.get("record", "Auto")
        queries = [prepare({"diagnostic": "dns", "target": target, "record": record,
                            "resolver": "" if resolver == "sistema" else resolver}) for resolver in normalized]
        return collect(list(zip(normalized, queries)), "dns-compare",
                       {"Registro": record, "Resolvedores": " · ".join(normalized)}, target,
                       "Todas as consultas saem da mesma estação. O comparativo ignora TTL e ordem dos registros.")
    if tool in ("ping", "series"):
        count = 10 if tool == "series" else request.get("count", 3)
        if type(count) is not int or not 1 <= count <= 100:
            raise ValueError("Informe uma quantidade inteira de 1 a 100 pacotes.")
        return collect(bash + ["ping", target, "--format", "json", "--count", str(count)],
                       tool, {"Pacotes": count}, target,
                       "Janela curta de dez sondas ICMP." if tool == "series" else None)
    if tool in ("tcp", "udp"):
        port = request.get("port")
        protocol = tool.upper()
        if not is_ip(target) or type(port) is not int or not 1 <= port <= 65535:
            raise ValueError(f"Informe um IP e uma porta {protocol} de 1 a 65535.")
        limitation = "Testa uma única conexão TCP. Um timeout pode ter diversas causas."
        if tool == "udp":
            address = ipaddress.ip_address(target)
            if address.version == 6 and address.ipv4_mapped:
                address = address.ipv4_mapped
            if address.is_multicast or address.is_unspecified or str(address) == "255.255.255.255":
                raise ValueError("Informe um endereço IP unicast para o teste UDP.")
            limitation = "Uma sonda UDP sem dados. Serviços que exigem uma mensagem válida podem ficar em silêncio."
        return collect((target, port), tool, {f"Porta {protocol}": port}, target, limitation)
    if tool == "route":
        return collect(bash + ["route", target], "route", target=target,
                       limitation="Um salto sem resposta ainda pode encaminhar tráfego.")
    if tool == "mtr":
        return collect(["mtr", "-n", "--report", "--report-cycles", "5",
                        "--max-ttl", "20", "--order", "LSRNABWVJ", "--", target], "mtr",
                       {"Ciclos": 5, "Limite de saltos": 20}, target,
                       "Perda intermediária isolada pode refletir limitação de ICMP naquele salto.")
    if tool == "mtu":
        size = request.get("size")
        if type(size) is not int or not 1280 <= size <= 9000:
            raise ValueError("Informe um tamanho IPv4 entre 1280 e 9000 bytes.")
        if ":" in target:
            raise ValueError("Este teste de MTU aceita apenas IPv4.")
        return collect(["ping", "-4", "-M", "do", "-c", "2", "-W", "2",
                        "-s", str(size - 28), "--", target], "mtu",
                       {"Tamanho do pacote": size, "Família": "IPv4"}, target,
                       "A resposta confirma o tamanho testado. Silêncio também pode indicar bloqueio de ICMP.")
    if tool == "dns":
        record = request.get("record", "Auto")
        resolver = request.get("resolver", "")
        if not isinstance(resolver, str):
            raise ValueError("Informe o IPv4 ou IPv6 do resolvedor.")
        if record == "Auto":
            if not resolver:
                return collect(bash + ["dns", target, "--format", "json"], "dns-cli",
                               {"Registro": "A ou PTR automático"}, target)
            record = "PTR" if is_ip(target) else "A"
        if record not in RECORDS:
            raise ValueError("Selecione um tipo de registro válido.")
        if resolver and ("%" in resolver or not is_ip(resolver)):
            raise ValueError("Informe o IPv4 ou IPv6 do resolvedor.")
        if record == "PTR" and not is_ip(target):
            raise ValueError("Use um endereço IP para consulta PTR.")
        if record != "PTR" and is_ip(target):
            raise ValueError("Use um domínio ou selecione PTR para consultar um IP.")
        command = ["dig", "-r", "+time=2", "+tries=1"]
        if resolver:
            command.append("@" + resolver)
        command += ["-x", target] if record == "PTR" else [target, record]
        return collect(command, "dns", {"Registro": record, "Resolvedor": resolver or "Sistema"}, target)

    scheme = request.get("scheme", "https")
    if scheme not in ("http", "https"):
        raise ValueError("Selecione HTTP ou HTTPS.")
    host = f"[{target}]" if ":" in target else target
    url = f"{scheme}://{host}/"
    return collect(
        ["curl", "-q", "--silent", "--show-error", "--head", "--output", os.devnull,
         "--write-out", "%{json}", "--connect-timeout", "4", "--max-time", "10",
         "--noproxy", "*", "--proto", "=" + scheme, "--", url],
        "http", {"Método": "HEAD", "Protocolo": scheme.upper()}, url,
        "Consulta à raiz do serviço. Redirecionamentos são registrados; a requisição termina no primeiro destino."
    )


def is_ip(value):
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


def run_command(command, timeout=40):
    with subprocess.Popen(
        command, cwd=CLI.parent, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
        errors="replace", start_new_session=True, env={**os.environ, "LC_ALL": "C"},
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.communicate()
            raise
        return process.returncode, stdout.strip(), stderr.strip()


def prepare_cidr(request):
    mode = request.get("mode", "block")
    if mode == "range":
        first, last = request.get("first"), request.get("last")
        try:
            if not all(isinstance(value, str) and "%" not in value for value in (first, last)):
                raise ValueError
            start, end = ipaddress.ip_address(first), ipaddress.ip_address(last)
            if start.version != end.version or int(start) > int(end):
                raise ValueError
            blocks = list(ipaddress.summarize_address_range(start, end))
        except ValueError:
            raise ValueError("Informe dois IPs da mesma versão, com o início menor ou igual ao fim.") from None
        return collect((start, end, blocks), "cidr-range", {"Modo": "Intervalo para CIDR"}, f"{start} a {end}")
    if mode != "block":
        raise ValueError("Selecione um modo da calculadora.")

    raw = request.get("target")
    if not isinstance(raw, str) or "%" in raw or not re.fullmatch(r"[^/]+/[0-9]{1,3}", raw):
        raise ValueError("Informe um IPv4 ou IPv6 com prefixo CIDR.")
    try:
        interface = ipaddress.ip_interface(raw)
    except ValueError:
        raise ValueError("Informe um CIDR válido, como 192.0.2.20/27 ou 2001:db8::1/64.") from None
    prefix = request.get("prefix")
    parameters = {"Modo": "Calcular rede"}
    if prefix not in (None, ""):
        if type(prefix) is not int or not 0 <= prefix <= interface.max_prefixlen:
            raise ValueError(f"Informe um prefixo adicional entre /0 e /{interface.max_prefixlen}.")
        parameters["Prefixo adicional"] = f"/{prefix}"
    else:
        prefix = None
    return collect((interface, prefix), "cidr", parameters, str(interface))


def cidr_data(network):
    values = {
        "Rede": str(network.network_address),
        "Prefixo": network.prefixlen,
        "Total de endereços": str(network.num_addresses),
        "Primeiro endereço": str(network.network_address),
        "Último endereço": str(network.broadcast_address),
    }
    if network.version == 4:
        values["Máscara"] = str(network.netmask)
        values["Wildcard"] = str(network.hostmask)
        values["Hosts utilizáveis"] = str(network.num_addresses - 2 if network.prefixlen < 31 else network.num_addresses)
        if network.prefixlen < 31:
            values["Broadcast"] = str(network.broadcast_address)
            values["Primeiro host"] = str(network.network_address + 1)
            values["Último host"] = str(network.broadcast_address - 1)
        else:
            values["Primeiro host"] = str(network.network_address)
            values["Último host"] = str(network.broadcast_address)
    return values


def cidr_result(interface, prefix):
    network = interface.network
    metrics = cidr_data(network)
    details = {"mode": "block", "family": f"IPv{interface.version}",
               "input": str(interface.ip), "network": str(network)}
    evidence = [str(network)]
    if prefix is not None:
        if prefix < network.prefixlen:
            blocks = [network.supernet(new_prefix=prefix)]
            kind, count = "Super-rede", 1
        elif prefix > network.prefixlen:
            count = 1 << (prefix - network.prefixlen)
            blocks = list(islice(network.subnets(new_prefix=prefix), 64))
            kind = "Sub-redes"
        else:
            blocks, kind, count = [network], "Mesmo bloco", 1
        details.update(blocks=[str(block) for block in blocks], kind=kind, count=str(count))
        evidence += [f"{kind} · {count} bloco(s)", *details["blocks"]]
        if count > len(blocks):
            evidence.append(f"Exibidos os primeiros {len(blocks)} de {count} blocos.")
    return {"metrics": metrics, "cidr_details": details, "evidence": "\n".join(evidence),
            "interpretation": "Rede calculada para o endereço e prefixo informados."}


def range_result(start, end, blocks):
    labels = [str(block) for block in blocks]
    return {"metrics": {"Primeiro endereço": str(start), "Último endereço": str(end),
                        "Total de endereços": str(int(end) - int(start) + 1), "Blocos CIDR": len(labels)},
            "cidr_details": {"mode": "range", "family": f"IPv{start.version}",
                             "blocks": labels, "kind": "Blocos CIDR", "count": str(len(labels))},
            "evidence": "\n".join(labels), "interpretation": "Conjunto mínimo de blocos que cobre o intervalo."}


def extract_ips(source):
    addresses = {}
    candidates = re.findall(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?!\w|\.\d)|[A-Fa-f0-9:.]*:[A-Fa-f0-9:.]+", source)
    for candidate in candidates:
        try:
            address = ipaddress.ip_address(candidate.rstrip("."))
        except ValueError:
            continue
        addresses[str(address)] = address.version
    return addresses


def parse_ip_evidence(evidence):
    local = []
    groups = {"Endereços IP locais": "local",
              "Endereço de origem selecionado para tráfego de saída": "outbound",
              "Endereços IP públicos (via ipify)": "public"}
    details = {"local": local, "outbound": {}}
    group = None
    for line in evidence.splitlines():
        line = line.strip()
        if line.endswith(":") and line[:-1] in groups:
            group = groups[line[:-1]]
            if group == "public":
                details[group] = {}
            continue
        if not line:
            group = None
            continue
        if group == "local":
            parts = line.split()
            if len(parts) == 3 and parts[1] in ("inet", "inet6"):
                interface, family, address = parts
                local.append({"interface": interface, "family": "IPv4" if family == "inet" else "IPv6",
                              "address": address})
        elif group in ("outbound", "public"):
            family, _, value = line.partition(":")
            if family in ("IPv4", "IPv6") and value.strip():
                details[group][family] = value.strip()
    return details


def read_station():
    details = {"hostname": socket.gethostname(), "gateways": [], "dns": []}
    issues = []
    for family in ("4", "6"):
        try:
            code, output, _ = run_command(["ip", "-j", "-" + family, "route", "show", "default"])
            if code:
                raise ValueError
            for route in json.loads(output):
                hops = route.get("nexthops") or [route]
                for hop in hops:
                    details["gateways"].append({
                        "family": "IPv" + family, "address": hop.get("gateway"),
                        "interface": hop.get("dev"), "metric": route.get("metric"),
                    })
        except (OSError, ValueError, TypeError, AttributeError, subprocess.TimeoutExpired):
            issues.append("Rotas padrão IPv" + family + " indisponíveis.")
    try:
        for line in Path("/etc/resolv.conf").read_text().splitlines():
            fields = line.split()
            if len(fields) > 1 and fields[0] == "nameserver":
                details["dns"].append(fields[1])
    except OSError:
        issues.append("Não foi possível ler /etc/resolv.conf.")
    return details, issues


def compare_dns(queries):
    def query(item):
        resolver, plan = item
        result = run_diagnostic("dns", plan)
        data = result.get("dns_details") or {}
        return {
            "resolver": resolver, "status": result["status"], "dns_code": data.get("status"),
            "answers": data.get("answers", []), "time_ms": data.get("response_time_ms"),
            "endpoint": data.get("resolver"), "reported_answers": data.get("answer_count"),
            "interpretation": result["interpretation"], "evidence": result["evidence"],
        }

    with ThreadPoolExecutor(max_workers=len(queries)) as executor:
        rows = list(executor.map(query, queries))
    available = [row for row in rows if row["dns_code"] is not None]
    complete = len(available) == len(rows) and all(
        row["reported_answers"] == len(row["answers"]) for row in available
    )
    signatures = {
        (row["dns_code"], frozenset(
            (answer["name"].lower(), answer["class"], answer["type"], answer["data"])
            for answer in row["answers"]
        )) for row in available
    }
    positive = all(row["status"] == "PASS" for row in rows)
    if not complete:
        status, message = "ERROR", "Comparação incompleta. Confira as respostas e erros de cada resolvedor."
    elif len(signatures) > 1:
        status, message = "FAIL", "Os resolvedores retornaram códigos DNS ou registros diferentes."
    elif not positive:
        status, message = "FAIL", "As respostas coincidiram, mas a consulta não retornou o registro solicitado."
    else:
        status, message = "PASS", "Os resolvedores retornaram os mesmos códigos e registros."
    evidence = "\n\n".join(
        f"Resolvedor: {row['resolver']} · {row['status']} · {row['interpretation']}\n{row['evidence']}".rstrip()
        for row in rows
    )
    return {"status": status, "interpretation": message, "evidence": evidence,
            "metrics": {"Resolvedores consultados": len(rows), "Respostas DNS recebidas": len(available)},
            "dns_comparison": [{key: value for key, value in row.items() if key != "evidence"} for row in rows]}


def ripestat_data(endpoint, resource):
    url = f"https://stat.ripe.net/data/{endpoint}/data.json?{urlencode({'resource': resource})}"
    command = ["curl", "-q", "--fail", "--silent", "--show-error", "--max-time", "4", "--", url]
    try:
        code, stdout, _ = run_command(command)
        if code == 0:
            data = json.loads(stdout).get("data")
            if isinstance(data, dict):
                return data
    except (OSError, ValueError, AttributeError, subprocess.TimeoutExpired):
        pass
    return {}


def public_network(details):
    networks = {}
    holders = {}
    for family in ("IPv4", "IPv6"):
        address = details.get("public", {}).get(family)
        if not address or not is_ip(address):
            continue
        data = ripestat_data("network-info", address)
        values = data.get("asns")
        asns = list(dict.fromkeys(
            f"AS{value}" for value in values if re.fullmatch(r"[0-9]+", str(value))
        )) if isinstance(values, list) else []
        owner = None
        if len(asns) == 1:
            asn = asns[0]
            if asn not in holders:
                holder = ripestat_data("as-overview", asn).get("holder")
                if isinstance(holder, str):
                    holder = re.sub(rf"^{re.escape(asn)}(?=\s|[-–—]|$)[\s–—-]*", "", holder.strip(),
                                    flags=re.IGNORECASE)
                holders[asn] = holder if isinstance(holder, str) and holder else None
            owner = holders[asn]
        networks[family] = {"address": address, "asns": asns, "holder": owner}
    return networks


def cached_network_identity(command):
    global _identity_cache
    with _identity_lock:
        expires_at, previous = _identity_cache
        if previous is not None and monotonic() < expires_at:
            return previous
        result = parse_command("ip-cli", *run_command(command))
        result["network_identity"] = public_network(result.get("ip_details", {}))
        ttl = 300 if result["network_identity"] else 30
        _identity_cache = (monotonic() + ttl, result)
        return result


def dns_details(evidence, metrics):
    _, marker, section = evidence.partition(";; ANSWER SECTION:")
    answers = []
    if marker:
        for line in section.strip().splitlines():
            if not line.strip() or line.lstrip().startswith(";"):
                break
            parts = line.split(None, 4)
            if len(parts) != 5 or not parts[1].isdigit():
                continue
            name, ttl, record_class, record_type, data = parts
            answers.append({"name": name, "ttl": int(ttl), "class": record_class,
                            "type": record_type, "data": data})
    server = re.search(r"^;; SERVER:\s+([^\s#]+)#(\d+)", evidence, re.MULTILINE)
    return {
        "status": metrics.get("dns_status"),
        "record_type": metrics.get("record_type"),
        "answer_count": metrics.get("answer_count"),
        "response_time_ms": metrics.get("response_time_ms"),
        "resolver": {"address": server[1], "port": int(server[2])} if server else None,
        "answers": answers,
    }


def enrich_dns_result(result, evidence):
    details = dns_details(evidence, result.get("metrics", {}))
    result["dns_details"] = details
    requested = details["record_type"]
    records = details["answers"]
    if (result["status"] == "PASS" and requested and records
            and all(record["type"] != requested for record in records)):
        result.update(status="FAIL", interpretation=f"Resposta DNS sem o registro {requested} solicitado.")
    return result


def route_hops(evidence):
    hops = {}
    for line in evidence.splitlines():
        match = re.match(r"^\s*(\d+)(?:\??:\s*|\s+)(\S+)(.*)$", line)
        if not match:
            continue
        number, address, remainder = match.groups()
        number = int(number)
        if address in ("*", "no", "???"):
            hops.setdefault(number, {"number": number, "address": None, "latency_ms": None})
            continue
        if not is_ip(address.split("%", 1)[0]) and not HOSTNAME.fullmatch(address):
            continue
        latency = re.search(r"(\d+(?:\.\d+)?)\s*ms\b", remainder)
        record = {"number": number, "address": address,
                  "latency_ms": float(latency[1]) if latency else None}
        if not hops.get(number, {}).get("address"):
            hops[number] = record
    return list(hops.values())


def mtr_hops(report):
    rows = []
    for line in report.splitlines():
        match = re.match(r"^\s*(\d+)\.\|--\s+(\S+)\s+(.*)$", line)
        if not match:
            continue
        number, address, values = match.groups()
        values = values.split()
        if len(values) != 9 or not re.fullmatch(r"\d+(?:\.\d+)?%", values[0]):
            continue
        sent, received = (int(value) if value.isascii() and value.isdigit() else None for value in values[1:3])
        timings = [float(value) if re.fullmatch(r"\d+(?:\.\d+)?", value) else None
                   for value in values[3:]]
        if received == 0:
            timings = [None] * 6
        rows.append({
            "number": int(number), "address": None if address == "???" else address,
            "loss_percent": float(values[0][:-1]) if sent else None, "sent": sent, "received": received,
            **dict(zip(("last_ms", "avg_ms", "best_ms", "worst_ms", "stdev_ms", "jitter_ms"), timings)),
        })
    return rows


def parse_command(parser, code, stdout, stderr):
    if parser in ("ping", "series", "dns-cli"):
        data = json.loads(stdout)
        if parser == "series":
            samples = {int(seq): float(rtt) if operator == "=" else "<" + rtt
                       for seq, operator, rtt in re.findall(
                           r"icmp_seq=(\d+).*?time([=<])([\d.]+)", data.get("evidence", "")
                       )}
            data["samples"] = [samples.get(i) for i in range(1, 11)]
        result = {key: data[key] for key in ("status", "evidence", "interpretation", "metrics", "samples",
                                              "error_code") if key in data}
        if parser == "dns-cli":
            return enrich_dns_result(result, result.get("evidence", ""))
        return result
    if parser in ("cli-text", "ip-cli", "route"):
        before, marker, after = stdout.rpartition("\nResultado: ")
        message = after.partition("\n")[2].removeprefix("Interpretação: ").strip()
        result = {"status": RETURN_STATUS.get(code, "ERROR"),
                  "evidence": before.strip() if marker else stdout or stderr, "interpretation": message}
        if parser == "ip-cli" and code == 0:
            result["ip_details"] = parse_ip_evidence(result["evidence"])
        if parser == "route":
            if code == 1 and not message:
                result["interpretation"] = "Falha ao executar o rastreamento neste PC."
            hops = route_hops(result["evidence"])
            if hops:
                answered = sum(bool(hop["address"]) for hop in hops)
                result.update(hops=hops, metrics={"Saltos registrados": len(hops), "Com resposta": answered,
                                                 "Sem resposta": len(hops) - answered})
        return result
    raw = "\n".join(filter(None, (stdout, stderr)))
    if parser == "mtr":
        hops = mtr_hops(stdout)
        status = "PASS" if code == 0 and hops else "ERROR"
        interpretation = "Não foi possível coletar um relatório MTR interpretável."
        if status == "PASS":
            interpretation = "Relatório MTR coletado. Use a tabela para verificar respostas por salto."
        elif "Operation not permitted" in raw or "Permission denied" in raw:
            interpretation = "O MTR não conseguiu abrir os sockets necessários neste PC."
        return {"status": status, "evidence": raw, "hops": hops,
                "metrics": {"Saltos registrados": len(hops)} if hops else {}, "interpretation": interpretation}
    if parser == "mtu":
        packets = re.search(r"(\d+) packets transmitted, (\d+) (?:packets )?received", stdout)
        received = int(packets.group(2)) if packets else 0
        status = "PASS" if received == 2 else "FAIL" if packets or "message too long" in raw.lower() else "ERROR"
        return {"status": status, "evidence": raw, "metrics": {"Pacotes recebidos": received} if packets else {},
                "interpretation": {"PASS": "As duas sondas responderam no tamanho configurado.",
                                   "FAIL": "O tamanho testado não recebeu as duas respostas.",
                                   "ERROR": "Não foi possível executar o teste de MTU."}[status]}
    if parser == "dns":
        header = re.search(r"status: (\w+).*?ANSWER: (\d+)", stdout, re.DOTALL)
        if code or not header:
            return {"status": "ERROR", "evidence": raw, "interpretation": "O resolvedor não retornou resposta interpretável."}
        status, count = header.groups()
        query = re.search(r"^;; QUESTION SECTION:\s*\n;[^\n]*\s+IN\s+(\w+)\s*$", stdout, re.MULTILINE)
        timing = re.search(r"^;; Query time: (\d+) msec", stdout, re.MULTILINE)
        metrics = {
            "dns_status": status,
            "answer_count": int(count),
            "record_type": query[1] if query else None,
            "response_time_ms": int(timing[1]) if timing else None,
        }
        result = {"status": "PASS" if status == "NOERROR" and int(count) else "FAIL",
                  "evidence": raw, "metrics": metrics,
                  "interpretation": f"O resolvedor respondeu {status} com {count} registro(s)."}
        return enrich_dns_result(result, stdout)
    try:
        data = json.loads(stdout)
    except ValueError:
        return {"status": "ERROR", "evidence": raw,
                "interpretation": "O curl não retornou um resultado HTTP estruturado."}
    metrics = {
        "Código HTTP": data.get("http_code") or None,
        "IP remoto": data.get("remote_ip") or None,
        "Tempo total (ms)": round(data.get("time_total", 0) * 1000),
        "Redirecionamento": data.get("redirect_url") or None,
    }
    if code == 0 and data.get("scheme", "").lower() == "https":
        metrics["TLS"] = "Certificado validado"
        expires = re.search(r"^Expire date:\s*(.+)$", data.get("certs") or "", re.MULTILINE)
        if expires:
            metrics["Validade do certificado"] = expires.group(1)
    status = "PASS" if code == 0 and 200 <= data.get("http_code", 0) < 400 else "FAIL" if code in (0, 7, 28, 35, 51, 60, 90) else "ERROR"
    evidence = "\n".join(f"{key}: {value}" for key, value in metrics.items() if value is not None)
    return {"status": status, "metrics": metrics, "evidence": "\n".join(filter(None, (evidence, stderr))),
            "interpretation": "Resposta HTTP coletada." if code == 0 else "Falha na conexão, no tempo de resposta ou na validação TLS."}


def check_tcp(endpoint):
    family = socket.AF_INET6 if ":" in endpoint[0] else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as connection:
        connection.settimeout(3)
        try:
            connection.connect(endpoint)
        except ConnectionRefusedError:
            return {"status": "FAIL", "evidence": "Conexão recusada.",
                    "interpretation": "O destino recusou a conexão TCP."}
        except TimeoutError:
            return {"status": "FAIL", "evidence": "Sem resposta em 3 segundos.",
                    "interpretation": "A conexão TCP excedeu o tempo limite."}
        except OSError as error:
            return {"status": "ERROR", "evidence": str(error),
                    "interpretation": "O PC servidor não conseguiu estabelecer a conexão."}
    return {"status": "PASS", "evidence": "Handshake TCP concluído.",
            "interpretation": "A porta aceitou uma conexão TCP."}


def check_udp(endpoint):
    family = socket.AF_INET6 if ":" in endpoint[0] else socket.AF_INET
    try:
        with socket.socket(family, socket.SOCK_DGRAM) as connection:
            connection.settimeout(3)
            connection.connect(endpoint)
            connection.send(b"")
            response = connection.recv(65535)
    except ConnectionRefusedError:
        return {"status": "FAIL", "evidence": "O sistema recebeu uma indicação de porta inalcançável.",
                "interpretation": "A sonda UDP foi recusada neste caminho."}
    except TimeoutError:
        return {"status": "ERROR", "error_code": "udp_no_response",
                "evidence": "Nenhum datagrama de resposta em 3 segundos.",
                "interpretation": "Inconclusivo. O silêncio não indica se a porta está aberta, fechada ou filtrada."}
    except OSError as error:
        return {"status": "ERROR", "evidence": str(error),
                "interpretation": "O coletor não conseguiu completar a sonda UDP."}
    return {"status": "PASS", "evidence": f"Datagrama UDP recebido com {len(response)} byte(s).",
            "interpretation": "O endereço e a porta testados responderam à sonda UDP.",
            "metrics": {"Bytes recebidos": len(response)}}


def start_result(tool, parameters, target, limitation):
    result = {
        "id": str(uuid.uuid4()), "schema_version": "1.0", "tool": "noc-tools", "diagnostic": tool,
        "target": {"value": target}, "origin": {"kind": "web-server", "hostname": socket.gethostname()},
        "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "parameters": parameters, "metrics": {}, "evidence": "", "error_code": None,
        "limitations": ["Processado no PC que hospeda o NOC Tools."],
    }
    if limitation:
        result["limitations"].append(limitation)
    return result


def finish_result(result, started):
    result["exit_code"] = {"PASS": 0, "FAIL": 3, "ERROR": 1}[result["status"]]
    result["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    result["duration_ms"] = round((monotonic() - started) * 1000)
    return result


def run_diagnostic(tool, plan):
    command, parser, parameters, target, limitation = plan
    timeout = max(40, parameters["Pacotes"] + 15) if parser == "ping" else 40
    started = monotonic()
    result = start_result(tool, parameters, target, limitation)
    try:
        if parser == "tcp":
            result.update(check_tcp(command))
        elif parser == "udp":
            result.update(check_udp(command))
        elif parser == "bgp-lab":
            result.update(looking_glass.simulate(*command))
        elif parser == "bgp-capture":
            result.update(command)
        elif parser == "bgp-live":
            network, source, use_sudo = command
            try:
                process = looking_glass.frr_command(network, use_sudo)
                code, stdout, stderr = run_command(process)
                result.update(looking_glass.frr_result(network, source, code, stdout, stderr))
                if use_sudo and code and stderr.startswith("sudo:"):
                    result["interpretation"] = "O sudo não autorizou a consulta BGP sem senha. Confira a regra sudoers para este prefixo."
            except FileNotFoundError:
                dependency = "sudo" if use_sudo else "vtysh"
                result.update(looking_glass.frr_result(network, source, 1, "", f"{dependency} indisponível"))
                result["interpretation"] = f"O executável {dependency} está indisponível neste servidor."
            except subprocess.TimeoutExpired:
                result.update(looking_glass.frr_result(network, source, 1, "", "Tempo de consulta excedido"))
                result["interpretation"] = "O coletor FRRouting excedeu o tempo de resposta."
        elif parser == "cidr":
            result.update(status="PASS", **cidr_result(*command))
        elif parser == "cidr-range":
            result.update(status="PASS", **range_result(*command))
        elif parser == "extract":
            addresses = extract_ips(command)
            result.update(status="PASS" if addresses else "FAIL",
                          addresses=[{"address": address, "family": f"IPv{version}"}
                                     for address, version in addresses.items()],
                          metrics={"IPv4": sum(v == 4 for v in addresses.values()),
                                   "IPv6": sum(v == 6 for v in addresses.values())},
                          evidence="\n".join(addresses), interpretation=f"{len(addresses)} endereço(s) único(s).")
        elif parser == "network-identity":
            result.update(cached_network_identity(command))
        elif parser == "dns-compare":
            result.update(compare_dns(command))
        elif parser == "ip-cli":
            result.update(parse_command(parser, *run_command(command)))
            station, issues = read_station()
            result["station_details"] = station
            result["limitations"].extend(issues)
            station_text = json.dumps(station, ensure_ascii=False, indent=2)
            result["evidence"] = f"{result['evidence']}\n\nFicha da estação:\n{station_text}".strip()
        else:
            result.update(parse_command(parser, *run_command(command, timeout=timeout)))
    except FileNotFoundError:
        result.update(status="ERROR", interpretation=f"Dependência ausente no PC servidor: {command[0]}.")
    except subprocess.TimeoutExpired:
        result.update(status="ERROR", interpretation=f"O teste excedeu o limite de {timeout} segundos.")
    except (ValueError, TypeError, KeyError, OSError):
        result.update(status="ERROR", interpretation="Falha ao coletar ou interpretar o resultado.")
    if tool in ("tcp", "udp", "mtu"):
        result["metrics"] = {**parameters, **result["metrics"]}
    return finish_result(result, started)

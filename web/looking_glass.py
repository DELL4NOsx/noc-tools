"""Looking Glass laboratory data and read-only parsing of copied BGP output."""

from html import unescape
from ipaddress import ip_address, ip_network
import json
import re

SOURCES = {
    "rbr-lab": "PE laboratório · Rio Branco",
    "spo-lab": "PE laboratório · São Paulo",
}
PREFIXES = {
    "192.0.2.0/24": ("198.51.100.1", "198.51.100.2"),
    "2001:db8:120::/48": ("2001:db8:1::1", "2001:db8:1::2"),
}
ORDERS = {"rbr-lab": (0, 1), "spo-lab": (1, 0)}


def validate(target, source):
    if not isinstance(source, str) or source not in SOURCES:
        raise ValueError("Selecione um roteador do laboratório.")
    return validate_prefix(target)


def validate_prefix(target):
    if not isinstance(target, str) or len(target) > 64 or "/" not in target or "%" in target:
        raise ValueError("Informe um prefixo IPv4 ou IPv6 em CIDR.")
    address, length = target.strip().rsplit("/", 1)
    if not length.isascii() or not length.isdecimal():
        raise ValueError("Use o tamanho do prefixo após a barra, como /24 ou /48.")
    try:
        return ip_network(f"{address}/{length}", strict=True)
    except ValueError:
        raise ValueError("Informe o endereço de rede e um tamanho de prefixo válido.") from None


def simulate(network, source):
    router = SOURCES[source]
    prefix = str(network)
    table = "IPv4 unicast" if network.version == 4 else "IPv6 unicast"
    hops = PREFIXES.get(prefix)
    paths = []
    if hops:
        for position, peer in enumerate(ORDERS[source]):
            paths.append({
                "best": position == 0,
                "next_hop": hops[peer],
                "as_path": [64496 + peer, 64499],
                "local_preference": 200 if position == 0 else 100,
                "communities": [f"{64496 + peer}:100", "64499:10"],
            })

    evidence = [
        "DADOS SIMULADOS · NÃO UTILIZAR COMO EVIDÊNCIA DE PRODUÇÃO",
        f"Origem: {router}",
        f"Tabela: {table}",
        f"Prefixo exato: {prefix}",
        f"Caminhos encontrados: {len(paths)}",
    ]
    for path in paths:
        best = "Melhor caminho" if path["best"] else "Alternativo"
        as_path = " ".join(map(str, path["as_path"]))
        communities = " ".join(path["communities"])
        evidence.append(
            f"{best} | Next hop {path['next_hop']} | AS Path {as_path}"
            f" | Local Preference {path['local_preference']} | Communities {communities}"
        )

    return {
        "status": "PASS" if paths else "FAIL",
        "origin": {"kind": "simulation", "source": router},
        "parameters": {"Modo": "Simulação", "Roteador consultado": router, "Tabela": table},
        "metrics": {"Caminhos BGP": len(paths)},
        "bgp_details": {"table": table, "paths": paths},
        "interpretation": "Prefixo exato encontrado na tabela BGP simulada." if paths
                          else "Prefixo exato ausente da tabela BGP deste laboratório.",
        "limitations": ["Consulta simulada. O resultado representa apenas os dados do laboratório."],
        "evidence": "\n".join(evidence),
    }


def parse_arelion(capture):
    if not isinstance(capture, str) or not capture.strip() or len(capture) > 20000:
        raise ValueError("Cole a saída do Looking Glass Arelion, com até 20.000 caracteres.")

    text = unescape(capture).replace("**", "").replace("\u00a0", " ")
    entry = re.search(r"BGP routing table entry for\s+([^\s,]+)", text, re.IGNORECASE)
    summary = re.search(r"Paths:\s*\(\s*(\d+)\s+available([^)]*)\)", text, re.IGNORECASE)
    if not entry or not summary:
        raise ValueError("Inclua o cabeçalho BGP routing table entry e a linha Paths da consulta.")
    try:
        prefix = ip_network(entry[1], strict=True)
    except ValueError:
        raise ValueError("O prefixo no cabeçalho BGP está inválido.") from None
    router_label = re.search(r"Router:\s*(.+?)\s+Command:", text, re.IGNORECASE | re.DOTALL)
    router = " ".join(router_label[1].split()) if router_label else "Roteador não informado"
    best = re.search(r"\bbest\s*#(\d+)", summary[2], re.IGNORECASE)
    best_id = int(best[1]) if best else None
    count = int(summary[1])
    if count > 100000:
        raise ValueError("A contagem de caminhos no cabeçalho BGP está inválida.")

    blocks = re.split(r"\bPath\s+#(\d+)\s*:", text[summary.end():], flags=re.IGNORECASE)
    paths = {}
    for id_text, block in zip(blocks[1::2], blocks[2::2]):
        index = int(id_text)
        if not 1 <= index <= count:
            continue
        path = parse_arelion_path(block, index)
        if path:
            paths[index] = path
    if count and not paths:
        raise ValueError("Cole os blocos Path # completos para ler os caminhos BGP.")
    if best_id is None:
        flagged = [index for index, path in paths.items() if "best" in path["flags"]]
        if len(flagged) == 1:
            best_id = flagged[0]
    for index, path in paths.items():
        path["best"] = index == best_id

    selected = paths.get(best_id, {})
    rpki = selected.get("rpki")
    origin_as = re.search(r"(?:^|\s)([0-9]+)$", selected.get("as_path", ""))
    if not rpki and best_id is not None and re.search(
        r"active path (?:do not|does not) have a matching Route Origin Authorization", text, re.IGNORECASE
    ):
        rpki = "Unknown"
    table = f"IPv{prefix.version} unicast"
    limits = ["Captura colada pelo operador. O horário do relatório é o da importação."]
    if len(paths) < count or (best_id is not None and best_id not in paths):
        limits.append("Captura parcial. Confira os caminhos faltantes na saída original.")
    return str(prefix), {
        "status": "PASS" if paths else "FAIL",
        "origin": {"kind": "capture", "source": router},
        "parameters": {"Modo": "Captura importada · Arelion", "Roteador consultado": router, "Tabela": table},
        "metrics": {"Caminhos informados": count, "Caminhos lidos": len(paths),
                    "Melhor caminho": f"#{best_id}" if best_id is not None else "Não informado",
                    "RPKI do melhor caminho": rpki or "Não informado",
                    "AS de origem": f"AS{origin_as[1]}" if origin_as else None},
        "bgp_details": {"table": table, "paths": list(paths.values()), "best_id": best_id, "rpki": rpki},
        "interpretation": "Prefixo encontrado na captura do Arelion." if paths
                          else "A captura informa zero caminhos para o prefixo.",
        "limitations": limits,
        "evidence": capture,
    }


def parse_arelion_path(block, index):
    next_hop = re.search(
        r"(?:^|\s)([0-9a-f:.]+)\s+(?:\(metric\s+\d+\)\s+)?from\s+([0-9a-f:.]+)(?=\s|\(|$)",
        block, re.IGNORECASE,
    )
    if not next_hop:
        return None
    try:
        hop, peer = (str(ip_address(value)) for value in next_hop.groups())
    except ValueError:
        return None
    as_path = re.sub(r"^\s*Received by speaker\s+\d+\s*", "", block[:next_hop.start()], flags=re.IGNORECASE)
    received_only = bool(re.search(r"\(received-only\)", as_path, re.IGNORECASE))
    as_path = " ".join(re.sub(r",?\s*\(received-only\)", "", as_path, flags=re.IGNORECASE).split())
    attributes = re.split(
        r"\b(?:Communities|Originator|Cluster list):", block[next_hop.end():], maxsplit=1, flags=re.IGNORECASE
    )[0]
    flags = re.findall(r"(?<![\w-])(?:group-best|best|multipath|internal|external)(?![\w-])",
                       attributes.lower())
    localpref = re.search(r"\blocalpref\s+(\d+)", attributes, re.IGNORECASE)
    community_section = re.search(
        r"(?<![\w-])Communities:\s*(.*?)(?=\b(?:Originator|Cluster list|Extended communities|Large communities):|\[reCAPTCHA\]|\Z)",
        block, re.IGNORECASE | re.DOTALL,
    )
    communities = re.findall(r"(?<![:\w])\d+:\d+(?![:\w])",
                             community_section[1]) if community_section else []
    rpki = re.search(r"RPKI state\s+(Unknown|NotFound|Valid|Invalid)", block, re.IGNORECASE)
    return {
        "number": index, "next_hop": hop, "peer": peer, "as_path": as_path,
        "local_preference": int(localpref[1]) if localpref else None, "received_only": received_only,
        "flags": flags, "rpki": rpki[1] if rpki else None,
        "communities": list(dict.fromkeys(communities)),
    }


def frr_command(network, use_sudo=False):
    prefix = ["/usr/bin/sudo", "-n", "-k", "--", "/usr/bin/vtysh"] if use_sudo else ["vtysh"]
    return [*prefix, "-d", "bgpd", "-c", f"show bgp ipv{network.version} unicast {network} json"]


def frr_result(network, source, code, stdout, stderr):
    table = f"IPv{network.version} unicast"
    result = {
        "status": "ERROR",
        "origin": {"kind": "bgp-source", "source": source},
        "parameters": {"Modo": "Consulta direta", "Fonte BGP": source, "Tabela": table},
        "bgp_details": {"table": table, "paths": []},
        "evidence": "\n".join(part for part in (stdout, stderr) if part),
        "interpretation": "Falha ao ler a tabela BGP do coletor.",
        "limitations": ["Visão BGP do coletor selecionado."],
    }
    if code or stderr:
        return result
    try:
        data = json.loads(stdout)
        if not isinstance(data, dict):
            return result
        if not data or (data.get("prefix") == str(network) and data.get("paths") == []):
            paths = []
        elif data.get("prefix") and isinstance(data.get("paths"), list):
            reported = ip_network(data["prefix"], strict=True)
            if reported.version != network.version or not network.subnet_of(reported):
                return result
            if reported != network:
                result["limitations"].append(f"O FRRouting retornou apenas o prefixo abrangente {reported}.")
                paths = []
            else:
                paths = [frr_path(path, number) for number, path in enumerate(data["paths"], 1)]
        else:
            return result
    except (ValueError, TypeError, AttributeError):
        return result
    result["status"] = "PASS" if paths else "FAIL"
    result["interpretation"] = (
        "Prefixo exato encontrado na tabela BGP do coletor."
        if paths else "Nenhum caminho para o prefixo exato na tabela consultada."
    )
    result["bgp_details"]["paths"] = paths
    result["metrics"] = {"Caminhos BGP": len(paths)}
    best = next((path for path in paths if path["best"]), None)
    if best:
        result["metrics"]["Melhor caminho"] = f"#{best['number']}"
        if best["rpki"]:
            result["metrics"]["RPKI do melhor caminho"] = best["rpki"]
    return result


def frr_path(path, number):
    peer = path.get("peer") or {}
    nexthops = [hop["ip"] for hop in path.get("nexthops", []) if hop.get("ip")]
    communities = []
    for key in ("community", "largeCommunity", "extendedCommunity"):
        values = path.get(key) or {}
        entries = values.get("list")
        if isinstance(entries, list):
            communities.extend(entries)
        elif values.get("string"):
            communities.append(values["string"])
    best = path.get("bestpath") or {}
    return {
        "number": number,
        "best": best.get("overall") is True,
        "next_hop": nexthops,
        "peer": peer.get("peerId"),
        "as_path": (path.get("aspath") or {}).get("string"),
        "local_preference": path.get("locPrf"),
        "communities": communities,
        "rpki": path.get("rpkiValidationState"),
        "flags": [flag for flag in ("valid", "multipath") if path.get(flag) is True],
    }

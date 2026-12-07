"""Serve the NOC Tools interface and adapt the existing CLI to HTTP."""

import argparse
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import IPv4Address
import json
from html import escape
import sqlite3
from pathlib import Path
from threading import BoundedSemaphore, Thread
from time import monotonic
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen
import webbrowser

from diagnostics import prepare, run_diagnostic
from history import History, database_path

WEB_DIR = Path(__file__).resolve().parent
RELEASES_URL = "https://github.com/DELL4NOsx/noc-tools/releases/latest"
MAX_MANIFEST_BYTES = 65536
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/favicon.ico": ("favicon.ico", "image/vnd.microsoft.icon"),
    "/noc-tools-icon.png": ("noc-tools-icon.png", "image/png"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


def parse_manifest(raw):
    manifest = json.loads(raw)
    version, notes = manifest["current"], manifest["releases"]
    if not isinstance(version, str) or not isinstance(notes, list):
        return None
    return {"current": version, "releases": notes}


def release_manifest(path):
    try:
        return parse_manifest(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError):
        return None


@lru_cache(maxsize=1)
def github_manifest(_interval):
    try:
        with urlopen(RELEASES_URL + "/download/noc-tools-updates.json", timeout=3) as response:
            raw = response.read(MAX_MANIFEST_BYTES + 1)
        if len(raw) <= MAX_MANIFEST_BYTES:
            return parse_manifest(raw)
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None


def load_assets(version=None):
    # Serve the frontend that was on disk when this API version started.
    assets = {
        url: ((WEB_DIR / filename).read_bytes(), content_type)
        for url, (filename, content_type) in ASSETS.items()
    }
    if version:
        body, content_type = assets["/"]
        assets["/"] = (body.replace(b"__NOC_WEB_VERSION__", escape(version, quote=True).encode()), content_type)
    return assets


class InterfaceServer(ThreadingHTTPServer):
    def __init__(self, address, allowed_clients=None):
        self.allowed_clients = allowed_clients
        super().__init__(address, InterfaceHandler)

    def verify_request(self, request, client_address):
        return self.allowed_clients is None or client_address[0] in self.allowed_clients


class InterfaceHandler(BaseHTTPRequestHandler):
    def handle_one_request(self):
        try:
            super().handle_one_request()
        except (BrokenPipeError, ConnectionResetError):
            # A reload or a closed tab can disconnect before we send the response.
            self.close_connection = True

    def respond(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def respond_json(self, status, data):
        self.respond(status, json.dumps(data, ensure_ascii=False).encode(), "application/json")

    def local_history(self):
        address = f"http://{self.headers.get('Host', '')}"
        if self.client_address[0] == "127.0.0.1" and address in self.server.origins:
            return getattr(self.server, "history", None)
        return None

    def history_request(self):
        history = self.local_history()
        if history is None:
            self.respond_json(403, {"error": "Histórico local disponível no modo de acesso pelo próprio PC."})
            return
        url = urlsplit(self.path)
        try:
            if self.command == "POST":
                saved = history.save(self.read_json())
                self.respond_json(200, {"saved": saved})
            elif url.path == "/api/history":
                query = parse_qs(url.query)
                before = query.get("before", [None])[0]
                search = query.get("search", [""])[0].strip()
                if len(search) > 254:
                    raise ValueError("O termo de busca ultrapassou o limite.")
                self.respond_json(200, history.list(self.history_id(before) if before else None, search))
            else:
                record = history.get(self.history_id(url.path.rsplit("/", 1)[1]))
                if record is None:
                    self.respond_json(404, {"error": "Teste salvo não encontrado."})
                else:
                    self.respond_json(200, record)
        except (ValueError, TimeoutError) as error:
            self.respond_json(400, {"error": str(error) or "Dados do histórico inválidos."})
        except (OSError, sqlite3.Error):
            self.respond_json(500, {"error": "Não foi possível acessar o banco de histórico local."})

    @staticmethod
    def history_id(value):
        if not value.isascii() or not value.isdecimal() or len(value) > 18 or int(value) < 1:
            raise ValueError("Identificador de histórico inválido.")
        return int(value)

    def read_json(self):
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size <= 80000:
            raise ValueError("O tamanho da requisição é inválido.")
        return json.loads(self.rfile.read(size))

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/history" or path.startswith("/api/history/"):
            self.history_request()
            return
        if path == "/api/updates":
            installed = release_manifest(WEB_DIR / "releases.json") or self.server.release
            channel_path = self.server.release_channel
            candidate = release_manifest(channel_path) if channel_path else None
            github_channel = self.server.github_updates and not channel_path
            if github_channel:
                candidate = github_manifest(int(monotonic() // 300))
            self.respond_json(200, {
                "running": self.server.release["current"],
                "installed": installed["current"],
                "latest": candidate["current"] if candidate else installed["current"],
                "releases": (candidate or installed)["releases"],
                "download": RELEASES_URL if github_channel and candidate else None,
                "channelUnavailable": bool((channel_path or github_channel) and candidate is None),
            })
            return
        if self.path == "/api/bgp-source":
            self.respond_json(200, {"source": getattr(self.server, "bgp_source", None)})
            return
        asset = self.server.assets.get(self.path)
        if asset is None:
            self.respond_json(404, {"error": "Página não encontrada."})
            return
        body, content_type = asset
        self.respond(200, body, content_type)

    def do_POST(self):
        if self.path not in ("/api/diagnostics", "/api/history"):
            self.respond_json(404, {"error": "Rota não encontrada."})
            return
        if self.headers.get("Origin") not in self.server.origins:
            self.respond_json(403, {"error": "Origem da requisição não autorizada."})
            return
        if self.headers.get_content_type() != "application/json":
            self.respond_json(415, {"error": "Envie os dados em JSON."})
            return
        if self.path == "/api/history":
            self.history_request()
            return
        try:
            request = self.read_json()
        except (ValueError, TimeoutError):
            self.respond_json(400, {"error": "Dados do diagnóstico inválidos."})
            return
        try:
            plan = prepare(
                request,
                bgp_source=getattr(self.server, "bgp_source", None),
                bgp_sudo=getattr(self.server, "bgp_sudo", False),
            )
        except ValueError as error:
            self.respond_json(400, {"error": str(error)})
            return
        if not self.server.slots.acquire(blocking=False):
            self.respond_json(429, {"error": "O servidor está ocupado. Tente novamente em instantes."})
            return
        try:
            result = run_diagnostic(request["diagnostic"], plan)
        except OSError:
            self.respond_json(500, {"error": "Falha ao iniciar a CLI do NOC Tools."})
        else:
            history = self.local_history()
            if history is not None and not (request["diagnostic"] == "ip" and request.get("mode") == "identity"):
                history.remember(result)
            self.respond_json(200, result)
        finally:
            self.server.slots.release()

    def setup(self):
        super().setup()
        self.connection.settimeout(10)


def lan_ipv4(value):
    try:
        address = IPv4Address(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Informe um endereço IPv4 válido.") from None
    if address.is_loopback or address.is_unspecified or address.is_multicast or address.is_reserved:
        raise argparse.ArgumentTypeError("Informe um IPv4 unicast da rede local.")
    return str(address)


def main():
    parser = argparse.ArgumentParser(description="Interface web local do NOC Tools")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--origin", help="Origem HTTPS da interface atrás de um proxy interno")
    parser.add_argument("--lan-ip", type=lan_ipv4, help="IPv4 da interface LAN do PC servidor")
    parser.add_argument("--allow-ip", type=lan_ipv4, help="IPv4 do colega autorizado no modo LAN")
    parser.add_argument("--bgp-frr", metavar="NOME", help="Nome do coletor FRRouting local para o Looking Glass")
    parser.add_argument("--bgp-frr-sudo", action="store_true", help="Usar sudo sem senha para a consulta BGP autorizada")
    parser.add_argument("--release-manifest", type=Path, help="Manifesto local de versões publicadas (opcional)")
    parser.add_argument("--github-updates", action="store_true", help="Consultar versões estáveis no GitHub")
    parser.add_argument("--open-browser", action="store_true", help="Abrir a interface no navegador padrão")
    options = parser.parse_args()
    release = release_manifest(WEB_DIR / "releases.json")
    if release is None:
        parser.error("Manifesto web de versões inválido.")
    if options.bgp_frr_sudo and not (options.bgp_frr or "").strip():
        parser.error("--bgp-frr-sudo exige --bgp-frr com o nome da fonte.")
    if bool(options.lan_ip) != bool(options.allow_ip):
        parser.error("--lan-ip e --allow-ip devem ser usados juntos.")
    if options.lan_ip and options.origin:
        parser.error("Use --origin somente no modo local atrás de proxy.")
    if options.lan_ip and options.lan_ip == options.allow_ip:
        parser.error("--allow-ip deve ser o IPv4 do outro PC.")

    bind_ip = options.lan_ip or "127.0.0.1"
    allowed_clients = {bind_ip, options.allow_ip} if options.lan_ip else None
    with InterfaceServer((bind_ip, options.port), allowed_clients) as server:
        port = server.server_port
        authority = bind_ip if port == 80 else f"{bind_ip}:{port}"
        origin = f"http://{authority}"
        server.origins = {origin}
        if not options.lan_ip:
            server.origins.add("http://localhost" if port == 80 else f"http://localhost:{port}")
        if options.origin:
            server.origins.add(options.origin)
        server.bgp_source = (options.bgp_frr or "").strip() or None
        server.bgp_sudo = options.bgp_frr_sudo
        server.history = None if options.lan_ip or options.origin else History(database_path())
        server.slots = BoundedSemaphore(2)
        server.release = release
        server.release_channel = options.release_manifest
        server.github_updates = options.github_updates
        server.assets = load_assets(release["current"])
        print(f"NOC Tools disponível em {origin}/", flush=True)
        if options.lan_ip:
            print(f"Acesso LAN autorizado para {options.allow_ip} e o próprio PC.", flush=True)
        if options.open_browser:
            Thread(target=webbrowser.open, args=(f"{origin}/",), daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

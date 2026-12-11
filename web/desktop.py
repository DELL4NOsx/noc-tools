"""Open the local NOC Tools interface in its own application window."""

import os
from pathlib import Path
import subprocess
import sys
from threading import Thread
from urllib.parse import urlsplit

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gdk, GLib, Gtk, WebKit2


APP_ID = "io.github.dell4nosx.NocTools"
PORT = 8766
ORIGIN = f"http://127.0.0.1:{PORT}"
SERVER = Path(__file__).with_name("server.py")


class NocTools(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.process = None
        self.window = None
        self.view = None

    def do_activate(self):
        if self.window is not None:
            self.window.present()
            return

        self.window = Gtk.ApplicationWindow(application=self, title="NOC Tools")
        self.window.set_default_size(1180, 780)
        self.window.set_icon_name("noc-tools")
        header = Gtk.HeaderBar(title="NOC Tools", show_close_button=True)
        browser = Gtk.Button(label="Abrir no navegador")
        browser.connect("clicked", self.open_browser_mode)
        header.pack_end(browser)
        self.window.set_titlebar(header)

        data_dir = Path(GLib.get_user_data_dir()) / "noc-tools" / "desktop"
        cache_dir = Path(GLib.get_user_cache_dir()) / "noc-tools" / "desktop"
        manager = WebKit2.WebsiteDataManager(
            base_data_directory=str(data_dir),
            base_cache_directory=str(cache_dir),
        )
        context = WebKit2.WebContext.new_with_website_data_manager(manager)
        context.connect("download-started", self.download_started)
        self.view = WebKit2.WebView.new_with_context(context)
        self.view.connect("decide-policy", self.decide_navigation)
        self.view.connect("permission-request", self.request_permission)
        self.view.connect("close", lambda *_: self.window.destroy())
        self.window.connect("delete-event", self.request_close)
        self.window.add(self.view)
        self.window.show_all()

        self.process = subprocess.Popen(
            [sys.executable, str(SERVER), "--port", str(PORT), "--github-updates", "--desktop-restart"],
            stdout=subprocess.PIPE,
            text=True,
        )
        Thread(target=self.watch_server, args=(self.process,), daemon=True).start()

    def watch_server(self, process):
        for line in process.stdout:
            if line.rstrip() == f"NOC Tools disponível em {ORIGIN}/":
                GLib.idle_add(self.load_interface)
                break
        for _ in process.stdout:
            pass
        process.wait()
        GLib.idle_add(self.server_stopped, process)

    def load_interface(self):
        if self.process is not None and self.process.poll() is None:
            self.view.load_uri(ORIGIN + "/")
        return GLib.SOURCE_REMOVE

    def server_stopped(self, process):
        if self.process is process:
            self.show_error("O serviço local do NOC Tools foi encerrado. Feche e abra a janela para tentar novamente.")
        return GLib.SOURCE_REMOVE

    def do_shutdown(self):
        process, self.process = self.process, None
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        Gtk.Application.do_shutdown(self)

    def request_close(self, *_):
        self.view.try_close()
        return True

    def open_browser_mode(self, *_):
        subprocess.Popen(["noc-tools", "--browser"])

    def decide_navigation(self, _view, decision, decision_type):
        if decision_type == WebKit2.PolicyDecisionType.RESPONSE:
            return False
        action = decision.get_navigation_action()
        uri = action.get_request().get_uri()
        if decision_type == WebKit2.PolicyDecisionType.NAVIGATION_ACTION and (
            uri.startswith(ORIGIN + "/") or uri.startswith("blob:" + ORIGIN + "/")
        ):
            return False
        decision.ignore()
        if action.is_user_gesture() and urlsplit(uri).scheme in ("https", "http"):
            try:
                Gtk.show_uri_on_window(self.window, uri, Gtk.get_current_event_time())
            except GLib.Error as error:
                self.show_error(str(error))
        return True

    def request_permission(self, view, request):
        if isinstance(request, WebKit2.ClipboardPermissionRequest) and (view.get_uri() or "").startswith(ORIGIN + "/"):
            request.allow()
            return True
        request.deny()
        return True

    def download_started(self, _context, download):
        download.connect("decide-destination", self.choose_destination)

    def choose_destination(self, download, filename):
        dialog = Gtk.FileChooserDialog(
            title="Salvar evidência", transient_for=self.window, action=Gtk.FileChooserAction.SAVE,
        )
        dialog.add_buttons("Cancelar", Gtk.ResponseType.CANCEL, "Salvar", Gtk.ResponseType.ACCEPT)
        dialog.set_current_name(Path(filename).name)
        dialog.set_do_overwrite_confirmation(True)
        downloads = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
        if downloads and os.path.isdir(downloads):
            dialog.set_current_folder(downloads)
        response = dialog.run()
        uri = dialog.get_uri()
        dialog.destroy()
        if response == Gtk.ResponseType.ACCEPT and uri:
            download.set_allow_overwrite(True)
            download.set_destination(uri)
        else:
            download.cancel()
        return True

    def show_error(self, message):
        dialog = Gtk.MessageDialog(
            transient_for=self.window, modal=True, message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.CLOSE, text=message,
        )
        dialog.run()
        dialog.destroy()


if __name__ == "__main__":
    GLib.set_prgname(APP_ID)
    if not Gtk.init_check([])[0]:
        raise SystemExit("A janela do NOC Tools precisa de uma sessão gráfica. Use noc-tools --browser no modo web.")
    Gdk.set_program_class(APP_ID)
    Gtk.Window.set_default_icon_name("noc-tools")
    raise SystemExit(NocTools().run())

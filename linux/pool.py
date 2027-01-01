#!/usr/bin/python3
"""Linux pool-only frontend for numen-miner 1.0.0."""
import hashlib
import os
import re
import signal
import subprocess
import threading
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib

MODES = ("CPU", "GPU", "CPU + GPU")


def check_address(address):
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    if not re.fullmatch(r"nu[A-Za-z0-9]{45,50}", address):
        return False
    value = 0
    for c in address:
        if c not in alphabet:
            return False
        value = value * 58 + alphabet.index(c)
    raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return (len(raw) == 36 and raw[-2:] ==
            hashlib.blake2b(b"SS58PRE" + raw[:-2]).digest()[:2])


def arguments(binary, pool, wallet, worker, mode, threads, devices):
    if not Path(binary).is_absolute():
        raise ValueError("Select the numen-miner executable.")
    local = re.fullmatch(r"stratum\+tcp://127\.0\.0\.1:([1-9][0-9]{3,4})", pool)
    if local and 1024 <= int(local[1]) <= 65535:
        pass  # Local connector only. Remote pool traffic must use TLS.
    elif not re.fullmatch(r"stratum\+ssl://[A-Za-z0-9.-]+:[0-9]{1,5}", pool) or not 1 <= int(pool.rsplit(":", 1)[1]) <= 65535:
        raise ValueError("Use a TLS pool URL or your local connector URL.")
    if not check_address(wallet):
        raise ValueError("Check your public Numen address and checksum.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", worker):
        raise ValueError("Use 1–32 letters, numbers, underscores or hyphens.")
    args = [binary, "-o", pool, "-u", wallet + "." + worker, "-p", "x", "--api-port", "0"]
    if mode != "GPU":
        args.extend(["--cpu", "--threads", str(threads)])
    if mode == "CPU":
        return args + ["--no-gpu"]
    if not re.fullmatch(r"[0-9]+(,[0-9]+)*", devices):
        raise ValueError("Choose GPU numbers such as 0 or 0,1.")
    return args + ["--devices", devices, "--temp-stop", "70"]


class Miner(Gtk.Window):
    def __init__(self):
        super().__init__(title="Numen · Linux pool miner")
        self.set_default_size(650, 610)
        self.connect("delete-event", self.close_requested)
        self.proc = None
        self.closing = False
        layout = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=20)
        self.add(layout)
        layout.pack_start(Gtk.Label(label="Pool mining   /   Linux preview", xalign=0), False, False, 0)
        grid = self.form = Gtk.Grid(column_spacing=16, row_spacing=8)
        layout.pack_start(grid, False, False, 0)
        self.binary = Gtk.FileChooserButton(title="Choose verified numen-miner")
        self.pool = Gtk.Entry(placeholder_text="stratum+ssl://pool.example:4444")
        self.wallet = Gtk.Entry(placeholder_text="Public address only · Never enter recovery words")
        self.worker = Gtk.Entry(text="linux01")
        self.mode = Gtk.ComboBoxText()
        for name in MODES:
            self.mode.append_text(name)
        self.threads = Gtk.SpinButton.new_with_range(1, os.cpu_count() or 1, 1)
        self.devices = Gtk.Entry(text="0")
        for i, (name, widget) in enumerate([
            ("Miner executable", self.binary), ("Pool URL", self.pool),
            ("Reward address", self.wallet), ("Worker name", self.worker),
            ("Device", self.mode), ("CPU threads", self.threads),
            ("GPU numbers", self.devices),
        ]):
            widget.set_hexpand(True)
            grid.attach(Gtk.Label(label=name, xalign=0), 0, i, 1, 1)
            grid.attach(widget, 1, i, 1, 1)
        self.mode.connect("changed", self.changed)
        self.mode.set_active(0)
        self.status = Gtk.Label(label="Idle · Mining consumes electricity. Monitor temperatures.", xalign=0, wrap=True)
        layout.pack_start(self.status, False, False, 0)
        buttons = Gtk.Box(spacing=10)
        layout.pack_start(buttons, False, False, 0)
        self.scan, self.start, self.stop = [
            Gtk.Button(label=x) for x in ("List GPUs", "Start mining", "Stop")]
        for b in (self.scan, self.start, self.stop):
            buttons.pack_start(b, True, True, 0)
        self.start.get_style_context().add_class("suggested-action")
        self.scan.connect("clicked", self.launch)
        self.start.connect("clicked", self.launch)
        self.stop.connect("clicked", self.halt)
        self.stop.set_sensitive(False)
        pane = Gtk.ScrolledWindow()
        self.view = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.CHAR)
        pane.add(self.view)
        layout.pack_start(pane, True, True, 0)

    def changed(self, mode):
        self.threads.set_sensitive(mode.get_active_text() != "GPU")
        self.devices.set_sensitive(mode.get_active_text() != "CPU")

    def launch(self, button):
        if self.proc:
            return
        try:
            binary = self.binary.get_filename()
            if not binary:
                raise ValueError("Select the verified numen-miner executable first.")
            scan = button is self.scan
            argv = [binary, "devices"] if scan else arguments(
                binary, self.pool.get_text().strip(), self.wallet.get_text().strip(),
                self.worker.get_text().strip(), self.mode.get_active_text(),
                self.threads.get_value_as_int(), self.devices.get_text().strip())
            env = {k: v for k, v in os.environ.items() if not k.startswith("NUMEN_MINER_")}
            env["RUST_LOG"] = "info"  # Keep job and share messages visible in the GUI.
            self.proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         stdin=subprocess.DEVNULL, text=True, errors="replace", env=env)
        except (ValueError, OSError) as err:
            self.status.set_text(str(err))
            return
        self.view.get_buffer().set_text("")
        self.status.set_text("Listing GPUs…" if scan else "Miner running · Check the log for accepted shares")
        for widget in (self.form, self.start, self.scan):
            widget.set_sensitive(False)
        self.stop.set_sensitive(True)
        threading.Thread(target=self.read, args=(self.proc,), daemon=True).start()

    def read(self, proc):
        with proc.stdout:
            for line in proc.stdout:
                GLib.idle_add(self.append, line[:2048])
        GLib.idle_add(self.finished, proc.wait())

    def append(self, line):
        buf = self.view.get_buffer()
        buf.insert(buf.get_end_iter(), line)
        if buf.get_line_count() > 500:
            buf.delete(buf.get_start_iter(), buf.get_iter_at_line(100))
        self.view.scroll_to_iter(buf.get_end_iter(), 0, False, 0, 0)

    def finished(self, code):
        self.proc = None
        self.status.set_text(f"Idle · Process exited with code {code}")
        self.stop.set_sensitive(False)
        for widget in (self.form, self.start, self.scan):
            widget.set_sensitive(True)
        if self.closing:
            self.destroy()

    def halt(self, *_):
        if self.proc and self.stop.get_sensitive():
            proc = self.proc
            self.stop.set_sensitive(False)
            self.status.set_text("Stopping…")
            proc.send_signal(signal.SIGINT)
            GLib.timeout_add(5000, lambda: proc.kill() if proc.poll() is None else False)

    def close_requested(self, *_):
        self.closing = True
        self.halt()
        return self.proc is not None


if __name__ == "__main__":
    window = Miner()
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    Gtk.main()

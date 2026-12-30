#!/usr/bin/env python3
"""Tkinter GUI for the EntryNav1 SSH unlock.

Reads the local entrynav1.ini (never committed), connects to the ENET gateway/HU,
shows VIN + SVK (BTLD/SWFL) inventory, checks whether the EVFS version is patchable
and can run the full unlock through entrynav1_ssh_unlock.py.
"""
from __future__ import annotations

import argparse
import contextlib
import pathlib
import queue
import sys
import threading
import tkinter as tk
import types
from tkinter import filedialog, messagebox, ttk

import entrynav1_ssh_unlock as core
from entrynav1_config import ConfigError, read_config
from entrynav1_evfs_patch import EVFS_VERSIONS, EvfsPatchError, profile_for_stock
from entrynav1_uds import HSFZ_PORT, SVK_TYPES

APP_DIR = (pathlib.Path(sys.executable).resolve().parent
           if getattr(sys, "frozen", False) else pathlib.Path(__file__).resolve().parent)
HERE = APP_DIR
TITLE = "EntryNav1 SSH Unlock  —  HU_ENTRYNAV"


class QueueWriter:
    def __init__(self, q):
        self.q = q

    def write(self, text):
        if text:
            self.q.put(("log", text))
        return len(text)

    def flush(self):
        pass


class App:
    def __init__(self, root, ini_path):
        self.root = root
        self.root.title(TITLE)
        self.root.geometry("1120x820")
        self.root.minsize(900, 680)
        self.events = queue.Queue()
        self.cfg = None
        self.info = None
        self.gateway = None
        self.tester = 0xF4
        self.busy = False
        self._profile_cache = {}
        self._build_ui()
        self._load_config(ini_path, announce=False)
        self.root.after(100, self._poll_events)
        self.root.protocol("WM_DELETE_WINDOW", self.root.destroy)

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        outer = ttk.Frame(self.root, padding=12)
        outer.grid(sticky="nsew")
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(3, weight=1)
        outer.rowconfigure(5, weight=1)

        tk.Label(outer, text=TITLE, font=("Segoe UI", 16, "bold")).grid(
            row=0, column=0, sticky="w")

        conn = ttk.LabelFrame(outer, text="1 · Connection", padding=8)
        conn.grid(row=1, column=0, sticky="ew", pady=(8, 6))
        conn.columnconfigure(6, weight=1)

        ttk.Label(conn, text="Gateway:").grid(row=0, column=0, sticky="w")
        self.gateway_var = tk.StringVar()
        ttk.Entry(conn, textvariable=self.gateway_var, width=22).grid(row=0, column=1, padx=(4, 14))
        ttk.Label(conn, text="Tester:").grid(row=0, column=2)
        self.tester_var = tk.StringVar(value="F4")
        ttk.Combobox(conn, textvariable=self.tester_var, values=("F4", "F5"), width=4,
                     state="readonly").grid(row=0, column=3, padx=(4, 14))
        self.read_btn = ttk.Button(conn, text="Read HU", command=self.read_hu)
        self.read_btn.grid(row=0, column=4, padx=(0, 6))
        self.ini_btn = ttk.Button(conn, text="Choose INI…", command=self.choose_ini)
        self.ini_btn.grid(row=0, column=5)
        self.cfg_var = tk.StringVar(value="INI: not loaded")
        ttk.Label(conn, textvariable=self.cfg_var).grid(
            row=1, column=0, columnspan=7, sticky="w", pady=(6, 0))
        self.key_summary_var = tk.StringVar(value="")
        ttk.Label(conn, textvariable=self.key_summary_var).grid(
            row=2, column=0, columnspan=7, sticky="w")

        ident = ttk.LabelFrame(outer, text="2 · Unit identity and EVFS patchability", padding=8)
        ident.grid(row=2, column=0, sticky="new")
        for c in range(4):
            ident.columnconfigure(c, weight=1)

        ttk.Label(ident, text="VIN").grid(row=0, column=0, sticky="nw")
        self.vin_var = tk.StringVar(value="—")
        tk.Label(ident, textvariable=self.vin_var, font=("Segoe UI", 13, "bold"),
                 anchor="w").grid(row=1, column=0, sticky="ew")
        ttk.Label(ident, text="HU IP").grid(row=0, column=1, sticky="nw", padx=(12, 0))
        self.ip_var = tk.StringVar(value="—")
        ttk.Label(ident, textvariable=self.ip_var).grid(row=1, column=1, sticky="w", padx=(12, 0))
        ttk.Label(ident, text="SSH").grid(row=0, column=2, sticky="nw", padx=(12, 0))
        self.ssh_var = tk.StringVar(value="—")
        ttk.Label(ident, textvariable=self.ssh_var).grid(row=1, column=2, sticky="w", padx=(12, 0))
        ttk.Label(ident, text="EVFS").grid(row=0, column=3, sticky="nw", padx=(12, 0))
        self.evfs_var = tk.StringVar(value="—")
        ttk.Label(ident, textvariable=self.evfs_var).grid(row=1, column=3, sticky="w", padx=(12, 0))

        self.patch_var = tk.StringVar(value="Connect to read the SVK and check patchability.")
        self.patch_label = tk.Label(ident, textvariable=self.patch_var, anchor="w",
                                    justify="left", font=("Segoe UI", 10, "bold"))
        self.patch_label.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(10, 0))
        self.detail_var = tk.StringVar(value="")
        ttk.Label(ident, textvariable=self.detail_var, wraplength=1040, justify="left").grid(
            row=3, column=0, columnspan=4, sticky="ew", pady=(3, 0))

        inv = ttk.LabelFrame(outer, text="3 · SVK inventory (BTLD / SWFL / other)", padding=8)
        inv.grid(row=3, column=0, sticky="nsew", pady=(6, 6))
        inv.columnconfigure(0, weight=1)
        inv.rowconfigure(1, weight=1)
        self.inv_summary_var = tk.StringVar(value="No data yet.")
        ttk.Label(inv, textvariable=self.inv_summary_var).grid(row=0, column=0, sticky="w")
        cols = ("kind", "number", "version")
        self.tree = ttk.Treeview(inv, columns=cols, show="headings", height=10, selectmode="browse")
        for c, text, width in zip(cols, ("Type", "Number", "Version"), (150, 150, 180)):
            self.tree.heading(c, text=text)
            self.tree.column(c, width=width, anchor="w")
        ysb = ttk.Scrollbar(inv, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ysb.set)
        self.tree.grid(row=1, column=0, sticky="nsew")
        ysb.grid(row=1, column=1, sticky="ns")
        self.tree.tag_configure("btld", background="#fff0b3")
        self.tree.tag_configure("target", background="#d9f2d9")
        self.tree.tag_configure("other", foreground="#555555")

        act = ttk.LabelFrame(outer, text="4 · SSH unlock", padding=8)
        act.grid(row=4, column=0, sticky="ew")
        self.ready_var = tk.StringVar(value="Not ready.")
        self.ready_label = tk.Label(act, textvariable=self.ready_var, anchor="w",
                                    justify="left")
        self.ready_label.grid(row=0, column=0, sticky="w", padx=(0, 12))
        act.columnconfigure(0, weight=1)
        self.unlock_btn = ttk.Button(act, text="Full SSH unlock…", command=self.unlock_clicked)
        self.unlock_btn.grid(row=0, column=1, sticky="e")
        self.progress = ttk.Progressbar(act, mode="indeterminate", length=140)
        self.progress.grid(row=0, column=2, sticky="e", padx=(8, 0))
        self.progress.grid_remove()
        ttk.Label(act, text="The temporary EVFS patch triggers FIS if left in place; the procedure restores the original file and writes /var/opt/firewall/switch = 04 86.").grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(5, 0))

        logf = ttk.LabelFrame(outer, text="5 · Log", padding=6)
        logf.grid(row=5, column=0, sticky="nsew")
        logf.columnconfigure(0, weight=1)
        logf.rowconfigure(0, weight=1)
        self.log_text = tk.Text(logf, height=8, wrap="word", state="disabled",
                                font=("Consolas", 9))
        lsb = ttk.Scrollbar(logf, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=lsb.set)
        self.log_text.grid(row=0, column=0, sticky="nsew")
        lsb.grid(row=0, column=1, sticky="ns")
        self.status_var = tk.StringVar(value="Ready.")
        ttk.Label(outer, textvariable=self.status_var).grid(row=6, column=0, sticky="w", pady=(5, 0))

    # --------------------------------------------------------------- config
    def _load_config(self, path, announce=True):
        path = pathlib.Path(path)
        try:
            cfg = read_config(path)
        except (ConfigError, ValueError) as exc:
            self.cfg = None
            self.cfg_var.set("INI: %s — ERROR: %s" % (path, exc))
            self.key_summary_var.set("")
            self._update_ready()
            if announce:
                messagebox.showerror("Configuration error", str(exc))
            else:
                self._log("Configuration error: %s\n" % exc)
            return
        self.cfg = cfg
        self.gateway_var.set(cfg.gateway or "")
        self.tester_var.set("%02X" % cfg.tester_address)
        self.cfg_var.set("INI: %s" % cfg.path)
        levels = []
        for btld in sorted(set(cfg.l3_keys) | set(cfg.l4_keys)):
            levels.append("%s: L3 %s / L4 %s" % (
                btld,
                "set" if btld in cfg.l3_keys else "missing",
                "set" if btld in cfg.l4_keys else "missing"))
        self.key_summary_var.set(
            "Keys from INI: %s   ·   SSH password: %s   ·   Stock SWFL: %s" % (
                "; ".join(levels) or "none",
                "set" if cfg.password else "MISSING",
                cfg.stock_swfl or "MISSING"))
        self._log("Loaded configuration %s\n" % cfg.path)
        self._update_ready()

    def choose_ini(self):
        if self.busy:
            return
        path = filedialog.askopenfilename(
            title="Choose EntryNav1 INI", initialdir=str(HERE),
            filetypes=[("INI files", "*.ini"), ("All files", "*.*")])
        if path:
            self._load_config(path)
            self.info = None
            self._clear_info()

    def _clear_info(self):
        self.vin_var.set("—")
        self.ip_var.set("—")
        self.ssh_var.set("—")
        self.evfs_var.set("—")
        self.patch_var.set("Connect to read the SVK and check patchability.")
        self.patch_label.configure(fg="black")
        self.detail_var.set("")
        self.inv_summary_var.set("No data yet.")
        for i in self.tree.get_children():
            self.tree.delete(i)

    # ------------------------------------------------------------------ log
    def _log(self, text):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _poll_events(self):
        changed = False
        try:
            while True:
                ev = self.events.get_nowait()
                if ev[0] == "log":
                    self._log(ev[1])
                elif ev[0] == "info":
                    self._on_info(*ev[1:])
                    changed = True
                elif ev[0] == "conn_error":
                    self.status_var.set("Connection failed: %s" % ev[1])
                    self._log("Connection failed: %s\n" % ev[1])
                    messagebox.showerror("Connection failed", str(ev[1]))
                    changed = True
                elif ev[0] == "unlock_done":
                    rc = ev[1]
                    self.busy = False
                    self.progress.stop()
                    if rc == 0:
                        messagebox.showinfo("SSH unlock", "SSH unlock completed. See the log and Final line.")
                        self.read_hu()
                    else:
                        messagebox.showerror("SSH unlock", "Unlock stopped with code %s. See the log." % rc)
                    changed = True
                elif ev[0] == "idle":
                    self.busy = False
                    self.progress.stop()
                    self.status_var.set("Ready.")
                    changed = True
        except queue.Empty:
            pass
        if changed:
            self._update_ready()
        self.root.after(100, self._poll_events)

    # --------------------------------------------------------------- actions
    def _set_busy(self, busy, text):
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.read_btn.configure(state=state)
        self.ini_btn.configure(state=state)
        if busy:
            self.unlock_btn.configure(state="disabled")
            self.progress.grid()
            self.progress.start(15)
            self.status_var.set(text)
        else:
            self.progress.stop()
            self.progress.grid_remove()
            self.status_var.set(text)

    def _gateway_or_discover(self):
        text = self.gateway_var.get().strip()
        if text:
            return text
        found = core.discover_gateways()
        if len(found) != 1:
            raise RuntimeError("No unique gateway found (found %d); enter its IP." % len(found))
        return found[0][0]

    def read_hu(self):
        if self.busy or not self.cfg:
            return
        try:
            tester = int(self.tester_var.get(), 16)
        except ValueError:
            return
        gateway_text = self.gateway_var.get().strip()
        self._set_busy(True, "Reading gateway/HU…")
        threading.Thread(target=self._read_worker, args=(gateway_text, tester), daemon=True).start()

    def _read_worker(self, gateway_text, tester):
        q = self.events
        writer = QueueWriter(q)
        try:
            with contextlib.redirect_stdout(writer), contextlib.redirect_stderr(writer):
                gw = gateway_text or None
                if not gw:
                    print("Auto-discovering ENET gateway via UDP 6811...")
                    found = core.discover_gateways()
                    if len(found) != 1:
                        raise RuntimeError("expected one gateway, found %d; enter gateway IP" % len(found))
                    gw = found[0][0]
                    print("Gateway:", gw)
                print("Connecting to %s:%d (tester %02X)..." % (gw, HSFZ_PORT, tester))
                with core.HsfzClient(gw, timeout=self.cfg.timeout,
                                     pending_timeout=self.cfg.pending_timeout,
                                     tester=tester) as client:
                    print("Reading SVK, VIN, IP...")
                    info = core.inspect_unit(client, gateway=gw)
                q.put(("info", gw, tester, info))
        except Exception as exc:
            q.put(("conn_error", "%s: %s" % (type(exc).__name__, exc)))
        finally:
            q.put(("idle",))

    def _on_info(self, gw, tester, info):
        self.gateway = gw
        self.tester = tester
        self.info = info
        self.vin_var.set(info.get("vin") or "not returned")
        self.ip_var.set(info.get("ip") or "—")
        self.ssh_var.set("OPEN" if info.get("ssh_open") else "closed")
        self.evfs_var.set("SWFL_00002465_%s" % info["evfs_version"] if info.get("evfs_version") else "not found")
        p = info.get("profile")
        f15a_text = (info["f15a"].hex(" ") if info.get("f15a")
                     else "not returned — set this car's f15a explicitly in the INI")
        if info.get("supported") and p:
            self.patch_var.set("PATCHABLE — %s is supported (profile %s, %s)" % (
                info["evfs_version"], p["version"], p["debug_manager"]))
            self.patch_label.configure(fg="#176b29")
            self.detail_var.set("The connected HU has the exact SWFL version for this patch. "
                                "The original debug manager will be downloaded, reversed 8 bytes, "
                                "verified against the stock SHA-256, and restored before reboot.\n"
                                "F15A from F101: " + f15a_text)
        else:
            self.patch_var.set("NOT PATCHABLE — %s" % (info.get("support_message") or "unsupported EVFS"))
            self.patch_label.configure(fg="#b00000")
            self.detail_var.set("Supported EVFS SWFL_00002465 versions: " + ", ".join(EVFS_VERSIONS) +
                                "\nF15A from F101: " + f15a_text)
        # inventory
        for i in self.tree.get_children():
            self.tree.delete(i)
        def sort_key(e):
            return ({0x06: 0, 0x08: 1}.get(e[0], 2), e[1], e[2])
        for e in sorted(info["entries"], key=sort_key):
            kind = SVK_TYPES.get(e[0], "TYPE_%02X" % e[0])
            tags = []
            if e[0] == 0x06:
                tags.append("btld")
            elif e[0] == 0x08 and e[1] == 0x2465:
                tags.append("target")
            elif e[0] not in (0x06, 0x08):
                tags.append("other")
            self.tree.insert("", "end", values=(kind, "%08X" % e[1],
                                                 "%03d.%03d.%03d" % e[2]), tags=tags)
        self.inv_summary_var.set("%d SVK entries   ·   BTLD: %s   ·   EVFS: %s" % (
            len(info["entries"]), ", ".join(info["btlds"]) or "none",
            info.get("evfs_version") or "not found"))
        self.status_var.set("HU read at %s" % gw)
        self._log("Read HU at %s: %d SVK entries, VIN %s, EVFS %s, supported=%s\n" % (
            gw, len(info["entries"]), info.get("vin") or "-", info.get("evfs_version") or "-",
            info.get("supported")))

    def _stock_profile(self):
        if not self.cfg or not self.cfg.stock_swfl:
            raise RuntimeError("No stock SWFL is configured in the INI.")
        p = pathlib.Path(self.cfg.stock_swfl)
        try:
            st = p.stat()
        except OSError as exc:
            raise RuntimeError("Stock SWFL not found: %s" % p) from exc
        key = (str(p), st.st_size, st.st_mtime_ns)
        if key not in self._profile_cache:
            self._profile_cache[key] = profile_for_stock(p.read_bytes())
        return self._profile_cache[key]

    def _update_ready(self):
        enabled = False
        color = "#666666"
        reason = "Not ready."
        if self.busy:
            reason = "Working…"
        elif not self.cfg:
            reason = "No valid INI loaded."
        elif not self.info:
            reason = "Connect and read the HU first."
        elif self.info.get("ssh_open"):
            reason = "SSH is already open at %s — no unlock needed." % self.info.get("ip")
            color = "#176b29"
        elif not self.info.get("supported"):
            reason = "Not patchable: %s" % (self.info.get("support_message") or "unsupported EVFS")
            color = "#b00000"
        else:
            try:
                prof = self._stock_profile()
                if prof["version"] != self.info["evfs_version"]:
                    raise RuntimeError("Stock SWFL %s does not match HU EVFS %s" %
                                       (prof["version"], self.info["evfs_version"]))
                btlds = self.info.get("btld_numbers") or []
                if len(btlds) != 1:
                    raise RuntimeError("Expected one BTLD in SVK")
                self.cfg.key_for(btlds[0], "L3")
                if not self.cfg.password:
                    raise RuntimeError("SSH password is missing in the INI.")
                if self.cfg.f15a is None and not self.info.get("f15a"):
                    raise RuntimeError("F101 did not return a 13-byte F15A fingerprint; "
                                       "set this car's f15a in the INI.")
                reason = ("READY — EVFS %s matches stock SWFL; %s/%s. "
                          "Click Full SSH unlock (about 21 min UDS transfer)." %
                          (self.info["evfs_version"], prof["version"], prof["debug_manager"]))
                color = "#176b29"
                enabled = True
            except (EvfsPatchError, RuntimeError, ConfigError, OSError) as exc:
                reason = "Not ready: %s" % exc
                color = "#b00000"
        self.ready_var.set(reason)
        self.ready_label.configure(fg=color)
        if enabled and not self.busy:
            self.unlock_btn.configure(state="normal")
        else:
            self.unlock_btn.configure(state="disabled")
        if not self.busy:
            self.read_btn.configure(state="normal")
            self.ini_btn.configure(state="normal")

    def unlock_clicked(self):
        if self.busy or not self.cfg or not self.info:
            return
        try:
            self._stock_profile()
            btld = self.info["btld_numbers"][0]
            key = self.cfg.key_for(btld, "L3")
        except Exception as exc:
            messagebox.showerror("Not ready", str(exc))
            return
        if not messagebox.askokcancel(
                "Confirm SSH unlock",
                "This erases and reflashes the EVFS of the connected Head Unit.\n\n"
                "Do not disconnect power or ENET during the ~21 minute UDS flash.\n\n"
                "Continue?"):
            return
        self._set_busy(True, "Unlocking… do not disconnect power or ENET.")
        args = types.SimpleNamespace(
            gateway=self.gateway, local_ip=None,
            tester_address="%02X" % self.tester,
            timeout=self.cfg.timeout, pending_timeout=self.cfg.pending_timeout,
            stock_swfl=pathlib.Path(self.cfg.stock_swfl),
            l3_key=key, work_dir=pathlib.Path(self.cfg.work_dir),
            f15a=self.cfg.f15a, password_file=None,
            hostkey=self.cfg.hostkey, plink=self.cfg.plink, pscp=self.cfg.pscp,
            window_timeout=self.cfg.window_timeout,
            reboot_timeout=self.cfg.reboot_timeout,
            post_reboot_delay=self.cfg.post_reboot_delay,
            yes=True, preflight=False, _password=self.cfg.password,
        )
        threading.Thread(target=self._unlock_worker, args=(args,), daemon=True).start()

    def _unlock_worker(self, args):
        q = self.events
        writer = QueueWriter(q)
        try:
            with contextlib.redirect_stdout(writer), contextlib.redirect_stderr(writer):
                rc = core.cmd_unlock(args)
            q.put(("unlock_done", rc))
        except Exception as exc:
            q.put(("log", "Exception: %s: %s\n" % (type(exc).__name__, exc)))
            q.put(("unlock_done", 99))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ini", type=pathlib.Path, default=HERE / "entrynav1.ini",
                    help="local EntryNav1 INI file (default: entrynav1.ini next to this script)")
    args = ap.parse_args(argv)
    root = tk.Tk()
    try:
        ttk.Style(root).theme_use("vista")
    except tk.TclError:
        try:
            ttk.Style(root).theme_use("clam")
        except tk.TclError:
            pass
    App(root, args.ini)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

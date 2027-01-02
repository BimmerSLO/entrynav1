"""Dual logging for SSH Exploiter: the regular text log plus a packet trace.

A Wireshark-compatible .pcapng trace is produced by Wireshark's dumpcap when
Wireshark/Npcap is installed.  The capture is optional: the unlock pipeline
must still run (and still save its ordinary .log) when packet capture is
unavailable.  This module has no GUI dependencies and no third-party
requirements.
"""
from __future__ import annotations

import json
import locale
import os
import pathlib
import shutil
import socket
import subprocess
import time
from dataclasses import dataclass

LOG_DIR_ENV = "ENTRYNAV1_LOG_DIR"
DUMPCAP_ENV = "ENTRYNAV1_DUMPCAP"
INTERFACE_ENV = "ENTRYNAV1_CAPTURE_INTERFACE"
CAPTURE_FILTER = (
    "tcp port 6801 or udp port 6811 or tcp port 22 or arp "
    "or udp port 67 or udp port 68 or icmp"
)
CAPTURE_MAX_SECONDS = 3600
PCAPNG_MAGIC = b"\x0a\x0d\x0d\x0a"


class TraceError(RuntimeError):
    pass


@dataclass(frozen=True)
class RunFiles:
    """The two log files produced for one unlock run."""
    log: pathlib.Path
    pcap: pathlib.Path


def default_log_dir():
    override = os.environ.get(LOG_DIR_ENV)
    if override:
        return pathlib.Path(override).expanduser()
    return pathlib.Path.home() / "Documents" / "SSH Exploiter Logs"


def new_run_files(directory=None, timestamp=None):
    """Return a fresh timestamped .log/.pcapng pair in the log directory."""
    directory = pathlib.Path(directory) if directory is not None else default_log_dir()
    directory.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(timestamp))
    base = "entrynav1-%s" % stamp
    suffix = 1
    while (directory / (base + ".log")).exists() or (directory / (base + ".pcapng")).exists():
        suffix += 1
        base = "entrynav1-%s-%d" % (stamp, suffix)
    files = RunFiles(directory / (base + ".log"), directory / (base + ".pcapng"))
    # Reserve this timestamped name now; otherwise two quick calls before the
    # end-of-run write would choose the same pair.
    files.log.touch(exist_ok=False)
    return files


def write_regular_log(files, text):
    """Write the ordinary UI log text as UTF-8 to files.log."""
    files.log.parent.mkdir(parents=True, exist_ok=True)
    if not text.endswith("\n"):
        text += "\n"
    files.log.write_text(text, encoding="utf-8")
    return files.log


def _decode_console(raw):
    if not raw:
        return ""
    for enc in (locale.getpreferredencoding(False), "utf-8"):
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", "replace")


def _no_window_flags():
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return 0


def find_dumpcap():
    """Locate Wireshark's dumpcap.exe, or return None when it is not installed."""
    override = os.environ.get(DUMPCAP_ENV)
    if override:
        found = shutil.which(override)
        if found:
            return pathlib.Path(found)
        candidate = pathlib.Path(override).expanduser()
        if candidate.is_file():
            return candidate
        raise TraceError("%s does not point to dumpcap: %s" % (DUMPCAP_ENV, override))

    for name in ("dumpcap", "dumpcap.exe"):
        found = shutil.which(name)
        if found:
            return pathlib.Path(found)

    candidates = []
    if os.name == "nt":
        for env_name in ("ProgramFiles", "ProgramFiles(x86)"):
            root = os.environ.get(env_name)
            if root:
                candidates.append(pathlib.Path(root) / "Wireshark" / "dumpcap.exe")
        candidates.append(pathlib.Path(r"C:\Program Files\Wireshark\dumpcap.exe"))
    elif os.name == "posix":
        candidates += [
            pathlib.Path("/usr/bin/dumpcap"),
            pathlib.Path("/usr/local/bin/dumpcap"),
            pathlib.Path("/opt/homebrew/bin/dumpcap"),
            pathlib.Path("/Applications/Wireshark.app/Contents/MacOS/dumpcap"),
        ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def parse_dumpcap_interfaces(text):
    """Parse dumpcap -D lines into dictionaries with index/name/description."""
    out = []
    for raw in text.splitlines():
        line = raw.strip()
        number, sep, rest = line.partition(". ")
        if not sep or not number.isdigit():
            continue
        left = rest.rfind(" (")
        if left >= 0 and rest.endswith(")"):
            name, description = rest[:left], rest[left + 2:-1]
        else:
            name, description = rest, ""
        out.append({"index": int(number), "name": name.strip(), "description": description})
    return out


def list_capture_interfaces(dumpcap):
    try:
        proc = subprocess.run(
            [str(dumpcap), "-D"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=15, creationflags=_no_window_flags())
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise TraceError("could not list Wireshark capture interfaces: %s" % exc) from None
    text = _decode_console(proc.stdout) + "\n" + _decode_console(proc.stderr)
    interfaces = parse_dumpcap_interfaces(text)
    if proc.returncode != 0 or not interfaces:
        detail = text.strip()[-300:] or "no interfaces reported"
        raise TraceError("dumpcap -D failed (rc %s): %s" % (proc.returncode, detail))
    return interfaces


def local_ip_for_gateway(gateway):
    """Return the local IPv4 source address selected for the gateway."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(2.0)
        sock.connect((str(gateway), 6801))
        return sock.getsockname()[0]
    finally:
        sock.close()


def _windows_ip_aliases():
    """Map IPv4 address -> Windows interface alias, used to match dumpcap -D."""
    if os.name != "nt":
        return {}
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    if not powershell:
        return {}
    command = (
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
        "Get-NetIPAddress -AddressFamily IPv4 | "
        "Select-Object InterfaceAlias,IPAddress | ConvertTo-Json -Compress"
    )
    try:
        proc = subprocess.run(
            [powershell, "-NoProfile", "-NonInteractive", "-Command", command],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10,
            creationflags=_no_window_flags())
    except (OSError, subprocess.TimeoutExpired):
        return {}
    if proc.returncode != 0:
        return {}
    try:
        rows = json.loads(proc.stdout.decode("utf-8-sig", "replace"))
    except (ValueError, TypeError):
        return {}
    if isinstance(rows, dict):
        rows = [rows]
    mapping = {}
    for row in rows or []:
        if isinstance(row, dict) and row.get("IPAddress"):
            mapping[str(row["IPAddress"])] = str(row.get("InterfaceAlias") or "")
    return mapping


def choose_capture_interfaces(interfaces, gateway=None):
    """Pick the ENET adapter for gateway traffic, or all non-loopback adapters."""
    override = os.environ.get(INTERFACE_ENV)
    if override:
        wanted = override.strip().lower()
        matches = [i for i in interfaces
                   if str(i["index"]) == wanted or wanted in i["description"].lower()]
        if not matches:
            raise TraceError("%s did not match a capture interface: %s" %
                             (INTERFACE_ENV, override))
        return matches
    if gateway:
        try:
            local_ip = local_ip_for_gateway(gateway)
            alias = _windows_ip_aliases().get(local_ip)
        except (OSError, ValueError):
            alias = None
        if alias:
            matches = [i for i in interfaces
                       if i["description"].strip().casefold() == alias.strip().casefold()]
            if matches:
                return matches
    usable = [i for i in interfaces
              if "loopback" not in (i["name"] + " " + i["description"]).lower()]
    if not usable:
        raise TraceError("dumpcap reported no usable capture interface")
    return usable


class DumpcapCapture:
    """One live packet-capture process writing a .pcapng file."""

    def __init__(self, output, gateway=None, dumpcap=None):
        self.output = pathlib.Path(output)
        self.gateway = gateway
        self.dumpcap = pathlib.Path(dumpcap) if dumpcap else None
        self.process = None
        self.interfaces = []
        self.interface_summary = ""
        self.last_stderr = ""

    def start(self):
        if self.dumpcap is None:
            self.dumpcap = find_dumpcap()
        if self.dumpcap is None:
            raise TraceError("Wireshark dumpcap.exe was not found; install Wireshark "
                             "(with Npcap) or set %s" % DUMPCAP_ENV)
        self.output.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.output.unlink()
        except FileNotFoundError:
            pass
        interfaces = choose_capture_interfaces(list_capture_interfaces(self.dumpcap), self.gateway)
        self.interfaces = interfaces
        self.interface_summary = ", ".join(
            "%s (#%s)" % (i["description"] or i["name"], i["index"]) for i in interfaces)
        cmd = [str(self.dumpcap), "-q", "-F", "pcapng"]
        for iface in interfaces:
            cmd += ["-i", str(iface["index"])]
        cmd += ["-f", CAPTURE_FILTER, "-a", "duration:%d" % CAPTURE_MAX_SECONDS,
                "-w", str(self.output)]
        flags = _no_window_flags()
        if os.name == "nt":
            flags |= getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        self.process = subprocess.Popen(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            creationflags=flags)
        deadline = time.monotonic() + 8.0
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                rc = self.process.returncode
                stdout, stderr = self.process.communicate(timeout=2)
                self.last_stderr = _decode_console(stderr)
                detail = self.last_stderr.strip()[-400:] or _decode_console(stdout).strip()[-400:]
                self.process = None
                raise TraceError("dumpcap exited before capture started (rc %s): %s" %
                                 (rc, detail))
            try:
                with self.output.open("rb") as stream:
                    if stream.read(4) == PCAPNG_MAGIC:
                        return self
            except OSError:
                pass
            time.sleep(0.05)
        self.stop()
        raise TraceError("dumpcap did not start producing a pcapng trace within 8 seconds")

    def stop(self):
        proc = self.process
        if proc is None:
            return self.output
        try:
            if proc.poll() is None:
                proc.terminate()
            try:
                stdout, stderr = proc.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                stdout, stderr = proc.communicate(timeout=5)
            self.last_stderr = _decode_console(stderr)
        finally:
            self.process = None
        try:
            with self.output.open("rb") as stream:
                magic = stream.read(4)
        except OSError:
            magic = b""
        if magic != PCAPNG_MAGIC:
            detail = self.last_stderr.strip()[-400:]
            raise TraceError("dumpcap did not leave a valid pcapng file%s" %
                             (": " + detail if detail else ""))
        return self.output

#!/usr/bin/env python3
"""Experimental HU coding backup/restore for the HOTA unlock flow.

The HU coding is exposed over UDS as eight blocks, DIDs 0x3000..0x3007
(0x3007 contains the NCD signature). E-Sys code data is the same block set.
The tested bench coding write sequence is:

  10 03 -> 10 41 -> 27 01 -> 27 02
  22 30 00..07 -> save backup + pre-commit timestamp 22 37FE
  2E 30 00..07 -> 31 01 0F 01 (status 00) -> 2E 37FE <saved> -> 22 37FE check
  -> 22 30 00..07 readback -> 11 01 reset

The sequence, commit status and 37FE readback match the captured E-Sys CAFD
coding write. Whether restoring these blocks after an EVFS reflash recreates
the CAFD SVK entry has NOT yet been verified on hardware (in the reference
trace CAFD was already present before coding); the option is experimental.
"""
from __future__ import annotations

import json
import pathlib
import time

from entrynav1_uds import HU, TESTER_ID, load_l3_key, security_access

CODING_BACKUP_FORMAT = "entrynav1-coding-backup-v1"
GROUP_IDS = tuple(range(0x3000, 0x3008))
CODING_TIMESTAMP_DID = 0x37FE


class CodingError(RuntimeError):
    pass


def _did(did):
    return did.to_bytes(2, "big")


def _read_groups(client, log=print):
    groups = {}
    for did in GROUP_IDS:
        try:
            resp = client.request(HU, b"\x22" + _did(did), b"\x62" + _did(did))
        except Exception as exc:
            raise CodingError("could not read coding block 0x%04X: %s" % (did, exc)) from exc
        if len(resp) <= 3:
            raise CodingError("empty coding block 0x%04X" % did)
        groups[did] = bytes(resp[3:])
        log("  coding read 0x%04X: %d bytes" % (did, len(groups[did])))
    return groups


def _write_groups(client, groups, log=print):
    for did in GROUP_IDS:
        data = bytes(groups[did])
        resp = client.request(HU, b"\x2E" + _did(did) + data, b"\x6E" + _did(did))
        log("  coding write 0x%04X: %d bytes -> %s" % (did, len(data), resp[:5].hex(" ")))


def _enter_coding_session(client, l3_key, btld_hex, log=print):
    key = load_l3_key(l3_key)
    client.request(HU, bytes.fromhex("10 03"), bytes.fromhex("50 03"))
    client.request(HU, bytes.fromhex("10 41"), bytes.fromhex("50 41"))
    security_access(client, btld_hex, key, mode="coding", log=log, tester_id=TESTER_ID)


def capture_coding(client, l3_key, btld_hex, log=print):
    """Read the active coding blocks + pre-commit timestamp. Read-only backup step."""
    log("enter Coding session and authenticate for coding backup")
    _enter_coding_session(client, l3_key, btld_hex, log)
    try:
        groups = _read_groups(client, log)
        stamp = None
        try:
            r = client.request(HU, bytes.fromhex("22 37 FE"), bytes.fromhex("62 37 FE"))
            stamp = bytes(r[3:])
            log("  coding timestamp 0x37FE: %s" % stamp.hex(" "))
        except Exception as exc:
            log("  warning: could not read coding timestamp 0x37FE: %s" % exc)
        return encode_coding_backup(groups, stamp, btld_hex)
    finally:
        # Leave the bus in the default session; run_flash re-enters its own sessions.
        try:
            client.request(HU, bytes.fromhex("10 01"), bytes.fromhex("50 01"))
        except Exception:
            pass


def encode_coding_backup(groups, timestamp, btld_hex):
    """Build the JSON-safe backup dictionary from UDS response payloads."""
    by_did = {int(k): bytes(v) for k, v in groups.items()}
    if set(by_did) != set(GROUP_IDS):
        raise CodingError("coding backup must contain exactly DIDs 0x3000..0x3007")
    if any(not by_did[d] for d in GROUP_IDS):
        raise CodingError("coding backup contains an empty block")
    if timestamp is not None:
        timestamp = bytes(timestamp)
    return {
        "format": CODING_BACKUP_FORMAT,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "btld": str(btld_hex).upper().zfill(8),
        "groups": {"%04X" % d: by_did[d].hex() for d in GROUP_IDS},
        "coding_timestamp_37fe": timestamp.hex() if timestamp is not None else None,
    }


def decode_coding_backup(obj):
    """Validate a loaded backup object; return (groups_by_int, timestamp_bytes|None)."""
    if not isinstance(obj, dict) or obj.get("format") != CODING_BACKUP_FORMAT:
        raise CodingError("not an EntryNav1 coding backup (%s)" % CODING_BACKUP_FORMAT)
    groups = {}
    raw = obj.get("groups") or {}
    try:
        for d in GROUP_IDS:
            h = raw["%04X" % d]
            groups[d] = bytes.fromhex(h)
            if not groups[d]:
                raise CodingError("coding backup block 0x%04X is empty" % d)
    except (KeyError, TypeError, ValueError) as exc:
        raise CodingError("coding backup is missing/invalid 0x3000..0x3007 blocks") from exc
    stamp = obj.get("coding_timestamp_37fe")
    timestamp = bytes.fromhex(stamp) if stamp else None
    return groups, timestamp


def save_coding_backup(backup, work_dir, now=None):
    """Write a private backup under <work_dir>/coding_backups and return its path."""
    d = pathlib.Path(work_dir) / "coding_backups"
    d.mkdir(parents=True, exist_ok=True)
    stamp = now or time.strftime("%Y%m%d-%H%M%S")
    path = d / ("coding_backup_%s_%s.json" % (stamp, str(backup.get("btld", "unknown")).lower()))
    path.write_text(json.dumps(backup, indent=2) + "\n", encoding="utf-8")
    return path


def load_coding_backup(path):
    o = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    groups, timestamp = decode_coding_backup(o)
    return o, groups, timestamp


def restore_coding(client, l3_key, btld_hex, backup, *, log=print, reset=True):
    """Write saved coding blocks back, commit with original timestamp, read back, reset.

    Returns True on successful readback. Raises CodingError/ProtocolError if the write
    or readback fails. Does not itself wait for the post-reset reboot.
    """
    groups, timestamp = decode_coding_backup(backup)
    if str(backup.get("btld", "")).upper().zfill(8) != str(btld_hex).upper().zfill(8):
        raise CodingError("coding backup was made for a different BTLD")
    log("enter Coding session and authenticate for coding restore")
    _enter_coding_session(client, l3_key, btld_hex, log)
    _write_groups(client, groups, log)
    log("commit coding: 31 01 0F 01")
    resp = client.request(HU, bytes.fromhex("31 01 0F 01"), bytes.fromhex("71 01 0F 01"))
    if len(resp) < 5 or resp[4] != 0:
        raise CodingError("coding commit failed: %s" % resp.hex(" "))
    if timestamp is not None:
        # E-Sys writes the pre-commit 37FE value back after commit, then reads it.
        client.request(HU, bytes.fromhex("2E 37 FE") + timestamp, bytes.fromhex("6E 37 FE"))
        log("  restored coding timestamp 0x37FE: %s" % timestamp.hex(" "))
        got = bytes(client.request(HU, bytes.fromhex("22 37 FE"),
                                   bytes.fromhex("62 37 FE"))[3:])
        if got != timestamp:
            raise CodingError("coding timestamp readback mismatch: %s != %s" %
                              (got.hex(" "), timestamp.hex(" ")))
        log("  coding timestamp 0x37FE readback matches")
    back = _read_groups(client, lambda *_: None)
    if back != groups:
        raise CodingError("coding readback does not match the backup")
    log("coding readback matches backup")
    if reset:
        try:
            client.request(HU, bytes.fromhex("11 01"), bytes.fromhex("51 01"))
        except Exception as exc:
            log("  reset response not received after coding restore: %s" % exc)
    return True

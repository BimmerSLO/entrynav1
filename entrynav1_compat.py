#!/usr/bin/env python3
"""Sanitised, read-only EntryNav1 compatibility reports.

These reports are meant to be attached to GitHub issues by owners of other
EntryNav1 hardware/software revisions. They contain SVK inventory, F101 F15A
and the support decision, but never the VIN, L3/L4 key numbers, the root
crypt hash, the password, or local IP addresses.
"""
from __future__ import annotations

from datetime import datetime, timezone

from entrynav1_uds import SVK_TYPES, energy_mode_name

REPORT_SCHEMA = "ssh_exploiter.compat.v1"


def _ver(t):
    return "%03d_%03d_%03d" % tuple(t)


def build_compat_report(result, scan, *, generated_at=None, app_version="unreleased"):
    """Build a JSON-serialisable report from an SSH Exploiter evaluation result."""
    info = result["info"]
    entries = []
    for e in info.get("entries", []):
        entries.append({
            "type_code": "0x%02X" % e[0],
            "type": SVK_TYPES.get(e[0], "TYPE_%02X" % e[0]),
            "number": "%08X" % e[1],
            "version": _ver(e[2]),
        })
    f15a = info.get("f15a")
    if isinstance(f15a, (bytes, bytearray)):
        f15a_hex = bytes(f15a).hex(" ")
    else:
        f15a_hex = None
    f15a_effective = result.get("f15a_effective")
    f15a_effective_hex = (
        bytes(f15a_effective).hex(" ") if isinstance(f15a_effective, (bytes, bytearray)) else None
    )
    profile = result.get("profile")
    keys = result.get("keys")
    keys_from_ini = str(result.get("key_source", "")).startswith("INI:")
    swfls = sorted(scan.get("swfl_2465", {})) if scan else []
    btlds = sorted(scan.get("btld_1aba", {})) if scan else []
    file_btld = result.get("btld_file")
    file_evfs = result.get("evfs_file")
    report = {
        "schema": REPORT_SCHEMA,
        "generated_at": generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "app": {"name": "SSH Exploiter", "version": app_version},
        "privacy": {
            "vin": "omitted",
            "l3_l4_keys": "omitted",
            "root_crypt_hash": "omitted",
            "password": "omitted",
            "ip_addresses": "omitted",
        },
        "unit": {
            "vin_available": bool(info.get("vin")),
            "ssh_open": bool(info.get("ssh_open")),
            "energy_mode": info.get("energy_mode"),
            "energy_mode_name": (energy_mode_name(info["energy_mode"])
                                 if info.get("energy_mode") is not None else None),
            "f15a_hex": f15a_hex,
            "svk_entry_count": len(entries),
            "svk": entries,
            "svk_names": list(info.get("names", [])),
        },
        "psdzdata": {
            "source_mode": scan.get("mode", "psdzdata") if scan else None,
            "swfl_00002465_versions": swfls,
            "btld_00001aba_versions": btlds,
            "patchable_versions": sorted(scan.get("patchable_versions", [])) if scan else [],
            "tool_supported_evfs_versions": sorted(profile_versions()),
        },
        "evaluation": {
            "supported": bool(result.get("success")),
            "match_error": result.get("match_error"),
            "errors": list(result.get("match_errors") or []),
            "btld_number": result.get("btld_hex"),
            "btld_version": result.get("btld_ver"),
            "btld_file_in_psdzdata": file_btld.name if file_btld is not None else None,
            "evfs_part": "SWFL_00002465",
            "evfs_version": result.get("evfs_ver"),
            "evfs_file_in_psdzdata": file_evfs.name if file_evfs is not None else None,
            "patch_profile": {
                "version": profile.get("version"),
                "debug_manager": profile.get("debug_manager"),
                "patched_sha256": profile.get("patched_sha256"),
                "stock_sha256": profile.get("stock_sha256"),
            } if profile else None,
            "l3_key_derived": bool(keys and "L3" in keys and not keys_from_ini),
            "l4_key_derived": bool(keys and "L4" in keys and not keys_from_ini),
            "root_hash_kind": result.get("shadow_kind"),
            "key_source": result.get("key_source"),
            "l3_key_available": bool(keys and "L3" in keys),
            "l4_key_available": bool(keys and "L4" in keys),
            "password_verified": bool(result.get("password_verified")),
            "f15a_effective_hex": f15a_effective_hex,
        },
    }
    return report


def profile_versions():
    from entrynav1_evfs_patch import EVFS_VERSIONS
    return EVFS_VERSIONS.keys()

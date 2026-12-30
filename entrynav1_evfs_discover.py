#!/usr/bin/env python3
"""Maintainer aid: inspect an arbitrary stock swfl_00002465 EVFS image.

This does NOT add support by itself. It decompresses the stock SWFL, checks the
format and locates candidate debug_mode_manager data nodes using the context
signature observed in the three supported builds. A maintainer can use the
result to prepare a reviewed profile for a new EVFS version.
"""
from __future__ import annotations

import argparse
import json
import lzma
import pathlib
import re
import struct
import sys

from entrynav1_evfs_patch import (
    EVFS_VERSIONS, ORIGINAL_DEBUG_STUB, UBI_BLOCK_OFFSET, UBI_DATA_HEADER,
    UBI_MAGIC, _import_lzo, _sha256,
)

# 16 bytes preceding the original stub in check_debug_mode() across the three
# known images. Combined with the 8-byte stub, this signature is unique in
# every known EVFS and lands at block offset 3104.
DEBUG_CONTEXT_PREFIX = bytes.fromhex("77fcffeb0d00a0e184fcffebceffffea")
DEBUG_STUB_SIGNATURE = DEBUG_CONTEXT_PREFIX + ORIGINAL_DEBUG_STUB
DEBUG_MANAGER_NAME_RE = re.compile(rb"debug_mode_manager-[0-9]+(?:\.[0-9]+)+")


class DiscoveryError(RuntimeError):
    pass


def decompress_stock(stock):
    """Return (ubi_bytes, stream_len, descriptor_bytes) after format checks."""
    if len(stock) < 8 + 13 + 396:
        raise DiscoveryError("stock image too short")
    prefix = stock[:8]
    try:
        expected = int(prefix.decode("ascii"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise DiscoveryError("bad expanded-size prefix %r" % prefix) from exc
    dec = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
    try:
        ubi = dec.decompress(stock[8:])
    except lzma.LZMAError as exc:
        raise DiscoveryError("could not decompress LZMA stream") from exc
    if not dec.eof:
        raise DiscoveryError("LZMA stream did not end")
    stream_len = (len(stock) - 8) - len(dec.unused_data)
    desc = dec.unused_data
    if len(desc) != 396:
        raise DiscoveryError("descriptor tail is %d bytes (expected 396)" % len(desc))
    if len(ubi) != expected:
        raise DiscoveryError("expanded UBI length %d != prefix %d" % (len(ubi), expected))
    return ubi, stream_len, desc


def discover_evfs_stock(stock):
    """Inspect a stock EVFS; return known-profile match plus generic candidates."""
    ubi, stream_len, desc = decompress_stock(stock)
    digest = _sha256(stock)
    known = next((p for p in EVFS_VERSIONS.values() if p["stock_sha256"] == digest), None)
    lzo = _import_lzo()
    candidates = []
    names = set()
    pos = 0
    while True:
        off = ubi.find(UBI_MAGIC, pos)
        if off < 0:
            break
        pos = off + 1
        if off + 48 > len(ubi):
            continue
        nlen = struct.unpack_from("<I", ubi, off + 16)[0]
        if ubi[off + 20] != 1 or nlen < 48 or off + nlen > len(ubi):
            continue
        ctype = struct.unpack_from("<H", ubi, off + 44)[0]
        usize = struct.unpack_from("<I", ubi, off + 40)[0]
        if usize > 1024 * 1024:
            continue
        try:
            if ctype == 1:
                block = lzo.decompress(ubi[off + 48:off + nlen], False, usize)
            elif ctype == 0:
                block = ubi[off + 48:off + 48 + usize]
            else:
                continue
        except Exception:
            continue
        for nm in DEBUG_MANAGER_NAME_RE.findall(block):
            names.add(nm.decode("ascii", "replace"))
        p = 0
        while True:
            q = block.find(DEBUG_STUB_SIGNATURE, p)
            if q < 0:
                break
            p = q + 1
            candidates.append({
                "node_offset": off,
                "original_node_len": nlen,
                "aligned_len": (nlen + 7) // 8 * 8,
                "stub_offset_in_block": q + len(DEBUG_CONTEXT_PREFIX),
                "data_header_len": UBI_DATA_HEADER,
                "block_uncompressed_len": usize,
                "compression_type": ctype,
            })
    return {
        "stock_len": len(stock),
        "stock_sha256": digest,
        "expanded_ubi_len": len(ubi),
        "stream_len": stream_len,
        "descriptor_len": len(desc),
        "known_profile_version": known["version"] if known else None,
        "debug_manager_names_seen": sorted(names),
        "signature_candidates": candidates,
        "candidate_count": len(candidates),
        "expected_block_offset": UBI_BLOCK_OFFSET,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stock", type=pathlib.Path, help="path to a stock swfl_00002465.bin.* file")
    args = ap.parse_args(argv)
    stock = args.stock.read_bytes()
    try:
        info = discover_evfs_stock(stock)
    except (OSError, DiscoveryError) as exc:
        print("error:", exc, file=sys.stderr)
        return 2
    print(json.dumps(info, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

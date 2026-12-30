#!/usr/bin/env python3
"""Build the patched EntryNav1 EVFS SWFL without redistributing BMW firmware.

Input  : the stock SWFL_00002465_130_026_001 file (from the user's own PSdZData)
Output : an SWFL of the same length with the 8-byte debug_mode_manager change

The patch is exactly tied to SWFL_00002465_130_026_001 / debug_mode_manager-3.9.0.
The stock SHA-256 is checked before any modification.  This is an offline operation:
it never touches a head unit.
"""
from __future__ import annotations

import argparse
import hashlib
import lzma
import pathlib
import struct
import sys
import zlib

STOCK_SHA256 = "6ed24c4891b730de4e983c248d303c4372e6995e2afb43524f2f000cae233eb7"
PATCHED_SHA256 = "a44b39fb064cad42d995dd956989d62603fbc15b07bd5fc7f0c1e8aa0d82e7d5"

SWFL_LEN = 30223722
STREAM_LEN = 0x01CD2BD6
DESC_LEN = 396
UBI_LEN = 48758784
UBI_MAGIC = bytes.fromhex("31181006")            # UBIFS data-node magic
UBI_NODE_OFFSET = 47591944                         # PEB 363, data+8712 (flat UBI)
UBI_NODE_ORIGINAL_LEN = 2043
UBI_NODE_ALIGNED_LEN = 2048
UBI_DATA_HEADER = 48
UBI_BLOCK_OFFSET = 3104
UBI_BLOCK_LEN = 4096

ORIGINAL_DEBUG_STUB = bytes.fromhex("f04f2de995de4de2")
PATCHED_DEBUG_STUB = bytes.fromhex("0000a0e31eff2fe1")

ORIGINAL_DEBUG_MANAGER_SHA256 = "85d94a165fa624a454a3de3e322c904ba3724e4cfba3a977825c4035ba609fc4"
ORIGINAL_DEBUG_MANAGER_MD5 = "4bf630dede9ac52c48c01191f41ec398"
PATCHED_DEBUG_MANAGER_SHA256 = "0ed3d47b0b122ec6f271d3d07132130d5f6bb914bc630bcd943b6fc14b33a8c0"
PATCHED_DEBUG_MANAGER_MD5 = "0c2a961fd1a9165b6e412770daf05a4c"
DEBUG_MANAGER_SIZE = 29052
DEBUG_MANAGER_OFFSET = 0x2C20
DEBUG_MANAGER_PATH = "/bin/debug_mode_manager-3.9.0"


class EvfsPatchError(RuntimeError):
    pass


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _import_lzo():
    try:
        import lzo  # python-lzo
    except ImportError as exc:  # pragma: no cover - depends on user environment
        raise EvfsPatchError(
            "python-lzo is required for the EVFS builder: pip install python-lzo"
        ) from exc
    return lzo


def validate_stock_swfl(stock: bytes) -> None:
    if len(stock) != SWFL_LEN:
        raise EvfsPatchError("not the expected 30,223,722-byte SWFL (got %d)" % len(stock))
    digest = _sha256(stock)
    if digest != STOCK_SHA256:
        raise EvfsPatchError(
            "stock SWFL SHA-256 is %s, expected %s. This patch only supports "
            "SWFL_00002465_130_026_001." % (digest, STOCK_SHA256)
        )
    if stock[:8] != b"48758784":
        raise EvfsPatchError("stock SWFL is missing the 48758784 size prefix")
    if len(stock[8:8 + STREAM_LEN]) != STREAM_LEN or len(stock[8 + STREAM_LEN:]) != DESC_LEN:
        raise EvfsPatchError("unexpected EVFS stream/descriptor split")


def build_patched_swfl(stock: bytes) -> bytes:
    """Return a patched copy of the exact stock SWFL. No files are written."""
    validate_stock_swfl(stock)
    lzo = _import_lzo()

    stream = stock[8:8 + STREAM_LEN]
    try:
        ubi = lzma.decompress(stream)
    except lzma.LZMAError as exc:
        raise EvfsPatchError("could not decompress the stock EVFS stream") from exc
    if len(ubi) != UBI_LEN:
        raise EvfsPatchError("unexpected expanded UBI size %d" % len(ubi))

    old_node = ubi[UBI_NODE_OFFSET:UBI_NODE_OFFSET + UBI_NODE_ORIGINAL_LEN]
    if old_node[:4] != UBI_MAGIC:
        raise EvfsPatchError("the expected UBIFS data node was not found at its fixed offset")
    if struct.unpack_from("<I", old_node, 16)[0] != UBI_NODE_ORIGINAL_LEN:
        raise EvfsPatchError("unexpected original UBIFS node length")
    if (old_node[20] != 1
            or struct.unpack_from("<I", old_node, 40)[0] != UBI_BLOCK_LEN
            or struct.unpack_from("<H", old_node, 44)[0] != 1):
        raise EvfsPatchError("unexpected UBIFS data node fields (want data node, 4096, LZO)")
    try:
        block = lzo.decompress(old_node[UBI_DATA_HEADER:], False, UBI_BLOCK_LEN)
    except lzo.error as exc:
        raise EvfsPatchError("could not decompress the UBIFS LZO block") from exc
    if len(block) != UBI_BLOCK_LEN:
        raise EvfsPatchError("unexpected decompressed UBIFS block size %d" % len(block))
    if block[UBI_BLOCK_OFFSET:UBI_BLOCK_OFFSET + 8] != ORIGINAL_DEBUG_STUB:
        raise EvfsPatchError("the expected original debug_mode_manager bytes were not found")

    new_block = bytearray(block)
    new_block[UBI_BLOCK_OFFSET:UBI_BLOCK_OFFSET + 8] = PATCHED_DEBUG_STUB
    # The resulting 1,998-byte LZO packet is the same one used for the verified image.
    # python-lzo's level 9 (rather than level 1) produces it.
    compressed = lzo.compress(bytes(new_block), 9, False)
    new_node = bytearray(old_node[:UBI_DATA_HEADER])
    new_node[16:20] = (UBI_DATA_HEADER + len(compressed)).to_bytes(4, "little")
    new_node += compressed
    new_node[4:8] = (zlib.crc32(new_node[8:]) & 0xFFFFFFFF).to_bytes(4, "little")
    new_len = len(new_node)
    if new_len > UBI_NODE_ALIGNED_LEN:
        raise EvfsPatchError("patched UBIFS node would overflow its aligned slot")

    patched_ubi = bytearray(ubi)
    patched_ubi[UBI_NODE_OFFSET:UBI_NODE_OFFSET + UBI_NODE_ALIGNED_LEN] = (
        bytes(new_node) + b"\xff" * (UBI_NODE_ALIGNED_LEN - new_len)
    )

    lz = lzma.compress(bytes(patched_ubi), format=lzma.FORMAT_ALONE)
    if len(lz) < 13:
        raise EvfsPatchError("unexpected LZMA stream from compressor")
    # LZMA-alone's uncompressed-size field is bytes 5..12 (little endian).
    lz = lz[:5] + UBI_LEN.to_bytes(8, "little") + lz[13:]
    if len(lz) > STREAM_LEN:
        raise EvfsPatchError(
            "recompressed stream is larger than the fixed slot (%d > %d). "
            "Try the same Python/liblzma version instead of continuing." % (len(lz), STREAM_LEN)
        )
    lz = lz + b"\x00" * (STREAM_LEN - len(lz))
    result = stock[:8] + lz + stock[8 + STREAM_LEN:]
    if len(result) != SWFL_LEN:
        raise EvfsPatchError("patched SWFL has unexpected length")
    if hashlib.sha256(result).hexdigest() != PATCHED_SHA256:
        # Still usable: decompress and verify what this builder produced.
        try:
            check = lzma.decompress(result[8:8 + STREAM_LEN])
        except lzma.LZMAError as exc:
            raise EvfsPatchError("rebuilt stream does not decompress") from exc
        if check != bytes(patched_ubi):
            raise EvfsPatchError("rebuilt image is not the intended patched UBI")
        print("note: LZMA output differs from the reference stream because of compressor "
              "version; round-trip verified", file=sys.stderr)
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stock_swfl", type=pathlib.Path)
    ap.add_argument("output", nargs="?", type=pathlib.Path,
                    default=pathlib.Path("swfl_00002465_patched.bin"))
    args = ap.parse_args(argv)
    stock = args.stock_swfl.read_bytes()
    patched = build_patched_swfl(stock)
    args.output.write_bytes(patched)
    print("stock   SHA-256:", _sha256(stock))
    print("patched SHA-256:", _sha256(patched))
    print("wrote", args.output, "(%d bytes)" % len(patched))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except EvfsPatchError as exc:
        print("error:", exc, file=sys.stderr)
        raise SystemExit(2)

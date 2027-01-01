# EVFS patch report — every PSdZData swfl_00002465 version

Built and SHA-256-verified offline on 2026-12-30 from the locally supplied PSdZData
collections (4.49.20 and 4.02.13). No BMW firmware is in the repository.

## Version matrix

| EVFS version | Stock length | Stock SHA-256 | Patched SWFL SHA-256 |
|---|---:|---|---|
| `010_006_019` | 30,283,707 | `85163e65f72673da8e9843bedd43b39d06b74bd1060415de358100b8b9722227` | `f18c8bb9d6cc610edd8392f7543e9b37d4eccb9f1d6abbaf5a4e7ce782de18b6` |
| `130_008_003` | 30,239,716 | `d7e1df20af05766f7ef8f701483cfd73e35e0d6a63b0320376a4e4d7b325096a` | `05e2e0c0b51a83e008fabe095c941f1178a39ff24b0486260760509b91eb660e` |
| `130_009_004` | 30,239,267 | `86e8385c671adffde8fd31bd871c82a0238edb6bf653fcbfbbbc831b8c66776e` | `5c378241e771dc0961dcd87c921f93f0fac6f533e9aaed997f39e6f3bc7fa0c8` |
| `130_016_001` | 30,241,524 | `7c822251f4b3c98ff290763cacee1ca439025ca37e69a5c72b4f354389f92023` | `bcdc06fba654505c7d6a5b5555b456de5a94a47a88123b26463d41c00f6dd870` |
| `130_026_001` | 30,223,722 | `6ed24c4891b730de4e983c248d303c4372e6995e2afb43524f2f000cae233eb7` | `06a1a1dee5d6b52b5da3ae3caea3bc09c3eab5fd885f5bbd8962faad998d80fb` |

Only `130_026_001` has so far been booted on a bench unit with its patched image (the
original full SSH procedure was verified). The other four patched images are offline-built
and round-trip verified; they have not been flashed on hardware.

## Per-version construction details

| | `010_006_019` | `130_016_001` | `130_026_001` |
|---|---|---|---|
| expanded UBI length | 48,103,424 | 48,758,784 | 48,758,784 |
| LZMA stream slot | 30,283,303 | 30,241,120 | 30,223,318 |
| flat-UBI data node offset | `0x26F0D8` | `0x1C69E8` | `0x2D63208` |
| original UBIFS node len | 2,038 | 2,043 | 2,043 |
| aligned slot | 2,040 | 2,048 | 2,048 |
| LZO payload after patch | 1,992 | 1,998 | 1,995 |
| new UBIFS node len | 2,040 | 2,046 | 2,043 |
| patched stub (bytes) | 8 | 8 | 16 |
| stub bytes | `0000a0e30ef0a0e1` | `0000a0e31eff2fe1` | `0000a0e31eff2fe10000a0e10000a0e1` |
| stub disassembly | `mov r0,#0 ; mov pc,lr` | `mov r0,#0 ; bx lr` | `mov r0,#0 ; bx lr ; nop ; nop` |
| LZMA compression preset | 6 (8 MiB dict) | **7 (16 MiB dict)** | 6 (8 MiB dict) |
| debug manager file | `debug_mode_manager-3.5.0` | `debug_mode_manager-3.9.0` | `debug_mode_manager-3.9.0` |
| debug manager size | 210,524 | 29,052 | 29,052 |
| original manager SHA-256 | `2d0d20b739b6c3ca407f8caa775bac323fd3e92db5d504fc15e7b27994cd798b` | `b8a70cd18d61389da1b5873d3425a9d2aa85bd164055a6a472daf141a5be6f43` | `85d94a165fa624a454a3de3e322c904ba3724e4cfba3a977825c4035ba609fc4` |
| original manager MD5 | `c51acce2e54d48449e27d905a40a4202` | `3f03f804992181cc9375583cfdfaf353` | `4bf630dede9ac52c48c01191f41ec398` |
| patched manager SHA-256 | `d1ec73e37697cad52b66445ca55b394573457dd444f442496a02f87f60c3306c` | `aeeed917d1a3412e5275ce17c4503c36323f0c674517a39d3167cfe7cbaae966` | `9792876c94e1e6a63e46ec1533f2e366f8bf1fb76e4418e91a3d1a810d84b3e1` |
| patched manager MD5 | `9f893ddbe2702245284e3551163741c8` | `683565937105db708ec090429aab716b` | `f76e0fe4c12457aa42b4d526782895c8` |

The two additional builds from PSdZData 4.02.13 have the same patch geometry as
`130_016_001` (node offset `0x1C69E8`, 2,043-byte node, 2,048-byte aligned slot, 1,998-byte
patched LZO payload, 2,046-byte new node, canonical stub, preset 7, `debug_mode_manager-3.9.0`,
29,052 bytes) but distinct stock images and debug-manager binaries:

| | `130_008_003` | `130_009_004` |
|---|---|---|
| expanded UBI length | 48,758,784 | 48,758,784 |
| LZMA stream slot | 30,239,312 | 30,238,863 |
| stock SHA-256 | `d7e1df20af05766f7ef8f701483cfd73e35e0d6a63b0320376a4e4d7b325096a` | `86e8385c671adffde8fd31bd871c82a0238edb6bf653fcbfbbbc831b8c66776e` |
| patched SWFL SHA-256 | `05e2e0c0b51a83e008fabe095c941f1178a39ff24b0486260760509b91eb660e` | `5c378241e771dc0961dcd87c921f93f0fac6f533e9aaed997f39e6f3bc7fa0c8` |
| original manager SHA-256 | `d31f8ab160095b9b515d2149c7bb2a1235ea948b0ad5d250af483520331f59e7` | `25a20752c49fa8b16c8615aa0072d266934fb54567f4dc90ab1e209564b08006` |
| original manager MD5 | `eb615537c1362679caa2a24b4f82c2f9` | `14e9b362b60701331778babddb9e7703` |
| patched manager SHA-256 | `12eed10dfe0bee69df745cdfbade8374adf196658d71a2f065edef18b96d6ec1` | `afa71e4ed54e0b0aeb7256dfcb649b9f60c9cae704a0265826979809faa66b76` |
| patched manager MD5 | `9743e20030edaf52406c30c985ea4496` | `09276d3e2c76a49220d97e35ff1cc750` |

## Shared constants and method

- Original prologue bytes at `debug_mode_manager` file offset `0x2C20`:
  `f0 4f 2d e9 95 de 4d e2` (confirmed in all five builds; exported symbol
  `_ZN16DebugModeManager16check_debug_modeEv` at vaddr `0xAC20`, size 836).
- The replacement returns 0 (debug) before the original prologue.
- UBIFS data block offset is 3,104 of the 4,096-byte block in every version.
- The original node is LZO (compr_type 1), 4,096-byte uncompressed block. New LZO packet is
  built with python-lzo level 9, no header. For `130_026_001`, v1.7.6 uses the 16-byte stub
  above: the LZO payload is 1,995 bytes and the data-node length stays the original 2,043
  bytes, so it matches the UBIFS index and is readable. Other profiles still update the node
  length when recompression changes it (`zlib.crc32(node[8:])` CRC at node offset +4).
- The short aligned padding after the original node is replaced with `0xff` to the same
  alignment boundary; the next UBIFS node is not shifted.
- LZMA-alone stream: `lzma.compress(..., FORMAT_ALONE, preset=<per version>)`; bytes 5–12
  set to the expanded UBI length little-endian; zero-padded to the original fixed stream slot.
  Stock prefix `48758784` (010) / `48758784` (both 130) and original 396-byte SWE descriptor
  are preserved. The SWE descriptor/signature is intentionally not regenerated; CheckMemory
  returns `71 01 02 02 01` for the patched image.
- 3.5.0 needs `mov pc,lr` instead of `bx lr`: the LZO stream for the 8-byte canonical
  stub made a 2,041-byte node, one byte larger than its 2,040-byte aligned slot. The
  equivalent `mov pc,lr` stub produces exactly 2,040 bytes and fits.
- 130_008_003, 130_009_004 and 130_016_001 need preset 7 (16 MiB dictionary): their preset-6
  LZMA streams are 30,242,860 / 30,243,815 / 30,243,420 bytes and exceed their fixed slots.
  Preset 7 fits and round-trips. These are standard LZMA streams, but the 16 MiB dictionary
  has not been hardware-tested.

All five builder outputs are checked for exact hashes in `tests/test_evfs_builder.py` when the
stock files are available.

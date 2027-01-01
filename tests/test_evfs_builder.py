import hashlib
import lzma
import os
import pathlib
import struct
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from entrynav1_evfs_patch import (  # noqa: E402
    DEBUG_MANAGER_OFFSET,
    EVFS_VERSIONS,
    ORIGINAL_DEBUG_STUB,
    build_patched_swfl,
)


class EvfsBuilderTest(unittest.TestCase):
    def test_profile_table(self):
        self.assertEqual(set(EVFS_VERSIONS),
                         {"010_006_019", "130_008_003", "130_009_004", "130_016_001", "130_026_001"})
        self.assertEqual(len(ORIGINAL_DEBUG_STUB), 8)
        for version, p in EVFS_VERSIONS.items():
            self.assertEqual(p["version"], version)
            self.assertEqual(len(p["stock_sha256"]), 64)
            self.assertEqual(len(p["patched_sha256"]), 64)
            self.assertLessEqual(p["original_node_len"] + 48, p["aligned_len"] + 48)

    def test_builder_matches_all_known_patched_swfl(self):
        one = os.environ.get("ENTRYNAV1_STOCK_SWFL")
        directory = os.environ.get("ENTRYNAV1_STOCK_SWFL_DIR")
        if one:
            files = [pathlib.Path(one)]
        elif directory:
            files = sorted(pathlib.Path(directory).glob("swfl_00002465.bin.*"))
        else:
            self.skipTest("set ENTRYNAV1_STOCK_SWFL (single file) or ENTRYNAV1_STOCK_SWFL_DIR")
        if not files:
            self.skipTest("no stock swfl_00002465 files found")
        for path in files:
            with self.subTest(version=path.name):
                stock = path.read_bytes()
                version = path.name.rsplit(".", 1)[-1]
                if version not in EVFS_VERSIONS:
                    continue
                patched, original_page = build_patched_swfl(stock, return_original_page=True)
                self.assertEqual(hashlib.sha256(patched).hexdigest(),
                                 EVFS_VERSIONS[version]["patched_sha256"])
                if version == "130_026_001":
                    dec = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
                    patched_ubi = dec.decompress(patched[8:-396])
                    self.assertTrue(dec.eof)
                    node_offset = EVFS_VERSIONS[version]["node_offset"]
                    self.assertEqual(struct.unpack_from("<I", patched_ubi, node_offset + 16)[0],
                                     EVFS_VERSIONS[version]["original_node_len"])
                self.assertEqual(len(original_page), 4096)
                page_offset = DEBUG_MANAGER_OFFSET % 4096
                self.assertEqual(original_page[page_offset:page_offset + 8],
                                 ORIGINAL_DEBUG_STUB)


if __name__ == "__main__":
    unittest.main()

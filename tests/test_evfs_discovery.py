import os
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from entrynav1_evfs_discover import discover_evfs_stock  # noqa: E402
from entrynav1_evfs_patch import EVFS_VERSIONS  # noqa: E402


class EvfsDiscoveryTest(unittest.TestCase):
    def test_discovery_finds_known_profiles(self):
        directory = os.environ.get("ENTRYNAV1_STOCK_SWFL_DIR")
        if not directory:
            self.skipTest("set ENTRYNAV1_STOCK_SWFL_DIR")
        files = {p.name.rsplit(".", 1)[-1]: p
                 for p in pathlib.Path(directory).glob("swfl_00002465.bin.*")}
        for version in EVFS_VERSIONS:
            if version not in files:
                continue
            with self.subTest(version=version):
                profile = EVFS_VERSIONS[version]
                info = discover_evfs_stock(files[version].read_bytes())
                self.assertEqual(info["known_profile_version"], version)
                self.assertEqual(info["stock_len"], profile["stock_len"])
                self.assertEqual(info["stream_len"], profile["stream_len"])
                self.assertEqual(info["expanded_ubi_len"], profile["ubi_len"])
                self.assertEqual(info["candidate_count"], 1)
                cand = info["signature_candidates"][0]
                self.assertEqual(cand["node_offset"], profile["node_offset"])
                self.assertEqual(cand["original_node_len"], profile["original_node_len"])
                self.assertEqual(cand["aligned_len"], profile["aligned_len"])
                self.assertEqual(cand["stub_offset_in_block"], 3104)
                self.assertIn(profile["debug_manager"], info["debug_manager_names_seen"])


if __name__ == "__main__":
    unittest.main()

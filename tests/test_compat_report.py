import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from entrynav1_compat import REPORT_SCHEMA, build_compat_report  # noqa: E402


def fake_result():
    entries = [
        (1, 0x1703, (4, 2, 1)),
        (6, 0x1ABA, (130, 26, 1)),
        (8, 0x2465, (130, 26, 1)),
    ]
    info = {
        "entries": entries,
        "names": ["HWEL_00001703_004_002_001", "BTLD_00001ABA_130_026_001",
                  "SWFL_00002465_130_026_001"],
        "btld_hex": "00001ABA", "btld_ver": "130_026_001",
        "evfs_ver": "130_026_001", "f15a": bytes.fromhex("0102030405060708090a0b0c0d"),
        "vin": "0AAAAAAAAAAAAAAAA", "ip": "169.254.63.78", "ssh_open": False,
    }
    profile = {"version": "130_026_001", "debug_manager": "debug_mode_manager-3.9.0",
               "patched_sha256": "aa" * 32, "stock_sha256": "bb" * 32}
    result = {
        "info": info, "success": True, "match_error": None, "match_errors": [],
        "btld_hex": "00001ABA", "btld_ver": "130_026_001", "btld_file": pathlib.Path("btld_00001aba.bin.130_026_001"),
        "evfs_ver": "130_026_001", "evfs_file": pathlib.Path("swfl_00002465.bin.130_026_001"),
        "profile": profile,
        "keys": {"L3": {"L3_N": 987654321098765432109876543210},
                 "L4": {"L4_N": 123456789012345678901234567890}},
        "shadow_hash": "/ibCivcU3uiaE", "shadow_kind": "des-crypt",
    }
    scan = {"swfl_2465": {"130_026_001": pathlib.Path("x")},
            "btld_1aba": {"130_026_001": pathlib.Path("y")},
            "patchable_versions": ["130_026_001"]}
    return result, scan


class CompatReportTest(unittest.TestCase):
    def test_report_is_complete_and_sanitized(self):
        result, scan = fake_result()
        report = build_compat_report(result, scan, generated_at="2026-12-30T18:00:00Z",
                                     app_version="test")
        encoded = json.dumps(report)
        self.assertEqual(report["schema"], REPORT_SCHEMA)
        self.assertEqual(report["unit"]["svk_entry_count"], 3)
        self.assertEqual(report["unit"]["f15a_hex"], "01 02 03 04 05 06 07 08 09 0a 0b 0c 0d")
        self.assertIn("HWEL", [x["type"] for x in report["unit"]["svk"]])
        self.assertTrue(report["evaluation"]["supported"])
        self.assertTrue(report["evaluation"]["l3_key_derived"])
        self.assertEqual(report["evaluation"]["btld_file_in_psdzdata"], "btld_00001aba.bin.130_026_001")
        self.assertEqual(report["evaluation"]["root_hash_kind"], "des-crypt")
        self.assertNotIn("0AAAAAAAAAAAAAAAA", encoded)
        self.assertNotIn("987654321098765432109876543210", encoded)
        self.assertNotIn("/ibCivcU3uiaE", encoded)
        self.assertNotIn("169.254.63.78", encoded)

    def test_unsupported_unit_still_reports(self):
        result, scan = fake_result()
        result.update({"success": False, "profile": None, "keys": None,
                       "match_errors": ["EVFS 110_003_005 is not patchable by this release"],
                       "match_error": "EVFS 110_003_005 is not patchable by this release"})
        result["info"].update({"f15a": None})
        report = build_compat_report(result, scan, generated_at="2026-12-30T18:00:00Z")
        self.assertFalse(report["evaluation"]["supported"])
        self.assertIn("110_003_005", report["evaluation"]["match_error"])
        self.assertIsNone(report["unit"]["f15a_hex"])
        self.assertNotIn("keys", report["evaluation"])


if __name__ == "__main__":
    unittest.main()

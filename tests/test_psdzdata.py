import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from entrynav1_psdzdata import (  # noqa: E402
    PszDataError, derive_keys, find_root_shadow_hash, scan_psdzdata, verify_password,
)


def _psdzdata_path():
    p = os.environ.get("ENTRYNAV1_PSDZDATA")
    if not p:
        d = pathlib.Path(r"C:\Data\psdzdata")
        if d.is_dir():
            p = str(d)
    return p


class PsdzDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = _psdzdata_path()
        if not cls.p:
            raise unittest.SkipTest("set ENTRYNAV1_PSDZDATA")
        cls.scan = scan_psdzdata(cls.p)

    def test_scan_versions(self):
        self.assertTrue({"010_006_019", "130_016_001", "130_026_001"} <= set(self.scan["swfl_2465"]))
        self.assertTrue({"130_016_001", "130_026_001"} <= set(self.scan["btld_1aba"]))
        self.assertIn("130_026_001", self.scan["patchable_versions"])

    def test_derive_l3_l4(self):
        keys = derive_keys(self.scan, "00001ABA")
        for level in ("L3", "L4"):
            k = keys[level]
            self.assertGreaterEqual(k[level + "_N"].bit_length(), 1023)
            self.assertTrue(pow(pow(12345, k[level + "_D"], k[level + "_N"]),
                                k[level + "_E"], k[level + "_N"]) == 12345)
        self.assertNotEqual(keys["L3"]["L3_N"], keys["L4"]["L4_N"])

    def test_explicit_esys_directory_and_jar(self):
        automatic = derive_keys(self.scan, "00001ABA")
        label = automatic["resource_jar"]
        jar = pathlib.Path(label.split("resource.jar: ", 1)[1])
        install_dir = jar.parents[2]
        self.assertTrue((install_dir / "lib" / "PsdZ" / "resource.jar").is_file())
        by_dir = derive_keys(self.scan, "00001ABA", resource_jar=str(install_dir))
        by_jar = derive_keys(self.scan, "00001ABA", resource_jar=str(jar))
        for level in ("L3", "L4"):
            self.assertEqual(by_dir[level], automatic[level])
            self.assertEqual(by_jar[level], automatic[level])

    def test_invalid_explicit_esys_does_not_silently_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(PszDataError):
                derive_keys(self.scan, "00001ABA", resource_jar=td)

    def test_shadow_hash_and_password(self):
        p = os.environ.get("ENTRYNAV1_TEST_PASSWORD")
        hashes = {}
        for ver in ("010_006_019", "130_016_001", "130_026_001"):
            h = find_root_shadow_hash(self.scan["swfl_2465"][ver].read_bytes())
            hashes[ver] = h
            self.assertIn(h["kind"], ("des-crypt", "md5-crypt"))
        self.assertEqual(hashes["130_026_001"]["kind"], "des-crypt")
        self.assertEqual(hashes["130_016_001"]["kind"], "des-crypt")
        self.assertEqual(hashes["010_006_019"]["kind"], "md5-crypt")
        if p:
            self.assertTrue(verify_password(p, hashes["130_026_001"]["hash"], "des-crypt"))
            self.assertTrue(verify_password(p, hashes["130_016_001"]["hash"], "des-crypt"))
            self.assertFalse(verify_password("definitely-not-the-password",
                                             hashes["130_026_001"]["hash"], "des-crypt"))
        else:
            self.skipTest("set ENTRYNAV1_TEST_PASSWORD to verify the crypt hash")


if __name__ == "__main__":
    unittest.main()

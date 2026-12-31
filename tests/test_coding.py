import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import entrynav1_coding as coding  # noqa: E402


def sample_groups():
    return {d: (bytes([d & 0xFF]) + b"\xAA") * (8 if d == 0x3007 else 16)
            for d in coding.GROUP_IDS}


class FakeUds:
    def __init__(self, groups=None, stamp=b"\xF8\x70\x75\x00"):
        self.groups = dict(groups or {d: b"\x00" * 8 for d in coding.GROUP_IDS})
        self.stamp = stamp
        self.requests = []

    def request(self, target, req, expected=None):
        self.requests.append(bytes(req))
        if req[0] == 0x22:
            did = int.from_bytes(req[1:3], "big")
            if did == coding.CODING_TIMESTAMP_DID:
                return b"\x62\x37\xfe" + self.stamp
            return b"\x62" + req[1:3] + self.groups[did]
        if req[0] == 0x2E:
            did = int.from_bytes(req[1:3], "big")
            if did == coding.CODING_TIMESTAMP_DID:
                self.stamp = bytes(req[3:])
            else:
                self.groups[did] = bytes(req[3:])
            return b"\x6e" + req[1:3]
        if req == b"\x31\x01\x0f\x01":
            return b"\x71\x01\x0f\x01\x00"
        if req in (b"\x11\x01", b"\x10\x01"):
            return bytes([req[0] + 0x40]) + req[1:]
        raise AssertionError("unexpected request %s" % req.hex())


class CodingTest(unittest.TestCase):
    def test_encode_decode_roundtrip_and_validation(self):
        g = sample_groups()
        b = coding.encode_coding_backup(g, b"\x01\x02\x03\x04", "00001ABA")
        gg, ts = coding.decode_coding_backup(b)
        self.assertEqual(gg, g)
        self.assertEqual(ts, b"\x01\x02\x03\x04")
        bad = dict(b)
        bad["groups"] = dict(b["groups"])
        del bad["groups"]["3004"]
        with self.assertRaises(coding.CodingError):
            coding.decode_coding_backup(bad)
        with self.assertRaises(coding.CodingError):
            coding.decode_coding_backup({"format": "wrong"})

    def test_save_and_load_backup_file(self):
        b = coding.encode_coding_backup(sample_groups(), None, "00001ABA")
        with tempfile.TemporaryDirectory() as td:
            p = coding.save_coding_backup(b, td, now="20261230-200000")
            self.assertTrue(p.is_file())
            self.assertIn("coding_backups", p.parts)
            got, groups, stamp = coding.load_coding_backup(p)
            self.assertEqual(got["format"], coding.CODING_BACKUP_FORMAT)
            self.assertEqual(groups, sample_groups())
            self.assertIsNone(stamp)

    def test_capture_reads_groups_timestamp_and_returns_default_session(self):
        g = sample_groups()
        stamp = b"\xAA\xBB\xCC\xDD"
        c = FakeUds(groups=g, stamp=stamp)
        with mock.patch.object(coding, "_enter_coding_session") as enter:
            b = coding.capture_coding(c, b"dummy", "00001ABA", log=lambda *a: None)
        enter.assert_called_once()
        self.assertEqual(b["groups"], {("%04X" % d): g[d].hex() for d in coding.GROUP_IDS})
        self.assertEqual(b["coding_timestamp_37fe"], stamp.hex())
        self.assertEqual(c.requests[-1], b"\x10\x01")

    def test_restore_writes_original_blocks_timestamp_readback_and_reset(self):
        original = coding.encode_coding_backup(sample_groups(), b"\x01\x02\x03\x04", "00001ABA")
        c = FakeUds(groups={d: b"\x00" * 8 for d in coding.GROUP_IDS})
        with mock.patch.object(coding, "_enter_coding_session") as enter:
            ok = coding.restore_coding(c, b"dummy", "00001ABA", original, log=lambda *a: None)
        self.assertTrue(ok)
        enter.assert_called_once()
        self.assertEqual(c.groups, sample_groups())
        self.assertEqual(c.stamp, b"\x01\x02\x03\x04")
        self.assertIn(b"\x31\x01\x0f\x01", c.requests)
        self.assertIn(b"\x22\x37\xfe", c.requests)
        self.assertEqual(c.requests[-1], b"\x11\x01")

    def test_restore_rejects_bad_commit_status_and_timestamp_mismatch(self):
        payload = coding.encode_coding_backup(sample_groups(), b"\x01\x02\x03\x04", "00001ABA")
        c = FakeUds()
        original_request = c.request

        def bad_commit(target, req, expected=None):
            if req == b"\x31\x01\x0f\x01":
                return b"\x71\x01\x0f\x01\x01"
            return original_request(target, req, expected)

        c.request = bad_commit
        with mock.patch.object(coding, "_enter_coding_session"):
            with self.assertRaises(coding.CodingError):
                coding.restore_coding(c, b"dummy", "00001ABA", payload,
                                      log=lambda *a: None, reset=False)

        c = FakeUds(stamp=b"\xAA\xBB\xCC\xDD")
        original_request = c.request

        def bad_stamp(target, req, expected=None):
            resp = original_request(target, req, expected)
            if req == b"\x22\x37\xfe":
                return resp[:-1] + b"\x00"
            return resp

        c.request = bad_stamp
        with mock.patch.object(coding, "_enter_coding_session"):
            with self.assertRaises(coding.CodingError):
                coding.restore_coding(c, b"dummy", "00001ABA", payload,
                                      log=lambda *a: None, reset=False)

    def test_restore_rejects_wrong_btld_and_readback_mismatch(self):
        payload = coding.encode_coding_backup(sample_groups(), None, "00001ABA")
        c = FakeUds()
        with mock.patch.object(coding, "_enter_coding_session"):
            with self.assertRaises(coding.CodingError):
                coding.restore_coding(c, b"dummy", "00001ABB", payload,
                                      log=lambda *a: None, reset=False)
            with mock.patch.object(coding, "_read_groups", return_value={"x": b"y"}):
                with self.assertRaises(coding.CodingError):
                    coding.restore_coding(c, b"dummy", "00001ABA", payload,
                                          log=lambda *a: None, reset=False)

    def test_cli_restore_coding_flag(self):
        import argparse
        import entrynav1_ssh_unlock as core
        p = argparse.ArgumentParser()
        core.add_ssh_args(p)
        ns = p.parse_args(["--stock-swfl", "x", "--l3-key", "y", "--restore-coding"])
        self.assertTrue(ns.restore_coding)
        ns2 = p.parse_args(["--stock-swfl", "x", "--l3-key", "y"])
        self.assertFalse(ns2.restore_coding)


if __name__ == "__main__":
    unittest.main()

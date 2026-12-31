import argparse
import sys
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import entrynav1_ssh_unlock as core  # noqa: E402
import entrynav1_uds as uds  # noqa: E402


def make_svk_response(entries, fingerprint=None):
    if fingerprint is None:
        body = bytearray(7)
    else:
        body = bytearray(17)
        body[0:2] = b"\x01\x01"
        body[4:17] = fingerprint
    body[2:4] = len(entries).to_bytes(2, "big")
    for kind, number, version in entries:
        body += bytes([kind]) + number.to_bytes(4, "big") + bytes(version)
    return b"\x62\xf1\x01" + bytes(body)


class FakeHsfz:
    def __init__(self, entries, fingerprint=None):
        self.entries = entries
        self.resp = make_svk_response(entries, fingerprint)

    def request(self, target, uds, expected=None):
        if uds == bytes.fromhex("22 F1 01"):
            return self.resp
        if uds == bytes.fromhex("22 17 2A"):
            return bytes.fromhex("62 17 2A 00 00 00 00 00")
        if uds == bytes.fromhex("22 F1 90"):
            return b"\x62\xf1\x90" + b"0" + b"A" * 16
        if uds == bytes.fromhex("22 10 0A"):
            return bytes.fromhex("62 10 0A 00")
        raise AssertionError("unexpected request %s" % uds.hex())


class InventoryTest(unittest.TestCase):
    def test_supported_inventory_and_vin(self):
        entries = [
            (0x01, 0x1703, (4, 2, 1)),
            (0x06, 0x1ABA, (130, 26, 1)),
            (0x08, 0x2465, (130, 26, 1)),
            (0x08, 0x2466, (130, 26, 1)),
            (0x05, 0xDED, (3, 15, 41)),
        ]
        info = core.inspect_unit(FakeHsfz(entries), gateway=None)
        self.assertTrue(info["supported"])
        self.assertEqual(info["evfs_version"], "130_026_001")
        self.assertEqual(info["profile"]["version"], "130_026_001")
        self.assertEqual(info["vin"], "0" + "A" * 16)
        self.assertEqual(info["btld_numbers"], ["00001ABA"])
        self.assertEqual(len(info["entries"]), 5)
        self.assertIsNone(info["f15a"])
        self.assertEqual(info["energy_mode"], 0)

    def test_f15a_fingerprint_is_read_from_f101(self):
        entries = [
            (0x06, 0x1ABA, (130, 26, 1)),
            (0x08, 0x2465, (130, 26, 1)),
        ]
        fingerprint = bytes(range(1, 14))
        info = core.inspect_unit(FakeHsfz(entries, fingerprint))
        self.assertEqual(info["f15a"], fingerprint)

    def test_unsupported_evfs_version_is_reported(self):
        entries = [(0x06, 0x1ABA, (130, 26, 1)), (0x08, 0x2465, (130, 99, 1))]
        info = core.inspect_unit(FakeHsfz(entries))
        self.assertFalse(info["supported"])
        self.assertIsNone(info["profile"])
        self.assertIsNone(info["f15a"])
        self.assertIn("not in the supported", info["support_message"])

    def test_expect_btld_accepts_zero_padded_btld(self):
        entries = [(0x06, 0x1ABA, (130, 26, 1))]
        key = {"L3_N": 1, "L3_D": 1, "L3_E": 1, "L3_MODLEN": 1}
        btld_hex, returned_key = uds.identify_and_key(
            FakeHsfz(entries), key, "00001ABA", log=lambda *a: None)
        self.assertEqual(btld_hex, "00001ABA")
        self.assertEqual(returned_key, key)
        with self.assertRaises(uds.ProtocolError):
            uds.identify_and_key(FakeHsfz(entries), key, "00001ABB",
                                 log=lambda *a: None)


class F15AResolutionTest(unittest.TestCase):
    def test_explicit_override_wins(self):
        explicit = bytes(range(20, 33))
        info = {"f15a": bytes(range(1, 14))}
        self.assertEqual(core.resolve_f15a(explicit, info), explicit)

    def test_auto_uses_f101_fingerprint(self):
        from_f101 = bytes(range(1, 14))
        self.assertEqual(core.resolve_f15a(None, {"f15a": from_f101}), from_f101)

    def test_missing_fingerprint_requires_explicit_value(self):
        with self.assertRaises(core.ProtocolError):
            core.resolve_f15a(None, {"f15a": None})

    def test_cli_parser_accepts_auto_or_13_bytes(self):
        self.assertIsNone(core.parse_f15a_arg("auto"))
        self.assertIsNone(core.parse_f15a_arg(""))
        self.assertEqual(len(core.parse_f15a_arg("00" * 13)), 13)
        with self.assertRaises(argparse.ArgumentTypeError):
            core.parse_f15a_arg("00" * 12)


if __name__ == "__main__":
    unittest.main()

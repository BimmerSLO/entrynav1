import sys
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import entrynav1_ssh_unlock as core  # noqa: E402


def make_svk_response(entries):
    body = bytearray(7)
    body[2:4] = len(entries).to_bytes(2, "big")
    for kind, number, version in entries:
        body += bytes([kind]) + number.to_bytes(4, "big") + bytes(version)
    return b"\x62\xf1\x01" + bytes(body)


class FakeHsfz:
    def __init__(self, entries):
        self.entries = entries
        self.resp = make_svk_response(entries)

    def request(self, target, uds, expected=None):
        if uds == bytes.fromhex("22 F1 01"):
            return self.resp
        if uds == bytes.fromhex("22 17 2A"):
            return bytes.fromhex("62 17 2A 00 00 00 00 00")
        if uds == bytes.fromhex("22 F1 90"):
            return b"\x62\xf1\x90" + b"0" + b"A" * 16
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

    def test_unsupported_evfs_version_is_reported(self):
        entries = [(0x06, 0x1ABA, (130, 26, 1)), (0x08, 0x2465, (130, 99, 1))]
        info = core.inspect_unit(FakeHsfz(entries))
        self.assertFalse(info["supported"])
        self.assertIsNone(info["profile"])
        self.assertIn("not in the supported", info["support_message"])


if __name__ == "__main__":
    unittest.main()

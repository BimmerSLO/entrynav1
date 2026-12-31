import pathlib
import sys
import types
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from entrynav1_uds import (  # noqa: E402
    ProtocolError,
    energy_mode_name,
    ensure_normal_energy_mode,
    read_energy_mode,
)
import entrynav1_ssh_unlock as core  # noqa: E402


class FakeEnergyClient:
    def __init__(self, mode, stuck=False):
        self.mode = mode
        self.stuck = stuck
        self.requests = []

    def request(self, target, uds, expected=None):
        self.requests.append(bytes(uds))
        if uds == bytes.fromhex("22 10 0A"):
            return bytes.fromhex("62 10 0A") + bytes([self.mode])
        if uds == bytes.fromhex("10 03"):
            return bytes.fromhex("50 03")
        if uds == bytes.fromhex("10 01"):
            return bytes.fromhex("50 01")
        if uds.startswith(bytes.fromhex("31 01 0F 0C")):
            if not self.stuck:
                self.mode = uds[4]
            return bytes.fromhex("71 01 0F 0C")
        raise AssertionError("unexpected request %s" % uds.hex())


class EnergyModeTest(unittest.TestCase):
    def test_read_modes_and_names(self):
        for mode in (0, 1, 2, 3):
            self.assertEqual(read_energy_mode(FakeEnergyClient(mode)), mode)
        self.assertEqual(energy_mode_name(0), "normal")
        self.assertEqual(energy_mode_name(2), "transport")
        self.assertEqual(energy_mode_name(3), "flash")
        self.assertEqual(energy_mode_name(99), "unknown")

    def test_normal_mode_is_not_changed(self):
        c = FakeEnergyClient(0)
        self.assertEqual(ensure_normal_energy_mode(c, log=lambda *a: None), 0)
        self.assertEqual(c.requests, [bytes.fromhex("22 10 0A")])

    def test_transport_and_flash_are_cleared_to_normal(self):
        for mode in (2, 3):
            c = FakeEnergyClient(mode)
            self.assertEqual(ensure_normal_energy_mode(c, log=lambda *a: None), 0)
            self.assertEqual(c.mode, 0)
            self.assertIn(bytes.fromhex("31 01 0F 0C 00"), c.requests)
            self.assertEqual(c.requests[-1], bytes.fromhex("10 01"))

    def test_failed_clear_is_detected(self):
        c = FakeEnergyClient(2, stuck=True)
        with self.assertRaises(ProtocolError):
            ensure_normal_energy_mode(c, log=lambda *a: None)
        self.assertEqual(c.requests[-1], bytes.fromhex("10 01"))

    def test_preflight_clears_reported_non_normal_mode(self):
        info = {
            "entries": [], "names": [], "btlds": [], "swfls": [], "btld_numbers": [],
            "evfs_version": None, "profile": None, "supported": False,
            "support_message": "test", "btld_ok": False, "f15a": None, "vin": None,
            "ip": None, "ssh_open": False, "energy_mode": 2,
        }
        with mock.patch.object(core, "inspect_unit", return_value=info), \
             mock.patch.object(core, "ensure_normal_energy_mode", return_value=0) as clear:
            core.preflight_client(object(), types.SimpleNamespace(gateway=None),
                                  require_supported=False)
        clear.assert_called_once()
        self.assertEqual(info["energy_mode"], 0)


if __name__ == "__main__":
    unittest.main()

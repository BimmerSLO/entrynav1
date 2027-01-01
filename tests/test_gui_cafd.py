import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import ssh_exploiter as gui  # noqa: E402


class Var:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class GuiCafdTest(unittest.TestCase):
    def make_app(self, cafd_available=None):
        app = gui.ExploiterApp.__new__(gui.ExploiterApp)
        app.cafd_available = cafd_available
        app.cafd_warning_shown = False
        app.hu_ip_warning_shown = False
        app.ssh_open_warning_shown = False
        app.restore_coding_var = Var(True)
        app._log = mock.Mock()
        return app

    def test_svk_has_cafd(self):
        self.assertTrue(gui.svk_has_cafd({"entries": [(0x05, 0x0DED, (3, 15, 41))]}))
        self.assertFalse(gui.svk_has_cafd({"entries": [(0x08, 0x2465, (130, 26, 1))]}))
        self.assertFalse(gui.svk_has_cafd({}))

    def test_no_cafd_warns_unchecks_once_and_can_reenable(self):
        app = self.make_app()
        without_cafd = {"entries": [(0x08, 0x2465, (130, 26, 1))]}
        with mock.patch.object(gui.messagebox, "showwarning") as warning:
            app._apply_cafd_availability(without_cafd)
            self.assertFalse(app.cafd_available)
            self.assertFalse(app.restore_coding_var.get())
            warning.assert_called_once()
            self.assertIn("WARNING", app._log.call_args.args[0])
            app._apply_cafd_availability(without_cafd)
            self.assertEqual(warning.call_count, 1)

        with_cafd = {"entries": [(0x05, 0x0DED, (3, 15, 41))]}
        with mock.patch.object(gui.messagebox, "showwarning") as warning:
            app._apply_cafd_availability(with_cafd)
            self.assertTrue(app.cafd_available)
            self.assertTrue(app.restore_coding_var.get())
            warning.assert_not_called()

    def test_cafd_present_keeps_default_checked(self):
        app = self.make_app()
        with_cafd = {"entries": [(0x05, 0x0DED, (3, 15, 41))]}
        with mock.patch.object(gui.messagebox, "showwarning") as warning:
            app._apply_cafd_availability(with_cafd)
            self.assertTrue(app.restore_coding_var.get())
            warning.assert_not_called()

    def test_ssh_open_disables_unlock_and_no_cafd_disables_checkbox(self):
        app = self.make_app(cafd_available=False)
        app.busy = False
        app.scan = {"mode": "psdzdata"}
        app.cfg = None
        app.result = {"success": True, "match_error": None, "password_verified": False,
                      "info": {"ssh_open": True, "ip": "169.254.63.78"}}
        app.ready_var = Var("")
        for name in ("ready_label", "unlock_btn", "connect_btn", "report_btn", "browse_btn",
                     "restore_coding_chk", "swfl_btn", "esys_entry", "esys_btn", "scan_btn",
                     "choose_ini_btn", "clear_ini_btn", "psdz_entry"):
            setattr(app, name, mock.MagicMock())
        app._update_ready()
        self.assertIn("SSH is already unlocked. Patch not possible", app.ready_var.get())
        app.unlock_btn.configure.assert_called_with(state="disabled")
        app.restore_coding_chk.configure.assert_called_with(state="disabled")

    def test_zero_hu_ip_disables_unlock(self):
        app = self.make_app(cafd_available=True)
        app.busy = False
        app.scan = {"mode": "psdzdata"}
        app.cfg = None
        app.result = {"success": True, "match_error": None, "password_verified": False,
                      "info": {"ssh_open": False, "ip": "0.0.0.0"}}
        app.ready_var = Var("")
        for name in ("ready_label", "unlock_btn", "connect_btn", "report_btn", "browse_btn",
                     "restore_coding_chk", "swfl_btn", "esys_entry", "esys_btn", "scan_btn",
                     "choose_ini_btn", "clear_ini_btn", "psdz_entry"):
            setattr(app, name, mock.MagicMock())
        app._update_ready()
        self.assertIn("not connected to the ethernet", app.ready_var.get())
        app.unlock_btn.configure.assert_called_with(state="disabled")

    def test_fast_flash_with_valid_hu_ip_is_ready(self):
        app = self.make_app(cafd_available=True)
        app.busy = False
        app.scan = {"mode": "psdzdata"}
        app.cfg = None
        app.result = {"success": True, "match_error": None, "password_verified": False,
                      "info": {"ssh_open": False, "ip": "169.254.63.78"}}
        app.ready_var = Var("")
        for name in ("ready_label", "unlock_btn", "connect_btn", "report_btn", "browse_btn",
                     "restore_coding_chk", "swfl_btn", "esys_entry", "esys_btn", "scan_btn",
                     "choose_ini_btn", "clear_ini_btn", "psdz_entry"):
            setattr(app, name, mock.MagicMock())
        app._update_ready()
        self.assertIn("Ready: EVFS matches", app.ready_var.get())
        self.assertNotIn("Slow flash", app.ready_var.get())
        app.unlock_btn.configure.assert_called_with(state="normal")

    def test_zero_hu_ip_popup_is_shown_once(self):
        app = self.make_app()
        with mock.patch.object(gui.messagebox, "showwarning") as warning:
            app._warn_if_no_hu_ip({"ip": "0.0.0.0"})
            app._warn_if_no_hu_ip({"ip": "0.0.0.0"})
            warning.assert_called_once()
            self.assertEqual(
                warning.call_args.args[1],
                "Head unit is not connected to the ethernet. Check connections. "
                "Patch and unlock is not possible.")
        self.assertIn("not connected to the ethernet", app._log.call_args.args[0])

    def test_valid_hu_ip_does_not_show_zero_ip_popup(self):
        app = self.make_app()
        with mock.patch.object(gui.messagebox, "showwarning") as warning:
            app._warn_if_no_hu_ip({"ip": "169.254.63.78"})
            warning.assert_not_called()

    def test_ssh_open_popup_is_shown_once(self):
        app = self.make_app()
        with mock.patch.object(gui.messagebox, "showwarning") as warning:
            app._warn_if_ssh_open({"ssh_open": True, "ip": "169.254.63.78"})
            app._warn_if_ssh_open({"ssh_open": True, "ip": "169.254.63.78"})
            warning.assert_called_once()
            self.assertEqual(warning.call_args.args[1],
                             "SSH is already unlocked. Patch not possible")
        self.assertIn("SSH is already unlocked", app._log.call_args.args[0])

    def test_ssh_closed_does_not_show_open_popup(self):
        app = self.make_app()
        with mock.patch.object(gui.messagebox, "showwarning") as warning:
            app._warn_if_ssh_open({"ssh_open": False, "ip": "169.254.63.78"})
            warning.assert_not_called()


if __name__ == "__main__":
    unittest.main()

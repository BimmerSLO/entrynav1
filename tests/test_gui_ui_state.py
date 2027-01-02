import pathlib
import queue
import sys
import threading
import unittest
from types import SimpleNamespace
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


class UnlockDialogTests(unittest.TestCase):
    def make_app(self):
        app = gui.ExploiterApp.__new__(gui.ExploiterApp)
        app.busy = False
        app.root = object()
        app.result = {
            "success": True,
            "password_verified": True,
            "shadow_kind": "DES crypt",
        }
        app.cfg = SimpleNamespace(password="test-password")
        app._log = mock.Mock()
        return app

    def test_patch_confirmation_uses_patch_and_cancel_labels(self):
        app = self.make_app()
        with mock.patch.object(gui, "confirm_dialog", return_value=False) as confirm:
            app.unlock_clicked()
        confirm.assert_called_once()
        args = confirm.call_args.args
        kwargs = confirm.call_args.kwargs
        self.assertIs(args[0], app.root)
        self.assertEqual(args[1], gui.APP_NAME)
        self.assertIn("Password matches the EVFS", args[2])
        self.assertIn("Flash mode: Fast flash", args[2])
        self.assertEqual(kwargs["confirm_text"], "Patch")
        self.assertEqual(kwargs["cancel_text"], "Cancel")


class SshOpenDialogEventTests(unittest.TestCase):
    def test_ask_event_shows_yesno_dialog_and_returns_answer(self):
        app = gui.ExploiterApp.__new__(gui.ExploiterApp)
        app.events = queue.Queue()
        app.root = mock.MagicMock()
        reply = {"ok": False, "event": threading.Event()}
        prompt = ("SSH is already open at 169.254.1.2.\n\n"
                  "Do you really want to continue anyway?")
        app.events.put(("ask_ssh_open", prompt, reply))
        with mock.patch.object(gui.messagebox, "askyesno", return_value=True) as ask:
            app._poll_events()
        self.assertTrue(reply["event"].is_set())
        self.assertTrue(reply["ok"])
        self.assertEqual(ask.call_args.args[0], "SSH is already open")
        self.assertEqual(ask.call_args.args[1], prompt)
        self.assertIs(ask.call_args.kwargs["parent"], app.root)


class UnlockStatusTests(unittest.TestCase):
    def test_success_reports_success(self):
        text, kind = gui.unlock_completion_status(0, "ok")
        self.assertEqual(kind, "success")
        self.assertIn("final modes and SVK verified", text)
        text, kind = gui.unlock_completion_status(0)
        self.assertEqual(kind, "success")
        self.assertIn("SSH unlock completed", text)

    def test_already_open_and_declined_are_not_successes(self):
        text, kind = gui.unlock_completion_status(0, "already_open")
        self.assertEqual(kind, "normal")
        self.assertIn("No changes", text)
        text, kind = gui.unlock_completion_status(0, "ssh_open_declined")
        self.assertEqual(kind, "normal")
        self.assertIn("Cancelled", text)

    def test_warning_codes_report_their_specific_failure(self):
        for rc, expected in ((8, "final SVK check"), (7, "final mode check"),
                             (6, "stock SWFL restore")):
            with self.subTest(rc=rc):
                text, kind = gui.unlock_completion_status(rc, "ok")
                self.assertEqual(kind, "warning")
                self.assertIn(expected, text)

    def test_other_codes_report_failure_with_code(self):
        text, kind = gui.unlock_completion_status(9)
        self.assertEqual(kind, "error")
        self.assertIn("code 9", text)

    def test_status_colours_follow_kind(self):
        app = gui.ExploiterApp.__new__(gui.ExploiterApp)
        app.status_var = Var("Ready.")
        app.status_label = mock.MagicMock()
        for kind, colour in gui.STATUS_COLORS.items():
            with self.subTest(kind=kind):
                app._set_status("status", kind)
                app.status_label.configure.assert_called_with(fg=colour)
        self.assertEqual(app.status_var.get(), "status")


class PollEventsStatusTests(unittest.TestCase):
    def make_app(self):
        app = gui.ExploiterApp.__new__(gui.ExploiterApp)
        app.busy = True
        app.events = queue.Queue()
        app.result = {"success": True, "info": {}}
        app.progress = mock.Mock()
        app.root = mock.Mock()
        app._log = mock.Mock()
        app._update_ready = mock.Mock()
        app.status_var = Var(gui.UNLOCK_BUSY_TEXT)
        app.status_label = mock.MagicMock()
        return app

    def test_unlock_done_replaces_busy_text_with_failure_outcome(self):
        app = self.make_app()
        app.events.put(("unlock_done", 9, None, None, [], []))
        with mock.patch.object(gui.messagebox, "showerror") as error:
            app._poll_events()
        error.assert_called_once()
        self.assertFalse(app.busy)
        self.assertEqual(app.status_var.get(), "Failed — unlock stopped with code 9.")
        app.status_label.configure.assert_called_with(
            fg=gui.STATUS_COLORS["error"])
        app.root.after.assert_called_once()

    def test_connect_failure_is_not_cleared_by_idle_event(self):
        app = self.make_app()
        app.events.put(("conn_error", "boom"))
        app.events.put(("idle",))
        with mock.patch.object(gui.messagebox, "showerror"):
            app._poll_events()
        self.assertEqual(app.status_var.get(), "Connection failed: boom")
        self.assertEqual(app.status_label.configure.call_args.kwargs["fg"],
                         gui.STATUS_COLORS["error"])


if __name__ == "__main__":
    unittest.main()

import os
import pathlib
import queue
import sys
import tempfile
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
        app.coding_backup_path = None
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

    def test_complete_restore_is_previewed_only_with_a_selected_backup(self):
        app = self.make_app()
        app.result["evfs_ver"] = "130_026_001"
        with mock.patch.object(gui, "confirm_dialog", return_value=False) as confirm:
            app.unlock_clicked()
        self.assertNotIn("restores the complete NCD/CPS", confirm.call_args.args[2])
        app.coding_backup_path = "/tmp/complete-backup"
        with mock.patch.object(gui, "confirm_dialog", return_value=False) as confirm:
            app.unlock_clicked()
        self.assertIn("restores the complete NCD/CPS", confirm.call_args.args[2])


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

    def test_complete_restore_outcomes_override_pipeline_status(self):
        text, kind = gui.unlock_completion_status(0, "ok", 0)
        self.assertEqual(kind, "success")
        self.assertIn("/coding restore verified", text)
        text, kind = gui.unlock_completion_status(0, "ok", 9)
        self.assertEqual(kind, "warning")
        self.assertIn("complete /coding restore failed", text)

    def test_status_colours_follow_kind(self):
        app = gui.ExploiterApp.__new__(gui.ExploiterApp)
        app.status_var = Var("Ready.")
        app.status_label = mock.MagicMock()
        for kind, colour in gui.STATUS_COLORS.items():
            with self.subTest(kind=kind):
                app._set_status("status", kind)
                app.status_label.configure.assert_called_with(fg=colour)
        self.assertEqual(app.status_var.get(), "status")


class CompleteRestoreEligibilityTests(unittest.TestCase):
    def test_only_successful_gated_pipeline_with_backup_qualifies(self):
        self.assertTrue(
            gui.complete_coding_restore_eligible(0, "ok", "130_026_001", "/backup"))
        for case in (
            (8, "ok", "130_026_001", "/backup"),
            (2, "ssh_already_unlocked", "130_026_001", "/backup"),
            (0, "incomplete_svk", "130_026_001", "/backup"),
            (0, "ok", "130_016_001", "/backup"),
            (0, "ok", "130_026_001", None),
        ):
            with self.subTest(case=case):
                self.assertFalse(gui.complete_coding_restore_eligible(*case))


class CompleteRestoreArgsTests(unittest.TestCase):
    def make_args(self):
        return SimpleNamespace(
            coding_backup="/tmp/complete-backup",
            local_ip=None,
            gateway="169.254.114.63",
            timeout=10.0,
            reboot_timeout=300.0,
            _password="test-password",
            hostkey="SHA256:test",
            plink="/bin/plink",
            pscp="/bin/pscp",
        )

    def test_builds_helper_restore_args_from_verified_values(self):
        args = self.make_args()
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(gui, "local_ip_for_gateway",
                                  return_value="169.254.80.58") as local_ip:
            restore = gui.complete_restore_command_args(args)
        local_ip.assert_called_once_with("169.254.114.63")
        self.assertEqual(restore.backup, "/tmp/complete-backup")
        self.assertEqual(restore.local_ip, "169.254.80.58")
        self.assertEqual(restore.gateway, "169.254.114.63")
        self.assertEqual(restore._password, "test-password")
        self.assertEqual(restore.wait, 300.0)
        self.assertEqual(restore.hostkey, "SHA256:test")
        self.assertEqual(restore.plink, "/bin/plink")
        self.assertEqual(restore.pscp, "/bin/pscp")

    def test_environment_local_ip_overrides_route_lookup(self):
        args = self.make_args()
        with mock.patch.dict(os.environ, {"ENET_LOCAL": "192.0.2.20"}, clear=True), \
                mock.patch.object(gui, "local_ip_for_gateway",
                                  side_effect=AssertionError("route lookup should not run")):
            restore = gui.complete_restore_command_args(args)
        self.assertEqual(restore.local_ip, "192.0.2.20")

    def test_missing_required_inputs_fail_before_the_helper_runs(self):
        for field, value in (("coding_backup", None), ("_password", None)):
            args = self.make_args()
            setattr(args, field, value)
            with self.subTest(field=field):
                with self.assertRaises(RuntimeError):
                    gui.complete_restore_command_args(args)
        args = self.make_args()
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(gui, "local_ip_for_gateway", return_value=None):
            with self.assertRaises(RuntimeError):
                gui.complete_restore_command_args(args)


class LocalIpTests(unittest.TestCase):
    def test_route_ipv4_uses_the_gateway_route(self):
        sock = mock.MagicMock()
        sock.getsockname.return_value = ("169.254.80.58", 54789)
        with mock.patch("entrynav1_uds.socket.socket", return_value=sock) as factory:
            self.assertEqual(gui.local_ip_for_gateway("169.254.114.63"),
                             "169.254.80.58")
        factory.assert_called_once()
        sock.connect.assert_called_once_with(("169.254.114.63", 6801))
        sock.close.assert_called_once()

    def test_route_failure_returns_none(self):
        sock = mock.MagicMock()
        sock.connect.side_effect = OSError("no route")
        with mock.patch("entrynav1_uds.socket.socket", return_value=sock):
            self.assertIsNone(gui.local_ip_for_gateway("169.254.114.63"))


class PollEventsStatusTests(unittest.TestCase):
    def make_app(self):
        app = gui.ExploiterApp.__new__(gui.ExploiterApp)
        app.busy = True
        app.events = queue.Queue()
        app.result = {"success": True, "evfs_ver": "130_026_001", "info": {}}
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

    def test_finalize_started_updates_status_while_staying_busy(self):
        app = self.make_app()
        app.events.put(("finalize_started",))
        app._poll_events()
        self.assertIn("Restoring complete NCD/CPS + /coding backup",
                      app.status_var.get())
        self.assertTrue(app.busy)

    def test_finalize_success_reports_full_completion(self):
        app = self.make_app()
        app.events.put(("unlock_done", 0, "ok", "ok", [], [], None, None, 0))
        with mock.patch.object(gui.messagebox, "showinfo") as info:
            app._poll_events()
        info.assert_called_once()
        message = info.call_args.args[1]
        self.assertIn("Full pipeline and complete coding restore completed", message)
        self.assertIn("six files under /coding", message)
        self.assertIn("Optional final step", message)
        self.assertNotIn("Next: restore the complete", message)
        self.assertIn("/coding restore verified", app.status_var.get())
        self.assertFalse(app.complete_restore_failed)
        self.assertFalse(app.busy)

    def test_finalize_failure_is_a_warning_and_keeps_the_fallback_path(self):
        app = self.make_app()
        app.events.put(("unlock_done", 0, "ok", "ok", [], [], None, None, 5))
        with mock.patch.object(gui.messagebox, "showwarning") as warning, \
                mock.patch.object(gui.messagebox, "showinfo") as info:
            app._poll_events()
        warning.assert_called_once()
        info.assert_not_called()
        message = warning.call_args.args[1]
        self.assertIn("complete NCD/CPS + /coding restore failed (code 5)", message)
        self.assertIn("Debug SSH remains open", message)
        self.assertIn("Do not restore the original /var switch yet", message)
        self.assertIn("Warning — pipeline completed, but the complete /coding restore failed.",
                      app.status_var.get())
        self.assertEqual(app.status_label.configure.call_args.kwargs["fg"],
                         gui.STATUS_COLORS["warning"])
        self.assertTrue(app.complete_restore_failed)
        self.assertTrue(app.result["info"]["ssh_open"])
        self.assertFalse(app.busy)


class FinalizationFailureReadyStateTests(unittest.TestCase):
    def test_helper_failure_disables_another_flash_and_points_to_retry(self):
        app = gui.ExploiterApp.__new__(gui.ExploiterApp)
        app.busy = False
        app.scan = {"mode": "psdzdata"}
        app.cfg = object()
        app.cafd_available = True
        app.result = {
            "success": True,
            "password_verified": True,
            "evfs_ver": "130_026_001",
            "info": {"ssh_open": True, "ip": "169.254.114.63"},
        }
        app.coding_backup_path = "/tmp/complete-backup"
        app.complete_restore_failed = True
        app.ready_var = Var("")
        for name in ("ready_label", "unlock_btn", "connect_btn", "report_btn", "browse_btn",
                     "restore_coding_chk", "swfl_btn", "esys_entry", "esys_btn", "scan_btn",
                     "choose_ini_btn", "clear_ini_btn", "psdz_entry", "backup_btn"):
            setattr(app, name, mock.MagicMock())
        app._update_ready()
        self.assertIn("NOT READY: the complete /coding restore failed",
                      app.ready_var.get())
        self.assertIn("retry the helper restore", app.ready_var.get())
        app.unlock_btn.configure.assert_called_with(state="disabled")


class UnlockWorkerFinalizationTests(unittest.TestCase):
    def make_app(self, evfs_version="130_026_001"):
        app = gui.ExploiterApp.__new__(gui.ExploiterApp)
        app.events = queue.Queue()
        app.cfg = SimpleNamespace(
            coding_keys="/tmp/private/coding_keys.json")
        app.result = {"evfs_ver": evfs_version}
        app.coding_backup_path = "/tmp/complete-backup"
        return app

    def make_args(self, **overrides):
        values = dict(
            gateway="169.254.114.63",
            local_ip=None,
            timeout=10.0,
            reboot_timeout=300.0,
            _password="test-password",
            hostkey="SHA256:test",
            plink="/bin/plink",
            pscp="/bin/pscp",
            coding_backup="/tmp/complete-backup",
        )
        values.update(overrides)
        return SimpleNamespace(**values)

    def run_worker(self, app, args, unlock_rc=0, pipeline_status="ok",
                   restore_result=0, local_ip="169.254.80.58",
                   restore_error=None):
        seen = {}

        def fake_unlock(unlock_args):
            unlock_args._pipeline_status = pipeline_status
            unlock_args._coding_restore_status = "ok" if unlock_rc == 0 else None
            return unlock_rc

        def fake_restore(restore_args):
            seen["env"] = os.environ.get("F31_CODING_KEYS")
            seen["args"] = restore_args
            if restore_error is not None:
                raise restore_error
            return restore_result

        with mock.patch.object(gui.core, "cmd_unlock", side_effect=fake_unlock), \
                mock.patch.object(gui.coding_backup, "cmd_restore",
                                  side_effect=fake_restore) as restore, \
                mock.patch.object(gui, "local_ip_for_gateway",
                                  return_value=local_ip), \
                mock.patch.object(gui.trace, "new_run_files",
                                  side_effect=RuntimeError("trace disabled")), \
                mock.patch.dict(os.environ, {}, clear=True):
            app._unlock_worker(args)
        events = []
        while not app.events.empty():
            events.append(app.events.get_nowait())
        return events, restore, seen

    @staticmethod
    def unlock_done(events):
        return [event for event in events if event[0] == "unlock_done"][-1]

    def test_successful_pipeline_then_runs_complete_restore(self):
        app = self.make_app()
        args = self.make_args()
        events, restore, seen = self.run_worker(app, args)
        restore.assert_called_once()
        self.assertEqual(seen["env"], "/tmp/private/coding_keys.json")
        restore_args = seen["args"]
        self.assertEqual(restore_args.backup, "/tmp/complete-backup")
        self.assertEqual(restore_args.local_ip, "169.254.80.58")
        self.assertEqual(restore_args._password, "test-password")
        self.assertEqual(restore_args.gateway, "169.254.114.63")
        self.assertEqual(restore_args.wait, 300.0)
        self.assertEqual(restore_args.hostkey, "SHA256:test")
        self.assertEqual(restore_args.plink, "/bin/plink")
        self.assertEqual(restore_args.pscp, "/bin/pscp")
        self.assertIn(("finalize_started",), events)
        done = self.unlock_done(events)
        self.assertEqual(done[1], 0)
        self.assertEqual(done[8], 0)

    def test_failed_or_ineligible_pipeline_does_not_run_helper(self):
        cases = (
            ("pipeline failure", "130_026_001", 8, "incomplete_svk", "/tmp/backup"),
            ("ssh-open declined", "130_026_001", 0,
             "ssh_open_declined", "/tmp/backup"),
            ("other EVFS profile", "130_016_001", 0, "ok", "/tmp/backup"),
            ("missing backup", "130_026_001", 0, "ok", None),
        )
        for label, evfs, rc, pipeline, backup in cases:
            with self.subTest(case=label):
                app = self.make_app(evfs)
                args = self.make_args(coding_backup=backup)
                events, restore, _seen = self.run_worker(
                    app, args, unlock_rc=rc, pipeline_status=pipeline)
                restore.assert_not_called()
                self.assertIsNone(self.unlock_done(events)[8])

    def test_helper_failure_is_passed_back_to_the_ui(self):
        app = self.make_app()
        args = self.make_args()
        events, restore, _seen = self.run_worker(
            app, args, restore_result=3)
        restore.assert_called_once()
        done = self.unlock_done(events)
        self.assertEqual(done[1], 0)
        self.assertEqual(done[8], 3)

    def test_helper_exception_is_contained_as_finalize_failure(self):
        app = self.make_app()
        args = self.make_args()
        events, restore, _seen = self.run_worker(
            app, args, restore_error=RuntimeError("helper boom"))
        restore.assert_called_once()
        done = self.unlock_done(events)
        self.assertEqual(done[1], 0)
        self.assertEqual(done[8], 99)
        logs = "".join(event[1] for event in events if event[0] == "log")
        self.assertIn("Complete coding restore failed: RuntimeError: helper boom",
                      logs)

    def test_missing_local_route_prevents_helper_without_failing_pipeline(self):
        app = self.make_app()
        args = self.make_args()
        events, restore, _seen = self.run_worker(app, args, local_ip=None)
        restore.assert_not_called()
        done = self.unlock_done(events)
        self.assertEqual(done[1], 0)
        self.assertEqual(done[8], 99)
        logs = "".join(event[1] for event in events if event[0] == "log")
        self.assertIn("could not determine the local IPv4 route", logs)

    def test_capture_spans_pipeline_and_complete_restore(self):
        app = self.make_app()
        args = self.make_args()
        order = []
        with tempfile.TemporaryDirectory() as td:
            files = gui.trace.RunFiles(
                pathlib.Path(td) / "run.log",
                pathlib.Path(td) / "run.pcapng",
            )
            capture = mock.Mock(interface_summary="Ethernet 2 (#5)")
            capture.start.side_effect = lambda: order.append("capture_start")

            def stop_capture():
                order.append("capture_stop")
                files.pcap.write_bytes(gui.trace.PCAPNG_MAGIC)

            capture.stop.side_effect = stop_capture

            def fake_unlock(unlock_args):
                order.append("unlock")
                unlock_args._pipeline_status = "ok"
                unlock_args._coding_restore_status = "ok"
                return 0

            def fake_restore(restore_args):
                order.append("complete_restore")
                return 0

            with mock.patch.object(gui.trace, "new_run_files", return_value=files), \
                    mock.patch.object(gui.trace, "DumpcapCapture", return_value=capture), \
                    mock.patch.object(gui.core, "cmd_unlock", side_effect=fake_unlock), \
                    mock.patch.object(gui.coding_backup, "cmd_restore",
                                      side_effect=fake_restore), \
                    mock.patch.object(gui, "local_ip_for_gateway",
                                      return_value="169.254.80.58"), \
                    mock.patch.dict(os.environ, {}, clear=True):
                app._unlock_worker(args)
            events = []
            while not app.events.empty():
                events.append(app.events.get_nowait())
            self.assertEqual(order, ["capture_start", "unlock", "complete_restore",
                                     "capture_stop"])
            done = [event for event in events if event[0] == "unlock_done"][-1]
            self.assertIs(done[6], files)
            self.assertIsNone(done[7])
            self.assertEqual(done[8], 0)
            self.assertTrue(files.pcap.is_file())


if __name__ == "__main__":
    unittest.main()

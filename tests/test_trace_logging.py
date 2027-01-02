import os
import pathlib
import queue
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import entrynav1_trace as trace  # noqa: E402
import ssh_exploiter as gui  # noqa: E402
from test_unlock_coding_flow import make_args  # noqa: E402


class RunFilesTests(unittest.TestCase):
    def test_new_run_files_makes_pair_and_avoids_collision(self):
        with tempfile.TemporaryDirectory() as td:
            first = trace.new_run_files(td, timestamp=0)
            second = trace.new_run_files(td, timestamp=0)
            self.assertEqual(first.log.parent, pathlib.Path(td))
            self.assertEqual(first.log.suffix, ".log")
            self.assertEqual(first.pcap.suffix, ".pcapng")
            self.assertEqual(second.log.name, first.log.name.replace(".log", "-2.log"))
            self.assertTrue(first.log.exists())
            self.assertEqual(first.log.stat().st_size, 0)
            self.assertFalse(first.pcap.exists())

    def test_regular_log_written_utf8_with_final_newline(self):
        with tempfile.TemporaryDirectory() as td:
            files = trace.new_run_files(td, timestamp=0)
            trace.write_regular_log(files, "line one\nline two")
            self.assertEqual(files.log.read_text(encoding="utf-8"), "line one\nline two\n")


class InterfaceSelectionTests(unittest.TestCase):
    SAMPLE = (
        "1. \\Device\\NPF_{ONE} (Ethernet 2)\n"
        "2. \\Device\\NPF_{LOOP} (Adapter for loopback traffic capture)\n"
        "3. \\Device\\NPF_{THREE} (Ethernet)\n"
    )

    def test_parse_dumpcap_interfaces(self):
        parsed = trace.parse_dumpcap_interfaces(self.SAMPLE)
        self.assertEqual([i["index"] for i in parsed], [1, 2, 3])
        self.assertEqual(parsed[0]["description"], "Ethernet 2")
        self.assertEqual(parsed[1]["name"], r"\Device\NPF_{LOOP}")

    def test_maps_gateway_source_ip_to_matching_interface(self):
        interfaces = trace.parse_dumpcap_interfaces(self.SAMPLE)
        with mock.patch.dict(os.environ, {trace.INTERFACE_ENV: ""}), \
                mock.patch.object(trace, "local_ip_for_gateway", return_value="169.254.1.2"), \
                mock.patch.object(trace, "_windows_ip_aliases", return_value={"169.254.1.2": "ethernet 2"}):
            selected = trace.choose_capture_interfaces(interfaces, gateway="169.254.1.1")
        self.assertEqual([i["index"] for i in selected], [1])

    def test_falls_back_to_non_loopback_interfaces(self):
        interfaces = trace.parse_dumpcap_interfaces(self.SAMPLE)
        with mock.patch.dict(os.environ, {trace.INTERFACE_ENV: ""}):
            selected = trace.choose_capture_interfaces(interfaces, gateway=None)
        self.assertEqual([i["index"] for i in selected], [1, 3])

    def test_env_override_can_select_by_description(self):
        interfaces = trace.parse_dumpcap_interfaces(self.SAMPLE)
        with mock.patch.dict(os.environ, {trace.INTERFACE_ENV: "ethernet"}):
            selected = trace.choose_capture_interfaces(interfaces, gateway=None)
        self.assertEqual([i["index"] for i in selected], [1, 3])

    def test_missing_dumpcap_raises(self):
        with mock.patch.object(trace, "find_dumpcap", return_value=None):
            cap = trace.DumpcapCapture("unused.pcapng")
            with self.assertRaisesRegex(trace.TraceError, "dumpcap.exe was not found"):
                cap.start()


class WorkerCaptureTests(unittest.TestCase):
    def make_worker_app(self):
        app = gui.ExploiterApp.__new__(gui.ExploiterApp)
        app.events = queue.Queue()
        app._log = mock.Mock()
        return app

    def test_worker_starts_and_stops_capture_and_reports_paths(self):
        app = self.make_worker_app()
        args = make_args(False)
        args._pipeline_status = "ok"
        args._coding_restore_status = "ok"
        with tempfile.TemporaryDirectory() as td:
            files = trace.RunFiles(pathlib.Path(td) / "run.log",
                                   pathlib.Path(td) / "run.pcapng")
            cap = mock.Mock(interface_summary="Ethernet 2 (#5)")
            cap.stop.side_effect = lambda: files.pcap.write_bytes(b"\x0a\x0d\x0d\x0a")
            with mock.patch.object(gui.trace, "new_run_files", return_value=files), \
                    mock.patch.object(gui.trace, "DumpcapCapture", return_value=cap), \
                    mock.patch.object(gui.core, "cmd_unlock", return_value=0):
                app._unlock_worker(args)
        events = []
        while not app.events.empty():
            events.append(app.events.get_nowait())
        done = [e for e in events if e[0] == "unlock_done"][-1]
        self.assertEqual(len(done), 9)
        self.assertIs(done[6], files)
        self.assertIsNone(done[7])
        self.assertIsNone(done[8])
        self.assertEqual(done[1], 0)
        cap.start.assert_called_once()
        cap.stop.assert_called_once()
        self.assertTrue(any(e[0] == "log" and "Wireshark trace saved:" in e[1] for e in events))

    def test_capture_start_failure_does_not_block_unlock_and_is_reported(self):
        app = self.make_worker_app()
        args = make_args(False)
        with tempfile.TemporaryDirectory() as td:
            files = trace.RunFiles(pathlib.Path(td) / "run.log",
                                   pathlib.Path(td) / "run.pcapng")
            with mock.patch.object(gui.trace, "new_run_files", return_value=files), \
                    mock.patch.object(gui.trace, "DumpcapCapture",
                                      side_effect=trace.TraceError("dumpcap missing")), \
                    mock.patch.object(gui.core, "cmd_unlock", return_value=0):
                app._unlock_worker(args)
        events = []
        while not app.events.empty():
            events.append(app.events.get_nowait())
        done = [e for e in events if e[0] == "unlock_done"][-1]
        self.assertEqual(done[1], 0)
        self.assertIn("dumpcap missing", done[7])
        self.assertTrue(any(e[0] == "log" and "packet capture not available" in e[1]
                            for e in events))


class SaveLogsTests(unittest.TestCase):
    def make_app(self):
        app = gui.ExploiterApp.__new__(gui.ExploiterApp)
        app._log = mock.Mock()
        app.log_text = mock.Mock()
        app.log_text.get.return_value = "regular log contents\n"
        return app

    def test_saves_regular_log_and_announces_both_files(self):
        app = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            files = trace.RunFiles(pathlib.Path(td) / "run.log",
                                   pathlib.Path(td) / "run.pcapng")
            files.pcap.write_bytes(trace.PCAPNG_MAGIC)
            message = app._save_run_logs(files, capture_error=None)
            self.assertIn(str(files.log), message)
            self.assertIn(str(files.pcap), message)
            self.assertEqual(files.log.read_text(encoding="utf-8"), "regular log contents\n")

    def test_missing_capture_is_reported_but_regular_log_still_saved(self):
        app = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            files = trace.RunFiles(pathlib.Path(td) / "run.log",
                                   pathlib.Path(td) / "run.pcapng")
            message = app._save_run_logs(files, capture_error="dumpcap missing")
            self.assertIn("NOT AVAILABLE", message)
            self.assertIn("dumpcap missing", message)
            self.assertTrue(files.log.exists())


class UnlockDoneLogHandlerTests(unittest.TestCase):
    def test_unlock_done_writes_log_and_announces_pair(self):
        class Var:
            def __init__(self, value):
                self.value = value

            def get(self):
                return self.value

            def set(self, value):
                self.value = value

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
        app.log_text = mock.Mock()
        app.log_text.get.return_value = "regular log contents\n"
        with tempfile.TemporaryDirectory() as td:
            files = trace.RunFiles(pathlib.Path(td) / "run.log",
                                   pathlib.Path(td) / "run.pcapng")
            files.pcap.write_bytes(trace.PCAPNG_MAGIC)
            app.events.put(("unlock_done", 0, "ok", "ok", [], [], files, None))
            with mock.patch.object(gui.messagebox, "showinfo") as info:
                app._poll_events()
            self.assertEqual(files.log.read_text(encoding="utf-8"), "regular log contents\n")
            titles = [call.args[0] for call in info.call_args_list]
            self.assertIn(gui.APP_NAME, titles)
            self.assertIn("Run logs saved", titles)


if __name__ == "__main__":
    unittest.main()

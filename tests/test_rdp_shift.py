from __future__ import annotations

import hashlib
import gc
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
PROJECT_DIR = Path(__file__).resolve().parents[1]
LOADER = importlib.machinery.SourceFileLoader("rdp_shift", str(PROJECT_DIR / "rdp-shift"))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
quick_rdp = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = quick_rdp
LOADER.exec_module(quick_rdp)


class TargetParsingTests(unittest.TestCase):
    def test_hostname_and_default_port(self) -> None:
        self.assertEqual(
            quick_rdp.parse_target("Server.Example."),
            ("server.example", 3389, "server.example:3389", "server.example\0" + "3389"),
        )

    def test_hostname_and_custom_port(self) -> None:
        self.assertEqual(quick_rdp.parse_target("server:3390")[:3], ("server", 3390, "server:3390"))

    def test_ipv4_is_canonicalized(self) -> None:
        self.assertEqual(quick_rdp.parse_target("192.0.2.10")[:2], ("192.0.2.10", 3389))

    def test_bracketed_ipv6_and_port(self) -> None:
        self.assertEqual(
            quick_rdp.parse_target("[2001:0db8::1]:3391")[:3],
            ("2001:db8::1", 3391, "[2001:db8::1]:3391"),
        )

    def test_invalid_targets_are_rejected(self) -> None:
        for value in ("", "bad host", "host:0", "host:65536", "[not-ipv6]", "host/option"):
            with self.subTest(value=value), self.assertRaises(quick_rdp.RDPShiftError):
                quick_rdp.parse_target(value)


class UserInterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = quick_rdp.qt_application()

    def test_credential_fields_use_requested_order(self) -> None:
        dialog = quick_rdp.CredentialsDialog()
        labels = []
        for row in range(dialog.form.rowCount()):
            item = dialog.form.itemAt(row, quick_rdp.QFormLayout.ItemRole.LabelRole)
            self.assertIsNotNone(item)
            labels.append(item.widget().text().replace("&", ""))
        self.assertEqual(labels, ["Username:", "Password:", "Domain:"])
        self.assertEqual(
            dialog.password.echoMode(),
            quick_rdp.QLineEdit.EchoMode.Password,
        )
        dialog.close()

    def test_advanced_options_expand_with_safe_defaults(self) -> None:
        dialog = quick_rdp.ConnectionDialog()
        self.assertTrue(dialog.advanced_panel.isHidden())
        dialog.advanced_button.setChecked(True)
        self.assertFalse(dialog.advanced_panel.isHidden())
        self.assertEqual(dialog.resolution.currentData(), "80%")
        self.assertFalse(dialog.fullscreen.isChecked())
        self.assertTrue(dialog.clipboard_text.isChecked())
        self.assertFalse(dialog.clipboard_files.isChecked())
        dialog.close()

    def test_connection_options_are_returned_without_persistence(self) -> None:
        dialog = quick_rdp.ConnectionDialog()
        dialog.computer.setText("Server.Example:3390")
        dialog.resolution.setCurrentIndex(1)
        dialog.clipboard_files.setChecked(True)
        target, options = dialog.values()
        self.assertEqual(target[:3], ("server.example", 3390, "server.example:3390"))
        self.assertEqual(options.resolution, "1920x1080")
        self.assertTrue(options.clipboard_text)
        self.assertTrue(options.clipboard_files)
        dialog.close()

    def test_application_survives_a_discarded_caller_reference(self) -> None:
        quick_rdp.qt_application()
        gc.collect()
        dialog = quick_rdp.CredentialsDialog()
        self.assertIsNotNone(quick_rdp.QApplication.instance())
        dialog.close()

    def test_freerdp_arguments_disable_relative_mouse_and_keep_login_order(self) -> None:
        credentials = quick_rdp.Credentials("alice", "not-a-real-password", "EXAMPLE")
        options = quick_rdp.ConnectionOptions()
        arguments = quick_rdp.freerdp_arguments(
            "server:3389", bytes(32), credentials, options
        )
        username = arguments.index("/u:alice")
        password = arguments.index("/p:not-a-real-password")
        domain = arguments.index("/d:EXAMPLE")
        self.assertLess(username, password)
        self.assertLess(password, domain)
        self.assertIn("/mouse:relative:off,grab:off", arguments)
        self.assertIn("/wm-class:rdp-shift", arguments)
        self.assertIn("/size:80%", arguments)
        self.assertIn("+dynamic-resolution", arguments)
        self.assertIn("/clipboard:direction-to:all,files-to:off", arguments)

    def test_fullscreen_and_clipboard_options_map_to_freerdp(self) -> None:
        credentials = quick_rdp.Credentials("alice", "password", "")
        fullscreen = quick_rdp.ConnectionOptions(
            fullscreen=True,
            clipboard_text=True,
            clipboard_files=True,
        )
        arguments = quick_rdp.freerdp_arguments(
            "server:3389", bytes(32), credentials, fullscreen
        )
        self.assertIn("+f", arguments)
        self.assertNotIn("+dynamic-resolution", arguments)
        self.assertFalse(any(argument.startswith("/size:") for argument in arguments))
        self.assertIn("/clipboard:direction-to:all,files-to:all", arguments)

        no_clipboard = quick_rdp.ConnectionOptions(clipboard_text=False)
        arguments = quick_rdp.freerdp_arguments(
            "server:3389", bytes(32), credentials, no_clipboard
        )
        self.assertIn("-clipboard", arguments)

    def test_progress_operation_returns_result(self) -> None:
        self.assertEqual(quick_rdp.run_with_progress("Testing…", lambda: 42), 42)


class TrustDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.environment = mock.patch.dict(os.environ, {"XDG_DATA_HOME": self.temporary.name})
        self.environment.start()
        self.key = bytes(range(32))
        self.hostname = "private-host.example"
        self.tag = quick_rdp.host_tag(self.key, self.hostname + "\0" + "3389")
        self.fingerprint = hashlib.sha256(b"test certificate").digest()

    def tearDown(self) -> None:
        self.environment.stop()
        self.temporary.cleanup()

    def test_round_trip_is_opaque_and_private(self) -> None:
        self.assertIsNone(quick_rdp.read_record(self.key, self.tag))
        quick_rdp.write_record(self.key, self.tag, self.fingerprint)
        self.assertEqual(quick_rdp.read_record(self.key, self.tag), self.fingerprint)

        database, lock = quick_rdp.database_paths()
        raw = database.read_text(encoding="utf-8")
        self.assertNotIn(self.hostname, raw)
        self.assertNotIn(self.fingerprint.hex(), raw.lower())
        self.assertEqual(database.stat().st_mode & 0o777, 0o600)
        self.assertEqual(database.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual(lock.stat().st_mode & 0o777, 0o600)

    def test_ciphertext_tampering_is_detected(self) -> None:
        quick_rdp.write_record(self.key, self.tag, self.fingerprint)
        database, _ = quick_rdp.database_paths()
        data = json.loads(database.read_text(encoding="utf-8"))
        sealed = data["entries"][self.tag]
        data["entries"][self.tag] = ("A" if sealed[0] != "A" else "B") + sealed[1:]
        database.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(quick_rdp.RDPShiftError):
            quick_rdp.read_record(self.key, self.tag)


class CertificateProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temporary = tempfile.TemporaryDirectory()
        cls.cert = Path(cls.temporary.name) / "cert.pem"
        cls.key = Path(cls.temporary.name) / "key.pem"
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "1",
                "-subj",
                "/CN=probe.invalid",
                "-keyout",
                str(cls.key),
                "-out",
                str(cls.cert),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temporary.cleanup()

    def test_probe_hashes_the_der_certificate(self) -> None:
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        server_error: list[Exception] = []

        def serve() -> None:
            try:
                connection, _ = listener.accept()
                with connection:
                    request = connection.recv(64)
                    self.assertEqual(
                        request,
                        bytes.fromhex("030000130ee00000000000010008000b000000"),
                    )
                    connection.sendall(
                        bytes.fromhex("030000130ed000000000000200080002000000")
                    )
                    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                    context.load_cert_chain(self.cert, self.key)
                    with context.wrap_socket(connection, server_side=True):
                        pass
            except Exception as exc:  # Forward thread failures to the test.
                server_error.append(exc)
            finally:
                listener.close()

        thread = threading.Thread(target=serve)
        thread.start()
        actual = quick_rdp.fetch_fingerprint("127.0.0.1", port)
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive())
        if server_error:
            raise server_error[0]

        der = ssl.PEM_cert_to_DER_cert(self.cert.read_text(encoding="ascii"))
        self.assertEqual(actual, hashlib.sha256(der).digest())


if __name__ == "__main__":
    unittest.main()

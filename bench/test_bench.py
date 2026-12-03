"""Focused protocol, emulator, serial-adapter and Intel HEX checks."""
from __future__ import annotations

import sys
import shutil
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from compiler.cross import compile_source
from firmware.build import build_rom
from . import run
from .emulator import EmulatorTransport
from .ihex import decode_ihex, encode_ihex
from .transport import HostLink, SerialTransport

ROOT = Path(__file__).resolve().parents[1]


class BenchChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (ROOT / "compiler" / "self_bucketed.stack").read_text(encoding="ascii")
        cls.rom = build_rom(compile_source(source))

    def setUp(self):
        scratch_root = ROOT / "bench" / ".test-work"
        scratch_root.mkdir(exist_ok=True)
        self.tmp = scratch_root / self._testMethodName
        self.tmp.mkdir(exist_ok=True)
        self.addCleanup(shutil.rmtree, self.tmp)
        self.old_out = run.OUT
        run.OUT = self.tmp
        self.addCleanup(setattr, run, "OUT", self.old_out)

    def link(self):
        return HostLink(EmulatorTransport(self.rom))

    def test_smoke_echo_and_trap_recovery_over_real_emulator(self):
        link = self.link()
        evidence = {"checks": {}}
        run.run_smoke(link, evidence)
        self.assertTrue(evidence["checks"]["smoke_echo_and_recovery"])
        self.assertEqual(evidence["checks"]["smoke_run_statuses"], ["done", "error", "done"])
        self.assertTrue(all(marker in evidence["checks"]["smoke_markers"] for marker in ("52", "05", "02", "44", "45")))
        self.assertEqual((self.tmp / "smoke-echo-output.bin").read_bytes(), b"\x05\x52")
        self.assertEqual((self.tmp / "smoke-invalid-output.bin").read_bytes(), b"")

    def test_source_task_surfaces_syntax_and_trailing_input_then_recovers(self):
        link = self.link()
        evidence = {"checks": {}}
        for name, text in (("invalid", ": main unknown_word ;\n"),
                           ("trailing", ": main 65 put ; extra_word\n")):
            path = self.tmp / f"{name}.stack"
            path.write_text(text, encoding="ascii")
            with self.subTest(name=name), self.assertRaisesRegex(RuntimeError, "rejected source"):
                run.run_source(link, evidence, path)
            self.assertEqual(link.last_status, HostLink.ERROR)
            self.assertEqual(evidence["checks"]["source_compile_status"], "error")

        valid = self.tmp / "valid.stack"
        valid.write_text(": main 65 put 10 put ;\n", encoding="ascii")
        run.run_source(link, evidence, valid)
        self.assertEqual((self.tmp / "source-output.bin").read_bytes(), b"A\n")
        self.assertEqual(link.runs[-2:][0]["status"], "done")
        self.assertEqual(link.runs[-1]["status"], "done")

        echo = self.tmp / "echo.stack"
        echo.write_text(": main get put ;\n", encoding="ascii")
        run.run_source(link, evidence, echo, b"\xFF")
        self.assertEqual((self.tmp / "source-output.bin").read_bytes(), b"\xFF")
        self.assertEqual((self.tmp / "source-runtime-input.bin").read_bytes(), b"\xFF")

    def test_source_validation_requires_ascii_and_no_embedded_nul(self):
        path = self.tmp / "bad.stack"
        path.write_bytes(b": main \xff ;")
        with self.assertRaisesRegex(ValueError, "ASCII"):
            run.read_guest_source(path)
        path.write_bytes(b": main \0 ;")
        with self.assertRaisesRegex(ValueError, "NUL"):
            run.read_guest_source(path)

    def test_serial_adapter_is_lazy_and_uses_9600_default(self):
        class FakeSerial:
            def __init__(self, port, **kwargs):
                self.port, self.kwargs = port, kwargs
                self.written = bytearray()
                self.closed = False
                self.reads = [b"Q"]

            def read(self, size):
                return self.reads.pop(0) if self.reads else b""

            def write(self, data):
                self.written.extend(data)

            def close(self):
                self.closed = True

        module = types.SimpleNamespace(Serial=lambda port, **kwargs: FakeSerial(port, **kwargs))
        with patch.dict(sys.modules, {"serial": module}):
            serial = SerialTransport("COM-test")
            self.assertEqual(serial._serial.kwargs["baudrate"], 9600)
            self.assertEqual(serial.read_byte(timeout=0.1), ord("Q"))
            serial.write_byte(ord("R"))
            self.assertEqual(serial._serial.written, b"R")
            serial.close()
            self.assertTrue(serial._serial.closed)

    def test_intel_hex_rom_roundtrip_and_checksum_validation(self):
        image = bytes((i * 37 + 11) & 255 for i in range(32768))
        text = encode_ihex(image)
        self.assertEqual(decode_ihex(text, expected_size=len(image)), image)
        lines = text.splitlines()
        corrupt = lines[0][:-2] + ("00" if lines[0][-2:] != "00" else "01")
        with self.assertRaisesRegex(ValueError, "checksum"):
            decode_ihex("\n".join((corrupt, *lines[1:])))


if __name__ == "__main__":
    unittest.main()

"""Compile and execute the user's standalone receiver with host stubs, not an ESP32."""
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class FirmwareTests(unittest.TestCase):
    def test_receiver_parsing_gaps_timeout_and_serial_backpressure(self):
        compiler = shutil.which("clang++") or shutil.which("g++")
        if compiler:
            command = [compiler]
        elif importlib.util.find_spec("ziglang"):
            command = [sys.executable, "-m", "ziglang", "c++"]
        else:
            self.skipTest("Host C++ compiler required (clang++, g++, or optional ziglang)")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for header in ("WiFi.h", "WiFiUdp.h", "ESP32Servo.h"):
                (root / header).write_text("// Host stubs are in firmware_receiver.cpp\n")
            sketch = Path(__file__).resolve().parents[1] / "firmware/DeckDriveReceiver/DeckDriveReceiver.ino"
            (root / "receiver.cpp").write_text(sketch.read_text(encoding="utf-8"), encoding="utf-8")
            exe = root / "receiver-test.exe"
            source = Path(__file__).with_name("firmware_receiver.cpp")
            built = subprocess.run([*command, "-std=c++17", "-I", str(root), str(source), "-o", str(exe)],
                                   capture_output=True, text=True, timeout=180)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            ran = subprocess.run([str(exe)], capture_output=True, text=True, timeout=10)
            self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
            self.assertIn("Firmware host checks passed", ran.stdout)

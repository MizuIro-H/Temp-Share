"""Host-only tests; these never connect to the board."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import unittest

SCRIPT = Path(__file__).with_name('capture_stick_rotation.py')


class CaptureTests(unittest.TestCase):
    def load_capture(self):
        self.assertTrue(SCRIPT.is_file(), 'Read-only stick capture is not implemented')
        spec = importlib.util.spec_from_file_location('stick_capture_under_test', SCRIPT)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_default_does_not_access_hardware(self):
        result = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True,
                                text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('No hardware access', result.stdout)

    def test_decode_five_dma_halfwords_without_clamping(self):
        capture = self.load_capture()
        self.assertEqual(capture.decode_adc_words([0x00020001, 0x00040003, 0xABCD0005]),
                         [1, 2, 3, 4, 5])
        self.assertEqual(capture.decode_adc_words([0xFFFF1234, 0, 0]),
                         [0x1234, 0xFFFF, 0, 0, 0])

    def test_decode_rejects_incomplete_frame(self):
        capture = self.load_capture()
        with self.assertRaises(ValueError):
            capture.decode_adc_words([1, 2])

    def test_probe_dump_uses_ascii_scratch_path(self):
        capture = self.load_capture()
        self.assertTrue(hasattr(capture, 'probe_dump_path'), 'Probe dump path helper is missing')
        path = capture.probe_dump_path('host-only-test')
        self.assertTrue(path.as_posix().isascii())
        self.assertIn('scratch', path.parts)
        self.assertEqual(path.name, 'host-only-test-flash.bin')


if __name__ == '__main__':
    unittest.main()

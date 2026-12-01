"""Host-side payload checks only; these are not hardware measurements."""
import unittest
import subprocess
import sys

try:
    import run_mco_diag as diag
except ModuleNotFoundError as exc:
    if exc.name != 'run_mco_diag':
        raise
    diag = None


class McoConfigurationTests(unittest.TestCase):
    def test_pa2_pulldown_plan_does_not_require_hardware(self):
        assert diag is not None
        result = subprocess.run([sys.executable, diag.__file__, '--pa2-pulldown-step'], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('No hardware access', result.stdout)

    def test_pullup_step_plan_does_not_require_hardware(self):
        assert diag is not None
        result = subprocess.run([sys.executable, diag.__file__, '--pullup-step'], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('No hardware access', result.stdout)

    def test_burst_plan_does_not_require_hardware(self):
        assert diag is not None
        result = subprocess.run([sys.executable, diag.__file__, '--burst', 'HSI'], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('No hardware access', result.stdout)

    def test_default_cli_describes_without_attaching(self):
        assert diag is not None
        output = subprocess.check_output([sys.executable, diag.__file__], text=True)
        self.assertIn('No hardware access', output)
        self.assertIn('H2.5', output)

    def test_rejects_unreviewed_clock_sources(self):
        assert diag is not None
        try:
            diag.make_mco_config(0, 0, 'PLL')
        except Exception as exc:
            kind = type(exc).__name__
        else:
            kind = 'no exception'
        self.assertEqual(kind, 'ValueError')

    def test_changes_only_mco_source_and_pa8_mode(self):
        if diag is None:
            self.fail('MCO configuration helper has not been implemented')
        old_cfgr = 0x001d840a
        old_crh = 0x88888882
        for source, expected in [('HSI', 0x051d840a), ('HSE', 0x061d840a)]:
            with self.subTest(source=source):
                cfgr, crh = diag.make_mco_config(old_cfgr, old_crh, source)
                self.assertEqual(cfgr, expected)
                self.assertEqual(crh, 0x8888888b)
                self.assertEqual(cfgr & 0x00ffffff, old_cfgr & 0x00ffffff)
                self.assertEqual(crh & 0xfffffff0, old_crh & 0xfffffff0)


if __name__ == '__main__':
    unittest.main()

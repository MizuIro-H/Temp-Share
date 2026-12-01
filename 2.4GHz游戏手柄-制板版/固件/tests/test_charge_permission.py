"""Host-only regression of the actual gamepad charge-permission expression.

Synthetic inputs describe a power-only source, not additional target readings.
No probe, USB device, or target memory is accessed by these tests.
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "gamepad" / "src" / "main.c"

C_PREFIX = r"""
#include <stdint.h>
#include <stdio.h>

static int configured_value, suspended_value, reset_value;
static uint32_t origin_value;
int usb_configured(void) { return configured_value; }
int usb_suspended(void) { return suspended_value; }
int usb_seen_reset(void) { return reset_value; }


static int evaluate(int present, int cfg, int susp, int reset_seen,
                    uint32_t elapsed)
{
    int vbus = present;
    uint32_t now = origin_value + elapsed, vbus_since = origin_value;
    configured_value = cfg;
    suspended_value = susp;
    reset_value = reset_seen;

"""


class ChargePermissionTests(unittest.TestCase):
    def run_actual_policy(self, checks):
        main = MAIN.read_text(encoding="utf-8")
        start = main.index("        int chg =")
        end = main.index("        pin_write(CHG_EN_PORT, CHG_EN_PIN, chg);", start)
        block = main[start:end]
        delay = re.search(
            r"#define\s+(DUMB_CHARGER_MS|CHARGE_START_DELAY_MS)\s+(\d+)", main
        )
        self.assertIsNotNone(delay)
        assert delay is not None
        source_text = (
            f"#define {delay.group(1)} {delay.group(2)}u\n"
            + f"#define TEST_START_DELAY_MS {delay.group(2)}u\n"
            + C_PREFIX + block + "\n    return chg;\n}\n"
            + "int main(void) {\n" + checks
            + '\n    puts("PASS actual charge-permission C expression");\n    return 0;\n}\n'
        )
        compiler = shutil.which("gcc")
        self.assertIsNotNone(compiler, "Native GCC is required for the C regression")
        assert compiler is not None
        scratch = Path(os.environ["LOCALAPPDATA"]) / "hermes" / "cache" / "scratch"
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="r4-charge-", dir=scratch) as name:
            work = Path(name)
            self.assertTrue(str(work).isascii())
            source = work / "charge_policy_test.c"
            binary = work / "charge_policy_test.exe"
            source.write_text(source_text, encoding="utf-8")
            build = subprocess.run(
                [compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                 "-finput-charset=UTF-8", str(source), "-o", str(binary)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
            )
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            result = subprocess.run(
                [str(binary)], capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            print(result.stdout.strip())

    def test_reset_without_host_traffic_does_not_lock_out_power_only_source(self):
        self.run_actual_policy(r"""
    int actual = evaluate(1, 0, 1, 1, 2000);
    if (actual != 1) {
        fprintf(stderr, "RESET-only power source: expected charge permission 1 after delay, got %d\n", actual);
        return 1;
    }
""")

    def test_stable_vbus_is_the_gate_including_usb_suspend_and_tick_wrap(self):
        self.run_actual_policy(r"""
    const uint32_t origins[] = {0u, UINT32_MAX - 300u};
    const uint32_t elapsed[] = {
        0u, TEST_START_DELAY_MS - 1u, TEST_START_DELAY_MS,
        TEST_START_DELAY_MS + 1u, TEST_START_DELAY_MS + 500u
    };
    unsigned checks = 0;
    for (unsigned o = 0; o < sizeof origins / sizeof origins[0]; o++) {
        origin_value = origins[o];
        for (int present = 0; present < 2; present++)
        for (int cfg = 0; cfg < 2; cfg++)
        for (int susp = 0; susp < 2; susp++)
        for (int reset = 0; reset < 2; reset++)

        for (unsigned t = 0; t < sizeof elapsed / sizeof elapsed[0]; t++) {
            int expected = present && elapsed[t] >= TEST_START_DELAY_MS;
            int actual = evaluate(present, cfg, susp, reset, elapsed[t]);
            checks++;
            if (actual != expected) {
                fprintf(stderr, "VBUS policy mismatch: present=%d cfg=%d susp=%d reset=%d elapsed=%lu expected=%d actual=%d\n",
                        present, cfg, susp, reset, (unsigned long)elapsed[t], expected, actual);
                return 1;
            }
        }
    }
    printf("PASS %u C checks: VBUS loss, startup delay, USB states, tick wrap\n", checks);
""")


if __name__ == "__main__":
    unittest.main()

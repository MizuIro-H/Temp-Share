"""Run the real report-axis C implementation on the host; never access hardware."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / "gamepad" / "src" / "stick_report.h"

C_TEST = r"""
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "stick_report.h"

static unsigned checks;
#define CHECK(expr) do { \
    checks++; \
    if (!(expr)) { \
        fprintf(stderr, "line %d: %s\n", __LINE__, #expr); \
        return 1; \
    } \
} while (0)

static uint16_t axis(const uint8_t *r, unsigned i)
{
    return (uint16_t)(r[2 + 2 * i] | ((uint16_t)r[3 + 2 * i] << 8));
}

static void prepare(uint8_t *r)
{
    memset(r, 0x5A, 12);
    r[0] = 0xA5;
    r[1] = 7;
}

int main(void)
{
    uint8_t report[12];
    uint16_t input[4] = {2048, 2048, 2048, 2048};
    prepare(report);
    stick_report_axes(report, input);
    for (unsigned i = 0; i < 4; i++) CHECK(axis(report, i) == 2048);
    CHECK(report[0] == 0xA5 && report[1] == 7);
    CHECK(report[10] == 0x5A && report[11] == 0x5A);

    /* Physical up/right/down/left previously appeared left/up/right/down.
       HID Y increases down; the USB XInput conversion remains unchanged. */
    const uint16_t old_xy[4][2] = {
        {1024, 2048}, {2048, 1024}, {3072, 2048}, {2048, 3072}
    };
    const uint16_t wanted_xy[4][2] = {
        {2048, 1024}, {3072, 2048}, {2048, 3072}, {1024, 2048}
    };
    for (unsigned stick = 0; stick < 2; stick++) {
        for (unsigned direction = 0; direction < 4; direction++) {
            for (unsigned i = 0; i < 4; i++) input[i] = 2048;
            input[2 * stick] = old_xy[direction][0];
            input[2 * stick + 1] = old_xy[direction][1];
            uint16_t before[4];
            memcpy(before, input, sizeof input);
            prepare(report);
            stick_report_axes(report, input);
            CHECK(axis(report, 2 * stick) == wanted_xy[direction][0]);
            CHECK(axis(report, 2 * stick + 1) == wanted_xy[direction][1]);
            CHECK(axis(report, 2 * (1 - stick)) == 2048);
            CHECK(axis(report, 2 * (1 - stick) + 1) == 2048);
            CHECK(memcmp(before, input, sizeof input) == 0);
            CHECK(report[0] == 0xA5 && report[1] == 7);
            CHECK(report[10] == 0x5A && report[11] == 0x5A);
        }
    }

    /* Exercise every 12-bit Y value, including the asymmetric end stops. */
    for (unsigned stick = 0; stick < 2; stick++) {
        for (unsigned value = 0; value < 4096; value++) {
            for (unsigned i = 0; i < 4; i++) input[i] = 2048;
            input[2 * stick] = 1234;
            input[2 * stick + 1] = (uint16_t)value;
            prepare(report);
            stick_report_axes(report, input);
            int expected = 2048 - ((int)value - 2048);
            if (expected > 4095) expected = 4095;
            CHECK(axis(report, 2 * stick) == expected);
            CHECK(axis(report, 2 * stick + 1) == 1234);
            CHECK(report[0] == 0xA5 && report[1] == 7);
            CHECK(report[10] == 0x5A && report[11] == 0x5A);
        }
    }
    printf("PASS %u C checks: both sticks, four directions, neutral, bounds, report integrity\n", checks);
    return 0;
}
"""


class StickOrientationTests(unittest.TestCase):
    def test_actual_c_report_rotation_and_integration(self):
        self.assertTrue(HEADER.is_file(), "stick_report.h is missing")
        compiler = shutil.which("gcc")
        assert compiler is not None, "Native GCC is required for the C regression"
        scratch = Path(os.environ["LOCALAPPDATA"]) / "hermes" / "cache" / "scratch"
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="r4-axis-", dir=scratch) as name:
            work = Path(name)
            self.assertTrue(str(work).isascii(), "Native compiler paths must be ASCII")
            copied = work / HEADER.name
            shutil.copy2(HEADER, copied)
            self.assertEqual(copied.read_bytes(), HEADER.read_bytes())
            source = work / "orientation_test.c"
            source.write_text(C_TEST, encoding="ascii")
            binary = work / "orientation_test.exe"
            build = subprocess.run(
                [compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                 "-finput-charset=UTF-8", "-I", str(work), str(source), "-o", str(binary)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
            )
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            result = subprocess.run(
                [str(binary)], capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("PASS", result.stdout)
            print(result.stdout.strip())
        main = (ROOT / "gamepad" / "src" / "main.c").read_text(encoding="utf-8")
        self.assertIn('#include "stick_report.h"', main)
        self.assertIn("stick_report_axes(rep, normalized);", main)


if __name__ == "__main__":
    unittest.main()

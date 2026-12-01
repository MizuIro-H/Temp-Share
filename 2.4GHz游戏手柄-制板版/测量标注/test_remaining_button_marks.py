"""Validate the generated remaining-button measurement map, without hardware."""
import json
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent


class RemainingButtonMap(unittest.TestCase):
    def test_verified_points_and_pin_order(self):
        metadata = HERE / '剩余按键检查点-R4.json'
        self.assertTrue(metadata.is_file(), 'Remaining-button map has not been generated')
        r = json.loads(metadata.read_text(encoding='utf-8'))
        self.assertEqual(r['pads']['U1']['38']['net'], 'KEY1')
        self.assertEqual(r['pads']['U1']['42']['net'], 'LEFT5')
        self.assertEqual(r['pads']['SW1']['c']['net'], 'KEY1')
        self.assertEqual(r['pads']['SW1']['d']['net'], 'KEY1')
        self.assertEqual(r['pads']['SW29']['1']['net'], 'LEFT5')
        self.assertEqual(r['pads']['SW29']['2']['net'], 'LEFT5')
        self.assertEqual(r['left_row_top_to_bottom'][1], '38')
        self.assertEqual(r['left_row_top_to_bottom'][5], '42')
        self.assertLess(max(r['independent_header_pixel_errors']), 2.0)
        for name in r['outputs']:
            data = (HERE / name).read_bytes()
            self.assertTrue(data.startswith(b'\x89PNG\r\n\x1a\n'), name)


if __name__ == '__main__':
    unittest.main()

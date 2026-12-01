"""Host-only validation of the right-X measurement diagram."""
import json
from pathlib import Path
import unittest
HERE = Path(__file__).resolve().parent
class RightXMarks(unittest.TestCase):
    def test_signal_segments_and_orientation(self):
        path = HERE / '右摇杆X检查点-R4.json'
        self.assertTrue(path.is_file(), 'Right-X map has not been generated')
        r = json.loads(path.read_text(encoding='utf-8'))
        p = r['pads']
        self.assertEqual(p['U1']['13']['net'], 'ADC2_X')
        self.assertEqual(p['R3']['2']['net'], 'ADC2_X')
        self.assertEqual(p['R3']['1']['net'], p['SW2']['2']['net'])
        self.assertGreater(p['R3']['1']['y_mm'], p['R3']['2']['y_mm'])
        self.assertEqual(r['right_row_bottom_to_top'][0], '13')
        self.assertEqual(r['series_resistance_ohm'], 1000)
        self.assertTrue((HERE / r['output']).read_bytes().startswith(b'\x89PNG\r\n\x1a\n'))
if __name__ == '__main__':
    unittest.main()

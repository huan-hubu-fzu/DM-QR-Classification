"""Synthetic algorithm regressions; does not claim real-camera accuracy."""
import unittest
from qr_reference import locate


def fixture(centers=((24, 24), (80, 24), (24, 80)), dark=20, light=235):
    frame = [[light]*128 for _ in range(128)]
    for ox, oy in centers:
        for y in range(21):
            for x in range(21):
                u, v = x//3, y//3
                if u in (0, 6) or v in (0, 6) or (2 <= u <= 4 and 2 <= v <= 4):
                    frame[oy+y][ox+x] = dark
    return frame


class QRRules(unittest.TestCase):
    def test_three_finders(self):
        self.assertEqual(locate(fixture())['box'], (22, 22, 102, 102))

    def test_dark(self):
        self.assertIsNotNone(locate(fixture(dark=18, light=58)))

    def test_rotation(self):
        image = fixture()
        self.assertIsNotNone(locate([list(row) for row in zip(*image[::-1])]))

    def test_blank(self):
        self.assertIsNone(locate([[150]*128 for _ in range(128)]))

    def test_single_finder(self):
        self.assertIsNone(locate(fixture(centers=((24, 24),))))

    def test_stripes(self):
        self.assertIsNone(locate([[20 if x % 8 < 4 else 235 for x in range(128)] for _ in range(128)]))

    def test_collinear_finders(self):
        self.assertIsNone(locate(fixture(centers=((8, 24), (48, 24), (88, 24)))))


if __name__ == '__main__':
    unittest.main(verbosity=2)

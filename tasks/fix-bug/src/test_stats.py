import unittest

from stats import moving_average, percentile


class MovingAverage(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(moving_average([1, 2, 3, 4, 5], 2), [1.5, 2.5, 3.5, 4.5])

    def test_window_equals_length(self):
        self.assertEqual(moving_average([2, 4, 6], 3), [4.0])

    def test_window_too_big(self):
        self.assertEqual(moving_average([1, 2], 3), [])


class Percentile(unittest.TestCase):
    def test_median_odd(self):
        self.assertEqual(percentile([3, 1, 2], 50), 2)

    def test_p90(self):
        self.assertEqual(percentile(list(range(1, 11)), 90), 9)

    def test_p100(self):
        self.assertEqual(percentile([5, 1, 9], 100), 9)

    def test_p10(self):
        self.assertEqual(percentile(list(range(1, 11)), 10), 1)


if __name__ == "__main__":
    unittest.main()

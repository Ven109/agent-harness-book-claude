import unittest

from cart import total


class TestTotal(unittest.TestCase):
    def test_no_discount(self):
        self.assertEqual(total([20, 30]), 50)

    def test_ten_percent(self):
        self.assertEqual(total([20, 30], 10), 45)

    def test_empty_cart(self):
        self.assertEqual(total([], 10), 0)

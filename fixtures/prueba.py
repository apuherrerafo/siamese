import unittest
from saldo import saldo


class Saldo(unittest.TestCase):
    def test_saldos(self):
        for original, cargo, final in [(70, 20, 50), (70, 70, 0), (20, 70, -50),
                                       (2**60 + 1, 1, 2**60),
                                       (2**60 + 1, 2**60, 1),
                                       (2**60 + 2, 1, 2**60 + 1)]:
            with self.subTest(original=original, cargo=cargo):
                self.assertEqual(saldo(original, cargo), final)
                self.assertIs(type(saldo(original, cargo)), int)


if __name__ == "__main__":
    unittest.main()

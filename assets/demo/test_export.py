import unittest
from exporter import render


class TestExport(unittest.TestCase):
    def test_csv(self):
        self.assertEqual(render([["月报", 42]]), "月报,42\r\n")

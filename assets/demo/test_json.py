import json
import unittest
from json_writer import render


class TestJson(unittest.TestCase):
    def test_unicode(self):
        rows = [["月报", 42]]
        text = render(rows)
        self.assertIn("月报", text)
        self.assertEqual(json.loads(text), rows)

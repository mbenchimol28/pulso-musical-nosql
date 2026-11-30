from base64 import b64decode
import json
import re
import unittest
import zlib

from analytics.bi_data import COLUMNS, event
from analytics.powerbi import config, m_expression


class NativeReportTests(unittest.TestCase):
    def test_embedded_snapshot_retains_types_and_utf8(self):
        rows = []
        event(rows, "Escuta", at="2026-06-05T01:30:00Z", ConteudoID="id-1", Titulo="Canção", NaBiblioteca=1)
        expr = "\n".join(m_expression(rows, COLUMNS))
        blocks = re.findall(r'"([A-Za-z0-9+/=]+)"', expr.split("}),", 1)[0])
        decoded = json.loads(zlib.decompress(b64decode("".join(blocks)), wbits=-15))
        self.assertEqual(decoded, [[row[name] for name in COLUMNS] for row in rows])
        self.assertEqual(rows[0]["Data"], "2026-06-04")
        self.assertEqual(rows[0]["Hora"], 22)

    def test_measure_and_column_names_are_distinct_in_all_variants(self):
        columns = {key.casefold() for key in COLUMNS}
        for theme in ("music", "video"):
            for mode in ("demo", "takeout"):
                spec = config({"theme": theme, "mode": mode})
                self.assertTrue(columns.isdisjoint(name.casefold() for name in spec["metrics"]))
                self.assertEqual(len(spec["cards"]), 5)
                self.assertEqual(set(spec["cards"]) - spec["metrics"].keys(), set())

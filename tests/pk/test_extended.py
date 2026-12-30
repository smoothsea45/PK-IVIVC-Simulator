import math
import unittest
from copy import deepcopy

from src.pk import analyze
from src.pk.extended import analyze_extended

AUC = "auc_first_last_ng_h_ml"
LAST = "auc_last_ng_h_ml"
MOMENT = "aumc_last_ng_h2_ml"


def curve(pairs):
    return [
        dict(profile_id="SYN", time_h=t, concentration_ng_ml=c,
             status="observed" if c is not None else "blq")
        for t, c in pairs
    ]


class ExtendedNCA(unittest.TestCase):
    def assert_close(self, actual, expected):
        self.assertTrue(math.isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-12),
                        (actual, expected))

    def test_linear_legacy_and_moment(self):
        rows = curve([(0, 0), (1, 4), (3, 2)])
        original = deepcopy(rows)
        ext = analyze_extended(iter(rows))
        self.assertEqual(ext["metrics"][AUC], analyze(rows)["metrics"][AUC])
        self.assertEqual(ext["metrics"][LAST], 8)
        self.assertEqual(ext["metrics"][MOMENT], 12)
        self.assertEqual(rows, original)

    def test_log_exponential_area_moment_partial(self):
        rows = curve([(0, 8), (2, 2)])
        k = math.log(2)
        result = analyze_extended(rows, "log", partial_auc=[(0.5, 1.5)])
        m = result["metrics"]
        self.assert_close(m[LAST], 6 / k)
        self.assert_close(m[MOMENT], 6 / k**2 - 4 / k)
        self.assert_close(m["partial_auc_1_ng_h_ml"], (8 * math.exp(-k * .5)
                                                       - 8 * math.exp(-k * 1.5)) / k)

    def test_rising_log_and_linear_up(self):
        rows = curve([(0, 2), (2, 8)])
        self.assert_close(analyze_extended(rows, "log")["metrics"][LAST], 6/math.log(2))
        self.assertEqual(analyze_extended(rows, "linear_up_log_down")["metrics"][LAST], 10)
        self.assert_close(analyze_extended(rows, "log")["metrics"][MOMENT],
                          16/math.log(2) - 6/math.log(2)**2)

    def test_zero_and_flat(self):
        rows = curve([(0, 0), (1, 4), (2, 4), (3, 0)])
        r = analyze_extended(rows, "log")
        self.assertEqual(r["metrics"][AUC], 8)
        self.assertEqual(r["metrics"][LAST], 6)
        self.assertEqual(r["metrics"]["tlast_h"], 2)
        self.assertEqual([d["row"] for d in r["settings"]["warning_details"]
                          if d["code"] == "LOG_ZERO_LINEAR"], [2, 4])

    def test_partial_linear_inside_segments(self):
        rows = curve([(0, 0), (2, 4), (4, 0)])
        r = analyze_extended(rows, partial_auc=[(1, 3), (0, 1), (3, 4)])
        self.assertEqual([r["metrics"][f"partial_auc_{i}_ng_h_ml"]
                          for i in (1, 2, 3)], [6, 1, 1])

    def test_no_extrapolation_or_invented_zero(self):
        r = analyze_extended(curve([(1, 4), (3, 2)]), partial_auc=[(0, 2), (2, 4)])
        self.assertEqual(r["metrics"][AUC], 6)
        self.assertIsNone(r["metrics"][LAST])
        self.assertEqual(r["settings"]["missing_reasons"][LAST], "DOSE_TIME_NOT_OBSERVED")
        for i in (1, 2):
            self.assertIsNone(r["metrics"][f"partial_auc_{i}_ng_h_ml"])

    def test_blq_position_explicit_and_row_lloq_precedence(self):
        rows = curve([(0, None), (1, 4), (2, None), (3, 2), (4, None)])
        rows[2]["lloq_ng_ml"] = 2
        original = deepcopy(rows)
        r = analyze_extended(rows, blq_before="zero", blq_between="half_lloq",
                             blq_after="zero", lloq_ng_ml=8)
        self.assertEqual(r["metrics"][AUC], 7)
        self.assertEqual(r["metrics"][LAST], 6)
        self.assertEqual(r["metrics"]["cmax_ng_ml"], 4)
        self.assertEqual([x["concentration_ng_ml"] for x in
                          r["settings"]["blq_substitutions"]], [0, 1, 0])
        self.assertEqual(original, rows)

    def test_trailing_blq_does_not_invalidate_last(self):
        r = analyze_extended(curve([(0, 0), (1, 4), (2, None)]))
        self.assertIsNone(r["metrics"][AUC])
        self.assertEqual(r["metrics"][LAST], 2)

    def test_missing_never_crossed(self):
        rows = curve([(0, 0), (1, 4), (2, None), (3, 2), (4, 1)])
        rows[2]["status"] = "missing"
        r = analyze_extended(rows, blq_between="zero", partial_auc=[(0, 1), (1, 3), (3, 4)])
        self.assertIsNone(r["metrics"][LAST])
        self.assertEqual([r["metrics"][f"partial_auc_{i}_ng_h_ml"]
                          for i in (1, 2, 3)], [2, None, 1.5])

    def test_lloq_required_and_no_positive(self):
        r = analyze_extended(curve([(0, None), (1, 2)]), blq_before="half_lloq")
        self.assertIsNone(r["metrics"][LAST])
        self.assertIn("LLOQ_REQUIRED", r["warnings"])
        r = analyze_extended(curve([(0, 0), (1, None)]), blq_after="zero")
        self.assertIsNone(r["metrics"][LAST])
        self.assertEqual(r["settings"]["blq_substitutions"], [])

    def test_near_equal_and_large_ratio(self):
        r = analyze_extended(curve([(0, 1), (2, 1+1e-12)]), "log")
        self.assert_close(r["metrics"][LAST], 2+1e-12)
        self.assert_close(r["metrics"][MOMENT], 2+4e-12/3)
        r = analyze_extended(curve([(0, 1e100), (1, 1e-100)]), "log")
        self.assert_close(r["metrics"][LAST], 1e100/(200*math.log(10)))
        self.assert_close(r["metrics"][MOMENT], 1e100/(200*math.log(10))**2)

    def test_reject_invalid_settings(self):
        rows = curve([(0, 0), (1, 1)])
        for kwargs in ({"method": "bad"}, {"partial_auc": [(2, 1)]},
                       {"blq_before": "bad"}, {"lloq_ng_ml": -1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                analyze_extended(rows, **kwargs)


if __name__ == "__main__":
    unittest.main()

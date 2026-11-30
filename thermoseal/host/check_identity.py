import unittest
from identity import eer, evaluate


class IdentityChecks(unittest.TestCase):
    def setUp(self):
        self.rows = []
        def append(sensor, session, split, baseline, quality="valid"):
            self.rows.append(dict(sensor=sensor, session=session, split=split, quality=quality,
                                  origin="synthetic", run_id=str(len(self.rows)), condition="room",
                                  baseline_ohm=baseline, gain_ohm_per_mw=100, tau_s=5))
        for unit, base in (("N01", 10000), ("N02", 11000)):
            append(unit, "enrollment-A", "enroll", base)
            append(unit, "enrollment-B", "enroll", base + 2)
            append(unit, "held-out-C", "test", base)
        append("N01", "held-out-C", "test", 0, quality="invalid")

    def test_counts_include_invalid_windows(self):
        result = evaluate(self.rows, 3, (5, 1, 1))
        c = result["conditions"]["room"]
        self.assertEqual((c["genuine"], c["impostor"]), (3, 3))
        self.assertEqual((c["false_accept"], c["false_reject"], c["invalid_windows"]), (0, 1, 1))
        self.assertEqual(c["frr"], 1/3)

    def test_rejects_split_leakage(self):
        self.rows[-1]["session"] = "enrollment-A"
        with self.assertRaisesRegex(ValueError, "both sides"):
            evaluate(self.rows, 3, (5, 1, 1))

    def test_rejects_mixed_origin(self):
        self.rows[-1]["origin"] = "board"
        with self.assertRaisesRegex(ValueError, "one origin"):
            evaluate(self.rows, 3, (5, 1, 1))

    def test_eer_ties_and_missing_crossing(self):
        self.assertEqual(eer([2], [2]), 0.5)
        self.assertEqual(eer([1], [5]), 0.0)
        self.assertIsNone(eer([float("inf")], [float("inf")]))


if __name__ == "__main__":
    unittest.main()

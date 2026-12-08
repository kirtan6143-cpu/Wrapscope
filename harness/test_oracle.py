import unittest

from harness.oracle import expected_read64, expected_timeout, verdict


def timer(width=32, direction="up", origin=0, timeout=500, step=1, budget=100000):
    return dict(width_bits=width, direction=direction, origin=origin,
                timeout=timeout, poll_step=step, max_ticks=budget)


def result(status, ticks):
    return {"status": status, "fired_after": ticks}


class OracleTests(unittest.TestCase):
    def test_reference_examples(self):
        e1 = timer(origin=0xFFFFFF00)
        e6 = timer(origin=5, budget=400)
        e13 = dict(origin64=0xFFFFFFFF, inject=True)
        for name, case, status, ticks in [
            ("E1", e1, "FIRED", 500),
            ("E2", e1 | {"poll_step": 3}, "FIRED", 501),
            ("E3", timer(timeout=0, budget=10), "FIRED", 0),
            ("E4", timer(16, timeout=65535), "FIRED", 65535),
            ("E5", timer(16, timeout=65535, step=2, budget=200000), "OUT_OF_CONTRACT", None),
            ("E6", e6, "HANG", None),
            ("E7", timer(24, "down", 10, 100, 7, 1000), "FIRED", 105),
        ]:
            with self.subTest(name=name):
                self.assertEqual(expected_timeout(case), result(status, ticks))
        for name, case, status, ticks, want in [
            ("E8", e1, "FIRED", 0, "FAIL_EARLY"),
            ("E9", e1, "FIRED", 501, "FAIL_LATE"),
            ("E10", e1, "HANG", 100000, "FAIL_HANG"),
            ("E11", e6, "HANG", 400, "PASS"),
            ("E12", e6, "FIRED", 3, "FAIL_EARLY"),
        ]:
            with self.subTest(name=name):
                self.assertEqual(verdict("timeout", case, result(status, ticks)), want)
        self.assertEqual(expected_read64(e13), {"allowed": [0xFFFFFFFF, 1 << 32]}, "E13")
        self.assertEqual(verdict("read64", e13, {"value": 0}), "FAIL_TORN", "E14")
        top = (1 << 64) - 1
        self.assertEqual(expected_read64(dict(origin64=top, inject=True)), {"allowed": [0, top]}, "E15")
        with self.assertRaises(ValueError, msg="E16"):
            expected_timeout(timer(16, timeout=70000, budget=10))

    def test_origin_and_direction_independence(self):
        for width in (16, 24, 32):
            p = 1 << width
            origins = {0, 1, p-1, p-2, p//2} | {i*p//97 for i in range(97)}
            for timeout, step, budget, want in [
                (0, 7, 0, result("FIRED", 0)),
                (10, 3, 12, result("FIRED", 12)),
                (10, 3, 11, result("HANG", None)),
                (p-1, 2, 0, result("OUT_OF_CONTRACT", None)),
            ]:
                for origin in origins:
                    for direction in ("up", "down"):
                        case = timer(width, direction, origin, timeout, step, budget)
                        self.assertEqual(expected_timeout(case), want, case)

    def test_boundaries(self):
        for timeout, step, budget, status, ticks in [
            (65535, 1, 65535, "FIRED", 65535),          # F = P-1
            (65535, 2, 0, "OUT_OF_CONTRACT", None),     # F = P, over budget too
            (65535, 40000, 100000, "OUT_OF_CONTRACT", None),
            (9, 5, 10, "FIRED", 10),                   # F = budget
            (9, 5, 9, "HANG", None),                   # F = budget+1
        ]:
            case = timer(16, timeout=timeout, step=step, budget=budget)
            self.assertEqual(expected_timeout(case), result(status, ticks), case)

    def test_verdict_edges(self):
        self.assertEqual(verdict("timeout", timer(), result("FIRED", 500)), "PASS")
        case = timer(16, timeout=65535, step=2)
        for observed in (result("FIRED", 0), result("HANG", 0), {}):
            self.assertEqual(verdict("timeout", case, observed), "OUT_OF_CONTRACT")

    def test_read64_boundaries(self):
        top = (1 << 64) - 1
        for origin, after in [(0, [0, 1]), (0xFFFFFFFF, [0xFFFFFFFF, 1 << 32]), (top, [0, top])]:
            for inject, values in [(False, [origin]), (True, after)]:
                case = dict(origin64=origin, inject=inject)
                self.assertEqual(expected_read64(case), {"allowed": values})
                for value in values:
                    self.assertEqual(verdict("read64", case, {"value": value}), "PASS")
                self.assertEqual(verdict("read64", case, {"value": 42}), "FAIL_TORN")

    def test_bad_cases(self):
        for function, case, fields in [
            (expected_timeout, timer(16), {
                "width_bits": [8, True, 16.0], "direction": [1, "UP"],
                "origin": [-1, 65536, False, 0.0], "timeout": [-1, 65536, True, 1.0],
                "poll_step": [0, 65536, True, 1.0], "max_ticks": [-1, 1 << 31, False, 1.0],
            }),
            (expected_read64, dict(origin64=0, inject=False), {
                "origin64": [-1, 1 << 64, True, 1.0], "inject": [0, 1, None, "True"],
            }),
        ]:
            for bad in [None, case | {"extra": 1}]:
                with self.assertRaises(ValueError):
                    function(bad)
            for key, values in fields.items():
                with self.assertRaises(ValueError):
                    function({k: v for k, v in case.items() if k != key})
                for value in values:
                    with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                        function(case | {key: value})

    def test_bad_observations_and_api(self):
        for api, case, observations in [
            ("timeout", timer(), [None, {}, result("BAD", 0), result("FIRED", True),
                                  result("HANG", 1.0), result("HANG", None)]),
            ("read64", dict(origin64=0, inject=False), [{}, {"value": False}, {"value": 0.0}]),
            ("other", {}, [{}]),
        ]:
            for observed in observations:
                with self.assertRaises(ValueError):
                    verdict(api, case, observed)


if __name__ == "__main__":
    unittest.main()

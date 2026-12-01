import datetime
import unittest

from ratelimit import DailyCap, SlidingWindowLimiter


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class LimiterTests(unittest.TestCase):
    def test_blocks_after_limit_then_recovers(self):
        clock = Clock()
        lim = SlidingWindowLimiter([(3, 60)], clock=clock)
        self.assertEqual([lim.check("a")[0] for _ in range(3)], [True] * 3)
        allowed, retry = lim.check("a")
        self.assertFalse(allowed)
        self.assertTrue(1 <= retry <= 60)
        clock.now += 61
        self.assertTrue(lim.check("a")[0])

    def test_keys_are_independent(self):
        lim = SlidingWindowLimiter([(1, 60)], clock=Clock())
        self.assertTrue(lim.check("a")[0])
        self.assertFalse(lim.check("a")[0])
        self.assertTrue(lim.check("b")[0])

    def test_longest_rule_applies(self):
        clock = Clock()
        lim = SlidingWindowLimiter([(5, 60), (6, 3600)], clock=clock)
        for _ in range(5):
            self.assertTrue(lim.check("a")[0])
            clock.now += 15           # 5 calls spread over 75 s: per-minute OK
        clock.now += 600
        self.assertTrue(lim.check("a")[0])       # 6th within the hour
        self.assertFalse(lim.check("a")[0])      # 7th blocked by hourly rule

    def test_denied_calls_are_not_counted(self):
        clock = Clock()
        lim = SlidingWindowLimiter([(1, 60)], clock=clock)
        lim.check("a")
        for _ in range(20):
            lim.check("a")
        clock.now += 61
        self.assertTrue(lim.check("a")[0])

    def test_table_size_is_bounded(self):
        clock = Clock()
        lim = SlidingWindowLimiter([(1, 60)], max_keys=10, clock=clock)
        for i in range(100):
            clock.now += 0.01
            lim.check("k%d" % i)
        self.assertLessEqual(len(lim._hits), 11)


class DailyCapTests(unittest.TestCase):
    def test_cap_resets_each_day(self):
        day = [datetime.date(2026, 11, 29)]
        cap = DailyCap(2, today=lambda: day[0])
        self.assertEqual([cap.take() for _ in range(3)], [True, True, False])
        day[0] = datetime.date(2026, 11, 30)
        self.assertTrue(cap.take())


if __name__ == "__main__":
    unittest.main()

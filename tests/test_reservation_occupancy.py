"""Correctness tests for sweep-line reservation occupancy calculations."""
import random
import unittest
from datetime import datetime, timedelta, timezone

from wifiyar.services.reservations import _usage_by_slots, _used_at


class TestReservationOccupancySweep(unittest.TestCase):
    def test_adjacent_and_overlapping_intervals_use_start_inclusive_end_exclusive_rules(self):
        base = datetime(2026, 12, 20, tzinfo=timezone.utc)
        rows = [
            (base, base + timedelta(minutes=15), 2),
            (base + timedelta(minutes=15), base + timedelta(minutes=30), 3),
            (base + timedelta(minutes=10), base + timedelta(minutes=30), 4),
            (base + timedelta(minutes=30), base + timedelta(minutes=45), 5),
        ]
        instants = [base + timedelta(minutes=m) for m in (0, 10, 15, 29, 30, 45)]
        self.assertEqual(_usage_by_slots(rows, instants), [2, 6, 7, 7, 5, 0])

    def test_randomized_results_match_reference_scan(self):
        rng = random.Random(20261220)
        base = datetime(2026, 12, 20, tzinfo=timezone.utc)
        rows = []
        for _ in range(750):
            start = base + timedelta(minutes=rng.randint(-90, 720))
            end = start + timedelta(minutes=rng.randint(1, 240))
            rows.append((start, end, rng.randint(1, 12)))
        instants = [base + timedelta(minutes=5 * i) for i in range(145)]
        expected = [
            sum(people for start, end, people in rows if start <= instant < end)
            for instant in instants
        ]
        self.assertEqual(_usage_by_slots(rows, instants), expected)

    def test_instants_in_any_order_keep_the_callers_order(self):
        rnd = random.Random(11)
        base = datetime(2026, 12, 20, tzinfo=timezone.utc)
        for _ in range(500):
            rows = []
            for _ in range(rnd.randint(0, 10)):
                start = base + timedelta(minutes=15 * rnd.randint(0, 20))
                rows.append((start, start + timedelta(minutes=15 * rnd.randint(0, 6)), rnd.randint(0, 4)))
            instants = [base + timedelta(minutes=15 * rnd.randint(-2, 26)) for _ in range(rnd.randint(0, 15))]
            self.assertEqual(_usage_by_slots(rows, instants), [_used_at(rows, t) for t in instants])

    def test_empty_rows_and_empty_instants(self):
        base = datetime(2026, 12, 20, tzinfo=timezone.utc)
        instants = [base, base + timedelta(minutes=15)]
        self.assertEqual(_usage_by_slots([], instants), [0, 0])
        self.assertEqual(_usage_by_slots([(base, base + timedelta(minutes=15), 1)], []), [])

    def test_zero_length_interval_never_occupies_a_slot(self):
        base = datetime(2026, 12, 20, tzinfo=timezone.utc)
        rows = [(base, base, 9), (base, base + timedelta(minutes=15), 2)]
        self.assertEqual(_usage_by_slots(rows, [base, base + timedelta(minutes=15)]), [2, 0])


if __name__ == "__main__":
    unittest.main()

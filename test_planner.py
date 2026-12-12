"""Tests for the fleet maintenance planner. Standard library only.

Run with:  python3 -m unittest -v
"""

import datetime as dt
import unittest

import planner

D = dt.date


def vehicle(vehicle_id="V1", interval=10000, since=None):
    return planner.Vehicle(vehicle_id, "Test unit", interval, since)


def event(date, kind, km, cost=0.0, vehicle_id="V1"):
    return planner.ServiceEvent(vehicle_id, date, kind, km, cost)


class OilIntervalTests(unittest.TestCase):
    def test_tire_change_does_not_reset_the_oil_interval(self):
        events = [
            event(D(2026, 1, 5), planner.OIL_CHANGE, 50000, 500),
            event(D(2026, 2, 10), planner.TIRE_CHANGE, 58000, 1800),
        ]

        status = planner.oil_status(vehicle(interval=10000), events)

        self.assertEqual(planner.OIL_CHANGE, status.last_event.service_type)
        self.assertEqual(60000, status.next_due_km)
        self.assertEqual(2000, status.remaining_km)
        self.assertEqual(planner.OK, status.status)

    def test_overdue_vehicle_is_due(self):
        events = [
            event(D(2026, 1, 5), planner.OIL_CHANGE, 50000, 500),
            event(D(2026, 2, 10), planner.TIRE_CHANGE, 61500, 1800),
        ]

        status = planner.oil_status(vehicle(interval=10000), events)

        self.assertEqual(planner.DUE, status.status)
        self.assertEqual(-1500, status.remaining_km)


class ReviewFlagTests(unittest.TestCase):
    def test_missing_interval_is_flagged_instead_of_given_a_due_figure(self):
        events = [event(D(2026, 1, 5), planner.OIL_CHANGE, 50000, 500)]

        status = planner.oil_status(vehicle(interval=None), events)

        self.assertEqual(planner.REVIEW, status.status)
        self.assertIsNone(status.next_due_km)
        self.assertIsNone(status.remaining_km)

    def test_missing_odometer_on_the_last_oil_change_is_flagged(self):
        events = [
            event(D(2026, 1, 5), planner.OIL_CHANGE, None, 500),
            event(D(2026, 2, 10), planner.TIRE_CHANGE, 58000, 1800),
        ]

        status = planner.oil_status(vehicle(interval=10000), events)

        self.assertEqual(planner.REVIEW, status.status)
        self.assertIsNone(status.next_due_km)

    def test_vehicle_with_no_oil_change_is_flagged(self):
        events = [event(D(2026, 2, 10), planner.TIRE_CHANGE, 58000, 1800)]

        status = planner.oil_status(vehicle(interval=10000), events)

        self.assertEqual(planner.REVIEW, status.status)
        self.assertIsNone(status.last_event)


class MonthlyCostTests(unittest.TestCase):
    def test_mid_period_rate_change_splits_the_days(self):
        rates = [
            planner.Rate("V1", D(2026, 1, 1), 10.0),
            planner.Rate("V1", D(2026, 3, 15), 12.0),
        ]

        line = planner.monthly_cost(vehicle(), [], rates, 2026, 3)

        self.assertEqual(2, len(line.segments))
        first, second = line.segments
        self.assertEqual((D(2026, 3, 1), D(2026, 3, 14), 14, 10.0, 140.0), first)
        self.assertEqual((D(2026, 3, 15), D(2026, 3, 31), 17, 12.0, 204.0), second)
        self.assertEqual(344.0, line.rate_total)
        self.assertEqual(344.0, line.total)

    def test_service_costs_add_to_the_rate_days(self):
        rates = [planner.Rate("V1", D(2026, 1, 1), 10.0)]
        events = [
            event(D(2026, 3, 4), planner.OIL_CHANGE, 50000, 540),
            event(D(2026, 4, 4), planner.OIL_CHANGE, 60000, 999),
        ]

        line = planner.monthly_cost(vehicle(), events, rates, 2026, 3)

        self.assertEqual(1, line.service_count)
        self.assertEqual(540.0, line.service_total)
        self.assertEqual(850.0, line.total)  # 31 days x 10.00 + 540.00

    def test_days_before_a_rate_is_on_file_are_counted_as_unknown(self):
        rates = [planner.Rate("V1", D(2026, 3, 10), 10.0)]

        line = planner.monthly_cost(vehicle(), [], rates, 2026, 3)

        self.assertEqual(9, line.unknown_days)
        self.assertEqual(220.0, line.rate_total)  # 22 days x 10.00


class SampleDataTests(unittest.TestCase):
    def test_sample_files_load_and_every_vehicle_gets_a_status(self):
        from pathlib import Path

        here = Path(__file__).resolve().parent
        vehicles = planner.load_vehicles(here / "vehicles.csv")
        events = planner.load_events(here / "maintenance_log.csv")
        rates = planner.load_rates(here / "rates.csv")

        self.assertTrue(vehicles)
        statuses = [planner.oil_status(v, events) for v in vehicles.values()]
        self.assertEqual(len(vehicles), len(statuses))
        self.assertTrue(any(s.status == planner.REVIEW for s in statuses))
        self.assertTrue(any(s.status == planner.DUE for s in statuses))
        self.assertTrue(planner.monthly_cost(vehicles["DEMO-01"], events, rates, 2026, 3).segments)


if __name__ == "__main__":
    unittest.main()

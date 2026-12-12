#!/usr/bin/env python3
"""Fleet maintenance planner: a small demo built on invented data.

Four rules from day-to-day fleet maintenance work are implemented here:

1. Next oil change due = odometer of the last oil change + that vehicle's own
   fixed oil interval. No fleet-wide average, no "km per month" estimate.
2. Oil changes and tire changes are separate operations. A tire change never
   resets the oil interval, however recent it is.
3. A vehicle with a missing odometer reading, a missing interval, or no oil
   change on record is flagged for review instead of getting a due figure.
4. A monthly cost split counts the days before and after a mid-period rate
   change separately, so the month is never priced at one rate.

Standard library only.
"""

from __future__ import annotations

import argparse
import calendar
import csv
import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

OIL_CHANGE = "oil_change"
TIRE_CHANGE = "tire_change"

OK = "ok"
DUE = "due"
REVIEW = "needs review"


# --------------------------------------------------------------------------
# Records
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Vehicle:
    vehicle_id: str
    name: str
    oil_interval_km: int | None
    in_service_since: dt.date | None


@dataclass(frozen=True)
class ServiceEvent:
    vehicle_id: str
    date: dt.date
    service_type: str
    odometer_km: int | None
    cost: float
    note: str = ""


@dataclass(frozen=True)
class Rate:
    vehicle_id: str
    effective_from: dt.date
    daily_rate: float


@dataclass
class OilStatus:
    vehicle: Vehicle
    status: str
    last_event: ServiceEvent | None = None
    next_due_km: int | None = None
    remaining_km: int | None = None
    reason: str = ""


@dataclass
class CostLine:
    vehicle_id: str
    segments: list[tuple[dt.date, dt.date, int, float, float]] = field(default_factory=list)
    unknown_days: int = 0
    service_count: int = 0
    service_total: float = 0.0

    @property
    def rate_total(self) -> float:
        return round(sum(segment[4] for segment in self.segments), 2)

    @property
    def total(self) -> float:
        return round(self.rate_total + self.service_total, 2)


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------


def _parse_date(value: str, where: str) -> dt.date:
    text = (value or "").strip()
    if not text:
        raise ValueError(f"{where}: missing date")
    try:
        return dt.date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"{where}: bad date {text!r}, expected YYYY-MM-DD") from exc


def _parse_optional_date(value: str, where: str) -> dt.date | None:
    return _parse_date(value, where) if (value or "").strip() else None


def _parse_optional_int(value: str, where: str) -> int | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError as exc:
        raise ValueError(f"{where}: expected a whole number, got {text!r}") from exc


def _parse_optional_float(value: str, where: str) -> float:
    text = (value or "").strip()
    if not text:
        return 0.0
    try:
        return float(text)
    except ValueError as exc:
        raise ValueError(f"{where}: expected a number, got {text!r}") from exc


def load_vehicles(path: str | Path) -> dict[str, Vehicle]:
    vehicles: dict[str, Vehicle] = {}
    with open(path, newline="", encoding="utf-8") as handle:
        for lineno, row in enumerate(csv.DictReader(handle), start=2):
            where = f"{path}:{lineno}"
            vehicle = Vehicle(
                vehicle_id=(row.get("vehicle_id") or "").strip(),
                name=(row.get("name") or "").strip(),
                oil_interval_km=_parse_optional_int(row.get("oil_interval_km", ""), where),
                in_service_since=_parse_optional_date(row.get("in_service_since", ""), where),
            )
            if not vehicle.vehicle_id:
                raise ValueError(f"{where}: missing vehicle_id")
            vehicles[vehicle.vehicle_id] = vehicle
    return vehicles


def load_events(path: str | Path) -> list[ServiceEvent]:
    events: list[ServiceEvent] = []
    with open(path, newline="", encoding="utf-8") as handle:
        for lineno, row in enumerate(csv.DictReader(handle), start=2):
            where = f"{path}:{lineno}"
            events.append(
                ServiceEvent(
                    vehicle_id=(row.get("vehicle_id") or "").strip(),
                    date=_parse_date(row.get("date", ""), where),
                    service_type=(row.get("service_type") or "").strip().lower(),
                    odometer_km=_parse_optional_int(row.get("odometer_km", ""), where),
                    cost=_parse_optional_float(row.get("cost", ""), where),
                    note=(row.get("note") or "").strip(),
                )
            )
    return events


def load_rates(path: str | Path) -> list[Rate]:
    rates: list[Rate] = []
    with open(path, newline="", encoding="utf-8") as handle:
        for lineno, row in enumerate(csv.DictReader(handle), start=2):
            where = f"{path}:{lineno}"
            rates.append(
                Rate(
                    vehicle_id=(row.get("vehicle_id") or "").strip(),
                    effective_from=_parse_date(row.get("effective_from", ""), where),
                    daily_rate=_parse_optional_float(row.get("daily_rate", ""), where),
                )
            )
    return rates


# --------------------------------------------------------------------------
# Rules 1 and 2: fixed interval per vehicle, oil changes only
# --------------------------------------------------------------------------


def last_oil_change(events: list[ServiceEvent], vehicle_id: str) -> ServiceEvent | None:
    """The most recent oil change for one vehicle. Tire changes are ignored."""
    oil_changes = [
        event
        for event in events
        if event.vehicle_id == vehicle_id and event.service_type == OIL_CHANGE
    ]
    if not oil_changes:
        return None
    return max(
        oil_changes,
        key=lambda event: (event.date, event.odometer_km if event.odometer_km is not None else -1),
    )


def latest_odometer(events: list[ServiceEvent], vehicle_id: str) -> int | None:
    readings = [
        event
        for event in events
        if event.vehicle_id == vehicle_id and event.odometer_km is not None
    ]
    if not readings:
        return None
    return max(readings, key=lambda event: (event.date, event.odometer_km)).odometer_km


def oil_status(vehicle: Vehicle, events: list[ServiceEvent]) -> OilStatus:
    """Due = last oil change odometer + this vehicle's fixed interval."""
    last = last_oil_change(events, vehicle.vehicle_id)

    # Rule 3: no interval, no due figure.
    if vehicle.oil_interval_km is None:
        return OilStatus(vehicle, REVIEW, last, reason="no oil interval recorded for this vehicle")
    if last is None:
        return OilStatus(vehicle, REVIEW, None, reason="no oil change on record")
    if last.odometer_km is None:
        return OilStatus(
            vehicle,
            REVIEW,
            last,
            reason=f"oil change on {last.date.isoformat()} has no odometer reading",
        )

    current = latest_odometer(events, vehicle.vehicle_id)
    if current is None:
        return OilStatus(vehicle, REVIEW, last, reason="no odometer reading on record")

    next_due = last.odometer_km + vehicle.oil_interval_km
    if current < last.odometer_km:
        return OilStatus(
            vehicle,
            REVIEW,
            last,
            next_due_km=next_due,
            reason="latest odometer is lower than the last oil change reading",
        )

    remaining = next_due - current
    return OilStatus(
        vehicle,
        DUE if remaining <= 0 else OK,
        last,
        next_due_km=next_due,
        remaining_km=remaining,
    )


# --------------------------------------------------------------------------
# Rule 4: monthly cost with a mid-period rate change
# --------------------------------------------------------------------------


def rate_for_day(rates: list[Rate], vehicle_id: str, day: dt.date) -> float | None:
    applicable = [
        rate for rate in rates if rate.vehicle_id == vehicle_id and rate.effective_from <= day
    ]
    if not applicable:
        return None
    return max(applicable, key=lambda rate: rate.effective_from).daily_rate


def monthly_cost(
    vehicle: Vehicle,
    events: list[ServiceEvent],
    rates: list[Rate],
    year: int,
    month: int,
) -> CostLine:
    """Daily-rate days are grouped per rate, so a mid-month change is split."""
    last_day = calendar.monthrange(year, month)[1]
    days = [dt.date(year, month, day) for day in range(1, last_day + 1)]
    if vehicle.in_service_since is not None:
        days = [day for day in days if day >= vehicle.in_service_since]

    line = CostLine(vehicle_id=vehicle.vehicle_id)
    for day in days:
        rate = rate_for_day(rates, vehicle.vehicle_id, day)
        if rate is None:
            line.unknown_days += 1
            continue
        if (
            line.segments
            and line.segments[-1][3] == rate
            and line.segments[-1][1] == day - dt.timedelta(days=1)
        ):
            start, _, count, same_rate, amount = line.segments[-1]
            line.segments[-1] = (start, day, count + 1, same_rate, round(amount + rate, 2))
        else:
            line.segments.append((day, day, 1, rate, round(rate, 2)))

    in_month = [
        event
        for event in events
        if event.vehicle_id == vehicle.vehicle_id
        and event.date.year == year
        and event.date.month == month
    ]
    line.service_count = len(in_month)
    line.service_total = round(sum(event.cost for event in in_month), 2)
    return line


# --------------------------------------------------------------------------
# Reporting
# --------------------------------------------------------------------------


def print_schedule(vehicles: dict[str, Vehicle], events: list[ServiceEvent]) -> list[OilStatus]:
    statuses = [oil_status(vehicle, events) for vehicle in vehicles.values()]
    print("Oil change schedule (last oil change + that vehicle's fixed interval)")
    print(
        f"{'VEHICLE':<10} {'NAME':<12} {'LAST OIL':<11} {'AT KM':>8} "
        f"{'INTERVAL':>9} {'NEXT DUE':>9} {'LEFT':>8}  STATUS"
    )
    for status in statuses:
        last = status.last_event
        last_date = last.date.isoformat() if last else "-"
        last_km = str(last.odometer_km) if last and last.odometer_km is not None else "-"
        interval = (
            str(status.vehicle.oil_interval_km)
            if status.vehicle.oil_interval_km is not None
            else "-"
        )
        next_due = str(status.next_due_km) if status.next_due_km is not None else "-"
        left = str(status.remaining_km) if status.remaining_km is not None else "-"
        print(
            f"{status.vehicle.vehicle_id:<10} {status.vehicle.name:<12} {last_date:<11} "
            f"{last_km:>8} {interval:>9} {next_due:>9} {left:>8}  {status.status}"
        )

    flagged = [status for status in statuses if status.status == REVIEW]
    print()
    if flagged:
        print("Needs review (no due figure produced)")
        for status in flagged:
            print(f"  {status.vehicle.vehicle_id} ({status.vehicle.name}): {status.reason}")
    else:
        print("Needs review: nothing flagged")
    return statuses


def print_monthly_cost(
    vehicles: dict[str, Vehicle],
    events: list[ServiceEvent],
    rates: list[Rate],
    year: int,
    month: int,
) -> list[CostLine]:
    lines = [monthly_cost(vehicle, events, rates, year, month) for vehicle in vehicles.values()]
    print()
    print(f"Monthly cost {year:04d}-{month:02d} (daily rate + logged service costs)")
    fleet_rate = 0.0
    fleet_services = 0.0
    for line in lines:
        parts = []
        for start, end, days, rate, amount in line.segments:
            parts.append(f"{start.day:02d}-{end.day:02d} ({days}d) @ {rate:,.2f} = {amount:,.2f}")
        if line.unknown_days:
            parts.append(f"{line.unknown_days} day(s) with no rate on file")
        parts.append(f"services {line.service_count} = {line.service_total:,.2f}")
        print(f"  {line.vehicle_id:<10} " + " | ".join(parts) + f" | total {line.total:,.2f}")
        fleet_rate += line.rate_total
        fleet_services += line.service_total
    print(
        f"  Fleet total: {fleet_rate + fleet_services:,.2f} "
        f"(daily rates {fleet_rate:,.2f} + services {fleet_services:,.2f})"
    )
    return lines


def main(argv: list[str] | None = None) -> int:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Fleet maintenance planner (demo data only).")
    parser.add_argument("--vehicles", default=str(here / "vehicles.csv"))
    parser.add_argument("--log", default=str(here / "maintenance_log.csv"))
    parser.add_argument("--rates", default=str(here / "rates.csv"))
    parser.add_argument(
        "--month",
        default=None,
        help="Month for the cost split as YYYY-MM. Defaults to the latest month in the log.",
    )
    args = parser.parse_args(argv)

    vehicles = load_vehicles(args.vehicles)
    events = load_events(args.log)
    rates = load_rates(args.rates)

    print("Fleet maintenance planner - demo data, all figures invented")
    print(f"Vehicles: {len(vehicles)} | service events: {len(events)}")
    print()

    print_schedule(vehicles, events)

    if args.month:
        year_text, month_text = args.month.split("-")
        year, month = int(year_text), int(month_text)
    else:
        latest = max(event.date for event in events)
        year, month = latest.year, latest.month
    print_monthly_cost(vehicles, events, rates, year, month)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

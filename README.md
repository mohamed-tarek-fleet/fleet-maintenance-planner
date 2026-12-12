# Fleet Maintenance Planner (demo)

A small Python demo of the maintenance planning a fleet actually does every month: when each vehicle's next oil change is due, which vehicles cannot be scheduled because their records have a gap, and what the month cost.

**Every figure in this repo is invented.** Vehicle ids, odometers, dates, rates and workshop names were made up for the demo. Nothing here comes from a real fleet, a real supplier or a real workbook. All prices are in EGP and are not real prices.

## The four rules it implements

1. **Fixed interval per vehicle.** Next oil change due = odometer at the last oil change + that vehicle's own fixed interval. No fleet-wide average and no "km per month" estimate, because two vehicles on the same route can still be on different service intervals.
2. **Oil change and tire change are separate operations.** A tire change never resets the oil interval, however recent it is. The scheduler only ever reads `oil_change` rows to find the last oil service.
3. **Missing data is flagged, not guessed.** A vehicle with no interval on file, no oil change on record, no odometer reading on the last oil change, or a latest odometer lower than the last oil change reading is reported as `needs review` with a reason, and gets no due figure at all. A blank cell in the sheet never turns into a plausible looking number.
4. **A mid-period rate change is split.** The monthly cost counts the days at the old daily rate and the days at the new one separately, so a rate change on the 15th does not price the whole month at one rate.

## Files

| File | What it holds |
| --- | --- |
| `planner.py` | The planner. Reads the three CSVs, prints the schedule, the review flags and the monthly cost split. Standard library only. |
| `vehicles.csv` | Invented vehicles: `vehicle_id, name, oil_interval_km, in_service_since`. `oil_interval_km` is blank for one vehicle on purpose. |
| `maintenance_log.csv` | Invented service events: `vehicle_id, date, service_type, odometer_km, cost, note`. `service_type` is `oil_change` or `tire_change`. One row has a blank odometer on purpose. |
| `rates.csv` | Invented daily rates: `vehicle_id, effective_from, daily_rate`. A new row on a later date is a rate change from that day. |
| `test_planner.py` | Tests for the four rules, plus a check that the sample files load. |

## Run it

```bash
python3 planner.py --month 2026-03
```

`--month` takes `YYYY-MM`. Without it the script uses the latest month in the log. The CSV paths can be overridden with `--vehicles`, `--log` and `--rates`.

Output with the sample data:

```
Fleet maintenance planner - demo data, all figures invented
Vehicles: 6 | service events: 14

Oil change schedule (last oil change + that vehicle's fixed interval)
VEHICLE    NAME         LAST OIL       AT KM  INTERVAL  NEXT DUE     LEFT  STATUS
DEMO-01    Van A        2026-03-04     55900     10000     65900     5500  ok
DEMO-02    Van B        2026-01-20     40000     10000     50000     3000  ok
DEMO-03    Pickup C     2026-02-05     32000         -         -        -  needs review
DEMO-04    Truck D      2026-01-08     88000     15000    103000    -1500  due
DEMO-05    Van E        2026-02-14         -     10000         -        -  needs review
DEMO-06    Car F        -                  -     12000         -        -  needs review

Needs review (no due figure produced)
  DEMO-03 (Pickup C): no oil interval recorded for this vehicle
  DEMO-05 (Van E): oil change on 2026-02-14 has no odometer reading
  DEMO-06 (Car F): no oil change on record

Monthly cost 2026-03 (daily rate + logged service costs)
  DEMO-01    01-14 (14d) @ 12.00 = 168.00 | 15-31 (17d) @ 14.50 = 246.50 | services 1 = 540.00 | total 954.50
  DEMO-02    01-14 (14d) @ 12.00 = 168.00 | 15-31 (17d) @ 14.50 = 246.50 | services 1 = 1,850.00 | total 2,264.50
  DEMO-03    01-31 (31d) @ 9.50 = 294.50 | services 1 = 900.00 | total 1,194.50
  DEMO-04    01-14 (14d) @ 18.00 = 252.00 | 15-31 (17d) @ 19.75 = 335.75 | services 1 = 2,400.00 | total 2,987.75
  DEMO-05    01-31 (31d) @ 12.00 = 372.00 | services 1 = 950.00 | total 1,322.00
  DEMO-06    01-31 (31d) @ 7.25 = 224.75 | services 1 = 700.00 | total 924.75
  Fleet total: 9,648.00 (daily rates 2,308.00 + services 7,340.00)
```

What the sample data is there to show:

- `DEMO-01` had a tire change on 2026-02-20 at 53,100 km and another on 2026-04-02 at 60,400 km. Neither moved the oil interval: the clock still starts at the oil change of 2026-03-04 at 55,900 km, so the next oil change is due at 65,900 km.
- `DEMO-04` is past its due figure (103,000 km due, latest reading 104,500 km), so it comes out as `due` with a negative remaining distance instead of a hidden overdue vehicle.
- `DEMO-03`, `DEMO-05` and `DEMO-06` each miss one piece of data, so they are flagged with the exact reason and print no due figure.
- `DEMO-01`, `DEMO-02` and `DEMO-04` have a rate change on 2026-03-15, so March is printed as 14 days at the old rate plus 17 days at the new one.

## How the numbers are worked out

```
next_due_km   = odometer_at_last_oil_change + vehicle.oil_interval_km
remaining_km  = next_due_km - latest_odometer_reading
status        = "due" if remaining_km <= 0 else "ok"
              = "needs review" when any input above is missing or inconsistent
```

Monthly cost per vehicle:

```
daily part    = sum over days in the month of the rate in force on that day
service part  = sum of cost of every logged event in that month
total         = daily part + service part
```

Days before the first rate row on file are counted and reported as `N day(s) with no rate on file`, so a missing rate is visible instead of being charged at zero.

## Tests

```bash
python3 -m unittest -v
```

Nine tests, no dependencies beyond the standard library. They cover: a tire change not resetting the oil interval, an overdue vehicle, a missing interval, a missing odometer, a vehicle with no oil change, the mid-month rate split (14 days at one rate and 17 at the next), service costs adding to the daily part, days with no rate on file, and a load of the sample CSVs.

## Limits of the demo

- The daily rate stands in for a per-vehicle daily maintenance allowance. Real fleets price differently; the point here is the day-splitting, not the rate model.
- Only odometer-based oil intervals are covered. Date-based intervals, tire wear and per-workshop price lists are out of scope.
- The data is tiny on purpose. Add rows to the CSVs and the script picks them up; nothing is hard-coded.

## ملخص بالعربي

ده ديمو صغير بلغة بايثون لمتابعة صيانة الأسطول، وكل الأرقام واللوحات والأسعار فيه متخترعة وملهاش علاقة بأي شغل حقيقي.

الفكرة إنه بيعمل أربع حاجات: يحسب موعد تغيير الزيت الجاي بجمع عداد آخر تغيير زيت على المدة الثابتة بتاعة العربية نفسها (مش متوسط عام للأسطول)، ويفصل بين تغيير الزيت وتغيير الكاوتش فالكاوتش مابيصفرش عدّاد الزيت، ولو فيه قراءة عدّاد أو مدة ناقصة يعلّم العربية "محتاجة مراجعة" بدل ما يطلع رقم غلط، ويقسّم تكلفة الشهر على الأيام اللي قبل تغيير السعر واللي بعده كل واحدة لوحدها.

بيشتغل بالأمر `python3 planner.py --month 2026-03`، وبيقرأ ثلاث ملفات CSV: العربيات، سجل الصيانة، والأسعار اليومية. وفيه اختبارات بـ `python3 -m unittest -v` من غير أي مكتبات خارجية.

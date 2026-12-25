# SQL

Everything here is MySQL 8. `src/build_database.py` runs the files in order and saves each answer in `results`.

**Setup**
- `01_schema.sql` creates the tables.
- `02_transform.sql` does most of the work. It works out the usual time per route, marks late trips, matches shovel loads to truck trips and splits the lost time by cause.

**Questions**

| File | Question |
|---|---|
| `10_data_checks.sql` | How many trips are usable? |
| `11_headline.sql` | What did late trips cost overall? |
| `12_daily.sql` | Was any day worse than the others? |
| `13_loss_by_cause.sql` | Where did the hours go? |
| `14_refuelling.sql` | Does risk go up as a truck gets closer to refuelling? |
| `15_routes.sql` | Which routes lose the most? |
| `16_loading_units.sql` | Which shovels and loaders fill trucks fastest? |
| `17_truck_fleet.sql` | How does each truck compare on uptime and speed? |
| `18_shovel_queues.sql` | Where do trucks wait the longest? |

Two notes:

- MySQL has no median function, so I number the rows with `ROW_NUMBER()` and take the middle one.
- One trip can overlap several delays. I scale them down so a trip never explains more time than it actually lost.

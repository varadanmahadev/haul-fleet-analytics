# Data

Course data from an open-pit mine, 20 to 27 July 2020. I no longer had the original files, so `src/extract.py` reads the tables back out of my old Power BI report.

| File | Rows | What it is |
|---|---:|---|
| `cycles.csv` | 44,476 | One row per truck trip (22,562) or shovel/loader load (21,914) |
| `delays.csv` | 8,782 | Logged stops for every machine, with a cause and a category |
| `machines.csv` | 137 | Machine name, model and type |
| `test_predictions.csv` | 5,552 | The model's risk score for each trip on 26 and 27 July, next to what really happened |

## Columns that need explaining

**cycles.csv**
- `queue_sec` is how long the truck waited at the shovel. Only use it on loader rows.
- `payload_kg` is 0 when no weight was recorded.
- A destination of `NA` on loader rows is a real value in the source. It is not a blank.

**delays.csv**
- Some delays run past 27 July because the stop was still open when the trip data ends.

**test_predictions.csv**
- `typical_min` is the usual time for the route, worked out from the training days only.
- `late` is 1 if the trip ran more than 10 minutes over that.
- `risk` is the model's estimate and `risk_band` is High (top 10%), Medium (next 20%) or Low.

I removed duplicate rows. Some outliers were already capped in the original capstone cleaning, and I can't undo that.

# Model

The model answers one question: will this trip run more than 10 minutes late?

**How I tested it.** Splitting trips at random would let the model learn from trips that happened after the ones it is tested on. I split by date instead. The model type was picked using 25 July, then it was trained on 20 to 25 July and tested on 26 and 27 July.

**What it uses.** Source, destination, usual time, hour, hours since refuelling, recent queue and pace, how many trucks are on the same route, and whether a shovel is stopped. Nothing that happens after the trip starts.

**Results on the two test days**

- AUC 0.73 (95% range 0.70 to 0.74)
- 27% of flagged trips were late, against 9% of all trips
- The flagged 10% covers 29% of late trips and 35% of the lost time
- It guesses a bit high: 11% average risk, 9% actual

Destination and hours since refuelling matter most.

| File | What it is |
|---|---|
| `late_trip_model.joblib` | The trained model, used by the app |
| `metrics.json` | All the scores |
| `comparison.csv` | The model against two simpler methods |
| `importance.csv` | How much each input matters |
| `gains.csv` | Late trips caught as you check more trips |

The model file needs the scikit-learn version in `requirements.txt`. Another version may not open it.

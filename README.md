# Haul Fleet Analytics

This project is about haul trucks in an open-pit mine. Some trips take much longer than they should, and I wanted to know why, how much it costs, and whether dispatch could see it coming.

It started from my 2021 supply chain capstone. I kept the course data and built a new project on it with MySQL, Python, a machine learning model, a Power BI report and a small web app.

![Overview page of the Power BI report](docs/screenshots/01-overview.png)

## The short version

- Late trips cost **926 truck hours in eight days**, which is 9.5% of all trip time.
- Trucks queuing at shovels is the biggest cause I could find (21%), and it isn't in the delay log at all.
- Refuelling is next at 13%. Late trips jump from 10% to 17% once a truck goes past 24 hours since its last refuel.
- 12 of the 219 routes account for 42% of the lost hours.
- If dispatch checks the riskiest 10% of trips picked by the model, they catch 29% of the late ones.

A trip is "late" here if it runs more than 10 minutes over the median time for its route.

## Where the hours went

| Cause | Hours |
|---|---:|
| No cause recorded | 357 |
| Queue at shovel | 194 |
| Refuelling | 121 |
| Unplanned maintenance | 58 |
| Everything else in the delay log | 196 |

The queue number took some digging. The delay log records stops against each truck, but nobody logs a truck waiting its turn at a shovel. The shovel records do hold a queue time, so I matched each shovel load to the truck trip that carried it, using the location, the payload and the time. That worked for 97% of the loaded trips.

357 hours still have no explanation. I left them as their own line instead of spreading them over the other causes.

## The model

It gives each trip a chance of running late, using only what is known when the trip starts. I trained it on 20 to 25 July and tested it on 26 and 27 July.

| | AUC | Late trips caught in the riskiest 10% |
|---|---:|---:|
| Past late rate of the route, no model | 0.60 | 14% |
| Logistic regression | 0.69 | 26% |
| Gradient boosting | 0.73 | 29% |

It is useful but not magic. About 73% of the trips it flags still finish on time, so I'd use it to decide where to look first and nothing more. More detail in [`models`](models).

## What I'd do with this at the mine

1. Send trucks to another shovel when the queue at EX7021 or EX7154 builds up. EX7021 averages 5.2 minutes of waiting per trip and the quickest shovels average 2.
2. Plan refuelling before the 24-hour mark, at times when the shovels are already busy.
3. Start logging queues. You can't fix what nobody writes down.

## The web app

`app.py` is a Streamlit app. It replays the two test days like a dispatch board, and you can also type in a trip and see its risk.

![Dispatch board](docs/screenshots/app-dispatch-board.png)

To run it on your own machine:

```bash
pip install -r requirements.txt
streamlit run app.py
```

It doesn't need the database.

## What's in each folder

| Folder | What you'll find |
|---|---|
| [`data`](data) | Trips, delays, machines and the model's predictions |
| [`sql`](sql) | MySQL tables and the analysis queries |
| [`src`](src) | Python scripts, and how to run the whole thing |
| [`models`](models) | The trained model and its test results |
| [`powerbi`](powerbi) | The report |
| [`docs/screenshots`](docs/screenshots) | Pictures of every report page and app screen |

## Things to keep in mind

- It's eight days from one mine. I wouldn't trust the model on new data without testing it again.
- The lost hours are worth about 487,000 tonnes at the fleet's average rate, but that's a ceiling. The shovels and crushers might not keep up with the extra trips.
- I left out 98 trips under 2 minutes and 157 over 3 hours. They look like false starts and parked trucks.
- This shows what happened alongside late trips. It doesn't prove what would happen if you changed something.

Varadan Venkatesan

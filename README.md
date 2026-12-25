# Haul Fleet Analytics

> Which haul-truck trips run late, why, and can dispatch see them coming? This project traces every lost truck hour in an open-pit mine to its cause, predicts late trips before they start, and presents the results in a Power BI report and a web app.

![MySQL](https://img.shields.io/badge/MySQL-8.0-4479A1?logo=mysql&logoColor=white)
![Python](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-model-F7931E?logo=scikitlearn&logoColor=white)
![Power BI](https://img.shields.io/badge/Power%20BI-report-F2C811?logo=powerbi&logoColor=black)
![Streamlit](https://img.shields.io/badge/Streamlit-app-FF4B4B?logo=streamlit&logoColor=white)

![Overview page of the Power BI report](docs/screenshots/01-overview.png)

**Contents:** [Business problem](#business-problem) · [Key findings](#key-findings) · [Late trip model](#late-trip-model) · [Web app](#web-app) · [Power BI report](#power-bi-report) · [How it works](#how-it-works) · [Run it](#run-it) · [Limitations](#limitations)

## Business problem

A mine earns money by moving material. When a haul truck runs late, the shovel, the crusher and the trucks behind it can all lose time. The delay log should explain why, but it leaves gaps.

This project answers three questions:

1. How many truck hours do late trips cost, and what causes them?
2. Which routes, shovels and trucks should be fixed first?
3. Can dispatch spot a late trip before it starts?

A trip counts as **late** when it runs more than 10 minutes over the usual (median) time for its route.

## Key findings

The data covers 22,306 usable trips by 57 trucks over eight days in July 2020.

### 1. Late trips cost 926 truck hours

That is **9.5% of all trip time**. At the fleet's average rate, it is the time needed to haul about 487,000 tonnes. Treat that as an upper limit, because shovels and crushers may not be able to handle every extra trip.

### 2. The biggest known cause is missing from the delay log

| Cause | Hours lost | Share |
|---|---:|---:|
| No cause recorded | 357 | 38.5% |
| **Queue at shovel** | **194** | **21.0%** |
| Refuelling | 121 | 13.0% |
| Unplanned maintenance | 58 | 6.3% |
| All other logged delays | 196 | 21.2% |

Queues are not logged against trucks. They came to light by matching each shovel load to the trip it filled, using location, payload and time. This worked for 97% of loaded trips.

### 3. Refuelling catches trucks after 24 hours

The share of late trips rises from 10% to 17% once a truck passes 24 hours since refuelling. Nearly all of that rise is the refuelling stop itself.

### 4. The losses are concentrated

- **Routes:** 12 of 219 routes hold 42% of the lost hours.
- **Shovels:** trucks wait 5.2 minutes on average at EX7021, against 2.0 at the quickest shovels.

### What I would do next

1. Send trucks away from EX7021 and EX7154 when their queues build.
2. Plan refuelling before the 24-hour mark, for times when shovels are already busy.
3. Log queues and unexplained stops, since 39% of lost time has no recorded cause.

## Late trip model

The model estimates the chance that a trip will run late, using only what is known when it starts: the route, time since refuelling, recent queues, trucks already on the route and stopped shovels.

It was trained on 20 to 25 July and tested once on 26 and 27 July.

| Method | AUC | Late rate in riskiest 10% | Late trips caught in riskiest 10% |
|---|---:|---:|---:|
| Late rate by route, no model | 0.60 | 13% | 14% |
| Logistic regression | 0.69 | 24% | 26% |
| **Gradient boosting** | **0.73** | **27%** | **29%** |

Across all test trips, 9% ran late. So trips the model flags are about three times as likely to run late as an average trip. The flagged 10% also hold 35% of the lost time.

**It is a way to decide where to look first, not a guarantee.** About 73% of flagged trips still finish on time. It also runs slightly high, predicting an average risk of 11% against an actual 9%.

## Web app

[`app.py`](app.py) replays the two test days as a dispatch board, scores a trip you describe and shows how well the model does.

![Dispatch board listing trips by risk](docs/screenshots/app-dispatch-board.png)

<details>
<summary>More screens</summary>

![Form for checking one trip](docs/screenshots/app-check-a-trip.png)
![Model results](docs/screenshots/app-model-results.png)

</details>

## Power BI report

Five linked pages. All but the model page can be filtered by day and loading area. Open [`powerbi/HaulFleet.pbix`](powerbi/HaulFleet.pbix) in Power BI Desktop to explore it.

### Causes
![Shovel queues, refuelling and time of day](docs/screenshots/02-causes.png)

### Routes
![Lost hours by route](docs/screenshots/03-routes.png)

### Trucks
![Truck availability and performance](docs/screenshots/04-trucks.png)

### Late trip model
![Model results and highest risk trips](docs/screenshots/05-late-trip-model.png)

## How it works

```mermaid
flowchart LR
    A[Cycle and delay records] --> B[MySQL<br/>trips, loads, lost time]
    B --> C[SQL analysis]
    B --> D[Python<br/>features and model]
    D --> E[Streamlit app]
    C --> F[Power BI report]
    D --> F
```

| Step | File | What it does |
|---|---|---|
| Recover data | `src/extract.py` | Reads the tables out of the original Power BI file and removes duplicates |
| Load and analyse | `src/build_database.py`, `sql/` | Builds the MySQL tables and runs nine analysis queries |
| Features | `src/features.py` | Builds 15 inputs that use only information available at the start of a trip |
| Train and test | `src/train_model.py` | Picks a model on 25 July, then tests it on 26 and 27 July |
| Report | `src/build_dashboard.py` | Builds the Power BI project files |

**SQL used:** window functions, medians with `ROW_NUMBER`, running totals, merging overlapping stops, and time-window joins.

**How lost time is split:** logged delays on the truck come first, then queue time above the normal queue. Whatever is left is shown as "No cause recorded". The parts always add up to the total.

## Run it

**Web app only.** The model and test data are included, so no database is needed.

```bash
pip install -r requirements.txt
streamlit run app.py
```

**Full pipeline.** This needs MySQL 8 with an empty database called `haulage`. Set `MYSQL_PASSWORD`, and `MYSQL_USER` if it is not `analyst`.

```bash
pip install -r requirements-pipeline.txt
python src/build_database.py
python src/train_model.py
```

`python src/build_dashboard.py` rebuilds the text version of the report and **overwrites edits made to it**. The `.pbix` is not touched.

## Limitations

- Eight days at one mine is a small sample. Test the model on newer data before using it.
- The results show what happened alongside late trips. They do not prove that changing one thing would save the full time.
- Trips under 2 minutes (98) and over 3 hours (157) are left out as false starts or parked trucks.
- Outliers in some source fields were capped during the original cleaning, so extreme queue times at dumps are not visible.
- Truck availability counts logged equipment downtime only.

## Background

This builds on my 2021 supply chain analytics capstone. The data is a course dataset with cycle, delay and equipment records. The questions, database, model, report and app here are new.

## Author

**Varadan Venkatesan** · [@varadanmahadev](https://github.com/varadanmahadev)

# Python scripts

Run them in this order.

| Step | Script | What it does |
|---|---|---|
| 1 | `extract.py` | Pulls the tables out of the old Power BI file. You can skip this, the CSVs are already in `data` |
| 2 | `build_database.py` | Loads MySQL and runs the queries |
| 3 | `train_model.py` | Trains and tests the model |
| 4 | `build_dashboard.py` | Rebuilds the Power BI project files |

`features.py` builds the model inputs and `config.py` holds the paths and the database connection.

## Setup

You need MySQL 8 with an empty database called `haulage`, and a user that can write to it.

```bash
pip install -r requirements-pipeline.txt
export MYSQL_USER=analyst
export MYSQL_PASSWORD=your_password
python src/build_database.py
python src/train_model.py
```

On Windows Command Prompt use `set` in place of `export`. The names of all the settings are in `.env.example`.

Be careful with step 4. It overwrites the text version of the report, so any changes made to that version in Power BI will be lost. The `.pbix` is safe.

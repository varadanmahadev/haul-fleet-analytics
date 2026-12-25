"""Load the CSVs into MySQL, build the trip tables and save each analysis query to sql/results/."""
import pandas as pd
from sqlalchemy import text
from config import DATA, ROOT, engine

def statements(path):
    lines = [l for l in path.read_text().splitlines() if not l.strip().startswith("--")]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]

db = engine()
with db.begin() as con:
    for s in statements(ROOT / "sql/01_schema.sql"):
        con.execute(text(s))
for name in ("machines", "cycles", "delays"):
    # keep_default_na=False: "NA" is a real value in the destination column
    pd.read_csv(DATA / f"{name}.csv", keep_default_na=False, na_values=["\\N"]).to_sql(name, db, if_exists="append", index=False, chunksize=5000, method="multi")
with db.begin() as con:
    for s in statements(ROOT / "sql/02_transform.sql"):
        con.execute(text(s))
    for f in sorted((ROOT / "sql").glob("1*.sql")):
        df = pd.DataFrame(con.execute(text(statements(f)[0].replace(":", r"\:"))).mappings())
        df.to_csv(ROOT / f"sql/results/{f.stem}.csv", index=False)
        print(f"\n== {f.stem}\n{df.head(15).to_string(index=False)}")

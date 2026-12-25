import os
from pathlib import Path
from sqlalchemy import create_engine, URL

ROOT = Path(__file__).resolve().parents[1]
DATA, MODELS = ROOT / "data", ROOT / "models"


def engine():
    url = URL.create("mysql+pymysql", username=os.environ.get("MYSQL_USER", "analyst"), password=os.environ["MYSQL_PASSWORD"],
                     host=os.environ.get("MYSQL_HOST", "localhost"), database=os.environ.get("MYSQL_DATABASE", "haulage"))
    return create_engine(url)

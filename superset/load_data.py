"""
Load the synthetic CSV files into the analytics database that Superset queries.

Usage:
    python superset/load_data.py <sqlalchemy-uri>
    e.g. python superset/load_data.py postgresql://superset:superset@localhost:5432/telecom
"""
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine

DATA = Path(__file__).resolve().parent.parent / "data"
TABLES = ["dim_region", "dim_segment", "fact_customer_kpi", "fact_network_kpi"]


def main(uri: str) -> None:
    engine = create_engine(uri)
    for table in TABLES:
        df = pd.read_csv(DATA / f"{table}.csv")
        if "month" in df.columns:
            df["month"] = pd.to_datetime(df["month"])
        df.to_sql(table, engine, if_exists="replace", index=False)
        print(f"loaded {table}: {len(df)} rows")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])

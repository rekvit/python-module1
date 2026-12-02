
import pandas as pd

from decimal import Decimal
from prime.rates import get_cached_rate


def prepare_revenue(df, days):
    df = df.copy()
    df["day"] = pd.to_datetime(df["day"])

    return (
        df.set_index("day")
        .reindex(days, fill_value=0)
        .astype("int64")
        .rename_axis("day")
        .reset_index()
    )


def build_report(revenue, conn, currency):
    report = revenue.copy()

    report["currency"] = currency
    report["rate_date"] = None
    report["rate"] = None
    report["revenue_currency"] = None
    report["rate_status"] = None

    for i, row in report.iterrows():

        rate_date, rate, status = get_cached_rate(
            conn, row["day"], currency
        )

        report.loc[i, "rate_date"] = rate_date
        report.loc[i, "rate"] = rate
        report.loc[i, "rate_status"] = status

        if rate is not None:
            revenue_rub = Decimal(int(row["revenue_kopecks"])) / 100

            report.loc[i, "revenue_currency"] = round(
                revenue_rub / rate, 2
            )

    return report

def main():
    import os
    import sys
    import sqlite3
    import logging

    from pathlib import Path
    from dotenv import load_dotenv
    from sqlalchemy import create_engine
    from prime.revenue import get_pg_revenue
    from prime.rates import init_rates

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    root = Path(__file__).resolve().parents[2]
    load_dotenv(root / ".env")

    variant = int(sys.argv[1])

    first_day = pd.Timestamp("2025-04-07", tz="UTC")
    first_day += pd.Timedelta(days=variant - 1)
    end_day = first_day + pd.Timedelta(days=7)

    currency = ["USD", "CNY", "JPY"][(variant - 1) % 3]

    days = pd.date_range(
        first_day.date(),
        periods=7,
        freq="D",
    )

    engine = create_engine(os.environ["PRIME_DSN"])

    try:
        revenue = get_pg_revenue(engine, first_day, end_day)
    finally:
        engine.dispose()

    revenue = prepare_revenue(revenue, days)

    conn = sqlite3.connect(root / "notebooks" / "rates.db")

    try:
        init_rates(conn)
        report = build_report(revenue, conn, currency)
        print(report.to_string(index=False))
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logging.error("Ошибка отчёта: %s", type(e).__name__)
        raise SystemExit(1)

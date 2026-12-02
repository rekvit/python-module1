
import os
import sys
import subprocess
import logging
import pandas as pd
import clickhouse_connect

from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import create_engine
from prime.revenue import get_pg_revenue, get_ch_revenue
from prime.report import prepare_revenue


def main():
    root = Path(__file__).resolve().parents[2]
    load_dotenv(root / ".env")

    variant = int(sys.argv[1])
    n_days = int(sys.argv[2]) if len(sys.argv) > 2 else 7

    first_day = pd.Timestamp("2025-04-07", tz="UTC")
    first_day += pd.Timedelta(days=variant - 1)
    end_day = first_day + pd.Timedelta(days=n_days)

    days = pd.date_range(first_day.date(), periods=n_days)

    # Получаем данные из PostgreSQL
    engine = create_engine(os.environ["PRIME_DSN"])

    try:
        pg = prepare_revenue(
            get_pg_revenue(engine, first_day, end_day),
            days,
        )
    finally:
        engine.dispose()

    # Получаем данные из ClickHouse
    ch = clickhouse_connect.get_client(
        host=os.environ["CH_HOST"],
        port=int(os.environ["CH_PORT"]),
        username=os.environ["CH_USER"],
        password=os.environ["CH_PASSWORD"],
        database=os.environ["CH_DATABASE"],
        secure=True,
    )

    try:
        ch_df = prepare_revenue(
            get_ch_revenue(ch, first_day, end_day),
            days,
        )
    finally:
        ch.close()

    # Сверяем показатели по каждому дню
    for i in range(len(pg)):
        if not pg.iloc[i].equals(ch_df.iloc[i]):
            logging.error(
                f"Расхождение за {pg.loc[i, 'day']}"
            )
            sys.exit(1)

    print("Данные двух баз совпадают", flush=True)

    # Замеряем каждую базу в отдельном процессе
    for database in ["postgres", "clickhouse"]:
        subprocess.run(
            [
                sys.executable,
                "-m", "prime.benchmark",
                database,
                str(variant),
                str(n_days),
            ],
            check=True,
        )


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    try:
        main()
    except Exception as e:
        logging.error(
            "Ошибка сравнения: %s", type(e).__name__
        )
        sys.exit(1)

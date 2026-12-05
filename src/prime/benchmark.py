
import os
import sys
import time
import logging
import pandas as pd

from pathlib import Path
from statistics import median
from dotenv import load_dotenv
from prime.revenue import get_pg_revenue, get_ch_revenue

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


def peak_mib():
    if sys.platform == "win32":
        import psutil

        return psutil.Process().memory_info().peak_wset / 2**20

    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    return peak / (2**20 if sys.platform == "darwin" else 2**10)


def measure(query):
    # Прогрев
    query()

    times = []

    for _ in range(5):
        start = time.perf_counter()
        query()
        end = time.perf_counter()

        times.append((end - start) * 1000)

    print("Замеры, мс:", [round(t, 2) for t in times])
    print("Медиана, мс:", round(median(times), 2))
    print("Пик памяти, МиБ:", round(peak_mib(), 2))


def main():
    database = sys.argv[1]
    variant = int(sys.argv[2])
    n_days = int(sys.argv[3]) if len(sys.argv) > 3 else 7
    first_day = pd.Timestamp("2025-04-07", tz="UTC")
    first_day += pd.Timedelta(days=variant - 1)

    end_day = first_day + pd.Timedelta(days=n_days)

    print("База:", database)
    print("Период:", first_day.date(), "-", 
          (end_day - pd.Timedelta(days=1)).date())

    if database == "postgres":
        from sqlalchemy import create_engine

        engine = create_engine(os.environ["PRIME_DSN"])

        with engine.connect() as conn:
            measure(lambda: get_pg_revenue(conn, first_day, end_day))

        engine.dispose()

    elif database == "clickhouse":
        import clickhouse_connect

        ch = clickhouse_connect.get_client(
            host=os.environ["CH_HOST"],
            port=int(os.environ["CH_PORT"]),
            username=os.environ["CH_USER"],
            password=os.environ["CH_PASSWORD"],
            database=os.environ["CH_DATABASE"],
            secure=True,
        )

        try:
            measure(lambda: get_ch_revenue(ch, first_day, end_day))
        finally:
            ch.close()

    else:
        raise ValueError("Неизвестная база")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logging.basicConfig(
            format="%(asctime)s %(levelname)s %(message)s"
        )
        logging.error("Ошибка замера: %s", type(e).__name__)
        sys.exit(1)

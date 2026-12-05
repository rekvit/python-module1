
import sys
import sqlite3
import logging

from pathlib import Path
from datetime import date
from prime.rates import init_rates, refresh_rate


def main():
    day = date.fromisoformat(sys.argv[1])
    currency = sys.argv[2]

    root = Path(__file__).resolve().parents[2]

    conn = sqlite3.connect(root / "notebooks" / "rates.db")

    try:
        init_rates(conn)

        rate_date, rate, status = refresh_rate(
            conn, day, currency
        )

        print(day, currency, rate_date, rate, status)

        if status != "ok":
            sys.exit(1)

    finally:
        conn.close()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    main()

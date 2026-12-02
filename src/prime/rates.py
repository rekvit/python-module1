
import time
import logging
import requests
import xml.etree.ElementTree as ET

from decimal import Decimal, InvalidOperation
from datetime import datetime

url = "https://www.cbr.ru/scripts/XML_daily.asp"


def init_rates(conn):
    conn.execute("""
        create table if not exists rates (
            request_day text not null,
            currency text not null,
            rate_date text not null,
            rate text not null,
            primary key (request_day, currency)
        )
    """)
    conn.commit()


def get_rate(day, currency):
    response = requests.get(
        url,
        params={"date_req": day.strftime("%d/%m/%Y")},
        timeout=5,
    )

    response.raise_for_status()

    root = ET.fromstring(response.content)
    rate_date = root.attrib["Date"]
    datetime.strptime(rate_date, "%d.%m.%Y")

    for item in root.findall("Valute"):
        if item.findtext("CharCode") == currency:
            rate = Decimal(
                item.findtext("VunitRate", "").replace(",", ".")
            )

            if not rate.is_finite() or rate <= 0:
                raise ValueError("Некорректный курс")

            return rate_date, rate

    raise ValueError(f"Валюта {currency} не найдена")


def get_rate_with_retry(day, currency):
    for attempt in range(1, 4):
        try:
            rate_date, rate = get_rate(day, currency)
            return rate_date, rate, "ok"

        except requests.HTTPError as e:
            status = e.response.status_code
            error = f"HTTP {status}"

            if status != 429 and not (500 <= status < 600):
                logging.warning(f"{day}: {error}")
                return None, None, error

        except (requests.Timeout, requests.ConnectionError) as e:
            error = type(e).__name__

        except (ET.ParseError, ValueError, KeyError, InvalidOperation) as e:
            error = f"Некорректный ответ: {type(e).__name__}"
            logging.warning(f"{day}: {error}")
            return None, None, error

        except requests.RequestException as e:
            error = type(e).__name__
            logging.warning(f"{day}: {error}")
            return None, None, error

        logging.warning(
            f"{day}: {error}, попытка {attempt}/3"
        )

        if attempt < 3:
            time.sleep(1)

    return None, None, error


def save_rate(conn, day, currency, rate_date, rate):
    conn.execute("""
        insert into rates (
            request_day, currency, rate_date, rate
        )
        values (?, ?, ?, ?)
        on conflict (request_day, currency)
        do update set
            rate_date = excluded.rate_date,
            rate = excluded.rate
    """, (
        day.strftime("%Y-%m-%d"),
        currency,
        rate_date,
        str(rate),
    ))

    conn.commit()


def read_rate(conn, day, currency):
    row = conn.execute("""
        select
            rate_date
            , rate
        from rates
        where request_day = ?
            and currency = ?
    """, (
        day.strftime("%Y-%m-%d"),
        currency,
    )).fetchone()

    if row is None:
        return None, None

    return row[0], Decimal(row[1])


def get_cached_rate(conn, day, currency):
    rate_date, rate = read_rate(conn, day, currency)

    if rate is not None:
        return rate_date, rate, "ok"

    return refresh_rate(conn, day, currency)


def refresh_rate(conn, day, currency):
    rate_date, rate, status = get_rate_with_retry(day, currency)

    if rate is not None:
        save_rate(conn, day, currency, rate_date, rate)

    return rate_date, rate, status

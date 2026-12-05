
import pandas as pd


def get_pg_revenue(engine, first_day, end_day):
    from sqlalchemy import text

    return pd.read_sql(
        text("""
            select
                (paid_at at time zone 'UTC')::date as day
                , count(*) as attempts
                , count(*) filter (where status = 'success') as successful
                , coalesce(sum(amount) filter (where status = 'success'), 0) * 100 as revenue_kopecks
            from prime.payments
            where 1=1
                and paid_at >= :first_day
                and paid_at < :end_day
            group by 1
            order by 1
        """),
        engine,
        params={
            "first_day": first_day,
            "end_day": end_day,
        },
        coerce_float=False,
    )


def get_ch_revenue(ch, first_day, end_day):
    return ch.query_df("""
        select
            toDate(paid_at, 'UTC') as day
            , count(*) as attempts
            , countIf(status = 'success') as successful
            , sumIf(amount, status = 'success') * 100 as revenue_kopecks
        from prime.payments
        where 1=1
            and paid_at >= {first_day:DateTime('UTC')}
            and paid_at < {end_day:DateTime('UTC')}
        group by 1
        order by 1
    """, parameters={
        "first_day": first_day.to_pydatetime(),
        "end_day": end_day.to_pydatetime(),
    })

"""The numbers page: what the AI does, how fast, how often it fails, and what it would cost."""

from decimal import Decimal

from . import settings
from .db import connect


def numbers(days: int = 30) -> dict:
    since = "at > now() - make_interval(days => %s)"
    with connect() as conn:
        calls = conn.execute(f"SELECT outcome, count(*) AS count FROM ai_calls WHERE {since} GROUP BY outcome ORDER BY count DESC", (days,)).fetchall()
        speed = conn.execute(f"""SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY milliseconds) AS middle,
                                        percentile_cont(0.95) WITHIN GROUP (ORDER BY milliseconds) AS slow
                                 FROM ai_calls WHERE outcome = 'read' AND {since}""", (days,)).fetchone()
        tokens = conn.execute(f"""SELECT model, sum(input_tokens) AS input, sum(output_tokens) AS output
                                  FROM ai_calls WHERE {since} GROUP BY model""", (days,)).fetchall()
        by_day = conn.execute(f"""SELECT at::date AS day, count(*) FILTER (WHERE outcome = 'read') AS read,
                                         count(*) FILTER (WHERE outcome <> 'read') AS other
                                  FROM ai_calls WHERE {since} GROUP BY day ORDER BY day""", (days,)).fetchall()
        waiting = conn.execute("""SELECT count(*) FILTER (WHERE state IN ('waiting', 'reading')) AS waiting,
                                         count(*) FILTER (WHERE state = 'failed') AS failed FROM bills""").fetchone()
        review = conn.execute(f"SELECT count(*) AS count FROM ai_calls WHERE needs_review AND {since}", (days,)).fetchone()
    read = next((row["count"] for row in calls if row["outcome"] == "read"), 0)
    cost = sum((cost_of(row) for row in tokens), Decimal(0))
    return {
        "days": days, "read": read, "outcomes": calls, "by_day": by_day, **waiting, "needed_review": review["count"],
        "middle_seconds": round(speed["middle"] / 1000, 1) if read else None,
        "slow_seconds": round(speed["slow"] / 1000, 1) if read else None,
        "tokens": sum(row["input"] + row["output"] for row in tokens),
        "cost_dollars": f"{cost:.4f}", "cost_per_photo": f"{cost / read:.4f}" if read else None,
        "unknown_price": [row["model"] for row in tokens if row["model"] not in settings.PRICES],
    }


def cost_of(row: dict) -> Decimal:
    price_in, price_out = settings.PRICES.get(row["model"], (Decimal(0), Decimal(0)))
    return (row["input"] * price_in + row["output"] * price_out) / 1_000_000

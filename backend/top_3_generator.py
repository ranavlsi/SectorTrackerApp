"""Legacy entrypoint updated to invoke the multi-engine Daily Top 3 Conviction Report."""

from daily_top3_engine import generate_daily_top3_report


def generate_top_3():
    return generate_daily_top3_report(force_refresh=True, send_telegram=True)


if __name__ == "__main__":
    generate_top_3()

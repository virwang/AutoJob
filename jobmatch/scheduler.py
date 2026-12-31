"""Refresh the job list once a day. Run with: python -m jobmatch.scheduler

It checks every hour, so a computer that was off or asleep catches up soon after it is back.
"""
import os
import time

from .app import create_app

DAY = 24 * 3600
CHECK_EVERY = 3600


def due(marker, now):
    """True if the last good fetch was a day or more ago, or there has been none."""
    try:
        return now - os.path.getmtime(marker) >= DAY
    except OSError:
        return True


def run_once(app, marker):
    with app.app_context():
        result = app.extensions["fetch_jobs"]()
    print(result, flush=True)
    if result["fetched"]:  # nothing fetched: try again in an hour
        with open(marker, "w"):
            pass
    return result


def main():
    app = create_app()
    marker = os.path.join(os.path.dirname(os.path.abspath(app.config["DB_PATH"])), "last_fetch")
    while True:
        if due(marker, time.time()):
            try:
                run_once(app, marker)
            except Exception as e:  # keep running; never print the URL, it holds the API key
                print(f"fetch failed: {type(e).__name__}", flush=True)
        time.sleep(CHECK_EVERY)


if __name__ == "__main__":
    main()

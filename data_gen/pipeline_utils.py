"""Small helpers shared by the loaders: retry a step, and log failures."""
import datetime
import functools
import pathlib
import time

LOG_FILE = pathlib.Path(__file__).resolve().parent.parent / "logs" / "failures.log"


def log_failure(step, error):
    """Add one line to logs/failures.log (time | step | error)."""
    LOG_FILE.parent.mkdir(exist_ok=True)
    stamp = datetime.datetime.now().isoformat(timespec="seconds")
    with open(LOG_FILE, "a") as f:
        f.write(f"{stamp} | {step} | {type(error).__name__}: {error}\n")


def retry(tries=3, wait=2.0, step=None):
    """Run a function up to `tries` times. Log each failure. Raise after the last."""

    def decorator(fn):
        name = step or fn.__name__

        @functools.wraps(fn)
        def inner(*args, **kwargs):
            for attempt in range(1, tries + 1):
                try:
                    return fn(*args, **kwargs)
                except Exception as e:
                    log_failure(f"{name} (try {attempt}/{tries})", e)
                    if attempt == tries:
                        raise
                    time.sleep(wait * attempt)

        return inner

    return decorator
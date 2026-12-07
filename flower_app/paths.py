"""Paths used by the Flower apps, on every backend."""

import os
from datetime import UTC, datetime
from pathlib import Path

from flwr.app import Context

CLIENT_LOG_DIR = Path("/tmp/flower_lightning_logs")
OUTPUT_DIR_VARIABLE = "GRIDFM_OUTPUT_DIR"


def server_output_dir(context: Context) -> Path:
    """Return the output directory of this run.

    Args:
        context:
          Context of the ServerApp. Its run config holds `"experiment"`.

    Returns:
        `$GRIDFM_OUTPUT_DIR / <experiment> / <timestamp>`, where `<timestamp>` is the
        current UTC time as `YYYY-MM-DD_HH-MM-SS-mmmZ`. The directory is not created.

    Raises:
        KeyError:
          If the environment variable `GRIDFM_OUTPUT_DIR` is not set.
    """
    if OUTPUT_DIR_VARIABLE not in os.environ:
        message = f"The environment variable {OUTPUT_DIR_VARIABLE} is not set."
        raise KeyError(message)
    experiment = str(context.run_config["experiment"])
    return (
        Path(os.environ[OUTPUT_DIR_VARIABLE])
        / experiment
        / run_timestamp(now=datetime.now(tz=UTC))
    )


def run_timestamp(now: datetime) -> str:
    """Return the name of a run's output directory.

    Args:
        now:
          Timezone-aware start time of the run.

    Returns:
        `now` in UTC as `YYYY-MM-DD_HH-MM-SS-mmmZ`, with milliseconds.
    """
    utc = now.astimezone(tz=UTC)
    # `%f` gives microseconds, so the last three digits are dropped for milliseconds.
    return f"{utc.strftime('%Y-%m-%d_%H-%M-%S-%f')[:-3]}Z"

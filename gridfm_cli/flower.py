"""Flower commands on the running federation."""

import socket
import sys
from pathlib import Path

from .paths import FLOWER_HOME, REPO_ROOT
from .process import run

SUPERLINK_PORT = 8000
# Name of the SuperLink connection in `FLOWER_HOME / "config.toml"`.
CONNECTION_NAME = "gridfm"


def run_experiment(experiment: str) -> None:
    """Submit an experiment to the SuperLink on 127.0.0.1 and stream its logs.

    Runs `flwr run` of the running Python environment with `FLWR_HOME` set to
    `FLOWER_HOME`, whose `config.toml` defines the connection `CONNECTION_NAME`.
    Stops the command-line interface with the exit code of `flwr run` if it fails.

    Args:
        experiment:
          Name of the experiment, passed as the run config key `experiment`.
    """
    run(
        command=[
            # The `flwr` of this environment, also when the PATH lacks it.
            str(Path(sys.executable).parent / "flwr"),
            "run",
            ".",
            CONNECTION_NAME,
            "--run-config",
            f"experiment='{experiment}'",
            "--stream",
        ],
        cwd=REPO_ROOT,
        env={"FLWR_HOME": str(FLOWER_HOME)},
    )


def is_reachable(address: str, timeout: float) -> bool:
    """Return whether a TCP connection to an address succeeds.

    Args:
        address:
          Address as `host:port`.
        timeout:
          Seconds to wait for the connection.

    Returns:
        Whether the connection succeeded within `timeout`.
    """
    host, port = address.rsplit(":", maxsplit=1)
    try:
        with socket.create_connection(address=(host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False

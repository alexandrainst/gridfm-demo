"""Tests of the output and questions of the CLI when no terminal is attached."""

import collections.abc as c
import logging

import pytest
import typer

from gridfm_cli.choices import choose_federation
from gridfm_cli.main import _choose_backend
from gridfm_cli.ui import setup_logging, summary


@pytest.fixture
def console_logging() -> c.Generator[None]:
    """Log to the console as the command-line interface does, then restore logging."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    setup_logging()
    yield
    root.handlers[:] = handlers
    root.setLevel(level)


@pytest.mark.usefixtures("console_logging")
def test_log_without_terminal_is_plain_and_unwrapped(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Errors are prefixed, without colors and on one line, on standard error."""
    message = "Run `uv run gridfm up case14_2clients` " + "x" * 200
    logging.getLogger("gridfm_cli.test").error(message)
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"Error: {message}\n"


def test_summary_without_terminal_is_plain_lines(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A summary is one line per fact, without box drawing."""
    summary(
        title="The federation is running",
        rows={"Federation": "[a]"},
        commands={"Stop it": "uv run gridfm down a --backend docker"},
    )
    assert capsys.readouterr().err == (
        "The federation is running\n"
        "  Federation: [a]\n"
        "  Stop it: uv run gridfm down a --backend docker\n"
    )


def test_choice_without_terminal_is_an_error() -> None:
    """A missing federation is not asked for without a terminal."""
    with pytest.raises(typer.BadParameter, match="No federation given"):
        choose_federation(federation=None)


def test_backend_without_terminal_is_docker() -> None:
    """A missing backend defaults to docker without a terminal."""
    assert _choose_backend(backend=None) == "docker"

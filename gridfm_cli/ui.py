"""Terminal output and questions of the command-line interface."""

import logging
import sys

import questionary
import typer
from rich.console import Console
from rich.highlighter import RegexHighlighter
from rich.panel import Panel
from rich.table import Table
from rich.theme import Theme


class _CommandHighlighter(RegexHighlighter):
    """Highlights commands and code in messages."""

    base_style = "gridfm."
    highlights = [r"(?P<command>(uv run |lsof )[^\n`]*)", r"`(?P<code>[^`\n]+)`"]


# Messages go to standard error, as the local backend writes the output of the Flower
# processes to standard output. Rich leaves out colors when standard error is not a
# terminal or `NO_COLOR` is set.
console = Console(
    stderr=True,
    highlighter=_CommandHighlighter(),
    theme=Theme({"gridfm.command": "bold cyan", "gridfm.code": "cyan"}),
)

_LEVEL_STYLES = {logging.WARNING: "yellow", logging.ERROR: "bold red"}
_LEVEL_PREFIXES = {logging.WARNING: "Warning: ", logging.ERROR: "Error: "}


class _ConsoleHandler(logging.Handler):
    """Writes log records to `console`, with errors and warnings colored."""

    def emit(self, record: logging.LogRecord) -> None:
        """Write one log record as a message.

        Args:
            record:
              The log record.
        """
        try:
            message = self.format(record)
            console.print(
                f"{_LEVEL_PREFIXES.get(record.levelno, '')}{message}",
                style=_LEVEL_STYLES.get(record.levelno),
                # Log files, such as those of Slurm jobs, keep each line whole.
                soft_wrap=True,
                markup=False,
            )
        except Exception:  # noqa: BLE001
            self.handleError(record)


def setup_logging() -> None:
    """Write the log records of level INFO and above to `console`.

    Replaces the handlers of the root logger.
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
        handlers=[_ConsoleHandler()],
        force=True,
    )


def is_interactive() -> bool:
    """Return whether a person can answer questions.

    Returns:
        Whether standard input and standard output are terminals.
    """
    return sys.stdin.isatty() and sys.stdout.isatty()


def select(message: str, options: list[str], default: str | None = None) -> str:
    """Ask the user to choose one option with the arrow keys.

    Args:
        message:
          The question.
        options:
          The options, in the order shown.
        default:
          The option selected at first, or `None` for the first option.

    Returns:
        The chosen option.

    Raises:
        typer.Abort:
          If the user cancels with Ctrl+C.
    """
    answer = questionary.select(message, choices=options, default=default).ask()
    if answer is None:
        raise typer.Abort()
    return answer


def confirm(message: str, default: bool) -> bool:
    """Ask the user a yes or no question.

    Args:
        message:
          The question.
        default:
          The answer when the user presses Enter.

    Returns:
        The answer.

    Raises:
        typer.Abort:
          If the user cancels with Ctrl+C.
    """
    answer = questionary.confirm(message, default=default).ask()
    if answer is None:
        raise typer.Abort()
    return answer


def summary(title: str, rows: dict[str, str], commands: dict[str, str]) -> None:
    """Write a summary of facts and the commands that come next to `console`.

    At a terminal, the summary is a panel. Otherwise, it is one line per fact and
    command, without wrapping.

    Args:
        title:
          What happened, such as `The federation is running`.
        rows:
          Facts as label and value, such as the log file.
        commands:
          What to do next as description and command.
    """
    if not console.is_terminal:
        console.print(title, soft_wrap=True, markup=False)
        for label, value in {**rows, **commands}.items():
            console.print(f"  {label}: {value}", soft_wrap=True, markup=False)
        return
    table = Table.grid(padding=(0, 2))
    table.add_column(style="bold")
    table.add_column()
    # Highlighted values are text without markup, so brackets in paths stay.
    for label, value in {**rows, **commands}.items():
        table.add_row(label, console.highlighter(value))
    console.print(Panel(table, title=title, title_align="left", expand=False))

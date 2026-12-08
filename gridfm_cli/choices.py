"""Discovery and selection of federations and experiments."""

import typer

from .paths import EXPERIMENTS_DIR, FEDERATIONS_DIR
from .runs import Run, list_runs, missing_model_files
from .ui import is_interactive, select


def choose_federation(federation: str | None) -> str:
    """Return a federation, asking the user to choose one if none is given.

    Fails with `typer.BadParameter` if the name is unknown, or if no name is given
    and no terminal is attached.

    Args:
        federation:
          Name of the federation, or `None` to ask the user.

    Returns:
        The name of an existing federation.
    """
    options = sorted(path.parent.name for path in FEDERATIONS_DIR.glob("*/compose.yml"))
    return _choose(kind="federation", value=federation, options=options)


def choose_experiment(experiment: str | None) -> str:
    """Return an experiment, asking the user to choose one if none is given.

    Experiments are the packages in `flower_app/experiments/`. A package that is not
    registered in `EXPERIMENTS` is offered as well, and fails when the run starts.
    Fails with `typer.BadParameter` if the name is unknown, or if no name is given
    and no terminal is attached.

    Args:
        experiment:
          Name of the experiment, or `None` to ask the user.

    Returns:
        The name of an existing experiment.
    """
    options = sorted(path.parent.name for path in EXPERIMENTS_DIR.glob("*/__init__.py"))
    return _choose(kind="experiment", value=experiment, options=options)


def choose_run(federation: str, run: str | None) -> Run:
    """Return a run of a federation, asking the user to choose one if none is given.

    A given name may be any run of the federation. The runs offered to the user are
    only those whose model can be rebuilt. Fails with `typer.BadParameter` if the
    name is unknown, if no name is given and no terminal is attached, or if no run
    can be offered.

    Args:
        federation:
          Name of the federation.
        run:
          Name of the run as `<experiment>/<timestamp>`, or `None` to ask the user.

    Returns:
        The chosen run.
    """
    runs = {candidate.name: candidate for candidate in list_runs(federation=federation)}
    if run is None:
        usable = [
            name
            for name, candidate in runs.items()
            if not missing_model_files(run=candidate)
        ]
        return runs[_choose(kind="run with a model", value=None, options=usable)]
    return runs[_choose(kind="run", value=run, options=list(runs))]


def _choose(kind: str, value: str | None, options: list[str]) -> str:
    """Validate a given name, or ask the user to choose one of the options.

    Args:
        kind:
          What is being chosen, used in prompts and errors.
        value:
          The given name, or `None` to ask the user.
        options:
          The valid names.

    Returns:
        A name from `options`.

    Raises:
        typer.BadParameter:
          If there are no options, if `value` is not one of them, or if `value` is
          `None` and no terminal is attached.
    """
    if not options:
        raise typer.BadParameter(f"No {kind}s found.")
    listing = ", ".join(options)
    if value is None:
        if not is_interactive():
            raise typer.BadParameter(f"No {kind} given. Choose one of: {listing}.")
        return select(message=f"Which {kind}?", options=options)
    if value not in options:
        raise typer.BadParameter(f"Unknown {kind} {value!r}. Choose one of: {listing}.")
    return value

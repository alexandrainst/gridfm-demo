"""The local backend: Flower as child processes of the command-line interface."""

import collections.abc as c
import contextlib
import logging
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from types import FrameType

from .clients import ClientData, host_node_config, read_clients
from .flower import SUPERLINK_PORT, is_reachable
from .paths import OUTPUTS_DIR
from .ui import summary

logger = logging.getLogger(__name__)

SUPERLINK_ADDRESS = f"127.0.0.1:{SUPERLINK_PORT}"

_SUPERNODE_BASE_PORT = 9094
_STOP_TIMEOUT = 10.0
_POLL_INTERVAL = 0.5
# Seconds to wait for a stop signal after a child exits, as a signal can reach the
# children and the command-line interface at about the same time.
_SIGNAL_GRACE = 1.0
_READER_TIMEOUT = 5.0
_STOP_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
# Serializes the output lines of the reader threads.
_OUTPUT_LOCK = threading.Lock()


class _Stop(Exception):
    """A stop signal arrived: SIGINT, SIGTERM or SIGHUP."""


@dataclass(frozen=True)
class _Child:
    """A started Flower process.

    Attributes:
        name:
          Name of the process, which prefixes its output lines.
        process:
          The process, which leads its own process group.
        reader:
          The thread that prints the output of the process.
    """

    name: str
    process: subprocess.Popen[bytes]
    reader: threading.Thread


def superlink_command() -> list[str]:
    """Return the command that starts the SuperLink.

    Returns:
        The command, using the executable of the running Python environment.
    """
    return [
        str(_bin_dir() / "flower-superlink"),
        "--insecure",
        "--disable-runtime-dependency-installation",
    ]


def supernode_command(client: ClientData) -> list[str]:
    """Return the command that starts the SuperNode of a client.

    Args:
        client:
          The client dataset.

    Returns:
        The command, using the executable of the running Python environment. The
        ClientApp port is 9094 plus the client ID.
    """
    return [
        str(_bin_dir() / "flower-supernode"),
        "--insecure",
        "--superlink",
        SUPERLINK_ADDRESS,
        "--port",
        str(_SUPERNODE_BASE_PORT + client.client_id),
        "--node-config",
        host_node_config(client=client),
    ]


def serve(federation: str) -> None:
    """Run the SuperLink and one SuperNode per client until stopped.

    Blocks until SIGINT, SIGTERM or SIGHUP, then stops every process and returns.
    The processes are children of this process, each in its own process group with
    its own temporary Flower home, which is deleted at the end. The SuperNodes start
    together with the SuperLink and connect once it accepts connections. Their
    output is written to standard output line by line, prefixed with their name.
    Installs handlers for SIGINT, SIGTERM and SIGHUP while it runs.

    Args:
        federation:
          Name of the federation.

    Raises:
        RuntimeError:
          If something already listens on the SuperLink port, if a Flower
          executable cannot be started, or if a process exits on its own. The other
          processes are stopped first, and the message names the port or the
          process.
    """
    if is_reachable(address=SUPERLINK_ADDRESS, timeout=1.0):
        raise RuntimeError(port_in_use_message())
    clients = read_clients(federation=federation)
    width = len(f"supernode-{len(clients)}")
    children: list[_Child] = []
    try:
        with contextlib.ExitStack() as stack:
            stack.enter_context(_stop_on_signals())
            # Entered before the callback that stops the processes, so the Flower
            # homes are deleted after the processes have stopped.
            homes = stack.enter_context(contextlib.ExitStack())
            stack.callback(_stop, children=children)
            _spawn(
                command=superlink_command(),
                name="superlink",
                width=width,
                env={"GRIDFM_OUTPUT_DIR": str(OUTPUTS_DIR / federation)},
                homes=homes,
                children=children,
            )
            for client in clients:
                _spawn(
                    command=supernode_command(client=client),
                    name=f"supernode-{client.client_id + 1}",
                    width=width,
                    # PyTorch otherwise starts one OpenMP thread per core in every
                    # ClientApp, which oversubscribes the CPU for tiny graphs.
                    env={"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"},
                    homes=homes,
                    children=children,
                )
            _show_ready(federation=federation)
            _supervise(children=children)
    except _Stop:
        pass
    logger.info("The federation has stopped.")


def _show_ready(federation: str) -> None:
    """Write to the console that the federation runs and what comes next.

    Args:
        federation:
          Name of the federation.
    """
    summary(
        title="The federation is running",
        rows={"Federation": federation},
        commands={
            "Run an experiment from another terminal": (
                "uv run gridfm run <experiment> --backend local"
            ),
            "Stop it": "Press Ctrl+C",
        },
    )


def port_in_use_message() -> str:
    """Return the error message for a SuperLink port that is already in use.

    Returns:
        The message, with the command that finds the process on the port.
    """
    return (
        f"Port {SUPERLINK_PORT} is already in use, so the SuperLink cannot listen on "
        f"it. Find the process with `lsof -i :{SUPERLINK_PORT}` and stop it, or stop "
        "the federation that is running."
    )


@contextlib.contextmanager
def _stop_on_signals() -> c.Generator[None]:
    """Raise `_Stop` on the first SIGINT, SIGTERM or SIGHUP and ignore later ones.

    SIGHUP comes when the terminal closes, as the children, in their own sessions,
    do not get it. Later signals are ignored, so that they cannot interrupt the
    stopping of the processes.

    Yields:
        Nothing. The previous handlers are restored on exit.
    """
    # A signal ignored on start, such as SIGHUP under `nohup`, stays ignored.
    signals = [
        sig for sig in _STOP_SIGNALS if signal.getsignal(sig) is not signal.SIG_IGN
    ]

    def _handle(signum: int, frame: FrameType | None) -> None:
        for sig in signals:
            signal.signal(sig, signal.SIG_IGN)
        raise _Stop

    previous = {sig: signal.signal(sig, _handle) for sig in signals}
    try:
        yield
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def _supervise(children: list[_Child]) -> None:
    """Wait until a stop signal arrives or a process exits.

    Args:
        children:
          The running processes.

    Raises:
        RuntimeError:
          If a process exits without a stop signal, naming the process.
    """
    while True:
        for child in children:
            code = child.process.poll()
            if code is not None:
                # A stop signal in this sleep raises `_Stop` instead.
                time.sleep(_SIGNAL_GRACE)
                raise RuntimeError(f"{child.name} exited on its own with code {code}.")
        time.sleep(_POLL_INTERVAL)


def _spawn(
    command: list[str],
    name: str,
    width: int,
    env: dict[str, str],
    homes: contextlib.ExitStack,
    children: list[_Child],
) -> None:
    """Start a process in its own process group and print its output.

    The process is added to `children` right after it starts.

    Args:
        command:
          The program followed by its arguments.
        name:
          Name of the process, which prefixes its output lines.
        width:
          Width that the name is padded to.
        env:
          Environment variables set on top of `os.environ`.
        homes:
          Stack that deletes the temporary Flower home of the process on exit.
        children:
          The started processes, which the process is added to.

    Raises:
        RuntimeError:
          If the program cannot be started, such as when it is not installed.
    """
    home = homes.enter_context(tempfile.TemporaryDirectory(prefix=f"gridfm-{name}-"))
    environment = {
        **os.environ,
        # The ServerApp and ClientApp subprocesses are found through the PATH.
        "PATH": f"{_bin_dir()}{os.pathsep}{os.environ.get('PATH', '')}",
        "FLWR_HOME": home,
        # Python buffers its output in a pipe, which would delay the log lines.
        "PYTHONUNBUFFERED": "1",
        **env,
    }
    try:
        process = subprocess.Popen(
            command,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    except OSError as err:
        raise RuntimeError(
            f"Cannot start {name} ({command[0]}): {err.strerror}."
        ) from err
    reader = threading.Thread(
        target=_print_lines,
        kwargs={"process": process, "prefix": f"{name:<{width}} | "},
        daemon=True,
    )
    # Added before anything else can fail, so that it is stopped in any case.
    children.append(_Child(name=name, process=process, reader=reader))
    reader.start()


def _print_lines(process: subprocess.Popen[bytes], prefix: str) -> None:
    """Write every output line of a process to standard output with a prefix.

    Reads until the output of the process closes. Lines that cannot be written,
    such as after the terminal closed, are dropped.

    Args:
        process:
          The process, started with its output piped.
        prefix:
          Text put before every line.
    """
    assert process.stdout is not None
    for line in process.stdout:
        text = f"{prefix}{line.decode(errors='replace').rstrip()}\n"
        # The output of the processes goes to standard output, as with
        # `docker compose up`, and the messages of gridfm to the log on standard
        # error. Keep reading after a failed write, so the process never blocks on
        # a full pipe.
        with _OUTPUT_LOCK, contextlib.suppress(OSError, ValueError):
            sys.stdout.write(text)
            sys.stdout.flush()


def _stop(children: list[_Child]) -> None:
    """Stop process groups with SIGTERM, then SIGKILL after 10 seconds.

    Ignores SIGINT, SIGTERM and SIGHUP from then on.

    Args:
        children:
          The started processes. Groups that are already gone are ignored.
    """
    # A stop signal must not interrupt the stopping. The handlers are restored later
    # by `_stop_on_signals`.
    for sig in _STOP_SIGNALS:
        signal.signal(sig, signal.SIG_IGN)
    for child in children:
        _signal(pid=child.process.pid, sig=signal.SIGTERM)
    deadline = time.monotonic() + _STOP_TIMEOUT
    for child in children:
        with contextlib.suppress(subprocess.TimeoutExpired):
            child.process.wait(timeout=max(deadline - time.monotonic(), 0.0))
    # A group outlives its leader while ClientApp or ServerApp children run.
    for child in children:
        _signal(pid=child.process.pid, sig=signal.SIGKILL)
        child.process.wait()
    for child in children:
        child.reader.join(timeout=_READER_TIMEOUT)


def _bin_dir() -> Path:
    """Return the `bin` folder of the running Python environment."""
    return Path(sys.executable).parent


def _signal(pid: int, sig: signal.Signals) -> None:
    """Send a signal to the process group of `pid`, ignoring a gone group."""
    with contextlib.suppress(ProcessLookupError):
        os.killpg(pid, sig)

#!/bin/bash
#SBATCH --job-name=gridfm
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=3
#SBATCH --mem=6G
#SBATCH --gres=gpu:1
#SBATCH --time=04:00:00
# Runs one experiment on a federation on one node: starts the federation with the
# local backend, waits for its SuperLink, runs the experiment and stops the federation.
#
# Usage, from the repository folder after `uv run gridfm data <federation>`:
#
#   sbatch [sbatch options] slurm/federation.sbatch <federation> <experiment>
#
# The defaults above fit a federation of two clients: 1 CPU and 2 GB for the server and
# 1 CPU and 2 GB per client, which trains with one thread. Override them with sbatch
# options such as --cpus-per-task, --mem, --gres=none or --time. The log is Slurm's
# default, slurm-<job ID>.out in the folder of `sbatch`. The results are in
# outputs/<federation>/<experiment>/<timestamp>/.
#
# GRIDFM_VENV is the virtual environment (default: the repository's .venv) and
# GRIDFM_LAUNCHER an optional command prefix such as `apptainer exec image.sif`.

set -Eeuo pipefail

readonly USAGE="Usage: sbatch slurm/federation.sbatch <federation> <experiment>"
if (($# != 2)); then
    echo "${USAGE}" >&2
    exit 2
fi
readonly FEDERATION="$1"
readonly EXPERIMENT="$2"
# The port of the SuperLink, SUPERLINK_PORT in gridfm_cli/flower.py.
readonly SUPERLINK_PORT=8000
readonly READY_TIMEOUT_SECONDS=300

log() {
    echo "[federation.sbatch] $*" >&2
}

# Slurm runs a copy of this script in the folder of `sbatch`, which must be the
# repository, where the project, its data and its outputs are.
if [[ ! -f slurm/federation.sbatch || ! -d flower_app ]]; then
    log "Submit the job from the repository folder. ${USAGE}"
    exit 2
fi

# shellcheck disable=SC1091
source "${GRIDFM_VENV:-.venv}/bin/activate"

# The launcher is a command prefix that may have several words, so it is unquoted.
# shellcheck disable=SC2206
readonly LAUNCHER=(${GRIDFM_LAUNCHER:-})

federation_pid=""
experiment_pid=""

# Stops the experiment and the federation, which stops its processes on SIGTERM. Runs
# on exit, and on SIGTERM from `scancel` or the time limit. shellcheck does not follow
# the traps, so it would call the body unreachable.
# shellcheck disable=SC2317
stop() {
    trap - EXIT TERM INT
    if [[ -n "${experiment_pid}" ]] && kill -0 "${experiment_pid}" 2>/dev/null; then
        kill -TERM "${experiment_pid}" 2>/dev/null || true
        wait "${experiment_pid}" 2>/dev/null || true
    fi
    if [[ -n "${federation_pid}" ]] && kill -0 "${federation_pid}" 2>/dev/null; then
        log "Stopping the federation..."
        kill -TERM "${federation_pid}" 2>/dev/null || true
        wait "${federation_pid}" 2>/dev/null || true
    fi
}
trap stop EXIT
trap 'stop; exit 143' TERM INT

superlink_answers() {
    (: <"/dev/tcp/127.0.0.1/${SUPERLINK_PORT}") 2>/dev/null
}

# Another job's SuperLink on this node would pass the wait below and get the experiment.
if superlink_answers; then
    log "Port ${SUPERLINK_PORT} of 127.0.0.1 is in use on $(hostname), maybe by" \
        "another federation. Submit with --exclusive to get a node of your own."
    exit 1
fi

log "Starting ${FEDERATION} in job ${SLURM_JOB_ID:-?} on $(hostname)..."
"${LAUNCHER[@]}" gridfm up "${FEDERATION}" --backend local &
federation_pid=$!

deadline=$((SECONDS + READY_TIMEOUT_SECONDS))
until superlink_answers; do
    if ! kill -0 "${federation_pid}" 2>/dev/null; then
        log "The federation stopped before its SuperLink answered."
        exit 1
    fi
    if ((SECONDS >= deadline)); then
        log "The SuperLink did not answer within ${READY_TIMEOUT_SECONDS} s."
        exit 1
    fi
    sleep 2
done

log "Running ${EXPERIMENT}..."
# In the background, so that the trap runs as soon as a signal arrives.
"${LAUNCHER[@]}" gridfm run "${EXPERIMENT}" --backend local &
experiment_pid=$!
status=0
wait "${experiment_pid}" || status=$?
experiment_pid=""
log "${EXPERIMENT} exited with code ${status}."
exit "${status}"

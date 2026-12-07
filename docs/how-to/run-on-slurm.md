# How to Run an Experiment on Slurm

This guide shows you how to train an experiment on a Slurm cluster by submitting the job
script `slurm/federation.sbatch`. It applies when you can log in to a node that submits
jobs and that the compute nodes can reach over a shared file system.

Each job runs one experiment on one node. It starts the federation with the `local`
backend, the SuperLink and one SuperNode per client from a virtual environment, runs the
experiment, stops the federation and ends. Flower only uses `127.0.0.1` of the node.

Prerequisites:

- A login node with `sbatch`, a C++ compiler and
  [uv](https://docs.astral.sh/uv/getting-started/installation/)
- A checkout of this repository on a file system that the login node and the compute
  nodes share, at the same path

## Steps

1. Install the project on the login node:

   ```bash
   uv sync
   ```

   The compute nodes start Flower from this environment. If it must live elsewhere, such
   as on a faster file system, create it there and export its folder:

   ```bash
   export GRIDFM_VENV=<path/to/venv>
   ```

2. Generate the client data on the login node, so that it is on the shared file system:

   ```bash
   uv run gridfm data <federation>
   ```

3. If the compute nodes need a container to run Flower, export the command prefix. The
   job then starts `gridfm` behind it. This path is not yet tested:

   ```bash
   export GRIDFM_LAUNCHER="apptainer exec <image.sif>"
   ```

4. Submit the experiment from the repository folder:

   ```bash
   sbatch slurm/federation.sbatch <federation> <experiment>
   ```

   The job requests 3 CPUs, 6 GB of memory and one GPU, which the SuperNodes share, for
   at most 4 hours. That fits a federation of two clients: 1 CPU and 2 GB for the server
   and 1 CPU and 2 GB per client. Put `sbatch` options before the script to change them,
   or to choose an account and a partition. GPUs are not yet tested on a real cluster:

   ```bash
   sbatch --account=<account> --partition=<partition> --gres=none --time=01:00:00 \
       slurm/federation.sbatch <federation> <experiment>
   ```

   `sbatch` passes your environment, including `GRIDFM_VENV` and `GRIDFM_LAUNCHER`, on
   to the job. Submit from a login-node shell, not from inside an `salloc` or `srun`
   session, whose `SLURM_*` variables the job would also get.

5. Wait for the job to end. `squeue --me` lists it while it is queued (`PD`) or running
   (`R`). It logs to `slurm-<job ID>.out` in the repository folder. To stop it early:

   ```bash
   scancel <job ID>
   ```

## Confirm the Experiment Ran

The log ends with `<experiment> exited with code 0.`, and the run's results are in
`outputs/<federation>/<experiment>/<timestamp>/`.

## Run Several Experiments

Submit one job per experiment. Each job starts its own federation, and jobs on the same
node collide on port 8000 of `127.0.0.1`: the second job stops with an error before it
starts its federation. Ask for whole nodes with `--exclusive` if your site packs several
jobs on one node.

## Offline Compute Nodes

The SuperLink starts with `--disable-runtime-dependency-installation`, because Flower
1.45 would otherwise install app dependencies at run time, and SuperNodes install
nothing by default. Install everything on the login node in step 1 and keep the
repository on the shared file system.

## Security

The job starts Flower with `--insecure`: no TLS and no client authentication. The
SuperLink listens only on `127.0.0.1` of its node, so it is not reachable from the
cluster network. Other users' processes on the same node can still reach it and submit a
run, which is arbitrary Python that executes as your user. Use the job script only where
you trust the users who share your nodes, or ask for whole nodes with `--exclusive`.

To try the job script before using a cluster, follow
[How to Test on a Local Slurm Cluster](test-on-a-local-slurm-cluster.md).

# How to Test on a Local Slurm Cluster

This guide shows you how to submit the Slurm job script `slurm/federation.sbatch` to a
small Slurm cluster in Docker, so that you can test it without access to a real cluster.

The cluster is the
[slurm-docker-cluster](https://github.com/giovtorres/slurm-docker-cluster), a git
submodule in `slurm/slurm-docker-cluster/`, with the changes in `slurm/test-cluster/`.
It has a controller, `slurmctld`, which plays the login node, and two CPU nodes in the
partition `cpu`, each with all of the host's CPUs. Every node mounts the repository at
`/workspace` and has the project's environment in `/opt/venv`.

Prerequisites:

- Docker with Docker Compose
- Generated client data, from `uv run gridfm data <federation>`

## Steps

1. Fetch the submodule, then build and start the cluster. The first build compiles Slurm
   and installs the project's dependencies, which takes a long time. Later starts reuse
   the images:

   ```bash
   make slurm-cluster
   ```

2. Submit an experiment from the controller. It runs in the repository folder, as on a
   login node. The nodes have no GPU, so request none:

   ```bash
   docker compose -f slurm/test-cluster/compose.yml exec slurmctld \
       sbatch --gres=none slurm/federation.sbatch <federation> <experiment>
   ```

   `sbatch` prints the job ID and returns. The job runs the experiment and ends.

3. Follow the job until it leaves the queue, and read its log:

   ```bash
   docker compose -f slurm/test-cluster/compose.yml exec slurmctld squeue
   cat slurm-<job ID>.out
   ```

4. Stop the cluster and delete its volumes:

   ```bash
   make slurm-cluster-down
   ```

## Confirm the Cluster Works

After step 3, the log ends with `<experiment> exited with code 0.` and the results are
in `outputs/<federation>/<experiment>/<timestamp>/`. The cluster runs as root, so the
files it writes belong to root, as with the `docker` backend.

## Test with a GPU

On a host with an NVIDIA GPU, a driver that supports CUDA 13.1 and the
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html),
the cluster can also have a GPU node, `g1`, in the partition `gpu`:

1. Stop the CPU cluster, if it runs, and build and start the cluster with the GPU node.
   This builds Slurm again, on NVIDIA's CUDA images:

   ```bash
   make slurm-cluster-down
   make slurm-cluster GPU=true
   ```

2. Submit to the partition `gpu`, without `--gres=none`, so that the job gets its
   default of one GPU:

   ```bash
   docker compose -f slurm/test-cluster/compose.yml exec slurmctld \
       sbatch --partition=gpu slurm/federation.sbatch <federation> <experiment>
   ```

`make slurm-cluster-down` deletes the volumes, which hold the cluster's Slurm
configuration, so run it whenever you switch between the CPU and the GPU cluster.

## Update the Project's Dependencies

The nodes run the code of your checkout, but their Python packages are baked into the
image. After a change to `pyproject.toml` or `uv.lock`, run step 1 again to rebuild.

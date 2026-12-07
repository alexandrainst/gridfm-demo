# Node image of the local Slurm test cluster (compose.yml): the Slurm image of
# slurm-docker-cluster plus the project's Python environment in /opt/venv. Built with
# the repository as its context. The base image already has the C++ compiler that
# torch-scatter needs and git for the gridfm dependencies.
FROM slurm

COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /uvx /usr/local/bin/

# uv installs its own Python, as the system Python lacks the headers that torch-scatter
# builds with.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_INSTALL_DIR=/opt/uv-python \
    UV_PYTHON=3.12 \
    UV_PYTHON_PREFERENCE=only-managed \
    UV_LINK_MODE=copy

# The project is installed in editable mode from /workspace, where every node mounts
# the repository at run time, so the jobs run the code of the checkout. The
# dependencies are installed first, in their own layer, so that a change of the code
# reinstalls only the project and a change of the dependencies needs a rebuild.
WORKDIR /workspace
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --all-extras --no-cache --no-install-project
COPY README.md ./
COPY flower_app flower_app
COPY gridfm_cli gridfm_cli
RUN uv sync --frozen --all-extras --no-cache

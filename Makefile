# This ensures that we can call `make <target>` even if `<target>` exists as a file or
# directory.
.PHONY: help install install-dependencies install-pre-commit test check \
	format-markdown tree slurm-cluster slurm-cluster-down

SLURM_CLUSTER := docker compose -f slurm/test-cluster/compose.yml
# `make slurm-cluster GPU=true` adds a GPU worker, which needs an NVIDIA GPU and the
# NVIDIA Container Toolkit. The Slurm image is then built on NVIDIA's CUDA images, as
# the .env.example of slurm-docker-cluster describes.
GPU ?= false
ifeq ($(GPU),true)
SLURM_CLUSTER_UP := GPU_ENABLE=true \
	BUILDER_BASE=nvidia/cuda:13.1.1-devel-rockylinux9 \
	RUNTIME_BASE=nvidia/cuda:13.1.1-base-rockylinux9 \
	$(SLURM_CLUSTER) --profile gpu
else
SLURM_CLUSTER_UP := $(SLURM_CLUSTER)
endif

# Colors, only when the output is a terminal and NO_COLOR is unset (https://no-color.org).
# GNU Make 4.1 and later set MAKE_TERMOUT when the output is a terminal.
ifeq ($(if $(NO_COLOR),,$(MAKE_TERMOUT)),)
BOLD :=
CYAN :=
GREEN :=
RESET :=
else
BOLD := \033[1m
CYAN := \033[36m
GREEN := \033[32m
RESET := \033[0m
endif
# The prefixes of the lines that start and end a slow step.
STEP := $(CYAN)▶$(RESET)
DONE := $(GREEN)✔$(RESET)

# `make` without a target shows the help.
.DEFAULT_GOAL := help

# Lists the targets that have a `##` comment, under the `##@` headers above them.
help:
	@awk 'BEGIN {FS = ":.*## "; printf "Usage: make $(CYAN)<target>$(RESET) [GPU=true]\n"} \
		/^##@/ {printf "\n$(BOLD)%s$(RESET)\n", substr($$0, 5)} \
		/^[a-zA-Z0-9_-]+:.*## / {printf "  $(CYAN)%-20s$(RESET) %s\n", $$1, $$2}' \
		$(MAKEFILE_LIST)

##@ Setup

install:  ## Install the project and its dependencies
	@printf '$(STEP) Installing the gridfm-demo project...\n'
	@$(MAKE) --quiet install-dependencies
	@printf '$(DONE) Installed. Activate the environment with $(BOLD)source .venv/bin/activate$(RESET).\n'
	@printf '  This is a uv project: add a dependency with $(BOLD)uv add <package>$(RESET) and remove one with $(BOLD)uv remove <package>$(RESET).\n'

install-dependencies:
	@uv sync --all-extras --all-groups

install-pre-commit:  ## Install the git hooks that check each commit
	@uv run pre-commit install
	@uv run pre-commit autoupdate

##@ Development

test:  ## Run the tests
	@uv run pytest && uv run readme-cov

check:  ## Lint, format and type-check the code
	@uv run pre-commit run --files $$(git ls-files --cached --others --exclude-standard)

format-markdown:  ## Wrap and fix the Markdown files
	## markdownlint-cli2 does not support wrapping lines at 88 characters, so we use Prettier to wrap lines at 88 characters and then use markdownlint-cli2 to fix any remaining issues.
	prettier --write --prose-wrap=always --print-width=88 $(shell git ls-files '*.md')
	markdownlint-cli2 --fix $(shell git ls-files '*.md')

tree:  ## Print the folder tree
	@tree -a --gitignore -I .git .

##@ Slurm test cluster

slurm-cluster:  ## Build and start the cluster; GPU=true adds a GPU node
	@printf '$(STEP) Building and starting the Slurm test cluster$(if $(filter true,$(GPU)), with a GPU node)...\n'
	@git submodule update --init slurm/slurm-docker-cluster
	@$(SLURM_CLUSTER_UP) up -d --build --wait
	@printf '\n$(DONE) The Slurm test cluster is running. Submit a job with:\n\n'
	@printf '    $(BOLD)$(SLURM_CLUSTER) exec slurmctld \\\n        sbatch %s slurm/federation.sbatch <federation> <experiment>$(RESET)\n\n' \
		'$(if $(filter true,$(GPU)),--partition=gpu,--gres=none)'
	@printf '  Stop it with $(BOLD)make slurm-cluster-down$(RESET).\n'

slurm-cluster-down:  ## Stop the cluster and delete its volumes
	@printf '$(STEP) Stopping the Slurm test cluster...\n'
	@$(SLURM_CLUSTER) --profile gpu down --volumes
	@printf '$(DONE) The Slurm test cluster is stopped and its volumes are deleted.\n'

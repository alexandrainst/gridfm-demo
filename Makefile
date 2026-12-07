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

help:
	@grep -E '^[0-9a-zA-Z_-]+:.*?## .*$$' Makefile | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-30s\033[0m %s\n", $$1, $$2}'

install: ## Install dependencies
	@echo "Installing the 'gridfm-demo' project..."
	@$(MAKE) --quiet install-dependencies
	@echo "Installed the 'gridfm-demo' project! You can now activate your virtual environment with 'source .venv/bin/activate'."
	@echo "Note that this is a 'uv' project. Use 'uv add <package>' to install new dependencies and 'uv remove <package>' to remove them."

install-dependencies:
	@uv sync --all-extras --all-groups

install-pre-commit:
	@uv run pre-commit install
	@uv run pre-commit autoupdate

test:  ## Run tests
	@uv run pytest && uv run readme-cov

check:  ## Lint, format, and type-check the code
	@uv run pre-commit run --files $$(git ls-files --cached --others --exclude-standard)

format-markdown:
	## markdownlint-cli2 does not support wrapping lines at 88 characters, so we use Prettier to wrap lines at 88 characters and then use markdownlint-cli2 to fix any remaining issues.
	prettier --write --prose-wrap=always --print-width=88 $(shell git ls-files '*.md')
	markdownlint-cli2 --fix $(shell git ls-files '*.md')

tree:  ## Print directory tree
	@tree -a --gitignore -I .git .

slurm-cluster:  ## Build and start the local Slurm test cluster, with GPU=true a GPU node
	@git submodule update --init slurm/slurm-docker-cluster
	@$(SLURM_CLUSTER_UP) up -d --build --wait

slurm-cluster-down:  ## Stop the local Slurm test cluster and delete its volumes
	@$(SLURM_CLUSTER) --profile gpu down --volumes

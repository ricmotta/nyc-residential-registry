#!/usr/bin/env bash
# One-time setup inside the coding container (ADR 0011).
set -euo pipefail

workspace=/workspaces/nyc-residential-registry

# Interactive shells also derive the service endpoints from .env.
grep -q 'container-env.sh' ~/.bashrc || echo ". ${workspace}/.devcontainer/container-env.sh" >> ~/.bashrc

git config --global --add safe.directory "$workspace"

if [ -n "${GH_TOKEN:-}" ]; then
  # Commit identity is the token's own GitHub account, with its noreply email,
  # so no personal details live in this repository.
  login=$(gh api user --jq .login)
  id=$(gh api user --jq .id)
  git config --global user.name "$login"
  git config --global user.email "${id}+${login}@users.noreply.github.com"
  # git pushes through gh, which uses the scoped token.
  gh auth setup-git
else
  echo "post-create: NYC_REGISTRY_GH_TOKEN was not set on the host; gh, commits and pushes will not work." >&2
fi

uv sync --locked

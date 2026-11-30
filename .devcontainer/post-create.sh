#!/usr/bin/env bash
# One-time setup inside the coding container (ADR 0011).
set -euo pipefail

git config --global user.name "ricmotta"
git config --global user.email "64287235+ricmotta@users.noreply.github.com"
git config --global --add safe.directory /workspaces/nyc-residential-registry

if [ -n "${GH_TOKEN:-}" ]; then
  # git pushes through gh, which uses the scoped token.
  gh auth setup-git
else
  echo "post-create: GH_TOKEN is not set; gh and git push will not work." >&2
fi

uv sync --locked

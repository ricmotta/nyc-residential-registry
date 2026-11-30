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

# Agent skills (AGENTS.md requires mattpocock-skills:code-review for self-review).
# Installed from the marketplace, never copied from the host's ~/.claude; kept in
# the Claude Code config volume, so this is a no-op after the first run.
skills_plugin=mattpocock-skills@claude-plugins-official
skills_version=1.3.1
if ! claude plugin marketplace list | grep -q 'claude-plugins-official'; then
  claude plugin marketplace add anthropics/claude-plugins-official
fi
if ! claude plugin list | grep -q "$skills_plugin"; then
  claude plugin install "$skills_plugin" --scope user
fi
installed=$(claude plugin list | grep -A1 "$skills_plugin" | awk '/Version:/ {print $2}')
if [ "$installed" != "$skills_version" ]; then
  echo "post-create: $skills_plugin is at version ${installed:-unknown}, expected $skills_version; update skills_version here if the change is intended." >&2
fi

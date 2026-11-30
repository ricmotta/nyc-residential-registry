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
plugin_version() {
  claude plugin list --json | python3 -c '
import json, sys
wanted = sys.argv[1]
print(next((p["version"] for p in json.load(sys.stdin) if p["id"] == wanted), ""))
' "$skills_plugin"
}
marketplaces=$(claude plugin marketplace list)
if ! grep -qF 'claude-plugins-official' <<<"$marketplaces"; then
  claude plugin marketplace add anthropics/claude-plugins-official
fi
if [ -z "$(plugin_version)" ]; then
  claude plugin install "$skills_plugin" --scope user
fi
installed=$(plugin_version)
if [ "$installed" != "$skills_version" ]; then
  # The install command takes no version, so a new upstream release fails here
  # loudly instead of silently changing the skills agents rely on.
  echo "post-create: $skills_plugin is at version ${installed:-none}, expected $skills_version. Review the release, then update skills_version here." >&2
  exit 1
fi
echo "post-create: $skills_plugin $installed installed (check: claude plugin details $skills_plugin)."

#!/usr/bin/env bash
# Checks, from inside the coding container, that it is isolated from the host
# (ADR 0011). Exits non-zero on the first failure, printing what leaked.
set -uo pipefail

workspace=/workspaces/nyc-residential-registry
claude_config=/home/vscode/.claude
failed=0

fail() {
  echo "FAIL: $1" >&2
  failed=1
}
pass() { echo "ok:   $1"; }

# 1. No Docker socket: it would let the session start a container mounting any host folder.
if [ -e /var/run/docker.sock ] || [ -e /run/docker.sock ]; then
  fail "a Docker socket is mounted"
else
  pass "no Docker socket"
fi

# 2. Not privileged: CAP_SYS_ADMIN (bit 21) must be absent from the bounding set,
#    which limits root too (the vscode user has sudo).
cap_bnd=$(awk '/^CapBnd:/ {print $2}' /proc/self/status)
if (( (16#$cap_bnd >> 21) & 1 )); then
  fail "the container has CAP_SYS_ADMIN (privileged or extra capabilities)"
else
  pass "no CAP_SYS_ADMIN"
fi

# 3. No host folders other than this repository (/vscode is the VS Code server volume): list every mount point that is
#    not part of a plain container and is not one of the two expected mounts.
unexpected=$(awk '{print $5}' /proc/self/mountinfo | sort -u | grep -vE \
  "^(/|/proc(/.*)?|/sys(/.*)?|/dev(/.*)?|/etc/(hosts|hostname|resolv\.conf)|/vscode|${workspace}|${claude_config})$" || true)
if [ -n "$unexpected" ]; then
  fail "unexpected mounts: $(echo "$unexpected" | tr '\n' ' ')"
else
  pass "only the repository and the Claude Code volume are mounted"
fi

# 4. No forwarded SSH agent.
if [ -n "${SSH_AUTH_SOCK:-}" ]; then
  fail "SSH_AUTH_SOCK is set ($SSH_AUTH_SOCK)"
else
  pass "no SSH agent"
fi

# 5. No forwarded Git credential helper: only gh, or none.
helpers=$(git config --get-all credential.helper 2>/dev/null; \
  git config --get-regexp '^credential\..*\.helper$' 2>/dev/null | awk '{print $2}')
foreign=$(echo "$helpers" | grep -v '^$' | grep -vE '(^|/)gh auth git-credential$|^$' || true)
if [ -n "$foreign" ]; then
  fail "a non-gh Git credential helper is configured: $(echo "$foreign" | tr '\n' ' ')"
else
  pass "no host Git credential helper"
fi

# 6. GitHub access only through the scoped token.
if [ -z "${GH_TOKEN:-}" ]; then
  fail "GH_TOKEN is not set"
elif gh repo view ricmotta/nyc-residential-registry --json name >/dev/null 2>&1; then
  pass "gh reaches this repository with GH_TOKEN"
else
  fail "gh cannot reach this repository with GH_TOKEN"
fi

if [ "$failed" -ne 0 ]; then
  echo "Isolation check FAILED." >&2
  exit 1
fi
echo "Isolation check passed. The owner still checks by hand that cloning the private Holdout Scenarios repository fails here."

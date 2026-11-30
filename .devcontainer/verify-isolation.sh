#!/usr/bin/env bash
# Checks, from inside the coding container, that it is isolated from the host
# (ADR 0011). Runs every check, prints each leak found, and exits non-zero if
# any check failed.
set -uo pipefail

workspace=/workspaces/nyc-residential-registry
claude_config=/home/vscode/.claude
repo_slug=ricmotta/nyc-residential-registry
# Docker's default capability bounding set (unprivileged container, no --cap-add).
docker_default_caps=a80425fb
failed=0

fail() {
  echo "FAIL: $1" >&2
  failed=1
}
pass() { echo "ok:   $1"; }

# 1. No Docker daemon access: it would let the session start a container that
#    mounts any host folder.
sockets=$(find / -xdev \( -path /proc -o -path /sys \) -prune -o -type s -name 'docker.sock' -print 2>/dev/null)
if [ -n "$sockets" ] || [ -n "${DOCKER_HOST:-}" ]; then
  fail "Docker daemon reachable: ${sockets} ${DOCKER_HOST:-}"
else
  pass "no Docker socket and no DOCKER_HOST"
fi

# 2. No capabilities beyond Docker's default bounding set, which limits root too
#    (the vscode user has sudo). Catches --privileged and any --cap-add.
cap_bnd=$(awk '/^CapBnd:/ {print $2}' /proc/self/status)
extra=$(( 16#$cap_bnd & ~16#$docker_default_caps ))
if [ "$extra" -ne 0 ]; then
  fail "capabilities beyond Docker's default (CapBnd ${cap_bnd})"
else
  pass "default capabilities only"
fi

# 3. Mounts. mountinfo field 4 is the source path inside its filesystem,
#    field 5 the mount point. Allowed: the plain container's own mounts, this
#    repository (exactly, not a parent folder) and the Claude Code volume.
mounts_failed=0
while read -r root point; do
  case "$point" in
    /|/proc|/proc/*|/sys|/sys/*|/dev|/dev/pts|/dev/mqueue|/dev/shm|/etc/hosts|/etc/hostname|/etc/resolv.conf)
      ;;
    "$workspace")
      case "$root" in
        */nyc-residential-registry) ;;
        *) fail "the workspace mount comes from ${root}, not from this repository alone"; mounts_failed=1 ;;
      esac
      ;;
    "$claude_config")
      case "$root" in
        */volumes/nyc-registry-claude-config/_data) ;;
        *) fail "${claude_config} is not the Docker volume (source ${root})"; mounts_failed=1 ;;
      esac
      ;;
    *)
      fail "unexpected mount ${point} (source ${root})"; mounts_failed=1
      ;;
  esac
done < <(awk '{print $4, $5}' /proc/self/mountinfo | sort -u)
[ "$mounts_failed" -eq 0 ] && pass "only this repository and the Claude Code volume are mounted"

# 4. No forwarded SSH agent or editor channels back to the host.
leaks=""
[ -n "${SSH_AUTH_SOCK:-}" ] && leaks="$leaks SSH_AUTH_SOCK"
[ -n "${REMOTE_CONTAINERS_IPC:-}" ] && leaks="$leaks REMOTE_CONTAINERS_IPC"
[ -n "${VSCODE_IPC_HOOK_CLI:-}" ] && leaks="$leaks VSCODE_IPC_HOOK_CLI"
agent_sockets=$(find /tmp -maxdepth 2 -type s \( -name 'vscode-ssh-auth-*' -o -name 'vscode-git-*' -o -name 'ssh-*' \) 2>/dev/null)
[ -n "$agent_sockets" ] && leaks="$leaks $agent_sockets"
if [ -n "$leaks" ]; then
  fail "channels to the host:${leaks}"
else
  pass "no SSH agent or editor channels"
fi

# 5. Git config holds only what post-create.sh sets: no copied host .gitconfig,
#    no host credential helper.
foreign=""
if [ -f "$HOME/.gitconfig" ]; then
  foreign=$(git config --global --list --name-only 2>&1 | grep -vxE \
    'user\.name|user\.email|safe\.directory|credential\.https://(gist\.)?github\.com\.helper' || true)
fi
if [ -n "$foreign" ]; then
  fail "unexpected global git config: $(echo "$foreign" | tr '\n' ' ')"
fi
helpers=$(git config --get-regexp '^credential\..*helper$' 2>&1 | cut -d' ' -f2- | grep -v '^$' || true)
foreign_helpers=$(echo "$helpers" | grep -vE '^!?(/usr/bin/)?gh auth git-credential$' | grep -v '^$' || true)
if [ -n "$foreign_helpers" ]; then
  fail "a non-gh Git credential helper is configured: $(echo "$foreign_helpers" | tr '\n' ' ')"
fi
[ -z "$foreign" ] && [ -z "$foreign_helpers" ] && pass "git config and credential helper are the container's own"

# 6. GitHub access only through the scoped token, and only to this repository.
if [ -z "${GH_TOKEN:-}" ]; then
  fail "GH_TOKEN is not set (set NYC_REGISTRY_GH_TOKEN on the host)"
else
  if ! out=$(gh repo view "$repo_slug" --json name 2>&1); then
    fail "gh cannot reach ${repo_slug}: ${out}"
  fi
  # A fine-grained token can always read public repositories, so those are
  # listed too; what must never appear is any private repository, such as the
  # Holdout Scenarios one.
  if ! private=$(gh api --paginate user/repos --jq '.[] | select(.private) | .full_name' 2>&1); then
    fail "cannot list the token's repositories: ${private}"
  elif [ -n "$private" ]; then
    fail "the token reaches private repositories: $(echo "$private" | tr '\n' ' ')"
  else
    public=$(gh api --paginate user/repos --jq '.[].full_name' 2>&1 | grep -vx "$repo_slug" | tr '\n' ' ')
    pass "the token reaches no private repository (other public ones it can read: ${public:-none})"
  fi
fi

if [ "$failed" -ne 0 ]; then
  echo "Isolation check FAILED." >&2
  exit 1
fi
echo "Isolation check passed. The owner still checks by hand, inside the container, that the Holdout Scenarios clone is absent and that cloning that private repository fails."

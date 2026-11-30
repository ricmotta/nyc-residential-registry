# Coding sessions run here, isolated from the host (ADR 0011).
# Base image pinned by digest (tag 1-3.12-bookworm).
FROM mcr.microsoft.com/devcontainers/python@sha256:7876580dc67fd460fd962f004cbeb480027e9bbc0657096f1087db11f9eaff39

ARG GH_VERSION=2.106.0
ARG UV_VERSION=0.13.9
ARG CLAUDE_CODE_VERSION=2.1.332

# GitHub CLI, from its official apt repository. The base image's Yarn apt
# source fails its signature check and is not needed, so it is removed.
RUN rm -f /etc/apt/sources.list.d/yarn.list \
    && mkdir -p -m 755 /etc/apt/keyrings \
    && curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg \
       -o /etc/apt/keyrings/githubcli-archive-keyring.gpg \
    && chmod go+r /etc/apt/keyrings/githubcli-archive-keyring.gpg \
    && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
       > /etc/apt/sources.list.d/github-cli.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends "gh=${GH_VERSION}" \
    && rm -rf /var/lib/apt/lists/*

# uv, same version as CI.
RUN pip install --no-cache-dir "uv==${UV_VERSION}"

USER vscode

# The Claude Code config volume is mounted here; creating the folder first makes
# Docker initialise the volume owned by vscode instead of root.
RUN mkdir -p /home/vscode/.claude

# Claude Code, native installer, pinned version.
RUN curl -fsSL https://claude.ai/install.sh | bash -s "${CLAUDE_CODE_VERSION}"
ENV PATH="/home/vscode/.local/bin:${PATH}"

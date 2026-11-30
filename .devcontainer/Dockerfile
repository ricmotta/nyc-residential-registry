# Coding sessions run here, isolated from the host (ADR 0011).
FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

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
    && apt-get install -y --no-install-recommends gh \
    && rm -rf /var/lib/apt/lists/*

# uv, same version as CI.
RUN pip install --no-cache-dir uv==0.13.9

USER vscode

# Claude Code, native installer.
RUN curl -fsSL https://claude.ai/install.sh | bash
ENV PATH="/home/vscode/.local/bin:${PATH}"

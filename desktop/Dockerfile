# The build image for the desktop .deb: Debian bookworm, so the package installs on bookworm and anything newer.
#   docker build -f desktop/Dockerfile desktop/
ARG DEBIAN_RELEASE=bookworm
FROM debian:${DEBIAN_RELEASE}-slim

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    RUSTUP_HOME=/opt/rustup \
    CARGO_INSTALL_ROOT=/opt/cargo \
    PATH=/opt/cargo/bin:$PATH

# What Tauri builds against (Tauri's Linux prerequisites), and what the build script calls
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      build-essential curl ca-certificates file git pkg-config \
      libwebkit2gtk-4.1-dev libayatana-appindicator3-dev librsvg2-dev libssl-dev libxdo-dev patchelf \
      python3 dpkg-dev \
 && rm -rf /var/lib/apt/lists/*

# Rust, from rustup's installer: the build's compiler only; nothing of it ships in the .deb
RUN curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs -o /tmp/rustup-init.sh \
 && CARGO_HOME=/opt/cargo sh /tmp/rustup-init.sh -y --profile minimal --default-toolchain stable --no-modify-path \
 && rm /tmp/rustup-init.sh

# The Tauri CLI as a Cargo command (`cargo tauri`), so the build needs no Node
RUN CARGO_HOME=/opt/cargo cargo install tauri-cli --version '^2' --locked \
 && rm -rf /opt/cargo/registry /opt/cargo/git \
 && chmod -R a+rX /opt/rustup /opt/cargo

# Jenkins runs the container as its own user: crates download to a cargo folder inside the workspace
ENV CARGO_HOME=/tmp/cargo-home

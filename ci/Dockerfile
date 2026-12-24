# The CI image (#45): Debian plus the open-source tools garden uses, nothing else.
#   docker build --build-arg DEBIAN_RELEASE=trixie -f ci/Dockerfile ci/
# DEBIAN_RELEASE picks the Python under test: bookworm has 3.11, trixie 3.13.
ARG DEBIAN_RELEASE=bookworm
FROM debian:${DEBIAN_RELEASE}-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_BREAK_SYSTEM_PACKAGES=1 \
    PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright \
    LANG=C.UTF-8

# The same packages the README's "Try it" installs, plus perl (prove), fonts for the report, coverage.py (#253),
# and python3-icalendar, a second parser that reads garden's calendar (0475; @hesco, in chat, 2026-12-24 10:55)
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      git ca-certificates \
      python3 python3-venv python3-pip \
      libreoffice-calc-nogui python3-uno \
      python3-pypdf python3-matplotlib python3-dulwich \
      python3-coverage python3-icalendar \
      perl fonts-dejavu-core fonts-liberation \
 && rm -rf /var/lib/apt/lists/*

# TAP output for unittest, Textual (garden docs, a dependency of garden: #201), and Playwright's Chromium for the report's photo stage. System-wide, so the CI
# virtualenvs made with --system-site-packages see them.
RUN pip3 install --no-cache-dir playwright tap.py textual \
 && playwright install --with-deps chromium \
 && chmod -R a+rX "$PLAYWRIGHT_BROWSERS_PATH" \
 && rm -rf /var/lib/apt/lists/*

#!/usr/bin/env bash
# Paste this whole file into the cloud environment's "Setup script" box.
set -euo pipefail
S=""; [ "$(id -u)" = 0 ] || S="sudo"
command -v ffmpeg >/dev/null || { $S apt-get update -qq; $S apt-get install -y -qq ffmpeg; }
pip install -q "requests>=2.31" "openpyxl>=3.1" "numpy>=1.26" pytest || pip install -q --break-system-packages "requests>=2.31" "openpyxl>=3.1" "numpy>=1.26" pytest

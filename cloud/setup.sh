#!/usr/bin/env bash
# Paste this whole file into the cloud environment's "Setup script" box. The GitHub backup job uses it too.
set -euo pipefail
S=""; [ "$(id -u)" = 0 ] || S="sudo"
command -v ffmpeg >/dev/null || { $S apt-get update -qq; $S apt-get install -y -qq ffmpeg; }
pip install -q "requests>=2.31" "openpyxl>=3.1" "numpy>=1.26" pytest kokoro-onnx==0.6.1 soundfile || pip install -q --break-system-packages "requests>=2.31" "openpyxl>=3.1" "numpy>=1.26" pytest kokoro-onnx==0.6.1 soundfile
V=/opt/jobreels-voice; $S mkdir -p $V; $S chmod 777 $V
for f in kokoro-v1.0.onnx voices-v1.0.bin; do
  [ -s "$V/$f" ] || curl -sSL --fail --retry 3 -o "$V/$f" "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/$f"
done
ls -l $V

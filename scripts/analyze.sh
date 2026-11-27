#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p analysis
for name in beep0 beep1; do
    ffmpeg -v error -y -i "recordings/$name.m4a" -ac 1 -ar 8000 -c:a pcm_s16le "analysis/$name-8k.wav"
done
cargo test --locked
cargo build --release --locked --bin analyze
for name in beep0 beep1; do
    ffmpeg -v error -i "analysis/$name-8k.wav" -f s16le - | target/release/analyze > "analysis/$name-goertzel.csv"
    python3 scripts/plot.py "$name"
done

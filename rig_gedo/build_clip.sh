#!/usr/bin/env bash
# usage: build_clip.sh "text file" out.mp4   (run inside rig_gedo/)
set -euo pipefail
TXT=${1:-line.txt}; OUT=${2:-gedo_clip.mp4}
python3 -m edge_tts --voice ar-EG-ShakirNeural --rate=-6% --pitch=-18Hz --file "$TXT" --write-media line.mp3
ffmpeg -y -loglevel error -i line.mp3 -af loudnorm=I=-16:TP=-1.5 -ar 44100 line.wav
"${RHUBARB:-rhubarb}" -f json -o line.json line.wav --extendedShapes GHX >/dev/null
rm -rf fr; python3 render_g.py 0 100000
ffmpeg -y -loglevel error -framerate 24 -i fr/f%04d.png -i line.wav -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest "$OUT"
ffmpeg -hide_banner -i line.wav -af ebur128 -f null - 2>&1 | grep " I:" | tail -1

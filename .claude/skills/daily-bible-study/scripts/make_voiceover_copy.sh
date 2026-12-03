#!/usr/bin/env bash
# Make the Substack voiceover copy: a mono mp3 under 10 MB, written to
# <work>/audio/voiceover_small.mp3. The browser file_upload tool takes at most 10 MB,
# so Step 6a attaches this copy as the post's narration. The full-quality mp3 stays.
# make_audio.sh runs this after each build; run it by hand for a day built before then.
#
# Usage: make_voiceover_copy.sh podcast/dayN
set -euo pipefail

WORK="${1:?usage: make_voiceover_copy.sh podcast/dayN}"
LIMIT=10000000     # file_upload's cap, in bytes
SMALL="$WORK/audio/voiceover_small.mp3"

MAIN=""
for f in "$WORK"/audio/*.mp3; do
  [ -e "$f" ] || continue
  [ "$f" = "$SMALL" ] && continue
  MAIN="$f"; break
done
[ -n "$MAIN" ] || { echo "ERROR: no episode mp3 in $WORK/audio" >&2; exit 1; }

DUR=$(ffprobe -v error -show_entries format=duration -of default=nokey=1:noprint_wrappers=1 "$MAIN")
[ -n "$DUR" ] || { echo "ERROR: could not read the duration of $MAIN" >&2; exit 1; }

# Highest bitrate whose estimated size leaves a little room under the cap
# (32k fits ~41 min, 24k ~55 min, 20k ~66 min, 16k ~83 min). The size check after
# encoding is the real test; the estimate only skips encodes that can't fit.
for kbps in 32 24 20 16; do
  est=$(awk -v d="$DUR" -v k="$kbps" 'BEGIN{printf "%d", d*k*1000/8}')
  [ "$est" -lt 9900000 ] || continue
  ffmpeg -y -loglevel error -i "$MAIN" -ac 1 -b:a "${kbps}k" "$SMALL"
  size=$(wc -c < "$SMALL" | tr -d ' ')
  if [ "$size" -lt "$LIMIT" ]; then
    mins=$(awk -v d="$DUR" 'BEGIN{printf "%d:%02d", d/60, d%60}')
    echo "voiceover copy: $SMALL (${kbps}k mono, $size bytes, $mins)"
    exit 0
  fi
done

rm -f -- "$SMALL"
echo "ERROR: $MAIN ($DUR s) won't fit under 10 MB even at 16k; attach the voiceover by hand" >&2
exit 1

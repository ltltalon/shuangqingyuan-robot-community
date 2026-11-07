#!/bin/sh
# Render the deck with LibreOffice for visual QA: deck → QA copy (CJK font swapped for one this Mac
# can load) → PDF → page JPGs (PDFKit). usage: lo_qa.sh [deck.pptx] [outdir]
# Inside the command sandbox LibreOffice cannot see system CJK fonts, so they are copied into
# its private profile's user/fonts folder; the delivered deck keeps Microsoft YaHei.
set -e
cd "$(dirname "$0")"
DECK="$(realpath "${1:-../双清苑社区配送机器人_汇报.pptx}")"
OUT="${2:-${TMPDIR:-/tmp}/deck_qa}"
PY="${PY:-python3}"
PROFILE="$OUT/lo_profile"
mkdir -p "$OUT" "$PROFILE/user/fonts"
[ -f "$PROFILE/user/fonts/Hiragino Sans GB.ttc" ] || cp "/System/Library/Fonts/Hiragino Sans GB.ttc" "$PROFILE/user/fonts/"
rm -f "$OUT"/p*.jpg "$OUT"/qa.pdf
"$PY" qa_copy.py "$DECK" "$OUT/qa.pptx" "Hiragino Sans GB"
/Applications/LibreOffice.app/Contents/MacOS/soffice -env:UserInstallation="file://$PROFILE" --headless --convert-to pdf --outdir "$OUT" "$OUT/qa.pptx" >/dev/null 2>&1
swift pdfrender.swift "$OUT/qa.pdf" "$OUT" 1600 >/dev/null
echo "pages in $OUT: $(ls "$OUT" | grep -c '^p.*jpg')"

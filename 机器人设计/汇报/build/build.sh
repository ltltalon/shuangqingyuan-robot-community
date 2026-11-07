#!/bin/sh
# Rebuild the deck from the HTML draft: extract layout → build pptx → validate.
# Needs: Python with playwright + Chrome (extract.py, qa_render.py also needs python-pptx), Node with pptxgenjs,
# and the pptx skill for apply_theme.js / validate.py. Set S to a folder holding pw/ (venv), xl/ (venv) and pptbuild/node_modules.
set -e
cd "$(dirname "$0")"
S=${S:-/private/tmp/claude-502/-Users-talon-Desktop-bot-demo/77ef458d-05af-41d7-b7ba-bc65e80f25d9/scratchpad}
OUT="${1:-../双清苑社区配送机器人_汇报.pptx}"
$S/pw/bin/python extract.py ../汇报框架稿.html $S/deck.json
NODE_PATH=$S/pptbuild/node_modules node build_pptx.js $S/deck.json .. "$OUT" /Users/talon/.claude/skills/synced/b2cafc4f-e1cf-4dcc-9db0-6e655d02b1a9_63671cc0-e749-4ec2-8c7a-bf33fbdaf8d2/pptx
(cd /Users/talon/.claude/skills/synced/b2cafc4f-e1cf-4dcc-9db0-6e655d02b1a9_63671cc0-e749-4ec2-8c7a-bf33fbdaf8d2/pptx && $S/xl/bin/python scripts/office/validate.py "$(cd "$OLDPWD" && realpath "$OUT")" | tail -3)

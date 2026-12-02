"""Render the deployment version without editing the Git revision."""

import sys
from html import escape
from pathlib import Path

page = Path("part2/site/index.html")
source = page.read_text(encoding="utf-8")
if source.count("__VERSION__") != 1:
    raise SystemExit("Expected exactly one __VERSION__ placeholder")
page.write_text(source.replace("__VERSION__", escape(sys.argv[1])), encoding="utf-8")

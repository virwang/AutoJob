"""Show docs/data_use.md in the app, so there is only one copy of the notice."""
from pathlib import Path

from markupsafe import Markup, escape

PATH = Path(__file__).resolve().parent.parent / "docs" / "data_use.md"


def notice_html():
    out, items = [], []
    for line in PATH.read_text(encoding="utf-8").splitlines() + [""]:
        if line.startswith("- "):
            items.append(f"<li>{escape(line[2:])}</li>")
            continue
        if items:
            out.append(f"<ul>{''.join(items)}</ul>")
            items = []
        if line.startswith("## "):
            out.append(f"<h3>{escape(line[3:])}</h3>")
        elif line.startswith("# "):
            out.append(f"<h2>{escape(line[2:])}</h2>")
        elif line:
            out.append(f"<p>{escape(line)}</p>")
    return Markup("".join(out))

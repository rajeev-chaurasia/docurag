"""Draw docs/results.svg from evidence/compare-aws.json."""

import json
from pathlib import Path

ROOT = Path(__file__).parent.parent
INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"
ROW, TOP, SCALE = 44, 84, 9.5
PANELS = [
    ("unsupported", "Unsupported answers", "lower is better", "#f47230", 170),
    ("answered", "Answerable questions answered", "higher is better", "#257de0", 500),
]


def text(x, y, words, size=13, fill=INK, weight=400, anchor="start"):
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" '
        f'text-anchor="{anchor}">{words}</text>'
    )


def bar(x, y, value, fill):
    """Square at the baseline, rounded at the end."""
    width = max(value * SCALE, 0)
    if width < 4:
        return f'<rect x="{x}" y="{y}" width="{max(width, 1.5)}" height="18" fill="{fill}"/>'
    return (
        f'<path d="M{x} {y}h{width - 4}a4 4 0 0 1 4 4v10a4 4 0 0 1 -4 4h-{width - 4}z" '
        f'fill="{fill}"/>'
    )


def draw(rows, totals):
    height = TOP + ROW * len(rows) + 12
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 {height}" role="img" '
        'aria-label="Results for each prompt version" '
        'font-family="-apple-system, Segoe UI, Helvetica, Arial, sans-serif">',
        f'<rect width="800" height="{height}" fill="#ffffff"/>',
    ]
    for key, title, hint, fill, x in PANELS:
        parts.append(text(x, 34, title, 15, weight=600))
        parts.append(text(x, 54, f"out of {totals[key]}, {hint}", 12, MUTED))
        bottom = TOP + ROW * len(rows) - 14
        parts.append(f'<path d="M{x} {TOP - 8}V{bottom}" stroke="{GRID}"/>')
        for number, (_, counts) in enumerate(rows):
            y = TOP + ROW * number
            parts.append(bar(x, y, counts[key], fill))
            end = x + max(counts[key] * SCALE, 1.5) + 8
            parts.append(text(end, y + 14, counts[key], 14, weight=600))
    for number, (name, _) in enumerate(rows):
        parts.append(text(154, TOP + ROW * number + 14, name, anchor="end"))
    return "\n".join([*parts, "</svg>"]) + "\n"


def main():
    saved = json.loads((ROOT / "evidence/compare-aws.json").read_text())
    questions = json.loads((ROOT / "eval/questions.json").read_text())
    asked = [q for q in questions if q["set"] == saved["set"]]
    totals = {"unsupported": len(asked), "answered": sum(not q["withheld"] for q in asked)}
    rows = [(name.replace("-", " "), counts) for name, counts in saved["scores"].items()]
    checked = {key: saved["scores"]["quote-after"][f"{key}_checked"] for key in totals}
    rows.append(("+ both checks", checked))
    path = ROOT / "docs/results.svg"
    path.parent.mkdir(exist_ok=True)
    path.write_text(draw(rows, totals))


if __name__ == "__main__":
    main()

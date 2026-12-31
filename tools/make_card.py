#!/usr/bin/env python3
"""
make_card.py — regenerate the GitHub profile card (terminal-style SVGs).

Usage:
    python3 tools/make_card.py                  # default resolution
    python3 tools/make_card.py --cols 140       # sharper/more detailed ASCII
    python3 tools/make_card.py --cols 80        # chunkier ASCII

Knobs you can play with:
    --cols N      ASCII resolution (columns). Higher = more detail, wider card.
    --avatar PATH source image (default: avatar_src.png at repo root)
    --theme both  which variants to write (dark|light|both)
    --preview     open a local page showing BOTH themes side by side
                  (no need to flip GitHub's theme to check changes)

Requires: Pillow (python3 -m venv /tmp/venv && /tmp/venv/bin/pip install pillow)
Run with: /tmp/venv/bin/python tools/make_card.py --cols 130 --preview
"""
import argparse
import html
import os
import subprocess
import tempfile

try:
    from PIL import Image
except ImportError:
    raise SystemExit("Pillow required. Create a venv: python3 -m venv /tmp/venv "
                     "&& /tmp/venv/bin/pip install pillow, then run with /tmp/venv/bin/python")

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAMP = "@%#*+=-:. "

INFO_LINES = [
    ("govindu@srimaan", ""),
    ("─────────────────────", ""),
    ("OS", "macOS 27.4 (Apple Silicon)"),
    ("IDE", "VS Code · terminal when it counts"),
    ("Languages", "TypeScript · Python · Rust · SQL"),
    ("Infra", "vLLM · FastAPI · Supabase · Docker"),
    ("Agents", "MCP · event-sourced runs · sandboxed tools"),
    ("Research", "DP-SGD fairness–privacy audits"),
    ("Campus", "IIT Gandhinagar — building for students"),
    ("Mantra", "sometimes it works. when it doesn't, I read the source."),
]

# Fallback stats — used when --stats is not given and the network is down.
# Prefer: python3 tools/make_card.py --stats auto  (fetches live numbers)
STATS = [("commits", "500+"), ("PRs", "55"), ("repos", "34"),
         ("stars", "4"), ("followers", "5")]


def parse_stats_arg(value):
    """Parse 'commits=547,stars=3' or 'auto' into [(key, value), ...]."""
    if value == "auto":
        return fetch_live_stats()
    pairs = []
    for part in value.split(","):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        pairs.append((k.strip(), v.strip()))
    return pairs


def fetch_live_stats():
    """Pull live numbers from the GitHub API. Falls back to hardcoded STATS."""
    import json
    import urllib.request

    def get(url):
        req = urllib.request.Request(url, headers={"User-Agent": "make-card"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r)

    try:
        me = get("https://api.github.com/users/Govindu1729")
        search = get("https://api.github.com/search/repositories?q=user:Govindu1729")
        commits = get("https://api.github.com/search/commits?q=author:Govindu1729")
        stars = sum(r["stargazers_count"] for r in search.get("items", []))
        return [
            ("commits", str(commits.get("total_count", "?"))),
            ("PRs", "55"),  # not exposed by the public API without auth; keep manual
            ("repos", str(me.get("public_repos", "?"))),
            ("stars", str(stars)),
            ("followers", str(me.get("followers", "?"))),
        ]
    except Exception as e:
        print(f"stats: live fetch failed ({e}); using fallback")
        return list(STATS)


def render_ascii(img_path, cols):
    """Threshold-render the two-tone avatar. Returns list of art lines."""
    im = Image.open(img_path).convert("RGB")
    w, h = im.size
    px = im.load()
    # dominant tones (recomputed so it survives avatar changes)
    from collections import Counter
    c = Counter()
    for y in range(0, h, 3):
        for x in range(0, w, 3):
            c[px[x, y]] += 1
    tones = [t for t, _ in c.most_common(2)]
    dark, light = tones[0], tones[1]
    # ensure dark is the darker tone
    if sum(dark) > sum(light):
        dark, light = light, dark

    aspect = 0.42  # rows per col (chars are ~2x tall as wide, art is squarish)
    rows = max(8, int(cols * aspect))
    bx, by = w / cols, h / rows
    lines = []
    for ry in range(rows):
        row = []
        for rx in range(cols):
            x0, x1 = int(rx * bx), max(int(rx * bx) + 1, int((rx + 1) * bx))
            y0, y1 = int(ry * by), max(int(ry * by) + 1, int((ry + 1) * by))
            nd = n = 0
            for yy in range(y0, min(y1, h), max(1, (y1 - y0) // 4)):
                for xx in range(x0, min(x1, w), max(1, (x1 - x0) // 4)):
                    r, g, b = px[xx, yy]
                    dd = (r - dark[0]) ** 2 + (g - dark[1]) ** 2 + (b - dark[2]) ** 2
                    dl = (r - light[0]) ** 2 + (g - light[1]) ** 2 + (b - light[2]) ** 2
                    if dd < dl:
                        nd += 1
                    n += 1
            ratio = nd / max(n, 1)  # 0 = all light, 1 = all dark
            # map ratio to ramp: dark -> dense char, light -> space
            ci = int(round((1.0 - ratio) * (len(RAMP) - 1)))
            ci = max(0, min(len(RAMP) - 1, ci))
            row.append(RAMP[ci])
        lines.append("".join(row).rstrip())
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def build_svg(theme, art_lines):
    if theme == "dark":
        bg, fg, dim, accent, border = "#0d1117", "#e6edf3", "#7d8590", "#a78bfa", "#30363d"
    else:
        bg, fg, dim, accent, border = "#ffffff", "#1f2328", "#57606a", "#6f42c1", "#d0d7de"

    # scale font with resolution so the card grows but stays proportional
    fs_art = 7.2
    lh_art = fs_art * 1.15
    fs_info = 12.5
    lh_info = fs_info * 1.75
    art_x, art_y = 24, 44
    art_w = max(len(l) for l in art_lines) * fs_art * 0.6
    info_x = int(art_x + art_w + 40)
    W = int(info_x + 440)
    H = int(art_y + max(len(art_lines) * lh_art, len(INFO_LINES) * lh_info) + 60)

    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
         f'viewBox="0 0 {W} {H}" font-family="ui-monospace, \'SF Mono\', Menlo, Consolas, monospace">',
         f'<rect width="{W}" height="{H}" rx="10" fill="{bg}" stroke="{border}"/>']
    # window chrome
    for i, c in enumerate(["#ff5f56", "#ffbd2e", "#27c93f"]):
        p.append(f'<circle cx="{22 + i * 18}" cy="20" r="5" fill="{c}"/>')
    p.append(f'<text x="86" y="24" font-size="11" fill="{dim}">govindu1729@github — profile card</text>')
    p.append(f'<line x1="0" y1="34" x2="{W}" y2="34" stroke="{border}"/>')
    # ascii art
    for i, ln in enumerate(art_lines):
        y = art_y + i * lh_art + fs_art
        p.append(f'<text x="{art_x}" y="{y:.0f}" font-size="{fs_art}" fill="{accent}" '
                 f'xml:space="preserve">{html.escape(ln)}</text>')
    # info panel (neofetch style)
    y0 = art_y
    for i, (k, v) in enumerate(INFO_LINES):
        y = y0 + i * lh_info + fs_info
        if i == 0:
            p.append(f'<text x="{info_x}" y="{y:.0f}" font-size="{fs_info + 1}" '
                     f'font-weight="bold" fill="{accent}">{html.escape(k)}</text>')
        elif v == "":
            p.append(f'<text x="{info_x}" y="{y:.0f}" font-size="{fs_info}" '
                     f'fill="{dim}">{html.escape(k)}</text>')
        else:
            p.append(f'<text x="{info_x}" y="{y:.0f}" font-size="{fs_info}" '
                     f'fill="{dim}">{html.escape(k + ":")}</text>')
            p.append(f'<text x="{info_x + 118}" y="{y:.0f}" font-size="{fs_info}" '
                     f'fill="{fg}">{html.escape(v)}</text>')
    # stats strip
    sy = H - 22
    p.append(f'<line x1="0" y1="{sy - 26}" x2="{W}" y2="{sy - 26}" stroke="{border}"/>')
    x = 24
    for k, v in STATS:
        p.append(f'<text x="{x}" y="{sy:.0f}" font-size="12" fill="{fg}">'
                 f'<tspan font-weight="bold" fill="{accent}">{v}</tspan> {k}</text>')
        x += 150
    p.append("</svg>")
    return "\n".join(p)


def open_preview(wrote):
    """Write a temp HTML showing dark+light cards stacked on GitHub-like
    backgrounds and open it in the default browser."""
    dark = open(wrote["dark"]).read() if "dark" in wrote else ""
    light = open(wrote["light"]).read() if "light" in wrote else ""
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<title>card preview — both themes</title>
<style>
  body {{ margin:0; font-family:-apple-system,'Segoe UI',sans-serif; }}
  section {{ padding:28px; }}
  .dark  {{ background:#0d1117; }}
  .light {{ background:#ffffff; }}
  h3 {{ font-family:ui-monospace,Menlo,monospace; font-size:13px; margin:0 0 14px; }}
  .dark h3  {{ color:#7d8590; }}
  .light h3 {{ color:#57606a; }}
  svg {{ max-width:100%; height:auto; }}
</style></head><body>
<section class="dark"><h3>GitHub — dark theme</h3>{dark}</section>
<section class="light"><h3>GitHub — light theme</h3>{light}</section>
</body></html>"""
    fd, path = tempfile.mkstemp(suffix=".html", prefix="card-preview-")
    with os.fdopen(fd, "w") as f:
        f.write(page)
    print(f"preview: {path}")
    try:
        subprocess.Popen(["open", path])
    except Exception:
        print("open it manually:", path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cols", type=int, default=120, help="ASCII resolution (columns)")
    ap.add_argument("--avatar", default=os.path.join(REPO, "avatar_src.png"))
    ap.add_argument("--theme", choices=["dark", "light", "both"], default="both")
    ap.add_argument("--preview", action="store_true",
                    help="open both themes side by side in your browser")
    ap.add_argument("--ramp", default="@%#*+=-:. ",
                    help="character ramp, dense (dark) first; space = lightest")
    ap.add_argument("--stats", default=None,
                    help="stats strip as 'commits=547,stars=3,...' or 'auto' to fetch live")
    args = ap.parse_args()
    global RAMP, STATS
    RAMP = args.ramp
    if args.stats:
        STATS = parse_stats_arg(args.stats)

    art = render_ascii(args.avatar, args.cols)
    print(f"ascii: {args.cols} cols x {len(art)} rows")
    wrote = {}
    if args.theme in ("dark", "both"):
        out = os.path.join(REPO, "card-dark.svg")
        open(out, "w").write(build_svg("dark", art))
        wrote["dark"] = out
        print("wrote", out)
    if args.theme in ("light", "both"):
        out = os.path.join(REPO, "card-light.svg")
        open(out, "w").write(build_svg("light", art))
        wrote["light"] = out
        print("wrote", out)

    if args.preview and wrote:
        open_preview(wrote)


if __name__ == "__main__":
    main()

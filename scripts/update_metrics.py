#!/usr/bin/env python3
"""Generate self-hosted profile SVGs from live GitHub data (stdlib only).

Usage:
  python scripts/update_metrics.py                # live data (needs GITHUB_TOKEN for GraphQL)
  python scripts/update_metrics.py --pending      # honest "awaiting first sync" placeholders
  python scripts/update_metrics.py --sample DIR   # watermarked sample cards for layout preview only

Nothing is invented: if the API fails, existing SVGs are left untouched and the script exits 1.
"""
import argparse, datetime as dt, html, json, os, sys, time, urllib.error, urllib.request

USER = os.environ.get("PROFILE_USER", "shubhamshivane21-create")
SELF_REPO = USER  # profile repo is excluded from language stats
API = "https://api.github.com"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")

LANG_COLORS = {"Python": "#3b82f6", "TypeScript": "#22d3ee", "JavaScript": "#facc15", "HTML": "#f97316",
               "CSS": "#a78bfa", "C": "#94a3b8", "Java": "#fb7185", "Jupyter Notebook": "#f59e0b",
               "Shell": "#34d399", "C++": "#60a5fa"}
FALLBACK = ["#34d399", "#22d3ee", "#3b82f6", "#a78bfa", "#f59e0b", "#fb7185", "#94a3b8"]


class ApiError(Exception):
    pass


def call(url, token, payload=None):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "shubham-dev-profile",
               "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode() if payload is not None else None
    for attempt in range(4):
        req = urllib.request.Request(url, data=data, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (403, 429) and e.headers.get("X-RateLimit-Remaining") == "0":
                raise ApiError("GitHub API rate limit reached; try again after the reset time")
            if e.code >= 500 and attempt < 3:
                time.sleep(2 ** attempt)
                continue
            raise ApiError(f"HTTP {e.code} for {url}")
        except urllib.error.URLError as e:
            if attempt < 3:
                time.sleep(2 ** attempt)
                continue
            raise ApiError(f"network error: {e.reason}")


def collect(token):
    user = call(f"{API}/users/{USER}", token)
    repos, page = [], 1
    while True:
        batch = call(f"{API}/users/{USER}/repos?per_page=100&type=owner&page={page}", token)
        repos += batch
        if len(batch) < 100:
            break
        page += 1
    own = [r for r in repos if not r["fork"]]
    langs = {}
    for r in own:
        if r["name"].lower() == SELF_REPO.lower():
            continue
        for lang, n in call(f"{API}/repos/{USER}/{r['name']}/languages", token).items():
            langs[lang] = langs.get(lang, 0) + n
    stats = {"repos": user["public_repos"], "followers": user["followers"],
             "stars": sum(r["stargazers_count"] for r in own), "forks": sum(r["forks_count"] for r in own)}
    cal = None
    if token:
        q = """query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{
               totalContributions weeks{contributionDays{date contributionCount}}}}}}"""
        res = call(f"{API}/graphql", token, {"query": q, "variables": {"u": USER}})
        if res.get("errors") or not res.get("data", {}).get("user"):
            raise ApiError(f"GraphQL error: {res.get('errors')}")
        cal = res["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    return stats, langs, cal


def streaks(days):
    days = sorted(days)
    longest = run = 0
    for _, n in days:
        run = run + 1 if n > 0 else 0
        longest = max(longest, run)
    cur, i = 0, len(days) - 1
    if i >= 0 and days[i][1] == 0:  # today may not be done yet
        i -= 1
    while i >= 0 and days[i][1] > 0:
        cur += 1
        i -= 1
    return cur, longest


# ---------- SVG rendering ----------
CSS = """
text{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono','DejaVu Sans Mono',monospace;fill:#c9d6f2}
.dim{fill:#5b6b8c}.g{fill:#34d399}.c{fill:#22d3ee}.b{font-weight:700}
.in{animation:in .6s ease-out both}
@keyframes in{from{opacity:0}}
.grow{transform-box:fill-box;transform-origin:left center;animation:grow 1s cubic-bezier(.2,.8,.2,1) both}
@keyframes grow{from{transform:scaleX(0)}}
@media (prefers-reduced-motion:reduce){*{animation:none!important;opacity:1!important;transform:none!important}}
"""


def esc(s):
    return html.escape(str(s), quote=True)


def frame(w, h, title, path, body, note, watermark=None):
    wm = (f'<text x="{w/2}" y="{h/2+10}" text-anchor="middle" font-size="46" class="b" '
          f'style="fill:#f59e0b;opacity:.16" transform="rotate(-8 {w/2} {h/2})">{esc(watermark)}</text>') if watermark else ""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)}">
<title>{esc(title)}</title>
<style>{CSS}</style>
<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0b1220"/><stop offset="1" stop-color="#0d1117"/></linearGradient>
<linearGradient id="ac" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#34d399"/><stop offset="1" stop-color="#22d3ee"/></linearGradient></defs>
<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="14" fill="url(#bg)" stroke="#1e2a44"/>
<rect x=".5" y=".5" width="{w-1}" height="34" rx="14" fill="#101a2e"/><rect x=".5" y="20" width="{w-1}" height="15" fill="#101a2e"/>
<circle cx="22" cy="18" r="5" fill="#fb7185"/><circle cx="40" cy="18" r="5" fill="#fbbf24"/><circle cx="58" cy="18" r="5" fill="#34d399"/>
<text x="78" y="22" font-size="12" class="dim">{esc(path)}</text>
{body}
<text x="{w-20}" y="{h-14}" text-anchor="end" font-size="11" class="dim">{esc(note)}</text>
{wm}</svg>
'''


def fmt(n):
    return f"{n:,}"


def render_stats(stats, cal_info, note, wm=None, compact=False):
    items = [("repositories", stats["repos"]), ("followers", stats["followers"]),
             ("stars earned", stats["stars"]), ("forks", stats["forks"])] + list(cal_info)
    out = []
    for i, (label, val) in enumerate(items):
        if compact:  # 2 columns x 4 rows for phones
            col, row, x, y = i % 2, i // 2, 24 + (i % 2) * 222, 58 + (i // 2) * 90
            w = 210
        else:        # 4 columns x 2 rows
            col, row, x, y = i % 4, i // 4, 24 + (i % 4) * 214, 58 + (i // 4) * 92
            w = 198
        accent = "#34d399" if i < 4 else "#22d3ee"
        out.append(f'<g class="in" style="animation-delay:{i*.06:.2f}s"><rect x="{x}" y="{y}" width="{w}" height="78" rx="10" fill="#0f1a2f" stroke="#1e2a44"/>'
                   f'<text x="{x+16}" y="{y+42}" font-size="30" class="b" style="fill:{accent}">{esc(val)}</text>'
                   f'<text x="{x+16}" y="{y+63}" font-size="13" class="dim">{esc(label)}</text></g>')
    W, H = (480, 440) if compact else (900, 260)
    return frame(W, H, "GitHub statistics for Shubham Shivane", f"~/metrics — github.com/{USER}",
                 "\n".join(out), note, wm)


def render_languages(langs, note, wm=None, compact=False):
    total = sum(langs.values()) or 1
    items = sorted(langs.items(), key=lambda kv: -kv[1])
    top, rest = items[:6], sum(v for _, v in items[6:])
    if rest:
        top.append(("Other", rest))
    W = 480 if compact else 900
    barw = W - 48.0
    colw = (W - 48 - 20) if compact else 380
    parts, x, rows = [], 24.0, []
    for i, (name, n) in enumerate(top):
        color = LANG_COLORS.get(name, FALLBACK[i % len(FALLBACK)]) if name != "Other" else "#475569"
        pct = n / total * 100
        w = barw * n / total
        parts.append(f'<rect x="{x:.1f}" y="58" width="{max(w,1):.1f}" height="14" fill="{color}"/>')
        if compact:
            lx, ly = 24, 108 + i * 34
        else:
            lx, ly = 24 + (i % 2) * 436, 108 + (i // 2) * 34
        rows.append(f'<g class="in" style="animation-delay:{i*.08:.2f}s"><circle cx="{lx+6}" cy="{ly-4}" r="5" fill="{color}"/>'
                    f'<text x="{lx+20}" y="{ly}" font-size="13">{esc(name)}</text>'
                    f'<text x="{lx+20+colw}" y="{ly}" font-size="13" text-anchor="end" class="g b">{pct:.1f}%</text>'
                    f'<rect x="{lx+20}" y="{ly+8}" width="{colw}" height="3" rx="1.5" fill="#1e2a44"/>'
                    f'<rect class="grow" x="{lx+20}" y="{ly+8}" width="{colw*n/total:.1f}" height="3" rx="1.5" fill="{color}"/></g>')
        x += w
    body = (f'<clipPath id="r"><rect x="24" y="58" width="{barw:.0f}" height="14" rx="7"/></clipPath>'
            f'<g clip-path="url(#r)">{"".join(parts)}</g>' + "".join(rows))
    nrows = len(top) if compact else (len(top) + 1) // 2
    h = 108 + nrows * 34 + 24
    return frame(W, h, "Top languages across public repositories", "~/languages — by code bytes, own non-fork repos",
                 body, note, wm)


def render_heatmap(days, total, note, wm=None, compact=False):
    days = sorted(days)
    if compact:  # last 26 weeks so cells stay readable on a phone
        days = days[-182:]
        total = sum(n for _, n in days)
    mx = max((n for _, n in days), default=0) or 1
    shades = ["#14213a", "#0e4f45", "#12805f", "#1fb27e", "#34d399"]

    def lvl(n):
        if n == 0:
            return 0
        return 1 + min(3, int((n - 1) * 4 / mx))
    first = dt.date.fromisoformat(days[0][0])
    pad = (first.weekday() + 1) % 7  # Sunday-first columns
    cells, months, last_m = [], [], None
    for i, (d, n) in enumerate(days):
        idx = i + pad
        col, row = idx // 7, idx % 7
        x, y = 30 + col * 15.6, 62 + row * 15.6
        cells.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="12" height="12" rx="2.5" fill="{shades[lvl(n)]}"><title>{d}: {n}</title></rect>')
        m = dt.date.fromisoformat(d).strftime("%b")
        if m != last_m and row == 0:
            months.append(f'<text x="{x:.1f}" y="52" font-size="10" class="dim">{m}</text>')
            last_m = m
    W = 480 if compact else 900
    lx0 = W - 24 - 5 * 17 - 34 if compact else 690
    legend = "".join(f'<rect x="{lx0+i*17}" y="196" width="12" height="12" rx="2.5" fill="{c}"/>' for i, c in enumerate(shades))
    span = "26 weeks" if compact else "year"
    body = (f'<text x="24" y="226" font-size="12" class="dim">{esc(fmt(total))} contributions in the last {span}</text>'
            f'<text x="{lx0-8}" y="206" font-size="10" class="dim" text-anchor="end">less</text>'
            f'<text x="{lx0+5*17+4}" y="206" font-size="10" class="dim">more</text>' + legend
            + "".join(months) + '<g class="in">' + "".join(cells) + "</g>")
    return frame(W, 250, "GitHub contribution heatmap", "~/activity — contribution calendar", body, note, wm)


def write(name, content):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name) if not os.path.isabs(name) else name, "w", encoding="utf-8") as f:
        f.write(content)


def pending_card(name, title, path, h, w=900):
    body = (f'<text x="{w/2}" y="{h/2-6}" text-anchor="middle" font-size="15" class="c b">awaiting first sync</text>'
            f'<text x="{w/2}" y="{h/2+18}" text-anchor="middle" font-size="12" class="dim">Actions → "Refresh profile metrics" → Run workflow</text>')
    write(name, frame(w, h, title, path, body, "no data yet — nothing is estimated"))


def write_all(stats_cards, langs, days_info, note, wm=None):
    """stats_cards=(stats, cal_info); days_info=(days, total)"""
    s, ci = stats_cards
    days, total = days_info
    for suffix, c in (("", False), ("-mobile", True)):
        write(f"stats{suffix}.svg", render_stats(s, ci, note, wm, c))
        write(f"languages{suffix}.svg", render_languages(langs, note, wm, c))
        write(f"heatmap{suffix}.svg", render_heatmap(days, total, note, wm, c))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pending", action="store_true")
    ap.add_argument("--sample", metavar="DIR")
    a = ap.parse_args()
    global OUT
    if a.pending:
        pending_card("stats.svg", "GitHub statistics (awaiting first sync)", "~/metrics", 260)
        pending_card("languages.svg", "Top languages (awaiting first sync)", "~/languages", 220)
        pending_card("heatmap.svg", "Contribution heatmap (awaiting first sync)", "~/activity", 250)
        pending_card("stats-mobile.svg", "GitHub statistics (awaiting first sync)", "~/metrics", 260, 480)
        pending_card("languages-mobile.svg", "Top languages (awaiting first sync)", "~/languages", 220, 480)
        pending_card("heatmap-mobile.svg", "Contribution heatmap (awaiting first sync)", "~/activity", 250, 480)
        return 0
    if a.sample:
        OUT = a.sample
        import random
        random.seed(7)
        s = {"repos": 12, "followers": 5, "stars": 3, "forks": 0}
        l = {"Python": 61000, "TypeScript": 48000, "JavaScript": 22000, "CSS": 17000, "HTML": 14000, "C": 6000}
        start = dt.date.today() - dt.timedelta(days=364)
        d = [((start + dt.timedelta(i)).isoformat(), random.choice([0, 0, 0, 1, 2, 4, 7])) for i in range(365)]
        ci = [("contributions · 12 mo", 214), ("current streak", "4d"), ("longest streak", "19d"), ("active days", 141)]
        write_all((s, ci), l, (d, 214), "layout preview only", "SAMPLE DATA")
        return 0
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    try:
        stats, langs, cal = collect(token)
        if not langs:
            raise ApiError("no language data returned")
        if not cal:
            raise ApiError("contribution calendar unavailable (GITHUB_TOKEN missing?)")
    except ApiError as e:
        print(f"error: {e}; leaving existing SVGs unchanged", file=sys.stderr)
        return 1
    days = [(d["date"], d["contributionCount"]) for w in cal["weeks"] for d in w["contributionDays"]]
    days = [x for x in days if x[0] <= dt.date.today().isoformat()]
    cur, lng = streaks(days)
    active = sum(1 for _, n in days if n)
    note = f"public data · updated {dt.datetime.now(dt.timezone.utc):%Y-%m-%d} UTC"
    ci = [("contributions · 12 mo", fmt(cal["totalContributions"])), ("current streak", f"{cur}d"),
          ("longest streak", f"{lng}d"), ("active days", active)]
    write_all((stats, ci), langs, (days, cal["totalContributions"]), note)
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())

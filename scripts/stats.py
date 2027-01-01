"""Draws the live stat graphics in assets/stats/ from public GitHub data.

Run by .github/workflows/profile-stats.yml. Needs only the standard library.
"""
import json
import os
import urllib.request
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "assets" / "stats"
# Notebooks store their output inline, which would swamp every other language.
SKIP_LANGUAGES = {"Jupyter Notebook"}

BG, LINE, INK, MUTED, GOLD = "#12141b", "#272b36", "#f4efe4", "#a5a9b6", "#f5b82e"
RAMP = ["#1f232d", "#5a4210", "#8f6512", "#c48a17", "#f5b82e"]
LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
FONT = "font-family=\"'Segoe UI',system-ui,-apple-system,'Helvetica Neue',Arial,sans-serif\""


def query(text, **variables):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": text, "variables": variables}).encode(),
        headers={
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "User-Agent": "profile-stats",
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        body = json.load(response)
    if body.get("errors"):
        raise SystemExit(f"GitHub returned errors: {body['errors']}")
    return body["data"]["user"]


def fetch_days(login):
    """Every day since the account was created: [(date, count, level)]."""
    created = query("query($l:String!){user(login:$l){createdAt}}", l=login)["createdAt"]
    today = datetime.now(timezone.utc).date()
    days = {}
    for year in range(int(created[:4]), today.year + 1):
        user = query(
            """query($l:String!,$a:DateTime!,$b:DateTime!){user(login:$l){
            contributionsCollection(from:$a,to:$b){contributionCalendar{weeks{
            contributionDays{date contributionCount contributionLevel}}}}}}""",
            l=login, a=f"{year}-01-01T00:00:00Z", b=f"{year}-12-31T23:59:59Z",
        )
        for week in user["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for d in week["contributionDays"]:
                day = date.fromisoformat(d["date"])
                if day.year == year and day <= today:
                    days[day] = (d["contributionCount"], LEVELS.index(d["contributionLevel"]))
    return [(day, *days[day]) for day in sorted(days)]


def fetch_languages(login):
    """Bytes per language over the user's own public repositories, and how many there are."""
    sizes, cursor = {}, None
    while True:
        repos = query(
            """query($l:String!,$c:String){user(login:$l){repositories(first:100,after:$c,
            ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC){totalCount
            pageInfo{hasNextPage endCursor}
            nodes{languages(first:20){edges{size node{name}}}}}}}""",
            l=login, c=cursor,
        )["repositories"]
        for repo in repos["nodes"]:
            for edge in repo["languages"]["edges"]:
                name = edge["node"]["name"]
                if name not in SKIP_LANGUAGES:
                    sizes[name] = sizes.get(name, 0) + edge["size"]
        if not repos["pageInfo"]["hasNextPage"]:
            return sizes, repos["totalCount"]
        cursor = repos["pageInfo"]["endCursor"]


def streaks(days):
    """(current, longest). A quiet today does not end the current streak."""
    longest = run = 0
    for _, count, _ in days:
        run = run + 1 if count else 0
        longest = max(longest, run)
    past = days[:-1] if days and not days[-1][1] else days
    current = 0
    for _, count, _ in reversed(past):
        if not count:
            break
        current += 1
    return current, longest


def card(height, title, body, style=""):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 {height}" width="840" height="{height}" role="img" aria-label="{escape(title)}" {FONT}>
<title>{escape(title)}</title>
<style>{style}@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>
<rect x=".5" y=".5" width="839" height="{height - 1}" rx="14" fill="{BG}" stroke="{LINE}"/>
{body}
</svg>
"""


def draw_numbers(total, current, longest, repos):
    items = [(total, "contributions"), (current, "day streak"),
             (longest, "longest streak"), (repos, "public projects")]
    body = []
    for i, (value, label) in enumerate(items):
        x = 105 + i * 210
        if i:
            body.append(f'<path d="M{i * 210} 34v72" stroke="{LINE}"/>')
        body.append(
            f'<text x="{x}" y="76" text-anchor="middle" font-size="46" font-weight="700" '
            f'fill="{GOLD if i == 0 else INK}">{value:,}</text>'
            f'<text x="{x}" y="106" text-anchor="middle" font-size="17" fill="{MUTED}">{label}</text>')
    return card(140, ", ".join(f"{v:,} {name}" for v, name in items), "\n".join(body))


def draw_year(days):
    end = days[-1][0]
    start = end - timedelta(days=364)
    start -= timedelta(days=(start.weekday() + 1) % 7)  # back to a Sunday
    shown = [d for d in days if d[0] >= start]
    total = sum(d[1] for d in shown)
    left, top, step = 24, 84, 15
    body = [f'<text x="24" y="38" font-size="19" font-weight="600" fill="{INK}">'
            f'{total:,} contributions in the last year</text>']
    last_label = -9
    for day, count, level in shown:
        offset = (day - start).days
        col, row = divmod(offset, 7)
        x, y = left + col * step, top + row * step
        if day.day <= 7 and row == 0 and col - last_label > 2 and col < 51:
            body.append(f'<text x="{x}" y="{top - 12}" font-size="14" fill="{MUTED}">{day:%b}</text>')
            last_label = col
        body.append(f'<rect class="c" x="{x}" y="{y}" width="12" height="12" rx="2.5" '
                    f'fill="{RAMP[level]}" style="animation-delay:{col * 22 + row * 40}ms">'
                    f'<title>{day}: {count}</title></rect>')
    y = top + 7 * step + 12
    body.append(f'<text x="676" y="{y + 11}" text-anchor="end" font-size="14" fill="{MUTED}">Less</text>')
    for i, colour in enumerate(RAMP):
        body.append(f'<rect x="{686 + i * 17}" y="{y}" width="12" height="12" rx="2.5" fill="{colour}"/>')
    body.append(f'<text x="778" y="{y + 11}" font-size="14" fill="{MUTED}">More</text>')
    style = (".c{animation:in .5s ease-out backwards}"
             "@keyframes in{from{opacity:0;transform:translateY(-14px)}}")
    return card(228, f"{total:,} contributions in the last year", "\n".join(body), style)


def draw_languages(sizes):
    whole = sum(sizes.values()) or 1
    top = sorted(sizes.items(), key=lambda kv: -kv[1])[:6]
    body = [f'<text x="24" y="38" font-size="19" font-weight="600" fill="{INK}">Languages across public projects</text>']
    biggest = top[0][1] if top else 1
    for i, (name, size) in enumerate(top):
        y = 64 + i * 32
        width = max(4, 530 * size / biggest)
        body.append(
            f'<text x="24" y="{y + 15}" font-size="17" fill="{INK}">{escape(name)}</text>'
            f'<rect class="b" x="170" y="{y + 2}" width="{width:.1f}" height="16" rx="4" fill="{GOLD}" '
            f'style="animation-delay:{i * 90}ms"/>'
            f'<text x="{182 + width:.1f}" y="{y + 16}" font-size="16" fill="{MUTED}">{100 * size / whole:.1f}%</text>')
    height = 64 + len(top) * 32 + 36
    body.append(f'<text x="24" y="{height - 16}" font-size="14" fill="{MUTED}">By code size, notebooks excluded</text>')
    style = ".b{transform-origin:170px 0;animation:grow .9s ease-out backwards}@keyframes grow{from{transform:scaleX(0)}}"
    label = "Languages: " + ", ".join(f"{n} {100 * s / whole:.1f}%" for n, s in top)
    return card(height, label, "\n".join(body), style)


def main():
    login = os.environ["PROFILE_LOGIN"]
    days = fetch_days(login)
    sizes, repos = fetch_languages(login)
    current, longest = streaks(days)
    # Draw everything first, so a failure never leaves a half-updated set.
    files = {
        "numbers.svg": draw_numbers(sum(d[1] for d in days), current, longest, repos),
        "year.svg": draw_year(days),
        "languages.svg": draw_languages(sizes),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    for name, svg in files.items():
        (OUT / name).write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()

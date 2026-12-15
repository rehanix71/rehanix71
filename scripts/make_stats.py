"""Build the GitHub activity cards (SVG) for the profile README.

Runs in GitHub Actions once a day (see .github/workflows/stats.yml).
It reads public data from the GitHub GraphQL API and writes SVG files
into the generated/ folder. No outside service is needed, so the cards
always load.
"""

import json
import os
import urllib.request
from collections import Counter
from datetime import date, datetime

USER = os.environ.get("GH_USER", "rehanix71")
TOKEN = os.environ.get("GH_TOKEN", "")
OUT = "generated"

# Colours (GitHub dark theme)
BG = "#0d1117"
BORDER = "#30363d"
TEXT = "#c9d1d9"
MUTED = "#8b949e"
TITLE = "#58a6ff"
GREENS = ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"]
FONT = "'Segoe UI', Helvetica, Arial, sans-serif"

QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    repositories(ownerAffiliations: OWNER, isFork: false, first: 100) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def fetch():
    """Ask the GitHub GraphQL API for the user's public data."""
    body = json.dumps({"query": QUERY, "variables": {"login": USER}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as resp:
        data = json.load(resp)
    if "errors" in data:
        raise SystemExit(f"GitHub API error: {data['errors']}")
    return data["data"]["user"]


def card(width, height, title, body, right_note=""):
    """Wrap the card body in a rounded box with a title."""
    note = (
        f'<text x="{width - 24}" y="38" text-anchor="end" font-family="{FONT}" '
        f'font-size="13" fill="{MUTED}">{right_note}</text>'
        if right_note
        else ""
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">'
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" '
        f'fill="{BG}" stroke="{BORDER}"/>'
        f'<text x="24" y="40" font-family="{FONT}" font-size="20" font-weight="600" '
        f'fill="{TITLE}">{title}</text>{note}{body}</svg>'
    )


def stats_card(user):
    """Numbers: contributions, commits, PRs, repos, stars."""
    cc = user["contributionsCollection"]
    repos = user["repositories"]
    stars = sum(r["stargazerCount"] for r in repos["nodes"])
    rows = [
        ("Contributions (last year)", cc["contributionCalendar"]["totalContributions"]),
        ("Commits (last year)", cc["totalCommitContributions"]),
        ("Pull requests (last year)", cc["totalPullRequestContributions"]),
        ("Public repositories", repos["totalCount"]),
        ("Total stars", stars),
    ]
    body = ""
    for i, (label, value) in enumerate(rows):
        y = 82 + i * 30
        body += (
            f'<text x="24" y="{y}" font-family="{FONT}" font-size="15" fill="{TEXT}">{label}</text>'
            f'<text x="396" y="{y}" text-anchor="end" font-family="{FONT}" font-size="15" '
            f'font-weight="600" fill="#f0f6fc">{value}</text>'
        )
    return card(420, 230, "Stats", body)


def languages_card(user):
    """Top 6 languages by code size across public repos."""
    sizes, colors = Counter(), {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            sizes[name] += edge["size"]
            colors[name] = edge["node"]["color"] or MUTED
    total = sum(sizes.values()) or 1
    body = ""
    for i, (name, size) in enumerate(sizes.most_common(6)):
        y = 78 + i * 25
        share = size / total
        body += (
            f'<text x="24" y="{y}" font-family="{FONT}" font-size="14" fill="{TEXT}">{name}</text>'
            f'<rect x="170" y="{y - 10}" width="170" height="9" rx="4.5" fill="#21262d"/>'
            f'<rect x="170" y="{y - 10}" width="{max(170 * share, 4):.1f}" height="9" rx="4.5" '
            f'fill="{colors[name]}"/>'
            f'<text x="396" y="{y}" text-anchor="end" font-family="{FONT}" font-size="13" '
            f'fill="{MUTED}">{share * 100:.1f}%</text>'
        )
    return card(420, 230, "Top Languages", body, "public repos")


def level(count, top):
    """Pick a green shade for a day, like GitHub's own graph."""
    if count == 0:
        return GREENS[0]
    return GREENS[min(4, 1 + int(3 * count / max(top, 1)))]


def heatmap_card(user):
    """Contribution calendar for the last year."""
    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]
    top = max((d["contributionCount"] for d in days), default=1)
    cell, gap, x0, y0 = 13, 3, 24, 66
    body = ""
    for wi, week in enumerate(weeks):
        for day in week["contributionDays"]:
            weekday = (datetime.fromisoformat(day["date"]).weekday() + 1) % 7  # Sunday = 0
            body += (
                f'<rect x="{x0 + wi * (cell + gap)}" y="{y0 + weekday * (cell + gap)}" '
                f'width="{cell}" height="{cell}" rx="3" '
                f'fill="{level(day["contributionCount"], top)}"><title>{day["date"]}: '
                f'{day["contributionCount"]}</title></rect>'
            )
    width = x0 * 2 + len(weeks) * (cell + gap)
    total = user["contributionsCollection"]["contributionCalendar"]["totalContributions"]
    return card(width, 196, "Contributions", body, f"{total} in the last year")


def weekly_card(user):
    """Total contributions on each day of the week."""
    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    per_day = Counter()
    for w in weeks:
        for d in w["contributionDays"]:
            per_day[datetime.fromisoformat(d["date"]).weekday()] += d["contributionCount"]
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    top = max(per_day.values(), default=0) or 1
    peak = names[max(range(7), key=lambda i: per_day[i])] if any(per_day.values()) else "-"
    body = ""
    for i, name in enumerate(names):
        h = 110 * per_day[i] / top
        x = 40 + i * 52
        body += (
            f'<rect x="{x}" y="{180 - h:.1f}" width="34" height="{max(h, 2):.1f}" rx="5" '
            f'fill="{GREENS[4] if name == peak else GREENS[2]}"/>'
            f'<text x="{x + 17}" y="204" text-anchor="middle" font-family="{FONT}" '
            f'font-size="13" fill="{MUTED}">{name}</text>'
        )
    return card(420, 230, "Weekly Rhythm", body, f"Peak: {peak}")


def main(user=None):
    user = user or fetch()
    os.makedirs(OUT, exist_ok=True)
    cards = {
        "stats.svg": stats_card(user),
        "languages.svg": languages_card(user),
        "heatmap.svg": heatmap_card(user),
        "weekly.svg": weekly_card(user),
    }
    for name, svg in cards.items():
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            f.write(svg)
    print(f"Wrote {len(cards)} cards for {USER} on {date.today()}")


if __name__ == "__main__":
    main()

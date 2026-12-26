"""Draw the stats, contribution graph and quote cards for a profile README.

Runs in GitHub Actions using only the Python standard library.
"""

import json
import os
import textwrap
import urllib.request
from datetime import date, datetime, timezone
from html import escape
from pathlib import Path

OUT = Path("profile")
DAYS = 31

BACKGROUND = "#1a1b27"
ACCENT = "#22b8d6"
TEXT = "#c9d1d9"
MUTED = "#8b949e"
GRID = "#2f3347"
FONT = "font-family=\"'Segoe UI', Ubuntu, Helvetica, Arial, sans-serif\""

# One quote is shown per day. Add your own as ("quote", "author").
QUOTES = [
    ("Talk is cheap. Show me the code.", "Linus Torvalds"),
    ("Simplicity is prerequisite for reliability.", "Edsger W. Dijkstra"),
    ("Make it work, make it right, make it fast.", "Kent Beck"),
    ("Premature optimization is the root of all evil.", "Donald Knuth"),
    ("Readability counts.", "Tim Peters, The Zen of Python"),
    ("Given enough eyeballs, all bugs are shallow.", "Eric S. Raymond"),
    ("Simple is better than complex.", "Tim Peters, The Zen of Python"),
    ("The best way to predict the future is to invent it.", "Alan Kay"),
    (
        "Controlling complexity is the essence of computer programming.",
        "Brian Kernighan",
    ),
]

PROFILE_QUERY = """
query($login: String!) {
  user(login: $login) {
    pullRequests { totalCount }
    issues { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false,
                 privacy: PUBLIC) {
      totalCount
      nodes { stargazerCount }
    }
    contributionsCollection {
      contributionYears
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""

YEAR_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      contributionCalendar { totalContributions }
    }
  }
}
"""


def query(text: str, **variables: str) -> dict:
    """Run a GitHub GraphQL query and return its user."""
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": text, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.load(response)
    if result.get("errors"):
        raise RuntimeError(result["errors"])
    return result["data"]["user"]


def fetch(login: str) -> tuple[list[tuple[str, int]], list[tuple[date, int]]]:
    """Return the stats to show and the contributions for recent days."""
    user = query(PROFILE_QUERY, login=login)
    collection = user["contributionsCollection"]

    commits = contributions = 0
    for year in collection["contributionYears"]:
        found = query(
            YEAR_QUERY,
            login=login,
            **{"from": f"{year}-01-01T00:00:00Z", "to": f"{year}-12-31T23:59:59Z"},
        )["contributionsCollection"]
        commits += found["totalCommitContributions"]
        contributions += found["contributionCalendar"]["totalContributions"]

    repositories = user["repositories"]
    stats = [
        ("Total contributions", contributions),
        ("Public commits", commits),
        ("Pull requests", user["pullRequests"]["totalCount"]),
        ("Issues", user["issues"]["totalCount"]),
        ("Public repositories", repositories["totalCount"]),
        ("Stars earned", sum(r["stargazerCount"] for r in repositories["nodes"])),
    ]
    days = [
        (date.fromisoformat(day["date"]), day["contributionCount"])
        for week in collection["contributionCalendar"]["weeks"]
        for day in week["contributionDays"]
    ]
    return stats, days[-DAYS:]


def card(width: int, height: int, label: str, body: list[str]) -> str:
    """Wrap SVG elements in a rounded card."""
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
            f'height="{height}" viewBox="0 0 {width} {height}" role="img" '
            f'aria-label="{escape(label)}" {FONT}>',
            f'<rect width="{width}" height="{height}" rx="10" fill="{BACKGROUND}"/>',
            *body,
            "</svg>\n",
        ]
    )


def text(x: float, y: float, content: str, size: int, color: str, **extra: str) -> str:
    """Return one SVG text element."""
    options = "".join(f' {key.replace("_", "-")}="{v}"' for key, v in extra.items())
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}"'
        f"{options}>{escape(content)}</text>"
    )


def stats_card(login: str, stats: list[tuple[str, int]]) -> str:
    """Draw the stats in two columns."""
    body = [text(28, 42, f"{login}'s GitHub stats", 20, ACCENT, font_weight="600")]
    for index, (name, value) in enumerate(stats):
        left = 28 + (index % 2) * 272
        y = 84 + (index // 2) * 36
        body.append(text(left, y, name, 15, TEXT))
        body.append(
            text(
                left + 232, y, f"{value:,}", 16, ACCENT,
                font_weight="700", text_anchor="end",
            )
        )
    return card(560, 180, f"{login}'s GitHub stats", body)


def graph_card(login: str, days: list[tuple[date, int]]) -> str:
    """Draw recent contributions as a filled line chart."""
    left, right, top, bottom = 60, 970, 76, 250
    step = max(1, -(-max(count for _, count in days) // 4))
    peak = step * 4
    points = [
        (
            left + (right - left) * index / max(1, len(days) - 1),
            bottom - (bottom - top) * count / peak,
        )
        for index, (_, count) in enumerate(days)
    ]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)

    title = f"{login}'s contributions, last {len(days)} days"
    body = [text(500, 42, title, 20, ACCENT, font_weight="600", text_anchor="middle")]
    for value in range(0, peak + 1, step):
        y = bottom - (bottom - top) * value / peak
        body.append(
            f'<line x1="{left}" x2="{right}" y1="{y:.1f}" y2="{y:.1f}" '
            f'stroke="{GRID}"/>'
        )
        body.append(text(left - 12, y + 4, str(value), 12, MUTED, text_anchor="end"))
    body.append(
        f'<polygon points="{left},{bottom} {line} {right},{bottom}" '
        f'fill="{ACCENT}" fill-opacity="0.2"/>'
    )
    body.append(
        f'<polyline points="{line}" fill="none" stroke="{ACCENT}" '
        'stroke-width="2.5" stroke-linejoin="round"/>'
    )
    for index, ((x, y), (day, _)) in enumerate(zip(points, days)):
        body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{TEXT}"/>')
        if index % 5 == 0:
            label = f"{day:%b} {day.day}"
            body.append(text(x, bottom + 26, label, 12, MUTED, text_anchor="middle"))
    return card(1000, 295, title, body)


def quote_card(quote: str, author: str) -> str:
    """Draw a quote, wrapped and centered."""
    lines = textwrap.wrap(f"“{quote}”", 48)
    body = [
        text(
            300, 48 + index * 28, line, 19, TEXT,
            font_style="italic", text_anchor="middle",
        )
        for index, line in enumerate(lines)
    ]
    end = 48 + len(lines) * 28
    body.append(text(300, end + 6, f"— {author}", 15, ACCENT, text_anchor="middle"))
    return card(600, end + 32, f"{quote} — {author}", body)


def main() -> None:
    """Fetch everything first, so a failure never overwrites good cards."""
    login = os.environ["PROFILE_USER"]
    stats, days = fetch(login)
    today = datetime.now(timezone.utc).date()
    cards = {
        "stats.svg": stats_card(login, stats),
        "contributions.svg": graph_card(login, days),
        "quote.svg": quote_card(*QUOTES[today.toordinal() % len(QUOTES)]),
    }
    OUT.mkdir(exist_ok=True)
    for name, content in cards.items():
        (OUT / name).write_text(content, encoding="utf-8")


if __name__ == "__main__":
    main()

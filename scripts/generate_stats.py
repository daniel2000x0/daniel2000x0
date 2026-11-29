#!/usr/bin/env python3
"""Generate self-hosted SVG cards for the GitHub profile README.

Data sources: GitHub REST API + the public contribution calendar HTML.
Run locally with `python scripts/generate_stats.py` or via the scheduled
GitHub Actions workflow in .github/workflows/update-profile-stats.yml.
"""

from __future__ import annotations

import html
import json
import os
import re
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import date, timedelta

USER = "daniel2000x0"
ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
TOKEN = os.environ.get("GITHUB_TOKEN", "")

BG = "#753fb1"
ACCENT = "#e177f0"
LIGHT = "#f9fcfe"
CYAN = "#6acadf"
PINK = "#c73971"
PALETTE = [ACCENT, CYAN, PINK, LIGHT]

LANGUAGE_COLORS = {
    "TypeScript": "#3178c6",
    "JavaScript": "#f1e05a",
    "Java": "#b07219",
    "Python": "#3572A5",
    "PHP": "#4F5D95",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "SCSS": "#c6538c",
    "Shell": "#89e051",
    "Dockerfile": "#384d54",
}


def fetch(url: str) -> str:
    headers = {"User-Agent": "profile-stats-generator", "Accept": "application/vnd.github+json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", "replace")


def fetch_json(url: str):
    return json.loads(fetch(url))


def get_repos() -> list[dict]:
    repos: list[dict] = []
    for page in range(1, 6):
        batch = fetch_json(f"https://api.github.com/users/{USER}/repos?per_page=100&page={page}")
        if not isinstance(batch, list) or not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
    return repos


def get_languages(repos: list[dict]) -> dict[str, int]:
    totals: dict[str, int] = defaultdict(int)
    candidates = [r for r in repos if not r.get("fork") and r.get("size", 0) > 0][:40]
    for repo in candidates:
        try:
            data = fetch_json(
                f"https://api.github.com/repos/{USER}/{repo['name']}/languages"
            )
            for language, size in data.items():
                totals[language] += int(size)
        except (urllib.error.URLError, urllib.error.HTTPError, ValueError, KeyError):
            continue
    return dict(totals)


def get_contributions() -> tuple[int, int, int, int]:
    """Return (total_last_year, current_streak, longest_streak, days_with_activity)."""
    page = fetch(f"https://github.com/users/{USER}/contributions")
    total_match = re.search(r"([\d,]+)\s+contributions\s+in the last year", page)
    total = int(total_match.group(1).replace(",", "")) if total_match else 0

    active: set[date] = set()
    for match in re.finditer(r'<td\b([^>]*ContributionCalendar-day[^>]*)>', page):
        attrs = match.group(1)
        day_match = re.search(r'data-date="(\d{4}-\d{2}-\d{2})"', attrs)
        level_match = re.search(r'data-level="(\d+)"', attrs)
        if day_match and level_match and int(level_match.group(1)) > 0:
            active.add(date.fromisoformat(day_match.group(1)))

    if not active:
        return total, 0, 0, 0

    ordered = sorted(active)
    longest = run = 1
    for previous, current in zip(ordered, ordered[1:]):
        run = run + 1 if current - previous == timedelta(days=1) else 1
        longest = max(longest, run)

    latest = ordered[-1]
    current = 0
    if (date.today() - latest).days <= 1:
        cursor = latest
        while cursor in active:
            current += 1
            cursor -= timedelta(days=1)

    return total, current, longest, len(active)


def esc(text: object) -> str:
    return html.escape(str(text), quote=True)


def card(width: int, height: int, label: str, draw: str) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{esc(label)}">
  <defs>
    <linearGradient id="edge" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{ACCENT}"/>
      <stop offset="100%" stop-color="{PINK}"/>
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="20" fill="{BG}"/>
  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="20" fill="none" stroke="url(#edge)" stroke-opacity="0.65" stroke-width="2"/>
  <rect x="0" y="26" width="7" height="{height - 52}" rx="4" fill="{CYAN}" fill-opacity="0.9"/>
  {draw}
</svg>
"""


def title(text: str, y: int = 58) -> str:
    return (
        f'<text x="32" y="{y}" fill="{ACCENT}" font-family="Segoe UI,Arial,sans-serif" '
        f'font-size="32" font-weight="700">{esc(text)}</text>'
    )


def row(label: str, value: str, y: int, width: int, color: str = LIGHT) -> str:
    return (
        f'<text x="32" y="{y}" fill="{LIGHT}" fill-opacity="0.85" font-family="Segoe UI,Arial,sans-serif" font-size="26">{esc(label)}</text>'
        f'<text x="{width - 32}" y="{y}" text-anchor="end" fill="{color}" font-family="Segoe UI,Arial,sans-serif" font-size="30" font-weight="700">{esc(value)}</text>'
    )


def wrap(text: str, limit: int = 62, max_lines: int = 2) -> list[str]:
    cleaned = text.replace("**", "").replace("`", "")
    cleaned = re.sub(r"^[^\wÁÉÍÓÚáéíóúÑñ]+", "", cleaned)
    words = re.sub(r"\s+", " ", cleaned).strip().split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and len(candidate) > limit:
            lines.append(current)
            current = word
        else:
            current = candidate
        if len(lines) == max_lines:
            break
    if current and len(lines) < max_lines:
        lines.append(current)
    if lines and len(lines[-1]) > limit - 3 and len(lines) == max_lines:
        lines[-1] = lines[-1][: limit - 3].rstrip() + "..."
    return lines


def write(name: str, content: str) -> None:
    path = os.path.join(ASSETS, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)
    print(f"generated {name}")


def main() -> None:
    os.makedirs(ASSETS, exist_ok=True)
    user = fetch_json(f"https://api.github.com/users/{USER}")
    repos = get_repos()
    languages = get_languages(repos)
    total, current, longest, active_days = get_contributions()

    stars = sum(int(r.get("stargazers_count", 0)) for r in repos)
    forks = sum(int(r.get("forks_count", 0)) for r in repos)

    width = 760
    stats_draw = title("GitHub stats") + "".join(
        [
            row("Followers", user.get("followers", 0), 115, width, ACCENT),
            row("Public repos", user.get("public_repos", len(repos)), 160, width, CYAN),
            row("Total stars", stars, 205, width, ACCENT),
            row("Total forks", forks, 250, width, PINK),
        ]
    )
    write("stats.svg", card(width, 285, "GitHub statistics", stats_draw))

    streak_draw = title("Contribution streak") + "".join(
        [
            row("Current streak", f"{current} days", 115, width, ACCENT),
            row("Longest streak", f"{longest} days", 160, width, CYAN),
            row("Contributions (1y)", total, 205, width, PINK),
            f'<text x="32" y="252" fill="{LIGHT}" fill-opacity="0.7" font-family="Segoe UI,Arial,sans-serif" font-size="17">{active_days} active days in the last year</text>',
        ]
    )
    write("streak.svg", card(width, 285, "Contribution streak", streak_draw))

    ranked = sorted(languages.items(), key=lambda item: item[1], reverse=True)[:5]
    total_bytes = sum(languages.values()) or 1
    bars: list[str] = [title("Top languages")]
    for index, (language, size) in enumerate(ranked):
        y = 100 + index * 38
        percent = size / total_bytes
        bar_width = max(6, int(430 * percent))
        color = LANGUAGE_COLORS.get(language, PALETTE[index % len(PALETTE)])
        bars.append(
            f'<text x="32" y="{y}" fill="{LIGHT}" font-family="Segoe UI,Arial,sans-serif" font-size="22">{esc(language)}</text>'
            f'<rect x="205" y="{y - 17}" width="430" height="20" rx="10" fill="{LIGHT}" fill-opacity="0.12"/>'
            f'<rect x="205" y="{y - 17}" width="{bar_width}" height="20" rx="10" fill="{color}"/>'
            f'<text x="{width - 32}" y="{y}" text-anchor="end" fill="{ACCENT}" font-family="Segoe UI,Arial,sans-serif" font-size="21" font-weight="700">{percent:.1%}</text>'
        )
    if not ranked:
        bars.append(
            f'<text x="32" y="110" fill="{LIGHT}" font-family="Segoe UI,Arial,sans-serif" font-size="22">No language data available</text>'
        )
    write("top-langs.svg", card(width, 290, "Top languages", "".join(bars)))

    featured = ["practice-nest", "ecommerce-backend", "proyecto-solar-code-backend", "frenix-frontend"]
    by_name = {r["name"]: r for r in repos}
    for repo_name in featured:
        repo = by_name.get(repo_name)
        if not repo:
            continue
        lines = wrap(repo.get("description") or "Portfolio project", limit=58, max_lines=2)
        description = "".join(
            f'<text x="32" y="{92 + index * 27}" fill="{LIGHT}" fill-opacity="0.85" font-family="Segoe UI,Arial,sans-serif" font-size="21">{esc(line)}</text>'
            for index, line in enumerate(lines)
        )
        language = repo.get("language") or "N/A"
        info = (
            f'<circle cx="42" cy="174" r="8" fill="{LANGUAGE_COLORS.get(language, CYAN)}"/>'
            f'<text x="60" y="181" fill="{CYAN}" font-family="Segoe UI,Arial,sans-serif" font-size="21">{esc(language)}</text>'
            f'<text x="{width - 32}" y="181" text-anchor="end" fill="{ACCENT}" font-family="Segoe UI,Arial,sans-serif" font-size="21">★ {repo.get("stargazers_count", 0)}  ·  ⑂ {repo.get("forks_count", 0)}</text>'
        )
        draw = title(repo["name"], y=52) + description + info
        write(f"pin-{repo_name}.svg", card(width, 210, repo["name"], draw))

    print(
        json.dumps(
            {
                "followers": user.get("followers"),
                "repos": user.get("public_repos"),
                "stars": stars,
                "forks": forks,
                "contributions": total,
                "current_streak": current,
                "longest_streak": longest,
                "languages": ranked,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()

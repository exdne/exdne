#!/usr/bin/env python3
"""Regenerates card.svg for github.com/exdne using live GitHub API data."""

from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import urllib.error
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USER", "exdne")
DISPLAY_NAME = "eren"
FOCUS_LINE = "automation, scripts, small tools"
ENV_LINE = "windows · powershell · python"
TZ_OFFSET_HOURS = 3
TZ_LABEL = "+03"

RAMP = " .:-=+*#%@"
WAVE_COLS = 42
WAVE_ROWS = 9


def api_get(path: str) -> object:
    url = f"https://api.github.com{path}"
    headers = {
        "User-Agent": f"{USERNAME}-profile-sync",
        "Accept": "application/vnd.github+json",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def compute_uptime(created_iso: str, now_utc: dt.datetime) -> tuple[str, int, str]:
    created = dt.datetime.fromisoformat(created_iso.replace("Z", "+00:00"))
    total_days = max(0, (now_utc - created).days)

    years = now_utc.year - created.year
    months = now_utc.month - created.month
    days = now_utc.day - created.day
    if days < 0:
        prev_month = (now_utc.replace(day=1) - dt.timedelta(days=1)).day
        days += prev_month
        months -= 1
    if months < 0:
        months += 12
        years -= 1

    return f"{years}y {months}m {days}d", total_days, created.strftime("%Y-%m-%d")


def compute_year_progress(now_local: dt.datetime) -> tuple[str, str, float]:
    year_start = dt.datetime(now_local.year, 1, 1, tzinfo=now_local.tzinfo)
    next_year = dt.datetime(now_local.year + 1, 1, 1, tzinfo=now_local.tzinfo)
    ratio = (now_local - year_start).total_seconds() / (next_year - year_start).total_seconds()
    ratio = max(0.0, min(1.0, ratio))
    slots = 20
    filled = int(round(ratio * slots))
    bar_filled = "█" * filled
    bar_empty = "░" * (slots - filled)
    return bar_filled, bar_empty, ratio * 100.0


def build_wave_svg(phase: float) -> str:
    start_x = 517
    start_y = 29
    line_h = 11.8
    lines = ['  <g class="mono" font-size="11.5" xml:space="preserve">']
    for y in range(WAVE_ROWS):
        py = start_y + y * line_h
        parts = [f'    <text x="{start_x}" y="{py:.1f}">']
        for x in range(WAVE_COLS):
            u = x / (WAVE_COLS - 1)
            v = (y / (WAVE_ROWS - 1)) * 2.0 - 1.0
            edge_fade = math.sin(u * math.pi)
            w1 = math.sin(u * 9.5 + phase) * 0.55
            w2 = math.cos(u * 16.0 - phase * 1.4) * 0.28
            d1 = abs(v - w1)
            d2 = abs(v - w2 * 0.85)
            energy = math.exp(-d1 * d1 * 5.5) * 0.92 + math.exp(-d2 * d2 * 7.5) * 0.52
            lum = min(1.0, energy * math.pow(max(0.0, edge_fade), 0.55))
            idx = min(len(RAMP) - 1, int(math.floor(lum * len(RAMP))))
            ch = RAMP[idx]
            g = int(round(lum * 238.0))
            if ch == " " or g < 18:
                parts.append(" ")
            else:
                parts.append(f'<tspan fill="rgb({g},{g},{g})">{html.escape(ch)}</tspan>')
        parts.append("</text>")
        lines.append("".join(parts))
    lines.append("  </g>")
    return "\n".join(lines)


def format_repo_rows(repos: list[dict]) -> str:
    # Prioritize own non-fork repos first, then forks, sorted by most recently pushed
    ordered = sorted(
        repos,
        key=lambda r: (bool(r.get("fork")), -(dt.datetime.fromisoformat(
            (r.get("pushed_at") or r.get("updated_at") or "1970-01-01T00:00:00Z").replace("Z", "+00:00")
        ).timestamp())),
    )
    selected = ordered[:3]

    rows_y = [169, 191, 213]
    out = ['  <g class="mono" font-size="12" xml:space="preserve">']
    for i, y in enumerate(rows_y):
        if i < len(selected):
            repo = selected[i]
            name = str(repo.get("name", ""))[:22]
            is_fork = bool(repo.get("fork"))
            lang = repo.get("language") or ("profile" if name.lower() == USERNAME.lower() else ("fork" if is_fork else "repo"))
            stars = int(repo.get("stargazers_count") or 0)
            tag = f"{lang.lower()}" + (f" · ★{stars}" if stars > 0 else (" · fork" if is_fork and lang.lower() != "fork" else ""))
            name_color = "#d8d8d8" if not is_fork else "#9a9a9a"
            out.append(
                f'    <text x="496" y="{y}"><tspan fill="#4c4c4c">▸ </tspan><tspan fill="{name_color}">{html.escape(name)}</tspan></text>'
            )
            out.append(
                f'    <text x="824" y="{y}" text-anchor="end" fill="#5c5c5c">{html.escape(tag)}</text>'
            )
        else:
            out.append(f'    <text x="496" y="{y}" fill="#2b2b2b">· —</text>')
    out.append("  </g>")
    return "\n".join(out)


def render_svg(user: dict, repos: list[dict], now_utc: dt.datetime) -> str:
    tz = dt.timezone(dt.timedelta(hours=TZ_OFFSET_HOURS))
    now_local = now_utc.astimezone(tz)

    uptime_str, total_days, created_date = compute_uptime(
        user.get("created_at") or "2021-09-18T21:13:00Z", now_utc
    )
    bar_filled, bar_empty, year_pct = compute_year_progress(now_local)

    public_repos = int(user.get("public_repos") or len(repos))
    followers = int(user.get("followers") or 0)
    total_stars = sum(int(r.get("stargazers_count") or 0) for r in repos)

    # Smooth daily wave phase drift based on day-of-year + half-day slot
    day_of_year = now_local.timetuple().tm_yday
    days_in_year = 366 if (now_local.year % 4 == 0 and (now_local.year % 100 != 0 or now_local.year % 400 == 0)) else 365
    half_day = 0.5 if now_local.hour >= 12 else 0.0
    phase = ((day_of_year + half_day) * 0.37) % (math.pi * 2.0)

    repo_meta_parts = [f'<tspan fill="#cfcfcf">{public_repos:02d} public</tspan>']
    if total_stars > 0:
        repo_meta_parts.append(f'<tspan fill="#8a8a8a">{total_stars} stars</tspan>')
    if followers > 0:
        repo_meta_parts.append(f'<tspan fill="#8a8a8a">{followers} followers</tspan>')
    if total_stars == 0 and followers == 0:
        repo_meta_parts.append(f'<tspan fill="#7a7a7a">day {day_of_year}/{days_in_year}</tspan>')
    repo_meta_svg = '<tspan fill="#444444"> · </tspan>'.join(repo_meta_parts)

    sync_stamp = now_local.strftime(f"%Y-%m-%d %H:%M {TZ_LABEL}")
    wave_svg = build_wave_svg(phase)
    repo_rows_svg = format_repo_rows(repos)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 856 256" width="856" height="256" role="img" aria-label="{html.escape(USERNAME)}">
  <style>
    .mono {{ font-family: "Cascadia Mono", ui-monospace, "JetBrains Mono", "Fira Code", Consolas, monospace; }}
  </style>

  <!-- Outer frame matching tunnel.gif (856px wide, #000000 fill, 1px #181818 border) -->
  <rect x="0.5" y="0.5" width="855" height="255" fill="#000000" stroke="#181818" />

  <!-- Top-left: identity & stack -->
  <g class="mono" xml:space="preserve">
    <text x="32" y="38" font-size="14"><tspan fill="#ececec" font-weight="600">{html.escape(DISPLAY_NAME)}</tspan><tspan fill="#555555">  @{html.escape(USERNAME)}</tspan></text>
    <line x1="32" y1="52" x2="436" y2="52" stroke="#181818" />

    <text x="32" y="75"  font-size="12.5"><tspan fill="#5c5c5c">focus   </tspan><tspan fill="#cfcfcf">{html.escape(FOCUS_LINE)}</tspan></text>
    <text x="32" y="97"  font-size="12.5"><tspan fill="#5c5c5c">env     </tspan><tspan fill="#a8a8a8">{html.escape(ENV_LINE)}</tspan></text>
    <text x="32" y="119" font-size="12.5"><tspan fill="#5c5c5c">uptime  </tspan><tspan fill="#cfcfcf">{html.escape(uptime_str)}</tspan><tspan fill="#525252">  ({total_days}d · since {created_date[:4]})</tspan></text>
  </g>

  <!-- Top divider -->
  <line x1="468" y1="22" x2="468" y2="126" stroke="#181818" />

  <!-- Top-right: daily shifting ASCII wave -->
{wave_svg}

  <!-- Mid horizontal divider -->
  <line x1="24" y1="144" x2="832" y2="144" stroke="#181818" />

  <!-- Bottom-left: live progress & stats -->
  <g class="mono" font-size="12" xml:space="preserve">
    <text x="32" y="169"><tspan fill="#5c5c5c">year    </tspan><tspan fill="#404040">[</tspan><tspan fill="#d4d4d4">{bar_filled}</tspan><tspan fill="#282828">{bar_empty}</tspan><tspan fill="#404040">]</tspan><tspan fill="#8a8a8a">  {year_pct:4.1f}%</tspan></text>
    <text x="32" y="191"><tspan fill="#5c5c5c">repos   </tspan>{repo_meta_svg}</text>
    <text x="32" y="213"><tspan fill="#5c5c5c">sync    </tspan><tspan fill="#a0a0a0">{html.escape(sync_stamp)}</tspan><tspan fill="#444444"> · </tspan><tspan fill="#5c5c5c">12h cron</tspan></text>
  </g>

  <!-- Bottom vertical divider -->
  <line x1="468" y1="156" x2="468" y2="218" stroke="#181818" />

  <!-- Bottom-right: auto-synced repo index -->
{repo_rows_svg}

  <!-- Footer hairline & quiet metadata -->
  <line x1="24" y1="230" x2="832" y2="230" stroke="#141414" />
  <g class="mono" font-size="12" xml:space="preserve">
    <text x="32" y="246" fill="#4f4f4f">github.com/{html.escape(USERNAME)}</text>
    <text x="824" y="246" text-anchor="end" fill="#4f4f4f">wave φ={phase:.2f} · actions</text>
  </g>
</svg>
"""


def main() -> None:
    now_utc = dt.datetime.now(dt.timezone.utc)
    user = api_get(f"/users/{USERNAME}")
    repos = api_get(f"/users/{USERNAME}/repos?per_page=100&sort=pushed")
    if not isinstance(user, dict) or not isinstance(repos, list):
        raise RuntimeError("Unexpected GitHub API response")

    svg = render_svg(user, repos, now_utc)
    out_path = Path(__file__).resolve().parent.parent / "card.svg"
    out_path.write_text(svg, encoding="utf-8", newline="\n")
    print(f"Updated {out_path} ({len(svg)} bytes)")


if __name__ == "__main__":
    main()

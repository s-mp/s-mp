"""Refresh only the marked sections of the s-mp profile using anonymous GitHub data."""
from datetime import date, timedelta
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
OWNER = "s-mp"
URL = f"https://github.com/users/{OWNER}/contributions"


class Calendar(HTMLParser):
    """Join calendar cells to their accessible counts by ID, never by position."""

    def __init__(self):
        super().__init__()
        self.cells = {}
        self.counts = {}
        self.tooltip = None
        self.text = []

    def handle_starttag(self, tag, attrs):
        props = dict(attrs)
        if tag == "td" and "data-date" in props and "data-level" in props:
            self.cells[props["id"]] = (date.fromisoformat(props["data-date"]), int(props["data-level"]))
        elif tag == "tool-tip":
            self.tooltip = props.get("for")
            self.text = []

    def handle_data(self, data):
        if self.tooltip:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag == "tool-tip" and self.tooltip:
            match = re.match(r"(No|[\d,]+) contributions?\b", "".join(self.text).strip())
            if match:
                count = match[1].replace(",", "")
                self.counts[self.tooltip] = 0 if count == "No" else int(count)
            self.tooltip = None

    def history(self):
        if len(self.cells) < 365 or not self.cells.keys() <= self.counts.keys():
            raise ValueError("Missing contribution counts. Keeping the last good profile.")
        end = max(day for day, level in self.cells.values())
        start = end - timedelta(days=364)
        history = {day: (level, self.counts[key]) for key, (day, level) in self.cells.items() if day >= start}
        if len(history) != 365 or any(level not in range(5) or bool(level) != bool(count)
                                      for level, count in history.values()):
            raise ValueError("Inconsistent contribution data. Keeping the last good profile.")
        return dict(sorted(history.items()))


def fetch(url):
    # Intentionally anonymous. Never send GITHUB_TOKEN or use authenticated user data.
    request = Request(url, headers={"User-Agent": "s-mp-profile", "Accept-Language": "en-US"})
    with urlopen(request, timeout=30) as response:
        return response.read().decode()


def project_lines(repos):
    # Keep the existing, credited fork gallery separate. Use only validated names in Markdown.
    projects = []
    for repo in repos:
        name = repo["name"]
        if (repo.get("private") is not False or repo.get("visibility") != "public"
                or repo.get("fork") is not False or repo["archived"] or repo["disabled"]
                or repo["owner"]["login"].lower() != OWNER or name.lower() == OWNER
                or not re.fullmatch(r"[a-zA-Z0-9_.-]+", name) or name in (".", "..")
                or not repo.get("pushed_at") or repo.get("size", 0) == 0):
            continue
        pushed = date.fromisoformat(repo["pushed_at"][:10])
        projects.append((repo["pushed_at"], f"- [`{name}`](https://github.com/{OWNER}/{name}) · {pushed:%d %b %Y}"))
    if not projects:
        return ""
    return "## Recently updated projects\n\n" + "\n".join(line for _, line in sorted(projects, reverse=True)[:4])


def projects():
    # Only the most recently pushed public projects are needed.
    repos = []
    for page in range(1, 11):
        data = json.loads(fetch(f"https://api.github.com/users/{OWNER}/repos?type=owner&sort=pushed&direction=desc&per_page=100&page={page}"))
        if not isinstance(data, list) or (page == 1 and not data):
            raise ValueError("Repository list unavailable.")
        repos.extend(data)
        lines = project_lines(repos)
        if len(data) < 100 or lines.count("\n- ") >= 4:
            return lines
    return lines


def metrics(history):
    counts = [n for _, n in history.values()]
    return sum(counts), sum(n > 0 for n in counts), sum(counts[-30:])


def render(history, compact=False):
    total, active, recent = metrics(history)
    end = max(history)
    days = {day: level for day, (level, count) in history.items()
            if not compact or day >= end - timedelta(days=174)}
    first, end = min(days), max(days)
    first -= timedelta(days=(first.weekday()+1) % 7)
    width = ((end-first).days//7+1)*17 + 18
    colors = ['#252628', '#435427', '#719334', '#a3da39', '#d0ff58']
    cells, rows = [], {}
    for when, level in sorted(days.items()):
        col, row = divmod((when - first).days, 7)
        x, y = 11 + col*17, 11 + row*17
        cells.append(f'<rect x="{x}" y="{y}" width="13" height="13" rx="3" fill="{colors[level]}"/>')
        if level:
            rows.setdefault(col, []).append(row)

    # Walk through each active column, alternating direction to limit backtracking.
    route = []
    y = 3
    for x in range((end-first).days//7+1):
        route.append((x, y))
        targets = rows.get(x, [])
        if targets:
            low, high = min(targets), max(targets)
            if abs(y-high) < abs(y-low):
                low, high = high, low
            for target in (low, high):
                while y != target:
                    y += 1 if target > y else -1
                    route.append((x, y))
        elif x % 4 == 1:
            y += 1 if x % 8 == 1 else -1
            y = max(0, min(6, y))
            route.append((x, y))
    # Loop below the visible grid.
    route.extend([(x+1, y), (x+2, y), (x+2, 9), (-2, 9), (-2, 3), (-1, 3)])
    frames = ''.join(f'{100*i/len(route):.3f}%{{transform:translate({a*17+11}px,{b*17+11}px)}}'
                     for i, (a,b) in enumerate(route))
    snake = []
    for index, color in enumerate(['#ffffff','#e4ecff','#c2ceff','#9eaefa','#8486ed','#6c6ed4','#524fae']):
        pause = -(len(route)-18-index)*.145
        size = 13-index*.65
        extra = '<circle cx="9" cy="4" r="1.4" fill="#141518"/><circle cx="9" cy="9" r="1.4" fill="#141518"/>' if index == 0 else ''
        snake.insert(0,f'<g style="animation-delay:{pause:.3f}s"><rect width="{size}" height="{size}" x="{(13-size)/2}" y="{(13-size)/2}" rx="4" fill="{color}"/>{extra}</g>')
    # Keep a full year in the desktop chart. The small layout zooms in on recent months.
    scale = 1 if compact else 1.08
    stats = [(total, "Contributions"), (active, "Active days"), (recent, "Last 30 days")]
    rail = []
    for index, (value, label) in enumerate(stats):
        x = width * (index + .5) / 3
        rail.append(f'<text x="{x:.1f}" y="52" class="metric">{value:,}</text>'
                    f'<text x="{x:.1f}" y="74" class="label">{label}</text>')
        if index:
            divider = width * index / 3
            rail.append(f'<path d="M{divider:.1f} 23v47" stroke="#35363b"/>')
    months = []
    for day in sorted(days):
        if day.day != 1:
            continue
        left = 11 + ((day - first).days // 7) * 17
        if left < width - 35:
            months.append(f'<text x="{left}" y="107" class="month">{day:%b}</text>')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="250" viewBox="0 0 {width} 250">
<title>GitHub activity through {end}. {total} contributions on {active} days in the last year, {recent} contributions in the last 30 days.</title>
<style>
text{{font-family:'Segoe UI',Arial,sans-serif}}
.metric{{fill:#c8ff56;font-size:{36*scale:.1f}px;font-weight:700;text-anchor:middle}}
.label{{fill:#ebebee;font-size:{15*scale:.1f}px;text-anchor:middle}}
.month{{fill:#b0b3ba;font-size:13px}}
@keyframes travel{{{frames}100%{{transform:translate(11px,62px)}}}}
g{{animation:travel {len(route)*.145:.3f}s linear infinite}}
@media (prefers-reduced-motion:reduce){{g{{display:none}}}}
</style>
<rect width="100%" height="100%" rx="13" fill="#141517"/>
{''.join(rail)}
{''.join(months)}
<svg x="0" y="107" width="{width}" height="137" overflow="hidden">
{''.join(cells)}
{''.join(snake)}
</svg>
</svg>\n"""


def replace_block(text, section, content):
    start, end = (f"<!-- {section}:{mark} -->" for mark in ("start", "end"))
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) >= text.index(end):
        raise ValueError(f"Check the README markers for {section}.")
    return text[:text.index(start) + len(start)] + "\n" + content + "\n" + text[text.index(end):]


def update(text, history, project_list):
    total, active, recent = metrics(history)
    alt = (f"{total:,} contributions across {active} days in the past year. "
           f"{recent:,} contributions in the last 30 days.")
    block = f"""<picture>
  <source media="(max-width: 650px), (min-width: 768px) and (max-width: 995px)" srcset="https://raw.githubusercontent.com/{OWNER}/{OWNER}/main/assets/activity-mini.svg">
  <img src="./assets/activity.svg" width="100%" alt="{alt}">
</picture>

<sub>Past 365 days through {max(history):%d %b %Y} · [Public repositories](https://github.com/{OWNER}?tab=repositories)</sub>"""
    return replace_block(replace_block(text, "projects", project_list), "activity", block)


def main():
    calendar = Calendar()
    calendar.feed(fetch(URL))
    calendar.close()
    history = calendar.history()
    readme = ROOT / "README.md"
    content = update(readme.read_text(encoding="utf-8"), history, projects())
    for name, compact in (("activity.svg", False), ("activity-mini.svg", True)):
        (ROOT / "assets" / name).write_text(render(history, compact), encoding="utf-8")
    readme.write_text(content, encoding="utf-8")


if __name__ == "__main__":
    main()

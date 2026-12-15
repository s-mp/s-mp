"""Build the public contribution calendar. Uses only the Python standard library."""
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

OUTPUT = Path(__file__).resolve().parents[2] / "assets" / "activity.svg"
URL = "https://github.com/users/s-mp/contributions"


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}

    def handle_starttag(self, tag, attrs):
        props = dict(attrs)
        if tag == 'td' and 'data-date' in props and 'data-level' in props:
            self.days[date.fromisoformat(props["data-date"])] = int(props["data-level"])


def fetch():
    request = Request(URL, headers={"User-Agent": "s-mp-profile-calendar"})
    parsed = Calendar()
    with urlopen(request, timeout=30) as response:
        parsed.feed(response.read().decode())
    return parsed.days


def render(days):
    if len(days) < 360 or set(days.values()) - {0, 1, 2, 3, 4}:
        raise ValueError("Incomplete GitHub calendar. Keeping the previous image.")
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
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="137" viewBox="0 0 {width} 137">
<title>Public contribution levels for s-mp through {end}</title>
<style>
@keyframes travel{{{frames}100%{{transform:translate(11px,62px)}}}}
g{{animation:travel {len(route)*.145:.3f}s linear infinite}}
@media (prefers-reduced-motion:reduce){{g{{display:none}}}}
</style>
<rect width="100%" height="100%" rx="13" fill="#141517"/>
{''.join(cells)}
{''.join(snake)}
</svg>"""


if __name__ == "__main__":
    OUTPUT.write_text(render(fetch()), encoding='utf-8')

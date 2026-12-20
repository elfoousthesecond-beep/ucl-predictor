"""Current home field advantage (HFA) from ClubElo, in Elo points.

ClubElo updates HFA over time: one value for the Champions League (all UCL games
on a date share it) and one per country for domestic games. The values are not
offered as a download, so they are read from ClubElo club pages, whose match
tables list the HFA used in each game plus each opponent's country.

  ucl      = HFA of the most recent international game of any UCL club checked
  domestic = {country code: HFA of that country's most recent domestic game}
"""
import html, re
import requests

BASE = 'https://clubelo.com/'
HEADERS = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36'}

# Ranking list on every page: country flag link, then club link with short and full name.
DIRECTORY = re.compile(r'<a href="/([A-Z]{3})"><img[^>]*alt="\1"[^>]*></a>\s*<span class="min481"><small>[^<]*</small></span>\s*'
                       r'<a href="/([^"]+)"><span class="NonAst">[^<]*</span><span class="Ast">([^<]+)</span></a>')
# Match table on a club page: date, H/A, opponent country, opponent, prior Elo diff, HFA.
MATCH = re.compile(r'<tr><td><a href="/(\d{4}-\d{2}-\d{2})">.*?</a></td><td>([HA])</td><td class="l">'
                   r'<a href="/[A-Z]{3}"><img[^>]*alt="([A-Z]{3})".*?<span class="min641">([^<]*)</span>.*?</td>'
                   r'<td class="r">.*?</td>\s*<td class="r"><span class="min481">(-?\d+)</span>', re.S)


def _page(path):
    r = requests.get(BASE + path, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.text


def directory(page):
    """{ClubElo name: (page path, country code)}. The list is in ranking order; where two
    clubs share a name (e.g. Liverpool of Uruguay) the higher-ranked one is kept."""
    out = {}
    for country, path, name in DIRECTORY.findall(page):
        out.setdefault(html.unescape(name).strip(), (path, country))
    return out


def matches(page):
    """[(date, 'H'/'A', opponent country, opponent, hfa)]"""
    return [(d, ha, c, html.unescape(o).strip(), int(h)) for d, ha, c, o, h in MATCH.findall(page)]


def current(clubs, domestic_clubs=()):
    """Read current UCL and domestic HFA from ClubElo.

    clubs: ClubElo names of the Champions League clubs; domestic_clubs: those of them with
    upcoming domestic games. One page per needed country is fetched, plus more if needed
    to find a recent international game.
    Returns (ucl_hfa, {country: hfa}, {club: country})."""
    dir_ = directory(_page(''))
    if len(dir_) < 100:
        raise ValueError('ClubElo club directory could not be read')
    country_of = {c: dir_[c][1] for c in clubs if c in dir_}
    missing = [c for c in clubs if c not in dir_]
    if missing:
        raise ValueError('Clubs not found on ClubElo: ' + ', '.join(missing))
    countries_needed = {country_of[c] for c in domestic_clubs if c in country_of}

    # One club per country (the ones whose domestic HFA we need first), then the rest.
    order, seen = [], set()
    for want_first in (True, False):
        for c in clubs:
            k = country_of[c]
            if k not in seen and (not want_first or k in countries_needed):
                order.append(c); seen.add(k)

    ucl_latest, domestic = None, {}
    for club in order:
        rows = matches(_page(dir_[club][0]))
        home_country = country_of[club]
        dom = [r for r in rows if r[2] == home_country]
        intl = [r for r in rows if r[2] != home_country]
        if dom:
            domestic[home_country] = max(dom)[4]
        if intl:
            latest = max(intl)
            if ucl_latest is None or latest[0] > ucl_latest[0]:
                ucl_latest = latest
        if ucl_latest and set(countries_needed) <= set(domestic):
            break
    if ucl_latest is None:
        raise ValueError('Could not read the Champions League home advantage from ClubElo')
    return ucl_latest[4], domestic, country_of

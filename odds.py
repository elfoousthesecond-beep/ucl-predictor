"""Outright (tournament winner) betting odds, de-vigged and blended with the model.

Sources, in order:
  1. The Odds API (https://the-odds-api.com) when ODDS_API_KEY is set.
     Pinnacle is preferred (ODDS_BOOKMAKER, default "pinnacle"); if that book
     has no winner market, the median price across the other books is used.
  2. A local odds.csv with columns Team,Odds (decimal odds), for prices copied
     by hand, e.g. from Pinnacle's own site.
If neither is available, no blend is applied.
"""
import csv, json, os, re, unicodedata
from pathlib import Path
from statistics import median
import requests

MARKET_WEIGHT = float(os.getenv('MARKET_WEIGHT', '0.75'))
ODDS_API_URL = 'https://api.the-odds-api.com/v4/sports/{sport}/odds'


def _norm(name):
    s = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'\b(fc|cf|afc|sc|ac|club|de|futbol|fk|sk|as|ss|ssc|calcio|1\.)\b', ' ', s)
    return re.sub(r'[^a-z0-9]+', '', s)


def devig(odds):
    """Power-method de-vig: find k with sum((1/o)^k) = 1.

    Shades longshots more than favourites, which suits outright markets
    with a large overround and favourite-longshot bias."""
    implied = {t: 1 / o for t, o in odds.items() if o > 1}
    if not implied:
        raise ValueError('No valid decimal odds (must be > 1)')
    lo, hi = 0.5, 5.0
    for _ in range(100):
        k = (lo + hi) / 2
        if sum(p ** k for p in implied.values()) > 1:
            lo = k
        else:
            hi = k
    k = (lo + hi) / 2
    probs = {t: p ** k for t, p in implied.items()}
    total = sum(probs.values())
    return {t: p / total for t, p in probs.items()}


def _get(url, key, **params):
    r = requests.get(url, params={'apiKey': key, **params}, timeout=30)
    if r.status_code != 200:
        # Report the provider's message but never the URL, which contains the key.
        raise ValueError(f'Odds API HTTP {r.status_code}: {r.text[:300].replace(key, "***")}')
    return r.json()


class NoMarket(ValueError):
    pass


def _find_sport(key):
    """Find the Champions League winner (outrights) sport key. Listing sports uses no quota."""
    sports = _get('https://api.the-odds-api.com/v4/sports', key, all='true')
    cands = [s for s in sports if s.get('has_outrights') and 'champs_league' in s['key']
             and 'women' not in s['key'] and 'qualification' not in s['key']]
    if not cands:
        raise NoMarket('No Champions League winner market listed by The Odds API; outright keys: '
                         + ', '.join(s['key'] for s in sports if s.get('has_outrights')))
    return cands[0]['key']


def _from_api(key):
    sport = os.getenv('ODDS_SPORT_KEY') or _find_sport(key)
    book = os.getenv('ODDS_BOOKMAKER', 'pinnacle')
    data = _get(ODDS_API_URL.format(sport=sport), key, regions='eu', markets='outrights', oddsFormat='decimal')
    prices = {}  # bookmaker -> {team: odds}
    for event in data:
        for bm in event.get('bookmakers', []):
            for market in bm.get('markets', []):
                if market.get('key') == 'outrights':
                    prices[bm['key']] = {o['name']: float(o['price']) for o in market['outcomes']}
    if not prices:
        raise NoMarket(f'No outright odds returned for {sport}')
    if book in prices:
        return prices[book], f'The Odds API ({book}, {sport})'
    teams = {t for p in prices.values() for t in p}
    consensus = {t: median(p[t] for p in prices.values() if t in p) for t in teams}
    return consensus, f'The Odds API (median of {len(prices)} books; {book} unavailable)'


def fetch_odds():
    """Return ({odds-name: decimal odds}, source label) or (None, None)."""
    key = os.getenv('ODDS_API_KEY')
    if key:
        try:
            return _from_api(key)
        except NoMarket as exc:
            print('Odds API:', exc, '- trying odds.csv')
    path = Path(os.getenv('ODDS_CSV', 'odds.csv'))
    if path.exists():
        rows = csv.DictReader(path.read_text(encoding='utf-8').splitlines())
        return {r['Team'].strip(): float(r['Odds']) for r in rows if r.get('Team')}, f'local {path.name}'
    return None, None


def match_teams(odds, teams, aliases_path='odds_aliases.json'):
    """Map odds-feed names onto football-data team names."""
    p = Path(aliases_path)
    aliases = json.loads(p.read_text()) if p.exists() else {}
    by_norm = {_norm(t): t for t in teams}
    matched, unmatched = {}, []
    for name, price in odds.items():
        team = aliases.get(name) or (name if name in teams else by_norm.get(_norm(name)))
        if team in teams:
            matched[team] = price
        else:
            unmatched.append(name)
    if unmatched:
        raise ValueError('Odds teams not matched to fixtures (add to odds_aliases.json): ' + ', '.join(sorted(unmatched)))
    return matched


def blend(results, market_probs, weight=MARKET_WEIGHT):
    """champion = weight*market + (1-weight)*model. Other rounds stay model-only.

    Teams the market does not price are excluded from the winner market:
    champion = 0 and priced = False. The model's winner probabilities are
    renormalised over the priced teams so the blended column still sums to 1."""
    priced_model = sum(r['champion'] for r in results if r['team'] in market_probs)
    for r in results:
        model = r['champion']
        r['champion_model'] = model
        r['priced'] = r['team'] in market_probs
        if r['priced']:
            r['champion_market'] = market_probs[r['team']]
            share = model / priced_model if priced_model > 0 else 0.0
            r['champion'] = weight * r['champion_market'] + (1 - weight) * share
        else:
            r['champion_market'] = None
            r['champion'] = 0.0
    return sorted(results, key=lambda x: -x['champion'])

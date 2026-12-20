"""Upcoming match odds (Pinnacle 1X2) blended with the Elo + Golo model.

match_odds.csv (written by update_odds.js) lists every upcoming senior match
involving a Champions League club: UCL, domestic league and cup games.

For each match: blended = MARKET_WEIGHT * de-vigged Pinnacle + (1 - MARKET_WEIGHT) * model.
Unplayed Champions League fixtures also feed the simulation: their expected goals
are refitted so the simulated home/draw/away chances equal the blended ones.
Other competitions are shown for information only.
"""
import csv, difflib, json
from pathlib import Path
from engine import expected_goals, outcome_probs, fit_lambdas
from odds import _norm, devig, MARKET_WEIGHT

UCL = 'UEFA - Champions League'
NEUTRAL = ('Super Cup',)  # one-off finals at neutral venues: no home advantage


def load(path='match_odds.csv'):
    p = Path(path)
    if not p.exists():
        return []
    rows = []
    for r in csv.DictReader(p.read_text(encoding='utf-8').splitlines()):
        rows.append({'competition': r['Competition'], 'start': r['Start'], 'home': r['Home'], 'away': r['Away'],
                     'odds': (float(r['OddsHome']), float(r['OddsDraw']), float(r['OddsAway']))})
    return rows


def _json(path):
    p = Path(path)
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}


class Names:
    """Map Pinnacle club names to football-data names (UCL clubs) and ClubElo names (any club)."""

    def __init__(self, fd_teams, fd_to_elo, elo_names):
        self.odds_aliases = _json('odds_aliases.json')   # Pinnacle -> football-data (UCL clubs)
        self.club_aliases = _json('club_aliases.json')   # Pinnacle -> ClubElo (other clubs)
        self.fd_teams = set(fd_teams)
        self.fd_by_norm = {_norm(t): t for t in fd_teams}
        self.fd_to_elo = fd_to_elo
        self.elo_names = set(elo_names)
        self.elo_by_norm = {}
        for n in elo_names:
            self.elo_by_norm.setdefault(_norm(n), n)

    def fd(self, name):
        t = self.odds_aliases.get(name) or (name if name in self.fd_teams else self.fd_by_norm.get(_norm(name)))
        return t if t in self.fd_teams else None

    def elo(self, name):
        fd = self.fd(name)
        if fd:
            return self.fd_to_elo.get(fd, fd)
        if name in self.club_aliases:
            return self.club_aliases[name]
        if name in self.elo_names:
            return name
        key = _norm(name).replace('manchester', 'man')
        if key in self.elo_by_norm:
            if self.elo_by_norm[key] != name:
                print('NORMALISED:', name, '->', self.elo_by_norm[key])
            return self.elo_by_norm[key]
        close = difflib.get_close_matches(key, list(self.elo_by_norm), n=1, cutoff=0.85)
        if close:
            print('FUZZY:', name, '->', self.elo_by_norm[close[0]])
            return self.elo_by_norm[close[0]]
        return None


def build(rows, fixtures, teams, golos, ratings, golo_ratings, fd_to_elo, ucl_hfa, dom_hfa, country_of, weight=MARKET_WEIGHT):
    """Blend every match; attach fitted expected goals to unplayed UCL fixtures.

    Home advantage follows ClubElo: ucl_hfa for Champions League games, dom_hfa[country]
    for domestic games (country of the Champions League club involved; country_of maps
    ClubElo names to countries), 0 at neutral venues.

    Returns (match rows for output, club names with no rating). Mutates fixtures."""
    names = Names(teams, fd_to_elo, ratings)
    open_fixtures = {(f['home'], f['away']): f for f in fixtures if f.get('score') is None}
    out, unrated = [], set()
    for r in rows:
        m = devig(dict(zip('hda', r['odds'])))
        market = [m['h'], m['d'], m['a']]
        model, fixture = None, None
        home, away = r['home'], r['away']

        if r['competition'] == UCL:
            h, a = names.fd(r['home']), names.fd(r['away'])
            if h and a:
                if (h, a) in open_fixtures:
                    fixture = open_fixtures[(h, a)]
                elif (a, h) in open_fixtures:  # listed the other way round: align to the fixture
                    fixture = open_fixtures[(a, h)]
                    h, a, market = a, h, market[::-1]
                    home, away = away, home
                model = list(outcome_probs(*expected_goals(teams[h], teams[a], golos[h], golos[a], home=ucl_hfa)))
            else:
                unrated.update(n for n, t in ((r['home'], h), (r['away'], a)) if not t)
        else:
            h, a = names.elo(r['home']), names.elo(r['away'])
            missing = [n for n, e in ((r['home'], h), (r['away'], a)) if e not in ratings or e not in golo_ratings]
            if missing:
                unrated.update(missing)
            else:
                country = country_of.get(h) or country_of.get(a)
                home_adv = 0 if any(k in r['competition'] for k in NEUTRAL) else dom_hfa.get(country)
                if home_adv is None:
                    print('NO HFA:', r['competition'], country)
                else:
                    model = list(outcome_probs(*expected_goals(ratings[h], ratings[a], golo_ratings[h], golo_ratings[a], home=home_adv)))

        blended = [weight * x + (1 - weight) * y for x, y in zip(market, model)] if model else None
        if fixture is not None and blended:
            fixture['xg'] = fit_lambdas(*blended)
        out.append({'competition': r['competition'], 'start': r['start'], 'home': home, 'away': away,
                    'pinnacle': market, 'model': model, 'blended': blended, 'in_simulation': fixture is not None})
    for n in sorted(unrated):  # diagnostics for club_aliases.json
        words = [w for w in _norm(n.split()[0]) and n.lower().split() if len(w) > 3]
        contains = [e for e in ratings if any(w[:5] in _norm(e) for w in map(_norm, words))][:12]
        print('UNRATED:', n, '| ClubElo suggestions:', difflib.get_close_matches(n, list(ratings), n=4, cutoff=0.4), '| containing:', contains)
    return out, sorted(unrated)

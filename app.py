import os, csv, io, json, time, threading, hashlib
from datetime import datetime, timezone
from pathlib import Path
import requests
from fastapi import FastAPI, HTTPException
from contextlib import asynccontextmanager
from engine import simulate
from odds import fetch_odds, match_teams, devig, blend, MARKET_WEIGHT
import matches as match_odds
import hfa
cache={}; error=None; fingerprint=None

def refresh():
    global cache,error,fingerprint
    try:
        token=os.environ['FOOTBALL_DATA_TOKEN']
        r=requests.get('https://api.football-data.org/v4/competitions/CL/matches',params={'season':2026},headers={'X-Auth-Token':token},timeout=30); r.raise_for_status()
        matches=r.json()['matches']; league=[m for m in matches if m['stage'] in ('LEAGUE_STAGE','LEAGUE_PHASE','GROUP_STAGE','REGULAR_SEASON')]
        if any(m['stage'] in ('LAST_16','QUARTER_FINALS','SEMI_FINALS','FINAL','PLAYOFFS') and m.get('homeTeam',{}).get('id') and m.get('awayTeam',{}).get('id') for m in matches): raise ValueError('Known knockout fixtures require a bracket-aware update; this version is league-phase only')
        url=os.getenv('CLUBELO_CSV_URL'); headers={}
        if os.getenv('CLUBELO_TOKEN'): headers['Authorization']='Bearer '+os.environ['CLUBELO_TOKEN']
        if url:
            rr=requests.get(url,headers=headers,timeout=30); rr.raise_for_status(); raw=rr.text
        else: raw=Path('ratings.csv').read_text()
        rows=list(csv.DictReader(io.StringIO(raw)))
        ratings={r['Club']:float(r['Elo']) for r in rows}
        golo_ratings={r['Club']:float(r['Golo']) for r in rows}
        mapping=json.loads(Path('aliases.json').read_text())
        fixtures=[]; teams={}; golos={}
        for m in league:
            a,b=m['homeTeam']['name'],m['awayTeam']['name']; teams[a]=ratings[mapping.get(a,a)]; teams[b]=ratings[mapping.get(b,b)]
            golos[a]=golo_ratings[mapping.get(a,a)]; golos[b]=golo_ratings[mapping.get(b,b)]
            score=m['score']['fullTime']; fixtures.append({'home':a,'away':b,'score':[score['home'],score['away']] if m['status']=='FINISHED' else None})
        rows=match_odds.load(); ucl_elo=[mapping.get(t,t) for t in teams]
        names=match_odds.Names(teams,mapping,ratings)
        dom_clubs={mapping.get(names.fd(n),names.fd(n)) for r in rows if r['competition']!=match_odds.UCL for n in (r['home'],r['away']) if names.fd(n)}
        ucl_hfa,dom_hfa,country_of=hfa.current(ucl_elo,dom_clubs)
        match_rows,unrated=match_odds.build(rows,fixtures,teams,golos,ratings,golo_ratings,mapping,ucl_hfa,dom_hfa,country_of)
        odds,odds_source=fetch_odds()
        market=devig(match_teams(odds,teams)) if odds else None
        n=int(os.getenv('SIMULATIONS','100000')); key=hashlib.sha256(json.dumps([teams,golos,fixtures,n,market,MARKET_WEIGHT,match_rows,ucl_hfa],sort_keys=True).encode()).hexdigest()
        if key!=fingerprint:
            results=simulate(teams,fixtures,n,golos=golos,home_adv=ucl_hfa); blend_info=None
            if market:
                results=blend(results,market)
                blend_info={'source':odds_source,'market_weight':MARKET_WEIGHT,'model_weight':1-MARKET_WEIGHT,'applies_to':'champion only','devig':'power','unpriced':sorted(set(teams)-set(market))}
            cache={'season':'2026/27','simulations':n,'updated_at':datetime.now(timezone.utc).isoformat(),'ratings_source':'authorized CSV feed' if url else 'local CSV','model':'uncalibrated Elo + Golo prototype','market_blend':blend_info,'teams':results,'home_advantage':{'source':'ClubElo (current)','ucl':ucl_hfa,'domestic':dom_hfa},'matches':match_rows,'matches_unrated_clubs':unrated}; fingerprint=key
        error=None
    except Exception as exc: error=type(exc).__name__+': '+str(exc) if isinstance(exc,(ValueError,KeyError,FileNotFoundError)) else type(exc).__name__

@asynccontextmanager
async def lifespan(app):
    stop=threading.Event()
    def loop():
        while not stop.is_set():
            refresh(); stop.wait(int(os.getenv('REFRESH_SECONDS','900')))
    thread=threading.Thread(target=loop,daemon=True); thread.start()
    yield
    stop.set()
app=FastAPI(lifespan=lifespan)
@app.get('/predictions')
def predictions():
    if not cache: raise HTTPException(503,error or 'Initial refresh pending')
    return {**cache,'stale':error is not None,'refresh_error':error}
@app.get('/status')
def status(): return {'ready':bool(cache),'error':error}

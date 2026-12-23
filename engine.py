import numpy as np

HOME_ADVANTAGE = 74
FINAL_HOST = "Club Atlético de Madrid"

def expected_goals(elo_a, elo_b, golo_a, golo_b, home=HOME_ADVANTAGE, scale=1):
    d = np.clip((elo_a-elo_b+home)*np.log(10)/800,-2,2)
    total = (golo_a+golo_b)*scale
    return total/(1+np.exp(-2*d)), total/(1+np.exp(2*d))

def simulate(teams, fixtures, n=100000, seed=42, golos=None, home_adv=HOME_ADVANTAGE):
    names = list(teams)
    m = len(names)
    assert m == 36
    ix = {t:i for i,t in enumerate(names)}
    elo = np.array([teams[t] for t in names])
    rng = np.random.default_rng(seed)

    if golos is None:
        raise ValueError("Golo ratings required for all teams")

    golo = np.array([golos[t] for t in names], dtype=float)

    if not np.all(np.isfinite(golo) & (golo > 0)):
        raise ValueError("Golo must be finite and positive")

    pts = np.zeros((n,m), np.int16)
    gf = pts.copy()
    ga = pts.copy()
    aw = pts.copy()
    wins = pts.copy()
    ag = pts.copy()
    opponents = np.zeros((m,m), np.int16)

    def goals(a,b,home=home_adv,scale=1):
        x,y = expected_goals(elo[a],elo[b],golo[a],golo[b],home,scale)
        return rng.poisson(x),rng.poisson(y)

    for f in fixtures:
        a,b = ix[f['home']],ix[f['away']]
        opponents[a,b] += 1
        opponents[b,a] += 1

        if f.get('score') is None:
            x,y = goals(np.full(n,a),np.full(n,b))
        else:
            x,y = f['score']

        x = np.asarray(x)
        y = np.asarray(y)

        gf[:,a] += x
        ga[:,a] += y
        gf[:,b] += y
        ga[:,b] += x
        ag[:,b] += y

        wins[:,a] += x>y
        wins[:,b] += y>x
        aw[:,b] += y>x

        pts[:,a] += 3*(x>y)+(x==y)
        pts[:,b] += 3*(y>x)+(x==y)

    if len(fixtures)!=144 or not np.all(opponents.sum(axis=1)==8):
        raise ValueError("Need all 144 league fixtures, eight per team")

    gd = gf-ga

    order = np.lexsort(
        (rng.random((n,m)),gf@opponents,gd@opponents,
         pts@opponents,aw,wins,ag,gf,gd,pts),
        axis=1
    )[:,::-1]

    def count(a):
        return np.bincount(a.ravel(),minlength=m)/n

    def tie(a,b,final=False):
        if final:
            host = ix.get(FINAL_HOST,-1)
            advantage = home_adv * (
                (a==host).astype(int) -
                (b==host).astype(int)
            )
            x,y = goals(a,b,advantage)
        else:
            x,y = goals(a,b)
            v,u = goals(b,a)
            x = x+u
            y = y+v

        ex,ey = goals(
            a,b,
            advantage if final else -home_adv,
            1/3
        )

        return np.where(
            (x>y) | (
                (x==y) & (
                    (ex>ey) | (
                        (ex==ey) & (rng.random(a.shape)<.5)
                    )
                )
            ),a,b
        )

    def pair(k):
        a,b = order[:,k],order[:,k+1]
        flip = rng.random(n)<.5
        return np.where(flip,a,b),np.where(flip,b,a)

    top = [pair(k) for k in [0,2,4,6]]

    play = [
        tuple(tie(a,b) for a,b in zip(pair(k),pair(30-k)))
        for k in [8,10,12,14]
    ]

    r16 = np.stack(
        [tie(top[k][h],play[3-k][h])
         for h in range(2) for k in [0,3,1,2]],
        axis=1
    )

    q = tie(r16[:,::2],r16[:,1::2])
    s = tie(q[:,::2],q[:,1::2])
    champion = tie(s[:,0],s[:,1],True)

    metrics = {
        'top8':count(order[:,:8]),
        'playoff':count(order[:,8:24]),
        'round16':count(np.stack([*top,*play],axis=1)),
        'quarterfinal':count(r16),
        'semifinal':count(q),
        'final':count(s),
        'champion':count(champion)
    }

    return sorted([
        {
            'team':t,
            'elo':teams[t],
            'golo':golos[t],
            **{k:float(v[i]) for k,v in metrics.items()}
        }
        for i,t in enumerate(names)
    ],key=lambda x:-x['champion'])

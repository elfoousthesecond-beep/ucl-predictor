from engine import simulate, expected_goals
import numpy as np
assert np.allclose(expected_goals(1800,1800,1.1,1.3,0),(1.2,1.2))
assert np.allclose(expected_goals(1800,1800,1.7,1.9,0),(1.8,1.8))
import time
teams={f'Demo {i+1}':1500+i*15 for i in range(36)}
names=list(teams); fixtures=[{'home':names[i],'away':names[(i+d)%36]} for i in range(36) for d in range(1,5)]
t=time.perf_counter(); result=simulate(teams,fixtures,golos={t:1.1+i*.02 for i,t in enumerate(names)}); print(result[:3]); print('seconds',time.perf_counter()-t)
for field,total in [('top8',8),('playoff',16),('round16',16),('quarterfinal',8),('semifinal',4),('final',2),('champion',1)]: assert abs(sum(r[field] for r in result)-total)<1e-8,field

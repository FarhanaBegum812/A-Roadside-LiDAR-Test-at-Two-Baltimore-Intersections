import os,sys,types,json,time,csv,pickle
from pathlib import Path
from dataclasses import replace
root=Path(os.environ['PEDMODEL_DIR']).resolve()
sys.dont_write_bytecode=True
sys.path.insert(0,str(root))
try:
 import carla
except ModuleNotFoundError:
 # Only the unused road-map helper imports CARLA. No CARLA method is called for cached episodes.
 sys.modules['carla']=types.ModuleType('carla')
import argonne_reader as AR, replay as R,zeng2017 as Z
out=root/'output'
fz=json.loads(next(out.glob('frozen_model*/frozen_model.json')).read_text())
L=Z.Params(**fz['arms']['L_frozen'])
cw=AR.crosswalks()
arg=next(out.glob('phase7_argonne*'))
cache=root/'_argonne/_cache/ctx'
from multiprocessing import Pool
from collections import defaultdict
def replay_group(job):
 s,h,ids=job
 AR.set_side(s)
 result=[]
 for ep in pickle.load(open(cache/s/(h+'.pkl'),'rb'))['episodes']:
  eid=ep['episode_id']
  if eid not in ids: continue
  for k in [-.12,-.09,-.06,-.03,0]:
   prm=replace(L,d2=k,d3=L.d3+(L.d2-k)*27)
   for seed in range(3):
    r=R.simulate(ep,prm,seed,cw['mapping'][s]['R'],'approach',None,'entry')
    result.append([s,eid,seed,k,r['sim_t_in_err'],r['sim_label']])
 return result
if __name__=='__main__':
 jobs=defaultdict(set);start=time.time()
 for side in cw['mapping']:
  with open(arg/side/'runs_L_frozen_approach.csv') as f:
   for row in csv.DictReader(f):
    e=row['episode_id']; jobs[side,e.split('|')[0]].add(e)
 items=[(s,h,ids) for (s,h),ids in jobs.items()]
 items.sort(key=lambda x:-len(x[-1]))
 print(len(items),sum(len(z) for z in jobs.values()),flush=True)
 assert sum(len(z) for z in jobs.values())==3132
 with open('sensitivity.csv','x',newline='') as f, Pool(int(os.environ.get('PEDMODEL_WORKERS','14'))) as pool:
  writer=csv.writer(f); writer.writerow(['side','episode_id','seed','coef','err','stage'])
  n=0
  for result in pool.imap_unordered(replay_group,items):
   writer.writerows(result);n+=len(result)
   if n//3000!=(n-len(result))//3000:print(n,round(time.time()-start),flush=True);f.flush()
 print(n,time.time()-start)

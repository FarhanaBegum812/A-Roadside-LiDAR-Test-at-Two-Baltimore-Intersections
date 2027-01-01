"""Independent check against archived phase changes. Run on a trusted private copy."""
from pathlib import Path
import os,pickle,sys
import pandas as pd
import numpy as np
f=Path(os.environ["PEDMODEL_DIR"]).resolve()/'output'
class Read(pickle.Unpickler):
 def find_class(self,module,name):
  if module in ('numpy.core.multiarray','numpy._core.multiarray') and name in ('_reconstruct','scalar'):return getattr(np._core.multiarray,name)
  if module in ('numpy.core.numeric','numpy._core.numeric') and name=='_frombuffer':return np._core.numeric._frombuffer
  if module=='numpy' and name in ('dtype','ndarray'):return getattr(np,name)
  raise ValueError((module,name))
def signals(sub,hour):
 path=f.parent/('_jan2026/_cache/ctx' if sub=='jan' else f'_argonne/_cache/ctx/{sub}')/(hour+'.pkl')
 with path.open('rb') as src:
  episodes=Read(src).load()['episodes']
 return {ep['episode_id']:ep['signal'] for ep in episodes}

df=pd.read_csv('gate05.csv',float_precision='round_trip')
assert len(df)==69210 and not df.duplicated(['episode_id','seed','model']).any()
df['hour']=df.episode_id.str.split('|').str[0]
rows=[]
for (sub,h),group in df.groupby(['side','hour']):
 phase={'2','6'} if sub.startswith('roadB') else {'4','8'}
 conflict={'4','8'} if sub.startswith('roadB') else {'2','6'}
 raw=signals(sub,h)
 for eid,vals in group.groupby('episode_id'):
  sig=raw[eid]
  t=np.array([r[0] for r in sig])
  pg=np.array([phase<=set(r[1].split('-')) for r in sig])
  xg=np.array([bool(conflict&set(r[1].split('-'))) for r in sig])
  assert len(vals)==18 and t[0]<=vals.ts.min() and all(np.diff(t)>=0)
  for y in vals.itertuples():
   ii=np.searchsorted(t,y.ts,side='right')-1
   for col,scol in [('orig','orig_stage'),('hit','stage')]:
    val=getattr(y,col)
    if not np.isfinite(val):continue
    jj=np.searchsorted(t,val,side='right')-1
    earlier=not pg[ii:jj+1].any()
    assert earlier==(val<y.firstP)
    if val<=y.window_end:
     assert pg[jj]==(getattr(y,scol)=='P green')
     assert (xg[jj] and not pg[jj])==(getattr(y,scol)=='X green')
    if y.model in ['wait','wait_pub']:
     if col=='hit':
      assert not earlier
      assert pg[np.searchsorted(t,y.commit,side='right')-1] and y.ts<=y.commit<=val
     rows.append(('Cold Spring' if sub=='jan' else 'Argonne',y.model,col,earlier,pg[jj],xg[jj],val>y.window_end))
a=pd.DataFrame(rows,columns=['site','walk','version','beforeP','onP','onX','outside'])
print(a.groupby(['site','walk','version']).agg({'beforeP':['size','sum'],'onP':'sum','onX':'sum','outside':'sum'}).to_string())
assert a.loc[a.version.eq('hit'),'beforeP'].sum()==0

import pandas as pd, numpy as np
from pathlib import Path
import os
out=Path(os.environ['PEDMODEL_DIR']).resolve()/'output'
jan=out/'phase7_january_2026-11-24_22-04';arg=out/'phase7_argonne_2026-11-25_13-27'
sides=['roadA_pos','roadA_neg','roadB_pos','roadB_neg']
def load(site):
 parts=[]
 for s in (['jan'] if site=='Jan' else sides):
  d=jan if s=='jan' else arg/s
  E=pd.read_csv(d/'eligibility.csv')
  E=E[E.eligible&~E.event_hour]
  def read(f,name):
   a=pd.read_csv(f,usecols=['episode_id','seed','sim_t_in_err'])
   return a[a.episode_id.isin(E.episode_id)].set_index(['episode_id','seed']).rename(columns={'sim_t_in_err':name})
  a=read(d/'runs_L_frozen_approach.csv','local')
  for other,f in [('pub',d/'runs_Z_published_approach.csv'),('const',out/f'paper/posthoc/posthoc4/runs_{s}_B_const.csv'),('arrive',out/f'paper/posthoc/posthoc4/runs_{s}_B_arrive.csv')]:
   o=read(f,other); assert a.index.is_unique and a.index.sort_values().equals(o.index.sort_values())
   a=a.join(o,validate='one_to_one')
  a=a.reset_index();a['side']=s
  a['joined']=a.episode_id.map(lambda x:'+' in x.split('|')[2]);parts.append(a)
 return pd.concat(parts,ignore_index=True)
def boot(d):
 d=d.dropna();t=d.groupby(level=0).agg(['sum','count']).to_numpy()
 n=len(t);rng=np.random.default_rng(2026)
 bs=[]
 for _ in range(20):
  idx=rng.integers(0,n,(100,n));bs.extend(t[:,0][idx].sum(1)/t[:,1][idx].sum(1))
 return (len(d),n,d.mean(),*np.quantile(bs,[.025,.975]))
def F(x):return ('%.2f'%(0 if abs(x)<.005 else x)).replace('-','−')
def diff(d):
 n,m,x,lo,hi=boot(d)
 return f'{F(x)} ({F(lo)} to {F(hi)})'
def group():
 g=[]
 for name,site,N in [('Cold Spring','Jan',713),('Argonne','Arg',3132)]:
  a=load(site)
  assert a.episode_id.nunique()==N and (a.groupby('episode_id').size()==3).all()
  for label,m in [('Single',a[~a.joined]),('Joined',a[a.joined])]:
   b=m.set_index('episode_id')[['local','pub','const','arrive']].abs()
   assert b[['local','const','arrive']].notna().all().all()
   g.append([name,label,f'{len(b)//3:,}',f'{b.pub.notna().sum():,}',*[diff(b.local-b[k]) for k in ['pub','const','arrive']]])
 return g
def sensitivity(path):
 a=load('Arg')
 d=pd.read_csv(path)
 ix=['episode_id','seed','side']
 base=d[d.coef==-.12].set_index(ix)
 assert base.index.is_unique
 a=a.set_index(ix).sort_index()
 assert len(a)==9396 and base.index.sort_values().equals(a.index)
 labels=pd.concat([pd.read_csv(arg/s/'runs_L_frozen_approach.csv',usecols=['episode_id','seed','sim_label']) for s in sides]).set_index(ix[:2])
 assert (base.stage==labels.reindex(base.index.droplevel('side')).sim_label.to_numpy()).all()
 mx=(base.err-a.local).abs().max()
 print('max abs difference',mx)
 assert mx==0 and d.err.notna().all() and d.stage.notna().all() and len(d)==46980
 rows=[]
 for s,name in zip(sides+['all'],['A1','A2','B1','B2','Pooled']):
  for c in [-.12,-.09,-.06,-.03,0]:
   b=d[d.coef==c].set_index(ix).sort_index()
   assert b.index.equals(a.index)
   if s!='all':b=b[b.index.get_level_values('side')==s]
   v=(b.err.abs()-a.loc[b.index,'local'].abs()).droplevel(['seed','side'])
   rows.append([name,F(c),F(b.err.abs().mean()),F(b.err.median()),f'{100*(b.err< -5).mean():.1f}',f'{100*(b.stage=="X green").mean():.1f}',diff(v) if c!=-.12 else 'Reference'])
 return rows


def track_context(site):
 # Count all eligible crossings, then one lead time per crossing with an approach replay.
 paths=[jan] if site=='Jan' else [arg/side for side in sides]
 e=pd.concat([pd.read_csv(d/'eligibility.csv') for d in paths],ignore_index=True)
 e=e[e.eligible & ~e.event_hour].copy()
 assert e.episode_id.is_unique
 e['joined']=e.episode_id.map(lambda eid:'+' in eid.split('|')[2])
 raw=pd.concat([pd.read_csv(d/'runs_L_frozen_approach.csv',
      usecols=['episode_id','seed','obs_t_in','t_start']) for d in paths],ignore_index=True)
 raw=raw[raw.episode_id.isin(e.episode_id)].copy()
 raw['lead']=raw.obs_t_in-raw.t_start
 assert raw.lead.notna().all() and (raw.groupby('episode_id').lead.nunique()==1).all()
 one=e.merge(raw[raw.seed==0][['episode_id','lead']],how='left',on='episode_id',validate='one_to_one')
 for joined,g in one.groupby('joined'):
  print(site,'Joined' if joined else 'Single','scored',g.lead.count(),'of',len(g),'median lead (s)',round(g.lead.median(),2))

if __name__=='__main__':
 for site in ['Jan','Arg']:track_context(site)
 for name,rows in [('S7',group()),('S8',sensitivity('sensitivity.csv'))]:
  for row in rows:print(name,' | '.join(row).replace('−','-'))

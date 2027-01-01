"""Paired analysis of the original and constrained approach models. Run after gate05.py."""
import sys,os,json
from pathlib import Path
import numpy as np
import pandas as pd
sys.stdout.reconfigure(encoding="utf8")
root=Path(os.environ["PEDMODEL_DIR"]).resolve()
out=root/'output'
keys=['episode_id','seed']
names={'local':'Local','pub':'Published','go':'Go on arrival','const':'Constant rate','wait':'Wait (L)','wait_pub':'Wait (P)'}
sides={'jan':'Cold Spring','roadA_pos':'A1','roadA_neg':'A2','roadB_pos':'B1','roadB_neg':'B2'}
stages=['P green','after X, before P','after P, before X','X green','did not enter']
b=pd.read_csv('gate05.csv',float_precision='round_trip').set_index(keys+['model']).sort_index()
assert b.index.is_unique and len(b)==69210
def same(x,y):return np.allclose(x,y,atol=1e-6,rtol=0,equal_nan=True)
assert b.loc[b.blocked.eq(0),'orig'].equals(b.loc[b.blocked.eq(0),'hit'])
assert (b.loc[b.blocked.eq(1),'hit'].fillna(np.inf)>b.loc[b.blocked.eq(1),'orig']).all()
assert ((b.hit>=b.commit)|b.hit.isna()).all()
assert (b.stage.eq('did not enter')==b.hit.isna()).all()
assert b.stage.isin(stages).all() and b.orig_stage.isin(stages).all()
b['err0']=b.orig-b.obs
b['err']=b.hit-b.obs
b['orig_abs']=b.err0.abs()
b['mae']=b.err.abs()
b['limit']=b.mae.fillna(b.end-b.obs)
arms={k:b.xs(k,level='model') for k in names}
l=arms['local']
assert all(t.index.equals(l.index) for t in arms.values()) and (l.groupby(level=0).size()==3).all()
for k,t in arms.items():
    assert same(l.obs,t.obs) and same(l.ts,t.ts) and same(l.firstP,t.firstP)
    if k.startswith('wait'):
        assert (t.hit.dropna() >= t.firstP[t.hit.notna()]).all()
        assert (t.commit.dropna() >= t.firstP[t.commit.notna()]).all()
    if k=='go':assert not t.blocked.any()
    if k=='wait_pub':continue
    for s in sides:
        path=out/'phase7_january_2026-11-24_22-04' if s=='jan' else out/'phase7_argonne_2026-11-25_13-27'/s
        if k in ('local','pub'):src=path/('runs_'+('L_frozen' if k=='local' else 'Z_published')+'_approach.csv')
        else:src=out/'paper/posthoc/posthoc4'/('runs_'+s+'_B_'+('arrive' if k=='go' else k)+'.csv')
        archive=pd.read_csv(src,float_precision='round_trip').set_index(keys)
        sub=t[t.side==s]
        ref=archive.loc[sub.index]
        assert same(ref.t_start,sub.ts) and same(ref.obs_t_in,sub.obs)
        assert same(ref.sim_t_in,sub.orig) and same(ref.sim_t_in_err,sub.err0)
        assert (ref.sim_label==sub.orig_stage).all() and (ref.obs_label==sub.obs_stage).all()
prior=pd.read_csv(sys.argv[1] if len(sys.argv)>1 else 'wait04.csv',float_precision='round_trip').set_index(keys+['model']).sort_index()
assert len(prior)==46140 and prior.index.is_unique
assert same(b.loc[prior.index,'err0'],prior.base)
assert (b.loc[prior.index,'blocked']==(prior.wait0==1)).all()
assert same(b.loc[prior.index,'obs_last_m'],prior.obs_last_m)
ids=prior[['base','m25','m50','p25','p50']].unstack().dropna().index
matched=l.index.isin(ids)
prev=prior.xs('local',level='model')

def f(x,d=2):return f'{0 if abs(x)<.5*10**(-d) else x:.{d}f}'.replace('-','−')
def pc(x):return f(100*x.mean(),1)
def n(x):return f'{x:,}'
def ci(x):
    y=x.dropna()
    g=y.groupby(level=0,sort=True).agg(['sum','count']).to_numpy()
    rng=np.random.default_rng(2026)
    z=[]
    for _ in range(40):
        s=g[rng.integers(len(g),size=(50,len(g)))].sum(axis=1)
        z.extend(s[:,0]/s[:,1])
    lo,hi=np.quantile(z,[.025,.975])
    return f(y.mean())+' ('+f(lo)+' to '+f(hi)+')'
def dist(col):
    return col.value_counts(normalize=True).reindex(stages,fill_value=0)
def tv(g):
    return 50*(dist(g.stage)-dist(g.obs_stage)).abs().sum()
r={key:[] for key in ['audit','timing','contrasts','stages','crosswalk','pauses','checks','offsets','subsets','sensitivity']}
def record(key,*args):r[key].append(list(args))
for sn,ms in [('Cold Spring',l.side=='jan'),('Argonne',l.side!='jan')]:
    a={k:v[ms] for k,v in arms.items()}
    L=a['local'];P=a['pub'];W=a['wait']
    assert len(L) in (2139,9396)
    assert np.all(W.hit.isna() | (W.hit>=W.firstP))
    assert L.hit.notna().all() and W.loc[W.hit.notna(),'commit'].notna().all()
    for k,v in a.items():
        orig=v[v.orig.notna()]
        step=orig.blocked==1
        early=orig.orig<orig.firstP
        x=orig.orig_stage=='X green'
        near=orig.progress>=-.5
        record('audit',sn,names[k],n(len(orig)),n(step.sum()),pc(step),n(near.sum()),pc(step[near]),n((step&x).sum())+'/'+n(x.sum()),n(early.sum()),pc(early),n((v.hit<v.firstP).sum()))
        record('timing',sn,names[k],n(v.orig.isna().sum()),f(v.orig_abs.mean()),n(v.hit.isna().sum()),f(v.mae.mean()),ci(v.mae-v.orig_abs),n((v.hit>v.window_end).sum()))
        if k!='wait_pub':
            record('stages',sn,names[k],*[f(100*q,1) for q in dist(v.stage)],f(tv(v),1),pc(v.orig_stage=='X green'),ci(100*((v.stage=='X green').astype(float)-(v.obs_stage=='X green').astype(float))))
    for A,B in [('local','pub'),('local','const'),('local','go'),('local','wait'),('pub','wait_pub')]:
        u,v=a[A],a[B]
        delta=u.mae-v.mae
        old=u.orig_abs-v.orig_abs
        win=(u.hit<=u.window_end)&(v.hit<=v.window_end)
        record('contrasts',sn,names[A],names[B],n(delta.count()),ci(old),ci(delta),ci(delta-old))
        record('sensitivity',sn,names[A],names[B],ci(u.limit-v.limit),ci(delta[win]),n(win.sum()))
    recorded=L.obs_stage
    record('stages',sn,'Recorded',*[f(100*q,1) for q in dist(recorded)],'—',pc(recorded=='X green'),'—')
    for sub in L.side.unique():
        q=L.side==sub
        record('crosswalk',sides[sub],n(q.sum()//3),pc(recorded[q]=='X green'),*[pc(a[k].stage[q]=='X green') for k in ['local','pub','go','const','wait']],*[f(tv(a[k][q]),1) for k in ['local','const']],*[ci((L.mae-a[k].mae)[q]) for k in ['pub','const','go']])
    # Retain the original S11 cohort for the descriptive observed-pause grouping.
    good=ms & matched & (l.obs_badtime==0)
    assert good.sum() in (1770,8404)
    for cat,g in [('Pause',l.obs_stop_s>0),('No pause',(l.obs_stop_s==0)&(l.obs_shortfall==0)),('Too short',l.obs_shortfall==1)]:
        ix=good & g
        for method,err,st in [('Original',l.err0,prev.sim_stop_s),('Constrained',l.err,l.sim_stop_s)]:
            v=err[ix]
            assert v.notna().all() and st[ix].notna().all()
            record('pauses',sn,cat,method,n(len(v)),f(v.abs().mean()),f(v.median()),pc(v< -5),pc(v.abs()<=2),pc(st[ix]>0),f(st[ix].mean()),f(l.obs_stop_s[ix].mean()),n(v.index.unique(0).size))
        record('subsets',sn,cat,*[ci((l.mae-arms[k].mae)[ix]) for k in ['pub','go','const']])
    q=(ms & matched & l.hit.notna() & arms['pub'].hit.notna())
    for key in ['m50','m25','err']:
        orig=prior.xs('pub',level='model')['base' if key=='err' else key].abs()-prev['base' if key=='err' else key].abs()
        now=arms['pub'][key].abs()-l[key].abs()
        assert now[q].notna().all() and orig[q].notna().all()
        record('offsets',sn,key,n(q.sum()),ci(orig[q]),ci(now[q]))
    wt=W.loc[W.orig<W.firstP]
    times=(wt.firstP-wt.orig).replace(np.inf,np.nan).dropna()
    short=(L.progress>=-.50)&P.orig.notna()
    allpass=P.orig.notna() & L.blocked.eq(0)&P.blocked.eq(0)
    record('checks',sn,n(len(wt)),n(len(times)),f(times.median()),n((times>5).sum()),n((W.hit<W.firstP).sum()),
           n(short.sum()),pc(L.blocked[short]),pc(P.blocked[short]),n(allpass.sum()),ci((P.orig_abs-L.orig_abs)[allpass]),
           f(l.loc[good,'sim_last_m'].median()),f(arms['pub'].loc[good&arms['pub'].hit.notna(),'sim_last_m'].median()))
with open('summary05.json','w',encoding='utf-8') as file:json.dump(r,file,ensure_ascii=False,indent=2)
for key,rows in r.items():
    for row in rows:print(key,' | '.join(row))

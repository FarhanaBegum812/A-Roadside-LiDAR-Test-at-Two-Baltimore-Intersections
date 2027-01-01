"""Post hoc diagnostics for Tables S12–S14. Use after wait04.py and curb.py."""
from pathlib import Path
import sys,json,numpy as np,pandas as pd
sys.stdout.reconfigure(encoding='utf8')
def f(x,d=2):
    return f'{0 if abs(x)<.5*10**(-d) else x:.{d}f}'.replace('-','−')
def paired(x,d=2):
    x=x.dropna()
    a=x.groupby(level=0).agg(['sum','count']).to_numpy()
    n=len(a);rng=np.random.default_rng(2026)
    v=[]
    for j in range(40):
        b=a[rng.integers(n,size=(50,n))].sum(axis=1)
        v.extend(b[:,0]/b[:,1])
    lo,hi=np.quantile(v,[.025,.975])
    return f'{f(x.mean(),d)} ({f(lo,d)} to {f(hi,d)})'

def pct(x):return f(100*x.mean(),1) if len(x) else '—'
keys=['episode_id','seed','model']
def load(file):
    a=pd.read_csv(file).set_index(keys).sort_index()
    assert a.index.is_unique and len(a)==46140
    return a
r=load('wait04.csv')
ref=load(sys.argv[1] if len(sys.argv)>1 else 'curb_errors.csv')
cols=['m50','m25','base','p25','p50']
assert ref.index.equals(r.index) and ref.side.equals(r.side)
assert np.allclose(ref[['progress']+cols],r[['progress']+cols],atol=1e-6,rtol=0,equal_nan=True)
print('Max absolute error discrepancy', (ref[cols]-r[cols]).abs().max().max())
out={k:[] for k in ['S12','S13','S14','checks']}
for label,sel,n in [('Cold Spring',r.side=='jan',1770),('Argonne',r.side!='jan',8425)]:
    a=r[sel]
    idx=a[cols].unstack('model').dropna().index
    assert len(idx)==n
    l,p=[a.xs(k,level='model').loc[idx] for k in ('local','pub')]
    assert l.filter(regex='^obs_').equals(p.filter(regex='^obs_'))
    assert (l.progress<-.5).all()
    base=l.base.abs()-p.base.abs()
    print(label, n, paired(base))
    for k,off in zip(['m50','m25','p25','p50'],['−0.50','−0.25','+0.25','+0.50']):
        ot=l['obs_t_'+k]
        for b in (l,p):
            assert np.allclose(b[k],b.base+b['sim_t_'+k]-ot,atol=1e-6,rtol=0)
        rec=(l.base-ot).abs()-(p.base-ot).abs()
        sim=(l.base+l['sim_t_'+k]).abs()-(p.base+p['sim_t_'+k]).abs()
        both=l[k].abs()-p[k].abs()
        out['S12'].append([label,off,paired(rec),paired(sim),paired(both),paired(both-base)])
    paths={'Recorded':l.filter(regex='^obs_').rename(columns=lambda k:k[4:]),
           'Local':l.filter(regex='^sim_').rename(columns=lambda k:k[4:]),
           'Published':p.filter(regex='^sim_').rename(columns=lambda k:k[4:])}
    good=pd.concat([b.badtime==0 for b in paths.values()],axis=1).all(axis=1)
    print('usable',good.sum(),'bad',(~good).sum(), 'unique bad',idx[~good].get_level_values(0).nunique())
    long=good & pd.concat([b.shortfall==0 for b in paths.values()],axis=1).all(axis=1)
    allstop=good & pd.concat([b.last_m.notna() for b in paths.values()],axis=1).all(axis=1)
    for name,b in paths.items():
        model={'Local':l,'Published':p}.get(name)
        assert (b.t_m50<=b.t_m25).all() and (b.t_m25<=0).all()
        for d in ('50','25'):
            delay=-b['t_m'+d]
            pause=b.loc[good,'after'+d+'_s']
            assert (pause<=delay[good]+1e-6).all()
            out['S13'].append([label,name,'−0.'+d,f(delay.mean()),f(delay.median()),pct(delay>5),
                              pct(b['repeat'+d]),pct(model['wait'+d]) if model is not None else '—',
                              f(pause.mean()),pct(pause>0)])
        g=b[good];last=g.last_m.dropna()
        bins=np.histogram(last,bins=[0,.25,.50,1,2,4])[0]
        assert bins.sum()==len(last)
        out['S14'].append([label,name,f'{len(last):,}',pct(g.last_m.notna()),f(last.median()),*[f(100*k/len(last),1) for k in bins]])
        last2=g.last2_m.dropna()
        out['checks'].append([label,name,int(g.shortfall.sum()),len(last2),f(last2.median()),pct(last2<.25),
                              int(long.sum()),pct(b.loc[long,'last_m'].notna()),int(allstop.sum()),f(b.loc[allstop,'last_m'].median()),pct(b.loc[allstop,'last_m']<.25),
                              pct(model.wait0) if model is not None else '—'])
    # Exploratory subsets. Condition on the recorded approach only for S15.
    for key,mask in [('Pause',l.obs_stop_s>0),('No pause',(l.obs_stop_s==0)&(l.obs_shortfall==0)),('Too short',l.obs_shortfall==1)]:
        assert good[mask].all()
        x=l.loc[mask,'base'].abs()
        out.setdefault('S15',[]).append([label,key,f'{len(x):,}',f(x.mean()),*[paired(x-a.xs(k,level='model').loc[x.index,'base'].abs()) for k in ('pub','const','go')]])
    for key,mask in [('valid time',good),('neither waiting',(l.wait0==0)&(p.wait0==0))]:
        out.setdefault('subsets',[]).append([label,key,int(mask.sum()),*[paired((l[k].abs()-p[k].abs())[mask]) for k in ('base','m25','m50')]])
for k,t in out.items():
    for row in t:print(k,*row)
with open('summary04.json','w',encoding='utf8') as fp:json.dump(out,fp,ensure_ascii=False,indent=2)

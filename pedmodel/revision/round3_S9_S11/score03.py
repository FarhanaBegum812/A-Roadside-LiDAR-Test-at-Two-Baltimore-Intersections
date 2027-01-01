"""Post hoc scoring for the third revision. Run this in a private working directory.
No individual records are written by this script.
"""
from pathlib import Path
import os, json
import numpy as np
import pandas as pd
root=Path(os.environ['PEDMODEL_DIR']).resolve()
out=root/'output'
sides={'jan':'Cold Spring','roadA_pos':'A1','roadA_neg':'A2','roadB_pos':'B1','roadB_neg':'B2'}
names={'obs':'Recorded','local':'Local','pub':'Published','go':'Go on arrival','const':'Constant rate','wait':'Wait for green'}
stages=['P green','after X, before P','after P, before X','X green','did not enter']
keys=['episode_id','seed']
def load(s):
    d=out/'phase7_january_2026-11-24_22-04' if s=='jan' else out/'phase7_argonne_2026-11-25_13-27'/s
    e=pd.read_csv(d/'eligibility.csv')
    ids=e.loc[e.eligible&~e.event_hour,'episode_id']
    a=None
    for model,file in [('local',d/'runs_L_frozen_approach.csv'),('pub',d/'runs_Z_published_approach.csv')]+[(k,out/f'paper/posthoc/posthoc4/runs_{s}_B_{v}.csv') for k,v in [('const','const'),('go','arrive'),('wait','wait')]]:
        b=pd.read_csv(file)
        b=b[b.episode_id.isin(ids)].set_index(keys).sort_index()
        assert b.index.is_unique and b.sim_label.isin(stages).all() and b.obs_label.isin(stages[:-1]).all()
        assert (b.sim_t_in_err.isna()==(b.sim_label=='did not enter')).all()
        if a is None:
            a=b[['obs_label','start_prog_m','obs_t_in','t_start']].copy()
        else:
            assert b.index.equals(a.index)
            assert (b.obs_label==a.obs_label).all()
            assert np.allclose(b.start_prog_m,a.start_prog_m,rtol=0,atol=1e-8)
            assert np.allclose(b.t_start,a.t_start,rtol=0,atol=1e-6)
        a[model]=b.sim_t_in_err
        a[model+'_label']=b.sim_label
    a['side']=s
    assert (a.groupby(level=0).size()==3).all() and set(a.index.get_level_values(1))=={0,1,2}
    assert (a.groupby(level=0)[['obs_label','start_prog_m','t_start','obs_t_in']].nunique()==1).all().all()
    return a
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
def starts(a,label):
    dist=-a.start_prog_m
    lead=a.obs_t_in-a.t_start
    rows=[]
    print(label,'N, <5, <4, <1 m, median m, lead <=0.5 s, median lead s:',len(a)//3,*[int((dist<x).sum()//3) for x in [5,4,1]],dist.median(),int((lead<=.5).sum()//3),lead.median())
    print('>=5 m and >5 s:',int(((dist>=5)&(lead>5)).sum()//3),'of >5 s:',int((lead>5).sum()//3))
    for group,b in [('All',a),('≥5 m',a[dist>=5]),('<5 m',a[dist<5])]:
        rows.append([label,group,f'{len(b)//3:,}',f'{b.pub.count():,}']+[paired(b.local.abs()-b[k].abs()) for k in ['pub','const','go']])
    return rows
def compare(a,label):
    rows=[]
    ref=a.obs_label.value_counts(normalize=True).reindex(stages,fill_value=0)
    for k,name in names.items():
        c=a[k+'_label']
        share=c.value_counts(normalize=True).reindex(stages,fill_value=0)
        tv=50*(share-ref).abs().sum()
        x=100*((c=='X green').astype(int)-(a.obs_label=='X green').astype(int))
        rows.append([label,name,*[f(n*100,1) for n in share],f(tv,1) if k!='obs' else '—',paired(x,1) if k!='obs' else '—'])
    return rows
def curb(a,errors,label):
    cols=['m50','m25','base','p25','p50']
    models=['local','pub','const','go']
    sub=errors[errors.side.isin(a.side.unique())]
    assert len(sub)==len(a)*4
    frame={}
    for k in models:
        b=sub[sub.model==k].set_index(keys).sort_index()
        assert b.index.is_unique and b.index.equals(a.index)
        assert np.allclose(b.progress,a.start_prog_m,rtol=0,atol=1e-9)
        assert b.base.isna().equals(a[k].isna())
        mx=(b.base-a[k]).abs().max()
        print('zero offset',label,k,mx)
        assert mx<1e-6
        frame[k]=b[cols]
    common=pd.concat(list(frame.values()),axis=1).notna().all(axis=1)
    print('retained',int(common.sum()),a[common].index.get_level_values(0).nunique(),'start <= -0.5',int((a.start_prog_m<-.5).sum()))
    rows=[]
    for c,offset in zip(cols,['−0.50','−0.25','0.00','+0.25','+0.50']):
        x=frame['local'].loc[common,c].abs()
        rows.append([label,offset,f(x.mean()),*[paired(x-frame[k].loc[common,c].abs()) for k in models[1:]]])
    return rows
def main():
    frames={k:load(k) for k in sides}
    data={'Cold Spring':frames['jan'],'Argonne':pd.concat([v for k,v in frames.items() if k!='jan']).sort_index()}
    assert [len(b) for b in data.values()]==[2139,9396]
    assert all(b.index.is_unique for b in data.values())
    tables={'S9':[],'S10':[],'S11':[]}
    for lab,a in data.items():tables['S9']+=starts(a,lab)
    for lab,a in [*data.items(),*[(sides[k],v) for k,v in frames.items() if k!='jan']]:
        tables['S10']+=compare(a,lab)
    # Average distances computed separately at each crosswalk, before pooling.
    tables['weighted']={}
    for model in list(names)[1:]:
        distance=0
        for s,b in frames.items():
            if s=='jan':continue
            def counts(col):return b[col].value_counts().reindex(stages,fill_value=0)
            distance+=50*(counts(model+'_label')-counts('obs_label')).abs().sum()/len(data['Argonne'])
        tables['weighted'][model]=f(distance,1)
    print('Crosswalk-weighted distance',tables['weighted'])
    if Path('curb_errors.csv').exists() and not os.environ.get('SKIP_CURB'):
        errors=pd.read_csv('curb_errors.csv')
        assert len(errors)==46140
        for lab,a in data.items():tables['S11']+=curb(a,errors,lab)
    with open('summary03.json','w',encoding='utf-8') as f0:json.dump(tables,f0,ensure_ascii=False,indent=2)
    for table,rows in tables.items():
        if table=='weighted':continue
        for row in rows:print(table,' | '.join(row).replace('−','-').replace('≥','>=').replace('—','--'))
if __name__=='__main__':main()

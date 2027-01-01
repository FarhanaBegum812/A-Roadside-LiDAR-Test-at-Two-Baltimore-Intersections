# Independent recomputation of the revision-round numbers (Tables S7, S8, S17) from the private run files, with separate code.
# Set PEDMODEL_DIR (pedmodel folder) and REVISION_WORK_DIR before running.
import pandas as pd, numpy as np, json, sys
import os
PM=os.path.join(os.environ['PEDMODEL_DIR'],'output')
W=os.environ['REVISION_WORK_DIR']  # folder holding sensitivity.csv and Revision_05/gate05.csv (private run files)
jan=f'{PM}/phase7_january_2026-11-24_22-04'; arg=f'{PM}/phase7_argonne_2026-11-25_13-27'
sides=['roadA_pos','roadA_neg','roadB_pos','roadB_neg']
def runs(s,f):
    d=jan if s=='jan' else f'{arg}/{s}'
    E=pd.read_csv(f'{d}/eligibility.csv'); ok=set(E.episode_id[E.eligible & ~E.event_hour])
    a=pd.read_csv(f,usecols=['episode_id','seed','sim_t_in_err']); return a[a.episode_id.isin(ok)]
def boot(v):
    g=v.groupby(level=0).agg(['sum','count']).to_numpy(); r=np.random.default_rng(1)
    b=[g[r.integers(len(g),size=len(g))].sum(0) for _ in range(1000)]; b=np.array([x[0]/x[1] for x in b])
    return round(v.mean(),2), round(np.quantile(b,.025),2), round(np.quantile(b,.975),2)
print('== S7 single vs joined, local minus other |err|')
for site,ss in [('Cold Spring',['jan']),('Argonne',sides)]:
    parts=[]
    for s in ss:
        d=jan if s=='jan' else f'{arg}/{s}'
        L=runs(s,f'{d}/runs_L_frozen_approach.csv').set_index(['episode_id','seed']).sim_t_in_err.abs().rename('L')
        P=runs(s,f'{d}/runs_Z_published_approach.csv').set_index(['episode_id','seed']).sim_t_in_err.abs().rename('P')
        G=runs(s,f'{PM}/paper/posthoc/posthoc4/runs_{s}_B_arrive.csv').set_index(['episode_id','seed']).sim_t_in_err.abs().rename('G')
        C=runs(s,f'{PM}/paper/posthoc/posthoc4/runs_{s}_B_const.csv').set_index(['episode_id','seed']).sim_t_in_err.abs().rename('C')
        parts.append(pd.concat([L,P,G,C],axis=1))
    D=pd.concat(parts); D['joined']=[('+' in e.split('|')[2]) for e in D.index.get_level_values(0)]
    D=D.reset_index(level=1)
    for j,g in D.groupby('joined'):
        print(site,'joined' if j else 'single',g.index.nunique(),'pub',boot((g.L-g.P).dropna()),'const',boot(g.L-g.C),'go',boot(g.L-g.G))
print('== S8 length coefficient: pooled local MAE and change vs -0.12')
S=pd.read_csv(f'{W}/sensitivity.csv')
for c in [-.12,-.09,-.06,-.03,0]:
    x=S[S.coef.round(2)==c]; print(c, round(x.err.abs().mean(),2), {s:round(x[x.side==s].err.abs().mean(),2) for s in sides})
print('== S16 constrained contrasts from gate05.csv')
b=pd.read_csv(f'{W}/Revision_05/gate05.csv')
b['mae']=(b.hit-b.obs).abs(); b['mae0']=(b.orig-b.obs).abs()
for site,m in [('Cold Spring',b.side=='jan'),('Argonne',b.side!='jan')]:
    t=b[m].pivot_table(index=['episode_id','seed'],columns='model',values=['mae','mae0'])
    for A,B in [('local','pub'),('local','const'),('local','go'),('local','wait')]:
        d=(t['mae'][A]-t['mae'][B]).dropna(); d0=(t['mae0'][A]-t['mae0'][B]).dropna()
        print(site,A,'-',B,'orig',round(d0.mean(),2),'constrained',round(d.mean(),2),'n',len(d))
    bl=b[m&(b.model=='local')]; print(site,'local runs blocked share %',round(100*bl.blocked.mean(),1),'wait(L) entries before firstP',int((b[m&(b.model=='wait')].orig<b[m&(b.model=='wait')].firstP).sum()))

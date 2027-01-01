"""Paired replay of first entry with and without a one-sided constraint during waiting.
Use only on trusted local caches. No model coefficients or geometry files are edited.
"""
import os,sys,csv,pickle,json,zlib,types,time
from pathlib import Path
from dataclasses import replace
from multiprocessing import Pool
from collections import defaultdict
import numpy as np
root=Path(os.environ["PEDMODEL_DIR"]).resolve()
sys.dont_write_bytecode=True
sys.path.insert(0,str(root))
try:
    import carla
except ModuleNotFoundError:
    # Empty namespace for an unused map import. Cached replays do not use the CARLA API.
    sys.modules["carla"]=types.ModuleType("carla")
import replay as R, zeng2017 as Z, argonne_reader as AR
out=root/"output"
fz=json.loads((out/"frozen_model_2026-11-24_14-33/frozen_model.json").read_text())
local=Z.Params(**fz["arms"]["L_frozen"])
zero=dict(d0=0.,d1=0.,d2=0.,d4=0.,d5=0.)
arms={"local":local,"pub":Z.Params(**fz["arms"]["Z_published"]),
      "go":replace(local,**zero,d3=20.),"const":replace(local,**zero,d3=-2.192564736658172)}
arms['wait']=replace(local,**zero,d3=-20.)
arms['wait_pub']=replace(arms['pub'],**zero,d3=-20.)
clearance=0.001  # numerical margin inside the approach side, in metres
assert all((z.dt,z.fp_step,z.T_fp)==(.04,local.fp_step,local.T_fp) for z in arms.values())
cw0=R.CWS
mapping=AR.crosswalks()["mapping"]
offsets=(-.5,-.25,0.,.25,.5)
def times(t,s):
    return [R.cross_time(t,s,x,1.) for x in offsets]

# Four crossings relative to the original time, then forward recrossings and stop summaries.
extra=['t_m50','t_m25','t_p25','t_p50','repeat50','repeat25','badtime','stop_s','last_m','after50_s','after25_s','last2_m','shortfall']
def measure(path,cw,hits):
    t=path[:,0]; p=path[:,1:3]; entry=hits[2]
    if not np.isfinite(entry):return [np.nan]*len(extra)
    s=((p-cw.p0)@cw.d-cw.near)*cw.sign
    shift=[hits[j]-entry for j in (0,1,3,4)]
    repeats=[int(np.sum((s[:-1]<x)&(s[1:]>=x)&(t[:-1]<entry))>1) for x in (-.5,-.25)]
    # Common 0.1-s grid. Both speed endpoints must be inside the pre-entry observation window.
    end=np.searchsorted(t,entry)+1
    ta=t[:end]-t[0]; p=p[:end]
    if np.any(np.diff(ta)<=0):return shift+repeats+[1]+[np.nan]*6
    dt=entry-t[0]
    grid=np.arange(int(np.floor(dt*10))+1)*.1
    g=np.column_stack([np.interp(grid,ta,p[:,i]) for i in (0,1)])
    v=np.linalg.norm(g[4:]-g[:-4],axis=1)/.4
    mid=grid[2:-2];dist=-((g[2:-2]-cw.p0)@cw.d-cw.near)*cw.sign
    slow=(v<.3)&(dist>=0)&(dist<=4)
    for j in np.flatnonzero(np.diff(ta)>.500001):
        slow[(mid+.2>ta[j])&(mid-.2<ta[j+1])]=False
    edges=np.flatnonzero(np.diff(np.r_[False,slow,False].astype(int)))
    total=after50=after25=0.;last=last2=np.nan
    for a,b in edges.reshape(-1,2):
        if b-a<11:continue
        lo=mid[a];hi=mid[b-1];total+=hi-lo
        last=float(np.median(dist[a:b]))
        if b-a>=21:last2=last
        if np.isfinite(shift[0]):after50+=max(0.,hi-max(lo,dt+shift[0]))
        if np.isfinite(shift[1]):after25+=max(0.,hi-max(lo,dt+shift[1]))
    return shift+repeats+[0,total,last,after50,after25,last2,int(dt<1.4)]

def group(job):
    side,hour,keys=job
    if side=="jan":
        R.CWS=cw0; R.SIDE="north"; R.P_PH={"4","8"}; R.X_PH={"2","6"}
        cache=root/"_jan2026/_cache/ctx"; red=fz["R_red_median_s"]
    else:
        AR.set_side(side); cache=root/"_argonne/_cache/ctx"/side; red=mapping[side]["R"]
    with open(cache/(hour+".pkl"),"rb") as f: episodes=pickle.load(f)["episodes"]
    result=[]
    for ep in episodes:
        eid=ep["episode_id"]
        if eid not in keys:continue
        cw=Z.Crosswalk.from_json(R.CWS[R.SIDE],ep["direction"])
        S=ep["subject"]; t,x,y=S[:,0],S[:,1],S[:,2]
        obs=R.summarize_path(t,x,y,np.hypot(S[:,3],S[:,4]),cw)
        prog=((np.c_[x,y]-cw.p0)@cw.d-cw.near)*cw.sign
        k_in=int(np.searchsorted(t,obs["t_in"]));past=np.where(prog[:k_in]>0)[0]
        run0=past[-1]+1 if len(past) else 0
        before=np.where((np.arange(len(t))>=run0)&(t<obs["t_in"])&(prog<=-5.0))[0]
        ts=max(t[run0],obs["t_in"]-30.,t[before[-1]] if len(before) else t[run0])
        i=min(int(np.searchsorted(t,ts)),k_in-1); ts=t[i]
        ref=times(t[i:],prog[i:])
        ref_stats=measure(S[i:,:3],cw,ref)
        te=obs["t_out"]+R.POST_S-1
        j=min(int(np.searchsorted(t,obs["t_out"]+2.)),len(t)-1)
        sw=R.SigWin(ep["signal"],red)
        # The same environment is read, never mutated, by all six models.
        scene=R.Scene(ep,ts,te,local)
        envs=[]
        normal=cw.d*cw.sign
        assert abs(normal@normal-1)<1e-8 and prog[i]<0 and abs(ref[2]-obs["t_in"])<1e-6
        assert np.all(np.diff(sw.t)>=0) and sw.t[0]<=ts
        firstP=ts if sw.at(ts)[0] else next((q for q,g in zip(sw.t,sw.pall) if g and q>ts),np.inf)
        def label(v):return sw.stage(v) if np.isfinite(v) else "did not enter"
        for name,prm in arms.items():
            for seed in range(3):
                rng=np.random.default_rng(zlib.crc32(f"{eid}|{seed}".encode()))
                ped=Z.new_ped((x[i],y[i]),(S[i,3],S[i,4]),(x[j],y[j]),prm,rng)
                R._sensitivity(ped,cw,(x[i],y[i]),eid,seed,None,"entry")
                a=np.empty((scene.n+1,3));a[0]=(ts,*ped.p)
                origin=hit=go_time=np.nan
                clips=0
                prev=prog[i]
                for k in range(scene.n):
                    tk=ts+k*prm.dt
                    if len(envs)==k:
                        green,tr,_=sw.at(tk)
                        envs.append(scene.env(k,green,tr,red,sw.stage(tk)))
                    info=Z.step(ped,envs[k],cw,prm,rng,tk)
                    if ped.go is True and np.isnan(go_time):go_time=tk
                    nxt=cw.progress(ped.p)
                    if nxt>=0:
                        cross=tk+((tk+prm.dt)-tk)*(-prev)/(nxt-prev)
                        # All earlier steps are identical. The first proposed crossing
                        # is the unconstrained outcome even if that step gets blocked.
                        if np.isnan(origin):origin=cross
                        if info["state"]=="wait":
                            assert ped.go is False and np.isnan(go_time)
                            clips+=1
                            ped.p=ped.p-(nxt+clearance)*normal
                            ped.v=ped.v-max(0.,ped.v@normal)*normal
                            nxt=cw.progress(ped.p)
                            assert abs(nxt+clearance)<1e-7
                        else:
                            assert ped.go is True and go_time<=cross
                            hit=cross
                    a[k+1]=(tk+prm.dt,*ped.p)
                    if np.isfinite(hit):break
                    prev=nxt
                if name.startswith("wait") and np.isfinite(hit):
                    assert np.isfinite(firstP) and hit>=firstP and sw.at(go_time)[0]
                a=a[:k+2]
                tc=times(a[:,0],((a[:,1:]-cw.p0)@cw.d-cw.near)*cw.sign)
                assert np.isclose(tc[2],hit,rtol=0,atol=1e-6,equal_nan=True)
                simstat=measure(a,cw,tc)
                result.append([side,eid,seed,name,prog[i],ts,ref[2],ep["t_out"]+R.POST_S,te,firstP,
                     label(ref[2]),origin,label(origin),int(clips>0),clips,go_time,hit,label(hit),
                     tc[0]-ref[0] if prog[i]<-.5 else np.nan,tc[1]-ref[1] if prog[i]<-.25 else np.nan,
                     *ref_stats,*simstat])
    return result

if __name__=="__main__":
    jobs=defaultdict(set)
    for s in ["jan",*mapping]:
        d=out/"phase7_january_2026-11-24_22-04" if s=="jan" else out/"phase7_argonne_2026-11-25_13-27"/s
        with open(d/"eligibility.csv") as f:
            eligible={r["episode_id"] for r in csv.DictReader(f) if r["eligible"]=="True" and r["event_hour"]=="False"}
        with open(d/"runs_L_frozen_approach.csv") as f:
            for r in csv.DictReader(f):
                eid=r["episode_id"]
                if eid in eligible:jobs[s,eid.split("|")[0]].add(eid)
    tasks=sorted([(s,h,a) for (s,h),a in jobs.items()],key=lambda v:-len(v[-1]))
    assert sum(len(a) for s,h,a in tasks)==3845
    if "--check" in sys.argv:
        for s in ["jan",*mapping]:
            t=next(t for t in reversed(tasks) if t[0]==s)
            print(s,len(group(t)))
        sys.exit()
    start=time.time();n=0
    with open("gate05.csv","x",newline="") as f,Pool(int(os.environ.get("PEDMODEL_WORKERS","17"))) as pool:
        w=csv.writer(f);w.writerow(["side","episode_id","seed","model","progress","ts","obs","window_end","end","firstP","obs_stage","orig","orig_stage","blocked","contacts","commit","hit","stage","m50","m25"]+["obs_"+v for v in extra]+["sim_"+v for v in extra])
        for rows in pool.imap_unordered(group,tasks):
            w.writerows(rows);n+=len(rows)
            if n//2000!=(n-len(rows))//2000: f.flush();print(n,round(time.time()-start),flush=True)
    print(n,round(time.time()-start));assert n==69210

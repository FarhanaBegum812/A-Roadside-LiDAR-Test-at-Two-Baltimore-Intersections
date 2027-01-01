"""Reconstruct fixed approach paths using the original simulator and rescore near-curb crossings.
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
cw0=R.CWS
mapping=AR.crosswalks()["mapping"]
offsets=(-.5,-.25,0.,.25,.5)
def times(t,s):
    return [R.cross_time(t,s,x,1.) for x in offsets]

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
        te=obs["t_out"]+R.POST_S-1
        j=min(int(np.searchsorted(t,obs["t_out"]+2.)),len(t)-1)
        sw=R.SigWin(ep["signal"],red)
        for name,prm in arms.items():
            scene=R.Scene(ep,ts,te,prm)
            for seed in range(3):
                rng=np.random.default_rng(zlib.crc32(f"{eid}|{seed}".encode()))
                ped=Z.new_ped((x[i],y[i]),(S[i,3],S[i,4]),(x[j],y[j]),prm,rng)
                R._sensitivity(ped,cw,(x[i],y[i]),eid,seed,None,"entry")
                a=np.empty((scene.n+1,3));a[0]=(ts,*ped.p)
                for k in range(scene.n):
                    tk=ts+k*prm.dt;green,tr,_=sw.at(tk)
                    stage=sw.stage(tk) if (prm.d4 or prm.d5 or prm.med_on or prm.arr_on) else None
                    Z.step(ped,scene.env(k,green,tr,red,stage),cw,prm,rng,tk)
                    a[k+1]=(tk+prm.dt,*ped.p)
                    if cw.progress(ped.p)>.5:break
                a=a[:k+2]
                sim=times(a[:,0],((a[:,1:]-cw.p0)@cw.d-cw.near)*cw.sign)
                errors=[p-q if prog[i]<o else np.nan for p,q,o in zip(sim,ref,offsets)]
                result.append([side,eid,seed,name,prog[i],*errors])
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
    with open("curb_errors.csv","x",newline="") as f,Pool(int(os.environ.get("PEDMODEL_WORKERS","14"))) as pool:
        w=csv.writer(f);w.writerow(["side","episode_id","seed","model","progress","m50","m25","base","p25","p50"])
        for rows in pool.imap_unordered(group,tasks):
            w.writerows(rows);n+=len(rows)
            if n//2000!=(n-len(rows))//2000: f.flush();print(n,round(time.time()-start),flush=True)
    print(n,round(time.time()-start));assert n==46140

"""Audit actual logs. Suppress policy and usage numbers for offline wiring tests."""
from pathlib import Path
from collections import Counter,defaultdict
import json,sys
from scenes import ARMS

def read(path):return json.loads(path.read_text(encoding="utf-8-sig"))
def ratio(n,d):return round(n/d,6) if d else None

def measure(records,live):
    stats=Counter()
    schemas=set()
    reasons=Counter()
    delivered=Counter()
    requested=Counter()
    for d,r,calls,initial in records:
        schemas.add(d["signs"]["schema"])
        if r["outcome"]=="infrastructure_error":
            stats["transport"]+=1
        else:
            stats["scored"]+=1
            stats["success"]+=int(r["outcome"]=="success")
            reasons[r["reason"]]+=1
        packets=[initial]+[c["result"] for c in calls]
        for p in packets:
            sensors=set(p.get("sensors",{}))
            if sensors & {"touch_left","touch_right"}:
                sensors-={"touch_left","touch_right"}
                sensors.add("touch")
            delivered.update(sensors)
        for i,c in enumerate(calls):
            a=c.get("action") or {}
            requested.update(a.get("observe_after") or [])
            if a.get("skill") in ("look_left","look_right","look_wrist","measure_depth","sense_heat","feel_contact","listen"):
                requested[a["skill"]]+=1
            stats["calls"]+=1
            stats["wall_s"]+=c.get("wall_s",0.)
            u=c.get("usage") or {}
            fields=("input_tokens","cached_input_tokens","output_tokens")
            if not all(isinstance(u.get(f),int) and u[f]>=0 for f in fields) or u["cached_input_tokens"]>u["input_tokens"]:
                stats["missing"]+=1
                continue
            stats.update({f:u[f] for f in fields})
            if i:
                stats["later_input"]+=u["input_tokens"]
                stats["later_cached"]+=u["cached_input_tokens"]
    out=dict(episodes=len(records),schemas=len(schemas),sensor_packets=dict(delivered),
             explicit_requests=dict(requested),policy=None,usage=None)
    if not live:return out
    out["policy"]=dict(successes=stats["success"],scored=stats["scored"],transport_errors=stats["transport"],
                       success_rate=ratio(stats["success"],stats["scored"]),reasons=dict(reasons))
    out.update(attempts=stats["calls"],missing_usage=stats["missing"],model_wall_s=round(stats["wall_s"],3))
    if stats["missing"]==0 and stats["calls"]:
        inp,cache,gen=[stats[f] for f in fields]
        out["usage"]=dict(input_tokens=inp,cached_input_tokens=cache,uncached_input_tokens=inp-cache,
                          output_tokens=gen,total_tokens=inp+gen,cache_fraction=ratio(cache,inp),
                          after_first_call_fraction=ratio(stats["later_cached"],stats["later_input"]))
    return out

def collect(root):
    m=read(root/"manifest.json")
    groups=defaultdict(list)
    missing=[]
    prefixes=set()
    for sc in m["cases"]:
        for arm in ARMS:
            folder=root/sc["uid"]/arm
            if not (folder/"diagnostics.json").exists():
                missing.append(sc["uid"]+"/"+arm)
                continue
            d=read(folder/"diagnostics.json")
            r=read(folder/"result.json")
            expected={"model":m["model"],"effort":m["effort"]}
            if d.get("effort")!=m["effort"] or d["signs"].get("requested")!=expected:
                raise ValueError("Inconsistent requested model or effort at "+str(folder))
            if (d["arm"],d["model"],d["mode"],d["scene"])!=(arm,m["model"],m["mode"],sc):
                raise ValueError("Mixed runs at "+str(folder))
            calls=list(map(json.loads,(folder/"turns.jsonl").read_text(encoding="utf-8-sig").splitlines()))
            if len(calls)!=r["calls"]:raise ValueError("Incomplete log")
            if m["mode"]=="live" and any(c.get("requested")!=expected for c in calls):
                raise ValueError("Mixed CLI requests at "+str(folder))
            initial=read(folder/"initial-observation.json")
            prefixes.add(d["signs"]["common_sha256"])
            names=["all",arm,f"{sc['kind']}/L{sc['level']}/{arm}",f"level/{sc['level']}/{arm}"]
            if sc["kind"]=="window":
                branch="hot" if sc["settings"]["hot"] else "dry"
                names.append(f"window/{branch}/{arm}")
            for name in names:
                groups[name].append((d,r,calls,initial))
    return dict(mode=m["mode"],configured_model=m["model"],effort=m["effort"],inline=m["inline"],
                instructions=sorted(prefixes),missing=missing,
                groups={k:measure(v,m["mode"]=="live") for k,v in sorted(groups.items())})

if __name__=="__main__":
    result=collect(Path(sys.argv[1]))
    print(json.dumps(result,indent=2,ensure_ascii=False))
    if result["missing"]:sys.exit(2)

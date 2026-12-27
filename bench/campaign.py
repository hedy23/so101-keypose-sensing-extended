"""Fixed 250-episode test run. Resume only the same episode with the same inputs."""
import argparse, ctypes, json, os, subprocess, sys, tempfile, time, uuid
from contextlib import contextmanager
from pathlib import Path
from run import play, dumps, sha
from model_profile import MODEL, EFFORT, cli_path, cli_info
from setup_env import setup
from scenes import schedule, ARMS, TASKS
import quota

HERE=Path(__file__).resolve().parent

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(".tmp-"+uuid.uuid4().hex)
    with temp.open("w",encoding="utf-8") as f:
        f.write(dumps(data)+"\n")
        f.flush()
        os.fsync(f.fileno())
    for delay in (0,.05,.15,.4,1,2,4,6):
        time.sleep(delay)
        try:
            temp.replace(path)
            return
        except PermissionError:
            if delay==6:raise

def authenticated(cli):
    check=subprocess.run([cli,"login","status"],capture_output=True,text=True,errors="replace",timeout=30)
    return check.returncode==0 and "chatgpt" in (check.stdout+check.stderr).lower()

@contextmanager
def prevent_idle():
    # The request is per-thread, and does not change plans, lid actions, or display sleep.
    if os.name!="nt":
        yield False
        return
    fn=ctypes.WinDLL("kernel32",use_last_error=True).SetThreadExecutionState
    fn.argtypes=[ctypes.c_uint32]
    fn.restype=ctypes.c_uint32
    ok=bool(fn(0x80000001))
    try:yield ok
    finally:
        if ok:fn(0x80000000)

def restored_reply(reply):
    # Receipts are sorted JSON. Replay needs the original key order to reproduce
    # the byte-for-byte history in the next request, including nested keyposes.
    restored=dict(reply,restored_from_checkpoint=True)
    if "response" in reply and "action" in reply:
        action={k:v for k,v in json.loads(reply["response"]).items() if v is not None}
        if isinstance(action.get("keyposes"),list):
            action["keyposes"]=[{k:v for k,v in x.items() if v is not None} for x in action["keyposes"]]
        if action!=reply["action"]:raise ValueError("Response and checkpoint action differ")
        restored["action"]=action
    return restored

class Checkpoint:
    def __init__(self,root):
        self.root=root
        self.prefix={}
    def bind(self,driver,folder,sc,arm,agent):
        prior=driver.decide
        agent.timeout=1800
        n=0
        def decide(prompt,images):
            nonlocal n
            n+=1
            prefix=sha((folder/"policy.txt").read_bytes())
            if self.prefix.setdefault((sc.kind,arm),prefix)!=prefix:
                raise RuntimeError("Mission changed within the same task and arm")
            key={"episode":sc.uid,"arm":arm,"call":n,"prefix":prefix,
                 "prompt":sha(prompt.encode()),"images":[sha(p.read_bytes()) for p in images],
                 "schema":agent.schema_sha256,"model":MODEL,"effort":EFFORT}
            dst=self.root/".receipts"/sc.uid/arm/f"{n:03d}.json"
            if dst.is_file():
                old=read(dst)
                if old["key"]!=key:raise ValueError("Cannot restore a turn with different model inputs")
                return restored_reply(old["reply"])
            # Only confirmed model responses are reusable, never other arms, scenes or replicas.
            if (self.root/"STOP.json").exists():
                raise quota.Hold("stop_file")
            try:
                left=quota.read()
                save(self.root/("weekly-"+sc.kind+".json"),dict(remaining=left,checked=time.time(),call=n))
                quota.check(left)
            except Exception as e:
                why=str(e) if isinstance(e,quota.Hold) else "quota_unavailable"
                save(self.root/"STOP.json",dict(reason=why,when=time.time()))
                raise quota.Hold(why) from e
            if (self.root/"STOP.json").exists():raise quota.Hold("stop_file")
            submitted=time.time()
            call=prior(prompt,images)
            call["model_request_unix"]=submitted
            if call.get("failure") not in (None,"invalid_action_format"):
                save(self.root/".transport"/sc.uid/arm/f"{n:03d}-{time.time_ns()}.json",
                     {"key":key,"failure":call["failure"],"status":call.get("transport_status_codes"),"usage":call.get("usage")})
                # Stop the upstream timeout retry from advancing our logical turn number.
                if call["failure"]=="decision_wall_timeout":call["failure"]="transport_timeout"
                return call
            usage=call.get("usage") or {}
            keys=("input_tokens","output_tokens","cached_input_tokens")
            if (call.get("receipt",{}).get("type")!="turn.completed" or
                call.get("receipt",{}).get("usage")!=usage or
                not all(type(usage.get(k))==int and usage[k]>=0 for k in keys) or
                usage["cached_input_tokens"]>usage["input_tokens"]):
                save(self.root/".unverified"/sc.uid/arm/f"{n:03d}.json",{"key":key,"reply":call})
                raise RuntimeError("Receipt missing or incomplete. Check .unverified before continuing.")
            save(dst,{"key":key,"reply":call})
            return call
        driver.decide=decide

def identity(repo,cases,version):
    import mujoco,numpy,PIL
    files=list((repo/"environment").rglob("*"))+[repo/"tools"/"run_astra_study.py"]
    runtime={p.relative_to(repo).as_posix():sha(p.read_bytes()) for p in files
             if p.is_file() and p.suffix.lower() in (".xml",".py",".stl",".obj",".png",".json",".txt")}
    for name in ("run","scenes","adapt","parts","valve","latch_audio","model_profile","setup_env","session_policy"):
        runtime["variant/"+name+".py"]=sha((HERE/(name+".py")).read_bytes())
    return json.loads(dumps(dict(mode="live",model=MODEL,effort=EFFORT,history=5,block=8,inline=False,
          profile_source="thread_start_confirmed",cli_version=version,subagents=False,weekly_floor=40,
          mujoco=mujoco.__version__,numpy=numpy.__version__,PIL=PIL.__version__,
          gripper=(repo/"environment/gripper/profile.txt").read_text().strip(),hashes=runtime,
          cases=[c.manifest() for c in cases])))

def completed(dst,sc,arm):
    if not (dst/"diagnostics.json").exists() or not (dst/"result.json").exists():return False
    d,r=read(dst/"diagnostics.json"),read(dst/"result.json")
    if r["outcome"]=="infrastructure_error":return False
    if (d["scene"]["uid"],d["arm"],d["mode"],d["model"],d["effort"])!=(sc.uid,arm,"live",MODEL,EFFORT):
        raise RuntimeError("Unrelated episode at "+str(dst))
    turns=[json.loads(s) for s in (dst/"turns.jsonl").read_text(encoding="utf-8").splitlines()]
    if len(turns)!=r["calls"] or not turns:raise RuntimeError("Incomplete episode report")
    return True

def conduct(root,repo,cli,version,task):
    from study_lock import lock_run
    from summarize import collect
    cases=schedule("test",10)
    plan=identity(repo,cases,version)
    root.mkdir(parents=True,exist_ok=True)
    with (root/(task+".lock")).open("a+b") as lock:
        lock_run(lock)
        if (root/"manifest.json").is_file():
            old=read(root/"manifest.json")
            if old!=plan:raise RuntimeError("Run settings or code changed. Refusing to mix results.")
        else:save(root/"manifest.json",plan)
        if any((root/".unverified").rglob("*.json")):
            raise RuntimeError("An incomplete usage receipt requires review.")
        jobs=[(sc,arm,root/sc.uid/arm) for sc in cases if sc.kind==task for arm in sc.order]
        pending=[(sc,a,d) for sc,a,d in jobs if not completed(d,sc,a)]
        total=len(jobs)
        done=total-len(pending)
        def status(state,**extra):
            info=dict(stage=state,completed=done,planned=total,model=MODEL,effort=EFFORT,**extra)
            save(root/("progress-"+task+".json"),info)
            print(dumps(info),flush=True)
        if pending and not authenticated(cli):
            status("needs_chatgpt_login")
            return 2
        ck=Checkpoint(root)
        with prevent_idle() as awake, tempfile.TemporaryDirectory(prefix="sensor-") as tmp:
            if os.name=="nt" and not awake:print("Warning: Windows did not grant the idle-sleep request.")
            for sc,a,dst in pending:
                for attempt in range(4):
                    status("running",scene=sc.uid,arm=a,attempt=attempt+1,idle_sleep_inhibited=awake)
                    if dst.exists():
                        archive=root/".partial"/sc.uid/a/str(time.time_ns())
                        archive.parent.mkdir(parents=True,exist_ok=True)
                        dst.rename(archive)
                    try:
                        signs=play(sc,a,dst,MODEL,Path(tmp),"live",False,cli,ck)
                    except quota.Hold as exc:
                        status("paused",scene=sc.uid,arm=a,reason=str(exc))
                        return 4
                    if completed(dst,sc,a):
                        done+=1
                        status("saved",scene=sc.uid,arm=a,prefix=signs["common_sha256"])
                        break
                    result=read(dst/"result.json")
                    last=json.loads((dst/"turns.jsonl").read_text(encoding="utf-8").splitlines()[-1])
                    why=result["reason"]
                    msgs=str(last.get("messages",[])).lower()
                    codes=last.get("transport_status_codes") or []
                    if any(t in msgs for t in ("not logged in","unauthorized","401","authentication")):
                        status("needs_chatgpt_login")
                        return 2
                    transient=(why=="transport_timeout" or bool(set(map(str,codes))&{"429","500","502","503","504"})
                               or any(t in msgs for t in ("rate limit","connection","reconnecting","stream disconnected","network","timed out")))
                    if not transient or attempt==3 or last.get("usage"):
                        status("paused",scene=sc.uid,arm=a,reason=why,codes=codes)
                        return 3
                    delay=(30,120,300)[attempt]
                    status("network_wait",seconds=delay)
                    time.sleep(delay)
        if done!=50:raise RuntimeError("Incomplete task")
        status("complete")
    return 0

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--repo",type=Path,required=True)
    a.add_argument("--out",type=Path,required=True)
    a.add_argument("--live",action="store_true")
    a.add_argument("--task",choices=TASKS)
    args=a.parse_args()
    if not args.live:
        print("Plan only. 50 matched scenes x 5 arms, 250 episodes. No requests.")
        return 0
    if sys.flags.optimize or (os.name=="nt" and not sys.flags.utf8_mode):a.error("Use python -X utf8 without -O")
    repo=args.repo.resolve()
    setup(repo)
    import run_astra_study as base
    if base.ROOT.resolve()!=repo:raise RuntimeError("Wrong base repository")
    exe=cli_path()
    version=cli_info(exe)
    for task in ([args.task] if args.task else TASKS):
        code=conduct(args.out.resolve(),repo,exe,version,task)
        if code:return code
    return 0

if __name__=="__main__":raise SystemExit(main())

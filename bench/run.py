"""Matched evaluation. No subscriber request unless --live is explicitly provided."""
import argparse, json, sys, tempfile, hashlib, shutil, types
from contextlib import contextmanager
from pathlib import Path
from setup_env import setup
from scenes import ARMS, TASKS, BASE, Scene, schedule
from model_profile import MODEL,EFFORT,configure,cli_info,cli_path,preflight

def sha(data):return hashlib.sha256(data).hexdigest()
def dumps(obj):return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
def write(p,obj):p.write_text(dumps(obj)+"\n",encoding="utf-8")

def static_prefix(base,equipment):
    # Reuse the original equipment calibration exactly once. It contains no object poses.
    return base.INSTRUCTIONS+"\nCommon instrument calibration (JSON)\n"+dumps(equipment)+"\n"

@contextmanager
def isolated(root):
    # Reuse a neutral path, never a conversation or a previous observation.
    work=root/"agent"
    work.mkdir()
    try:
        yield work
    finally:
        shutil.rmtree(work)

def play(sc,arm,folder,model,session_root,mode="smoke",baseline=False,executable=None,checkpoint=None):
    from adapt import base,Book,key_for,open_case
    from pilot_console import CHANNELS
    import numpy as np
    from PIL import Image
    cap=folder/"observations"
    cap.mkdir(parents=True,exist_ok=False)
    b,book=open_case(sc,cap,arm)
    try:
        task=BASE[sc.kind]
        is_heat=task=="thermal_window"
        # Let upstream simulate create both directories to retain its log semantics.
        cap.rmdir()
        folder.rmdir()
        key=key_for(sc)
        with isolated(session_root) as work:
            agent=base.Astra(work,0,task,"event",is_heat,arm,model=model)
            requested=configure(agent,executable)
            p=work/"instructions.txt"
            text=p.read_text()
            if task in ("valve","battery","plug"):text=base.INSTRUCTIONS
            note=text[len(base.INSTRUCTIONS):]
            signs={"requested":requested}
            original=book.greeting
            def greet():
                g=original()
                if note:g["calibration_notes"]=note
                # Put mutable values last. Camera matrices and dynamic images stay in observations.
                equipment=g["equipment"].copy()
                equipment["tactile_encoding"]="Zero-based taxel index and Fx,Fy,Fz in N. Unlisted taxels are exactly (0,0,0) at transmitted precision."
                common=static_prefix(base,equipment)
                fixed={k:v for k,v in g.items() if k not in ("equipment","initial","robot")}
                active=base.INSTRUCTIONS if baseline else common+"Fixed mission (JSON)\n"+dumps(fixed)+"\n"
                p.write_text(active)
                (folder/"policy.txt").write_text(active,encoding="utf-8")
                shutil.copyfile(work/base.SCHEMA_FILES[arm],folder/"schema.json")
                signs.update(common_sha256=sha(common.encode()),common_bytes=len(common.encode()),
                             policy_sha256=sha(active.encode()),schema=agent.schema_sha256)
                return g
            book.greeting=greet
            def payload(greeting,*a,**kw):
                if not baseline:
                    order=("skills","commands","rule","calibration_notes","fixture","indicator_legend","handling_rule","goal","robot")
                    if set(greeting)-set(order)-{"equipment"}:raise RuntimeError("Unexpected mission fields")
                    greeting={"robot":greeting["robot"]}
                return base.prompt_payload(greeting,*a,**kw)
            # Private copy of function bindings. No changes to upstream files or module state.
            ns=dict(base.simulate.__globals__, Bench=lambda *a,**kw:b,Skillbook=lambda *a,**kw:book,prompt_payload=payload)
            simulate=types.FunctionType(base.simulate.__code__, ns, base.simulate.__name__, base.simulate.__defaults__)
            if mode=="smoke":
                class Dry:
                    schema_sha256=agent.schema_sha256
                    i=0
                    def decide(self,prompt,images):
                        self.i+=1
                        if self.i==1:
                            if arm in ("AP","F"):
                                act=dict(skill="execute_sequence",keyposes=[dict(gap_mm=48),dict(gap_mm=50)])
                            else:act=dict(skill="set_grip",gap_mm=50)
                            if arm in ("E","F"):act['observe_after']=["sense_heat","feel_contact"]
                        elif self.i==2:act=dict(skill="measure_depth")
                        else:act=dict(skill="give_up")
                        return dict(action=act,wall_s=0.,usage=None)
                driver=Dry()
            else:
                from session_policy import Policy
                driver=Policy(agent,folder)
                if checkpoint is None:raise RuntimeError("Use campaign.py for guarded live measurement")
                checkpoint.bind(driver, folder, sc, arm, agent)
            try:
                outcome=simulate(key,arm,folder,driver,72 if is_heat else 48,5,"native_attachments","event","last_seen",is_heat,True)
            finally:
                if mode=="live":driver.close()
            calls=[json.loads(s) for s in (folder/"turns.jsonl").read_text().splitlines()]
            if mode=="smoke":
                f=json.loads((folder/"initial-observation.json").read_text())["sensors"]
                post=calls[0]["result"]["sensors"]
                all_set=set(CHANNELS)
                exp=all_set if arm in ("A","AP") else set()
                after={"thermal","touch_left","touch_right"} if arm in ("E","F") else exp
                assert set(f)==exp and set(post)==after
                if arm in ("AP","F"):assert calls[0]["result"]["sequence"]["completed_actions"]==2
                for j in range(1,4):
                    mission=json.loads((folder/f"prompt-{j:03d}.json").read_text())["mission"]
                    assert ("equipment" in mission)==baseline
                    assert not set(mission)&{"seed","index","arm","hot_slot","teacher","level","present"}
                depth=Path(calls[1]["result"]["sensors"]["depth"]["image"])
                with Image.open(depth) as im:signs["depth_valid_fraction"]=float(np.any(np.asarray(im)!=0,axis=2).mean())
                assert outcome["reason"]=="gave_up"
            write(folder/"diagnostics.json",dict(signs=signs,mode=mode,scene=sc.manifest(),arm=arm,
                                                 model=model,effort=EFFORT,physical=b.metrics(),prefix_mode="inline" if baseline else "shared"))
            return signs
    finally:
        # Upstream closes on return. This also handles exceptions before simulate starts.
        if not (folder/"result.json").exists():b.camera.close()

def main():
    a=argparse.ArgumentParser()
    a.add_argument("--repo",required=True,type=Path)
    a.add_argument("--out",type=Path)
    a.add_argument("--count",type=int,default=2)
    a.add_argument("--split",default="dev",choices=("dev","test"))
    a.add_argument("--task",choices=TASKS)
    a.add_argument("--level",type=int,choices=(1,2,3,4))
    a.add_argument("--model",choices=(MODEL,),default=MODEL)
    a.add_argument("--effort",choices=(EFFORT,),default=EFFORT,help="ChatGPT Pro effort in Codex")
    a.add_argument("--inline",action="store_true",help="Calibration in mission JSON, for a matched cache control")
    a.add_argument("--max-scenes",type=int)
    mode=a.add_mutually_exclusive_group()
    mode.add_argument("--live",action="store_true")
    mode.add_argument("--smoke",action="store_true")
    mode.add_argument("--check-cli",action="store_true",help="Check the local CLI model catalog without a model request")
    args=a.parse_args()
    if args.check_cli:preflight();return
    if args.live:a.error("Use campaign.py --live for the quota-guarded run.")
    if args.live or args.smoke:
        if sys.flags.optimize:a.error("Run without -O so validation stays enabled")
        if sys.platform=="win32" and not sys.flags.utf8_mode:
            a.error("Use python -X utf8 run.py ... on Windows")
    if args.max_scenes is not None and args.max_scenes<1:a.error("max-scenes must be positive")
    cases=[c for c in schedule(args.split,args.count) if (not args.task or c.kind==args.task)
           and (not args.level or c.level==args.level)][:args.max_scenes]
    if not cases:a.error("No scenes for this fixed task and difficulty")
    print(f"{len(cases)} scenes, {len(cases)*len(ARMS)} episodes, {args.model}, {args.effort}")
    if not (args.live or args.smoke):print("Plan only, zero model requests.");return
    if not args.out:a.error("Choose a new --out directory")
    executable=cli_path() if args.live else None
    version=cli_info(executable) if executable else None
    setup(args.repo)
    import run_astra_study as base, mujoco, numpy, PIL
    if args.model!=MODEL or args.effort!=EFFORT:a.error("Unexpected model profile")
    root=args.out.resolve()
    repo=args.repo.resolve()
    if base.ROOT.resolve()!=repo:a.error("Unexpected upstream module location")
    mode="live" if args.live else "smoke"
    profile=(repo/"environment/gripper/profile.txt").read_text().strip()
    files=list((repo/"environment").rglob("*"))+[repo/"tools/run_astra_study.py"]
    runtime={f.relative_to(repo).as_posix():sha(f.read_bytes()) for f in files if f.is_file() and f.suffix in (".py",".xml",".json",".stl",".obj",".png")}
    runtime.update({"variant/"+p.name:sha(p.read_bytes()) for p in Path(__file__).parent.glob("*.py")})
    manifest=dict(mode=mode,model=args.model,effort=EFFORT,history=5,inline=args.inline,
                  profile_source="requested_cli_flags",cli_version=version,subagents=False,
                  mujoco=mujoco.__version__,numpy=numpy.__version__,PIL=PIL.__version__,gripper=profile,
                  hashes=runtime,cases=[sc.manifest() for sc in cases])
    root.mkdir(parents=True,exist_ok=False)
    write(root/"manifest.json",manifest)
    seen=set()
    with tempfile.TemporaryDirectory(prefix="bench-") as session:
        for sc in cases:
            for arm in sc.order:
                dest=root/sc.uid/arm
                signs=play(sc,arm,dest,args.model,Path(session),mode,args.inline,executable)
                seen.add(signs["common_sha256"])
                if len(seen)>1:raise RuntimeError("Common calibration changed within this study")
                if args.live:
                    result=json.loads((dest/"result.json").read_text(encoding="utf-8"))
                    if result["outcome"]=="infrastructure_error":raise RuntimeError("Transport failed. Inspect this episode.")
    print("Completed",mode,len(cases)*5,"episodes. Common instruction variants:",len(seen))

if __name__=="__main__":main()

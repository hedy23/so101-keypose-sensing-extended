"""Offline camera replays of actual commands. Never calls a model."""
import argparse, hashlib, json, os, subprocess, tempfile, time, wave, traceback
from pathlib import Path
from scenes import schedule,ARMS
from setup_env import setup
from contextlib import ExitStack

FPS=10
def read(p):return json.loads(p.read_bytes())

def render(scene,arm,source,out,encoder,overview=False):
    from adapt import open_case
    from sensors import AUDIO_HZ
    import numpy as np
    diag=read(source/"diagnostics.json")
    result=read(source/"result.json")
    assert diag["mode"]=="live" and diag["scene"]==json.loads(json.dumps(scene.manifest()))
    assert diag["arm"]==result["condition"]==arm and result["outcome"] in ("timeout","success","failed")
    raw=(source/"turns.jsonl").read_bytes()
    calls=[json.loads(line) for line in raw.splitlines()]
    assert len(calls)==result["calls"]
    with tempfile.TemporaryDirectory(prefix="mu-film-") as tmp, ExitStack() as stack:
        root=Path(tmp)
        b,book=open_case(scene,root,arm)
        stack.callback(b.camera.close)
        resolution="640x360"
        if overview:
            import mujoco as mj
            from preview_rig import render_view
            b.model.vis.global_.offwidth=960
            b.model.vis.global_.offheight=576
            camera=mj.Renderer(b.model,height=576,width=960)
            stack.callback(camera.close)
            resolution="960x576"
        start=b.steps
        assert b.hz%FPS==0
        stride=b.hz//FPS
        advance=b.advance
        video=root/"frames.h264"
        sound=root/"sound.wav"
        frames=0
        prior=None
        rgb=None
        pipe=subprocess.Popen([encoder,"-nostdin","-loglevel","error","-f","rawvideo","-vcodec","rawvideo",
            "-pix_fmt","rgb24","-s",resolution,"-r",str(FPS),"-i","pipe:0","-c:v","libx264","-threads","2",
            "-preset","veryfast","-crf","23","-tune","zerolatency","-g",str(FPS),"-pix_fmt","yuv420p",str(video)],
            stdin=subprocess.PIPE,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        def frame():
            nonlocal frames,prior,rgb
            # Idle observations can span seconds. Reuse identical camera poses only in the film.
            state=b.data.qpos
            if prior is None or np.max(np.abs(state-prior))>1e-5:
                prior=state.copy()
                if overview:
                    rgb=render_view(camera,b.data,b.camera.options,np.array([1.,-.85,.63]),
                                    [.18,-.055,.165],[0.,0.,1.],.31).tobytes()
                else:
                    b.camera.rgb.update_scene(b.data,camera="rgb_scene_left",scene_option=b.camera.options)
                    rgb=b.camera.rgb.render().tobytes()
            pipe.stdin.write(rgb)
            frames+=1
        with wave.open(str(sound),"wb") as waveout:
            waveout.setparams((1,2,AUDIO_HZ,0,"NONE","not compressed"))
            def record(n):
                while n:
                    count=min(n,stride-(b.steps-start)%stride)
                    before=b.steps
                    advance(count)
                    if count==1:audio=b.ring[before%len(b.ring)]
                    else:audio=b.ring[np.arange(before,b.steps)%len(b.ring)]
                    waveout.writeframesraw((audio*32767).astype("<i2").tobytes())
                    n-=count
                    if (b.steps-start)%stride==0:frame()
            b.advance=record
            try:
                frame()
                book.greeting()
                for c in calls:
                    assert abs(c["simulation_before_s"]-b.data.time)<1e-5
                    try:
                        if not c.get("action"):raise ValueError()
                        packet=book.step(c["action"])
                        assert not c["result"].get("error")
                    except (ValueError,KeyError,TypeError):
                        if "error" not in c["result"]:raise
                        packet={}
                    assert abs(c["simulation_after_s"]-b.data.time)<1e-5
                    if packet.get("terminal"):
                        assert c==calls[-1] and packet["success"]==(result["outcome"]=="success")
                        assert packet["reason"]==result["reason"]
                assert abs((b.steps-start)/b.hz-result["simulation_s"])<1e-5
                for k,v in b.metrics().items():
                    expected=diag["physical"][k]
                    if type(expected)==float:assert abs(v-expected)<1e-6,k
                    else:assert v==expected,k
            finally:
                pipe.stdin.close()
                if pipe.wait(timeout=60):raise RuntimeError("encoder failed")
        tmpout=out.with_suffix(".rendering")
        subprocess.run([encoder,"-nostdin","-y","-loglevel","error","-r",str(FPS),"-i",str(video),"-i",str(sound),
            "-c:v","copy","-c:a","aac","-b:a","80k","-movflags","+faststart","-f","mp4",str(tmpout)],check=True,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        assert tmpout.stat().st_size>1000 and frames==1+(b.steps-start)//stride
        tmpout.replace(out)
        return {"frames":frames,"source_sha256":hashlib.sha256(raw).hexdigest(),"fps":FPS,
                "mp4_sha256":hashlib.sha256(out.read_bytes()).hexdigest()}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--repo",type=Path,required=True)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--follow",action="store_true")
    p.add_argument("--limit",type=int)
    p.add_argument("--overview",action="store_true",help="Also usable independently for the full plug rig view")
    args=p.parse_args()
    if not __debug__:raise RuntimeError("Do not disable validation")
    import imageio_ffmpeg
    encoder=imageio_ffmpeg.get_ffmpeg_exe()
    setup(args.repo)
    args.out.mkdir(parents=True,exist_ok=True)
    scenes=schedule("test",10)
    if args.overview:
        sc=next(s for s in scenes if s.kind=="plug" and s.index==1)
        out=args.out/"so101-plug-overview.mp4"
        if (args.root/"STOP.json").exists():return
        meta=render(sc,"A",args.root/sc.uid/"A",out,encoder,True)
        out.with_suffix(".json").write_text(json.dumps(meta))
        print(sc.uid,"A",meta)
        return
    jobs=[(s,a,args.root/s.uid/a,args.out/f"{s.uid}-{a}.mp4") for i in range(10)
          for k in ("plug","battery","view","valve","window") for s in [[x for x in scenes if x.kind==k][i]] for a in s.order]
    failed=set()
    n=0
    while True:
        waiting=0
        available=[]
        for sc,arm,src,dst in jobs:
            if dst in failed or dst.is_file() and dst.with_suffix(".json").exists():continue
            if not (src/"diagnostics.json").is_file() or read(src/"result.json")["outcome"]=="infrastructure_error":
                waiting+=1
                continue
            available.append((sc,arm,src,dst))
        for sc,arm,src,dst in available:
            if (args.root/"STOP.json").exists() or (args.root/"films.pause").exists():return
            try:
                stamp=time.monotonic()
                meta=render(sc,arm,src,dst,encoder)
                dst.with_suffix(".json").write_text(json.dumps(meta))
                n+=1
                print(dst.name,meta["frames"],round(time.monotonic()-stamp,1),flush=True)
                if args.limit and n>=args.limit:return
            except Exception:
                traceback.print_exc()
                failed.add(dst)
                if len(failed)>2:raise
        if not args.follow or waiting==0 or (args.root/"STOP.json").exists():break
        time.sleep(30)
    if failed:raise RuntimeError("Incomplete replays "+str([f.name for f in failed]))

if __name__=="__main__":main()

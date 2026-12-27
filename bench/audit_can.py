"""Recover the graded can-to-tray distance from fixed command logs, offline."""
from pathlib import Path
import argparse, hashlib, json, tempfile, time
from contextlib import ExitStack
from scenes import schedule
from setup_env import setup
from export_study import read, write_atomic


def recover(scene, arm, folder, target):
    from adapt import open_case
    import numpy as np
    diag = read(folder / "diagnostics.json")
    outcome = read(folder / "result.json")
    raw = (folder / "turns.jsonl").read_bytes()
    logs = [json.loads(line) for line in raw.splitlines()]
    assert len(logs) == outcome["calls"]
    assert diag["scene"]["uid"] == scene.uid and diag["arm"] == arm
    with tempfile.TemporaryDirectory(prefix="can-replay-") as tmp, ExitStack() as ctx:
        b, book = open_case(scene, Path(tmp), arm)
        ctx.callback(b.camera.close)
        book.greeting()
        for row in logs:
            assert abs(row["simulation_before_s"] - b.data.time) < 1e-5
            try:
                if not row.get("action"):
                    raise ValueError()
                packet = book.step(row["action"])
                assert not row["result"].get("error")
            except (ValueError, KeyError, TypeError):
                if not row["result"].get("error"):
                    raise
                packet = {}
            assert abs(row["simulation_after_s"] - b.data.time) < 1e-5
        if packet.get("terminal"):
            assert packet["success"] == (outcome["outcome"] == "success")
            assert packet["reason"] == outcome["reason"]
        for k,v in b.metrics().items():
            assert abs(v-diag["physical"][k]) < 1e-6
        offset = b.data.xpos[b.lab.target,:2] - b.data.geom("tray_base").xpos[:2]
        error = float(np.linalg.norm(offset)*1000)
        if outcome["outcome"] == "success":
            assert packet["success"] and error <= 10.000001
        if outcome["reason"] == "off_center":
            assert error > 10.000001
        sidecar = dict(source_sha256=hashlib.sha256(raw).hexdigest(), center_error_mm=error)
        write_atomic(target,json.dumps(sidecar).encode())
        print(scene.uid,arm,round(error,4),flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--follow", action="store_true")
    args = p.parse_args()
    if not __debug__:
        raise RuntimeError("Validation must be enabled")
    setup(args.repo)
    tasks = [(s,arm) for s in schedule("test",10) if s.kind=="view" for arm in s.order]
    out = args.root/".placements"
    out.mkdir(exist_ok=True)
    while True:
        waiting = 0
        for scene,arm in tasks:
            if (args.root/"STOP.json").exists():
                return
            folder = args.root/scene.uid/arm
            target = out/(scene.uid+"-"+arm+".json")
            if target.exists():
                continue
            if not (folder/"diagnostics.json").exists() or read(folder/"result.json")["outcome"]=="infrastructure_error":
                waiting += 1
                continue
            recover(scene,arm,folder,target)
        if not args.follow or not waiting:
            break
        time.sleep(30)


if __name__=="__main__":
    main()

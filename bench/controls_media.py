"""Replay the five development controls and record after each original action.

Only the privileged probe is used. The extra views are for the gallery and
are never returned to a policy or included in model usage statistics.
"""
import argparse
import contextlib
import io
import json
import shutil
import sys, wave
from pathlib import Path
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
BENCH = HERE if (HERE / "probe.py").is_file() else HERE / "five"
sys.path.insert(0, str(BENCH))
from setup_env import setup
from scenes import Scene, TASKS, LEVEL
from probe import exercise


def read_controls(ledger):
    if ledger is None:
        return {}
    rows = map(json.loads, ledger.read_text(encoding="utf-8-sig").splitlines())
    return {r["case"]: r for r in rows if not r["negative"]}


def capture(scene, out, references):
    import adapt
    import numpy as np
    from PIL import Image

    folder = out / (scene.kind if scene.index==0 else "plug_auto")
    folder.mkdir(parents=True, exist_ok=False)
    original_open = adapt.open_case
    frames = []

    def open_recorded(*args, **kwargs):
        bench, book = original_open(*args, **kwargs)
        original_step, original_greeting = book.step, book.greeting

        def snapshot(action):
            t = bench.data.time
            state = (bench.seq, bench.steps, bench.data.qpos.tobytes(),
                     bench.data.qvel.tobytes(), bench.data.ctrl.tobytes())
            channels=["rgb_left","thermal","touch_left","touch_right"]
            if scene.kind=="plug":channels.append("audio")
            prior=getattr(bench.lab,"heard_s",None)
            obs=bench.packet(channels)
            # Researcher-only captures must not count as delivery to the control policy.
            if scene.kind=="plug":bench.lab.heard_s=prior
            if t != bench.data.time or state != (
                bench.seq, bench.steps, bench.data.qpos.tobytes(),
                bench.data.qvel.tobytes(), bench.data.ctrl.tobytes()
            ):
                raise RuntimeError("Reading the camera altered the simulated state")
            idx = len(frames)
            frame = {
                "step": idx,
                "action": action,
                "time_s": round(t, 5),
                "thermal_time_s": obs["thermal"]["t_s"],
                "touch_N": [round(float(np.asarray(obs[name]["xyz_N"])[:, 2].sum()), 4)
                            for name in ("touch_left", "touch_right")],
            }
            if "cup_surface_roi_median_C" in obs["thermal"]:
                frame["cup_roi_C"] = obs["thermal"]["cup_surface_roi_median_C"]
            for channel, key, size in (("rgb_left", "frame", (640, 360)),
                                       ("thermal", "thermal", (32, 24))):
                name = f"{idx:02d}-{channel}.png"
                shutil.copyfile(obs[channel]["image"], folder / name)
                with Image.open(folder / name) as image:
                    if image.size != size:
                        raise ValueError(f"Unexpected {channel} dimensions: {image.size}")
                    image.verify()
                frame[key] = name
            if "audio" in obs:
                name=f"{idx:02d}-audio.png"
                shutil.copyfile(obs["audio"]["image"],folder/name)
                frame["audio"]=name
                if action["skill"]=="listen":
                    signal=bench.mic.waveform()
                    from sensors import AUDIO_HZ
                    wav="manual.wav" if scene.spec()["manual_lock"] else "auto.wav"
                    with wave.open(str(out/wav),"wb") as f:
                        f.setparams((1,2,AUDIO_HZ,0,"NONE","not compressed"))
                        f.writeframes(np.int16(np.clip(signal,-1,1)*32767).tobytes())
            frames.append(frame)

        def greet():
            result = original_greeting()
            snapshot({"skill": "initial"})
            return result

        def step(action):
            result = original_step(action)
            snapshot(dict(action))
            return result

        book.greeting, book.step = greet, step
        return bench, book

    report = io.StringIO()
    with patch.object(adapt, "open_case", open_recorded), contextlib.redirect_stdout(report):
        exercise(scene)
    result = json.loads(report.getvalue())
    if not result["success"] or result["negative"] or result["case"] != scene.uid:
        raise ValueError(f"Unexpected control result: {result}")
    if references and references.get(scene.uid) != result:
        raise ValueError(f"Control differs from ledger: {result}")
    if frames[0]["action"]["skill"] != "initial" or frames[-1]["action"]["skill"] != "finish":
        raise ValueError("Incomplete control replay")
    if any(a["time_s"] > b["time_s"] for a, b in zip(frames, frames[1:])):
        raise ValueError("Non-monotone simulator clock")
    (folder / "steps.json").write_text(
        json.dumps(frames, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(scene.uid, len(frames), "frames", result["reason"],
          "matched ledger" if references else "no ledger", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True, help="New output directory")
    ap.add_argument("--ledger", type=Path, help="Optional controls.jsonl from probe.py")
    args = ap.parse_args()
    setup(args.repo)
    ledger = args.ledger or next((p for p in (HERE / "controls5.jsonl",
                                             HERE / "validation" / "controls.jsonl")
                                  if p.is_file()), None)
    references = read_controls(ledger)
    if ledger and not references:
        raise ValueError("No normal reference controls found")
    args.out.mkdir(parents=True, exist_ok=False)
    for kind in TASKS:
        scene = Scene(kind, LEVEL[kind], 0, "dev")
        if kind == "window" and not scene.spec()["hot"]:
            raise ValueError("Expected the heated development twin at index zero")
        capture(scene, args.out, references)
    auto=Scene("plug",4,1,"dev")
    if auto.spec()["manual_lock"]:raise ValueError("Expected an auto-latching development twin")
    capture(auto,args.out,references)


if __name__ == "__main__":
    main()

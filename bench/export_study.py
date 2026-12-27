"""Export an allowlisted, static five-task report. No simulator, model or network calls.

A live run is optional. The development controls and smoke observations are always
kept separate from policy scores. Only the listed files in --out are public.
Usage: python export_study.py --smoke work/ultra5 --controls work/controls5.jsonl
       --controls-media work/replays5 --out report [--live runs/test] [--inline-assets]
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
import math
import os
from collections import Counter
from statistics import median
from pathlib import Path
import re
from datetime import datetime
from tempfile import NamedTemporaryFile

from PIL import Image

MODEL, EFFORT = "gpt-6.3-astra", "ultra"
PROFILE = {"model": MODEL, "effort": EFFORT}
ARMS = ("A", "C", "E", "AP", "F")
LEVELS = {"battery": 1, "window": 1, "view": 2, "valve": 3, "plug": 4}
DESCRIPTIONS = {
    "battery": "뜨거운 배터리 모형만 트레이 안에 세워 놓는 검증 동작",
    "window": "가열 구간에 시험지를 담근 뒤 다시 꺼내는 검증 동작",
    "view": "외부 카메라의 시야가 제한된 상태에서 캔을 옮기는 검증 동작",
    "valve": "고온 밸브를 50° 돌린 뒤 확인 스위치를 누르는 검증 동작",
    "plug": "고온 플러그를 끼운 뒤 최근 1.5초간의 체결음을 확인한다. 두 번이면 자동 잠금으로 손을 놓고, 한 번이면 플러그를 더 조여 수동으로 잠근 뒤 놓는다.",
}
CHANNELS = {
    "rgb_left": "look_left", "rgb_right": "look_right", "wrist_rgb": "look_wrist",
    "depth": "measure_depth", "thermal": "sense_heat", "touch_left": "feel_contact",
    "touch_right": "feel_contact", "audio": "listen",
}
SKILLS = tuple(dict.fromkeys(CHANNELS.values()))
ACTIONS = (*SKILLS, "move", "set_grip", "execute_sequence", "give_up", "finish", "initial")
PHYSICAL = set("""
lift_mm bilateral_lift_mm other_lift_mm depth_below_rim_mm center_error_mm yaw_error_deg
seated_s longest_seated_s bilateral_lift_s bilateral turn_peak_deg turn_final_deg other_deg
hold_s violation passed_stages first_entry_s first_entry_C longest_dip_s crossing_s
manual_lock click_count squeeze_s latched peak_squeeze_N insert_s audio_received_s
""".split())
TOKENS = ("input_tokens", "cached_input_tokens", "uncached_input_tokens", "output_tokens",
          "total_tokens", "cache_fraction")
CSV = {key: key + ".csv" for key in ("summary", "episodes", "steps", "skills")}
PRICING = dict(model=MODEL, tier="Standard", currency="USD", unit_tokens=1000000,
               input=8, cached_input=0.4, output=40, max_input=272000,
               source="https://developers.openai.com/api/docs/models/gpt-6.3-astra")
MONEY = ("usd_input","usd_cached","usd_output","usd_equivalent","usd_without_cache")

def equivalent(u):
    """Equivalent at Standard short-context rates. Integers in tenths of a microdollar."""
    if not u or u.get("input_tokens") is None:
        return dict.fromkeys(MONEY)
    i,c,o = (u[k] for k in ("input_tokens","cached_input_tokens","output_tokens"))
    if not 0 <= c <= i or o<0:
        raise ValueError("Inconsistent usage")
    plain,read,out = (i-c)*80, c*4, o*400
    return dict(zip(MONEY,[x/10000000 for x in (plain,read,out,plain+read+out,i*80+out)]))


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines()
            if line.strip()]


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def write_atomic(path, data):
    if path.exists() and path.read_bytes() == data:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    os.replace(tmp.name, path)


def number(value):
    if type(value) in (int, float) and math.isfinite(value):
        return round(value, 6)
    return None


def vec(value, n):
    if isinstance(value, list) and len(value) == n:
        out = [number(x) for x in value]
        if None not in out:
            return out
    return None


def ratio(n, d):
    return round(n / d, 8) if d else None


def reason(value):
    if isinstance(value, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,64}", value):
        return value
    return None


def metrics(raw):
    return {k: (reason(v) if k == "violation" else v if type(v) is bool else number(v))
            for k, v in raw.items() if k in PHYSICAL}


def pose(raw):
    out = {k: number(raw.get(k)) for k in ("tilt_deg", "roll_deg", "gap_mm")}
    out["xyz_m"] = vec(raw.get("xyz_m"), 3)
    return {k: v for k, v in out.items() if v is not None}


def action(raw):
    raw = raw if isinstance(raw, dict) else {}
    skill = raw.get("skill")
    out = {"skill": skill if skill in ACTIONS else "unknown", **pose(raw)}
    for key in ("at_s", "roi_at_least_C"):
        if number(raw.get(key)) is not None:
            out[key] = number(raw[key])
    if raw.get("detail") in ("full", "cup_roi"):
        out["detail"] = raw["detail"]
    if isinstance(raw.get("keyposes"), list):
        out["keyposes"] = [pose(v) for v in raw["keyposes"][:3] if isinstance(v, dict)]
    if isinstance(raw.get("observe_after"), list):
        out["observe_after"] = [v for v in raw["observe_after"] if v in SKILLS]
    return out


def tokens(usage):
    # Cached tokens are a subset of the input count. No rates or usage are
    # fabricated for an absent receipt, or for a block with missing receipts.
    u = usage or {}
    values = [u.get(k) for k in ("input_tokens", "cached_input_tokens", "output_tokens")]
    if all(type(v) is int and v >= 0 for v in values):
        i, c, o = values
        if c <= i:
            return dict(zip(TOKENS, (i, c, i - c, o, i + o, ratio(c, i))))
    return dict.fromkeys(TOKENS)


def stats(episodes):
    steps = [step for ep in episodes for step in ep["steps"] if step["step"] > 0]
    missing = sum(s["total_tokens"] is None for s in steps)
    successes = sum(ep["success"] for ep in episodes)
    flagged = [ep for ep in episodes if any(s["had_error"] for s in ep["steps"] if s["step"])]
    recovered = sum(ep["success"] for ep in flagged)
    clean = successes - recovered
    delivered = Counter(v for ep in episodes for s in ep["steps"] for v in s["delivered"])
    requested = Counter(v for s in steps for v in s["requested"])
    receipts = None
    later = [s for s in steps if s["step"] > 1]
    hit_later = None
    if steps and not missing:
        receipts = {k: sum(s[k] for s in steps)
                    for k in ("input_tokens", "cached_input_tokens", "output_tokens")}
        hit_later = ratio(sum(s["cached_input_tokens"] for s in later),
                          sum(s["input_tokens"] for s in later))
    wall = None
    if steps and all(s.get("wall_s") is not None for s in steps):
        wall = round(sum(s["wall_s"] for s in steps), 4)
    elapsed=sum(ep["elapsed_s"] for ep in episodes)
    sim=sum(ep["simulation_s"] for ep in episodes)
    active=[s for s in steps if s.get("block_turn",1)>1]
    uninterrupted=[ep for ep in episodes if not ep.get("restored_calls",0) and not ep.get("standby_overlap",False)]
    clean_wall=[sum(s["wall_s"] for s in ep["steps"] if s["step"])
                for ep in uninterrupted] if wall is not None else []
    costs=equivalent(receipts)
    total=costs["usd_equivalent"]
    return dict(episodes=len(episodes), successes=successes,
                **costs,usd_per_success=ratio(total,successes) if total is not None else None,
                usd_per_episode=ratio(total,len(episodes)) if total is not None else None,
                usd_per_call=ratio(total,len(steps)) if total is not None else None,
                cache_write_input_tokens=sum(s.get("cache_write_input_tokens",0) or 0 for s in steps),
                restored_calls=sum(ep.get("restored_calls",0) for ep in episodes),
                resumed_episodes=sum(bool(ep.get("restored_calls")) for ep in episodes),
                interrupted_episodes=len(episodes)-len(uninterrupted),
                median_uninterrupted_elapsed_s=median(ep["elapsed_s"] for ep in uninterrupted) if uninterrupted else None,
                median_uninterrupted_model_s=round(median(clean_wall),4) if clean_wall else None,
                error_calls=sum(s["had_error"] for s in steps),
                tilt_hint_calls=sum(s.get("tilt_hint",False) for s in steps),
                next_tilt_matches=sum(s.get("next_tilt_match",False) for s in steps),
                next_pose_matches=sum(s.get("next_pose_match",False) for s in steps),
                error_episodes=len(flagged), clean_successes=clean,
                recovered_successes=recovered,
                clean_success_rate=ratio(clean,len(episodes)),
                recovered_success_rate=ratio(recovered,len(episodes)),
                recovery_rate=ratio(recovered,len(flagged)),
                elapsed_s=round(elapsed,4),sim_total_s=round(sim,4),
                mean_elapsed_s=ratio(elapsed,len(episodes)),mean_sim_s=ratio(sim,len(episodes)),
                mean_model_s=ratio(wall,len(episodes)),mean_call_s=ratio(wall,len(steps)),
                avg_calls=ratio(len(steps),len(episodes)),
                calls_with_cache=sum((s.get("cached_input_tokens") or 0)>0 for s in steps),
                reasoning_tokens=sum(s["reasoning_tokens"] for s in steps),
                continued_cache_fraction=ratio(sum(s["cached_input_tokens"] for s in active),sum(s["input_tokens"] for s in active)),
                tokens_per_success=ratio(sum(s["total_tokens"] for s in steps),successes) if not missing else None,
                success_rate=ratio(successes, len(episodes)), calls=len(steps),
                missing_usage=missing, wall_s=wall, after_first_call_fraction=hit_later,
                requested={skill: requested[skill] for skill in SKILLS},
                delivered={skill: delivered[skill] for skill in SKILLS}, **tokens(receipts))


class Assets:
    """Copy only fresh simulator pixels. Never honor an absolute path from a log."""
    def __init__(self, args):
        self.out = args.out
        self.inline = args.inline_assets
        self.width = args.width
        self.quality = args.quality
        self.paths = {}

    def add(self, folder, name, thermal=False):
        if not name or not isinstance(name, str):
            return None
        leaf = name.replace("\\", "/").split("/")[-1]
        if not re.fullmatch(r"\d{1,8}[-_](rgb_left|rgb_right|wrist_rgb|depth|thermal|audio)([-_](crop|roi))?\.png", leaf):
            return None
        src = folder / leaf
        if not src.is_file() or src.is_symlink() or src.resolve().parent != folder.resolve():
            return None
        if src in self.paths:
            return self.paths[src]
        # Repeated snapshots reuse only the already encoded public preview.
        if not self.inline:
            fingerprint=hashlib.sha256(src.read_bytes()+f"v1-{self.width}-{self.quality}-{thermal}".encode()).hexdigest()
            url="assets/"+fingerprint[:24]+".webp"
            if (self.out/url).is_file():
                self.paths[src]=url
                return url
        with Image.open(src, formats=("PNG",)) as raw:
            if raw.width > 1920 or raw.height > 1080:
                raise ValueError("Unexpected frame dimensions")
            im = raw.convert("RGB")
        im.info.clear()
        if not thermal:
            im.thumbnail((self.width, self.width), Image.Resampling.LANCZOS)
        stream = io.BytesIO()
        im.save(stream, format="WEBP", lossless=thermal, quality=self.quality, method=4)
        data = stream.getvalue()
        if self.inline:
            url = "data:image/webp;base64," + base64.b64encode(data).decode("ascii")
        else:
            write_atomic(self.out / url, data)
        self.paths[src] = url
        return url


def public_controls(path):
    rows = []
    if not path:
        return rows
    for r in records(path):
        case = r["case"]
        task = case.split("-")[1]
        if (task not in LEVELS or not re.fullmatch(f"dev-{task}-L{LEVELS[task]}-[0-9]{{4}}", case)
                or r.get("terminal") is not True or type(r["success"]) is not bool
                or type(r["negative"]) is not bool):
            raise ValueError("Unrecognized development control")
        rows.append(dict(case=case, task=task, negative=r["negative"], success=r["success"],
                         reason=reason(r["reason"]), metrics=metrics(r.get("metrics", {})),
                         offset_mm=number(r.get("offset_mm")),
                         pad_loads_N=[vec(v, 2) for v in r.get("pad_loads_N", [])]))
    return rows


def task_gallery(args, assets, controls):
    if args.smoke and read(args.smoke / "manifest.json")["mode"] != "smoke":
        raise ValueError("--smoke requires a smoke run")
    tasks = []
    for task, level in LEVELS.items():
        media = args.controls_media / task if args.controls_media else None
        raw = read(media / "steps.json") if media and (media / "steps.json").exists() else []
        case = f"dev-{task}-L{level}-0000"
        if raw and raw[0].get("case", case) != case:
            raise ValueError("Control case mismatch")
        ctl = next((r for r in controls if r["case"] == case and not r["negative"]), {})
        steps = []
        for n, item in enumerate(raw):
            if item["step"] != n:
                raise ValueError("Unordered control frames")
            act = action(item.get("action"))
            steps.append(dict(step=n, action=act, time_s=number(item.get("time_s")),
                              frame=assets.add(media, item.get("frame")), frame_source="rgb_left",
                              thermal=assets.add(media, item.get("thermal"), True),
                              audio=assets.add(media, item.get("audio")) if task == "plug" else None,
                              touch_N=vec(item.get("touch_N"), 2), wall_s=None,
                              temperature_C=number(item.get("cup_roi_C")),
                              thermal_time_s=number(item.get("thermal_time_s")),
                              requested=[], delivered=[], had_error=False, **tokens(None)))
        first = steps[0] if steps else {}
        thumb, therm = first.get("frame"), first.get("thermal")
        if args.smoke:
            folder = args.smoke / case / "A" / "observations"
            thumb = thumb or assets.add(folder, "00001-rgb_left.png")
            therm = therm or assets.add(folder, "00001-thermal.png", True)
        tasks.append(dict(id=task, level=level, thumbnail=thumb, thermal=therm, steps=steps,
                          control_case=case if ctl else None, control_description=DESCRIPTIONS[task],
                          control_success=ctl.get("success"), control_metrics=ctl.get("metrics", {})))
    return tasks


def touch(sensors):
    loads = []
    for side in ("touch_left", "touch_right"):
        xyz = sensors.get(side, {}).get("xyz_N")
        if not xyz or any(vec(v, 3) is None for v in xyz):
            return None
        loads.append(round(sum(v[2] for v in xyz), 4))
    return loads


def hint_followup(call,following):
    """Compare recorded commands, without attributing intention to the policy."""
    err=str(call["result"].get("error",""))
    match=re.search(r"Same XYZ/roll is reachable at tilt_deg=(-?\d+(?:\.\d+)?)\. Arm stationary\.",err)
    if not match:
        return {}
    deg=float(match[1])
    prev=call.get("action") or {}
    nxt=(following or {}).get("action") or {}
    first=(nxt.get("keyposes") or [nxt])[0]
    tilt=first.get("tilt_deg")==deg
    same=tilt and bool(first.get("xyz_m")) and any(
        first.get("xyz_m")==p.get("xyz_m") and first.get("roll_deg",-87.2)==p.get("roll_deg",-87.2)
        for p in (prev.get("keyposes") or [prev]))
    return dict(tilt_hint_deg=deg,next_tilt_match=tilt,next_pose_match=same)

def live_step(n, packet, call, folder, assets, plug=False):
    sensors = packet.get("sensors", {})
    act = action(call.get("action") if n else {"skill": "initial"})
    requested = [act["skill"]] if act["skill"] in SKILLS else []
    requested.extend(act.get("observe_after", []))
    delivered = list(dict.fromkeys(CHANNELS[k] for k in sensors if k in CHANNELS))
    heat = sensors.get("thermal", {})
    frame = source = thermal = audio = None
    views={}
    if assets:
        for k in ("rgb_left", "rgb_right", "wrist_rgb", "depth"):
            img=assets.add(folder,sensors.get(k,{}).get("image"))
            if img:
                views[k]=img
                if not frame:frame,source=img,k
        thermal = assets.add(folder, heat.get("image"), True)
        audio = assets.add(folder, sensors.get("audio", {}).get("image"))
    pads=None
    if touch(sensors) is not None:
        pads=[]
        for side in ("touch_left","touch_right"):
            forces=sensors[side]["xyz_N"]
            if len(forces)!=77:raise ValueError("Unexpected tactile array")
            pads.append([[i,*vec(v,3)] for i,v in enumerate(forces) if any(v)])
    state=packet.get("robot") or packet
    pose_state={k:number(state[k]) for k in ("tilt_deg","roll_deg","gripper_gap_mm") if k in state}
    if "ee_m" in state:pose_state["ee_m"]=vec(state["ee_m"],3)
    now = call.get("simulation_after_s", packet.get("sim_t_s",
                   packet.get("robot", {}).get("sim_t_s")))
    return dict(step=n, action=act, time_s=number(now), frame=frame, frame_source=source,
                views=views, taxels=pads, pose=pose_state,
                sensor_times={k:number(v.get("t_s")) for k,v in sensors.items() if k in CHANNELS},
                thermal=thermal, audio=audio, touch_N=touch(sensors), requested=requested,
                delivered=delivered, wall_s=number(call.get("wall_s")),
                reasoning_tokens=call.get("usage",{}).get("reasoning_output_tokens",0),
                cache_write_input_tokens=call.get("usage",{}).get("cache_write_input_tokens"),
                block_turn=call.get("block_turn"),wire_sha256=call.get("wire_sha256"),
                wire_images=call.get("wire_images",[]),
                simulation_before_s=number(call.get("simulation_before_s")),
                had_error=bool(packet.get("error") or call.get("failure")),
                restored=bool(call.get("restored_from_checkpoint")),
                tilt_hint="Same XYZ/roll is reachable at tilt_deg=" in str(packet.get("error","")),
                temperature_C=number(heat.get("cup_surface_roi_median_C")), thermal_time_s=number(heat.get("t_s")),
                **tokens(call.get("usage")),**equivalent(call.get("usage")))

def verified_runs(args):
    """Accept only finalized, identically configured, individually attested runs."""
    entries = {}
    errors = set()
    prefixes = set()
    for root in args.live:
        m = read(root / "manifest.json")
        if m.get("block")!=8 or m.get("profile_source")!="thread_start_confirmed":
            raise ValueError("Not a session-based study")
        if m["mode"] != "live" or m.get("inline") is not False or any(m[k] != v for k, v in PROFILE.items()):
            raise ValueError("Expected a shared-prompt GPT-6.3 Astra Ultra live run")
        for sc in m["cases"]:
            k, i = sc["kind"], sc["index"]
            if k not in LEVELS or not 0 <= i < args.per_task or sc["level"] != LEVELS[k]:
                raise ValueError("Unrecognized task, level or index")
            uid = f"{args.split}-{k}-L{LEVELS[k]}-{i:04d}"
            if sc["uid"] != uid or sc["split"] != args.split:
                raise ValueError("Mismatched split or scene identifier")
            for arm in ARMS:
                folder = root / uid / arm
                ident = (k, i, arm)
                if not (folder / "diagnostics.json").is_file():
                    continue
                d, r = read(folder / "diagnostics.json"), read(folder / "result.json")
                if (d["arm"] != arm or r["condition"] != arm or d["scene"] != sc or d["mode"] != "live"
                        or d.get("prefix_mode") != "shared" or d["signs"].get("requested") != PROFILE
                        or any(d.get(key) != v for key, v in PROFILE.items())):
                    raise ValueError("Incompatible episode: " + uid + "-" + arm)
                if r["outcome"] == "infrastructure_error":
                    errors.add(ident)
                    continue
                if r["outcome"] not in ("success", "failed", "timeout"):
                    raise ValueError("Unsupported outcome")
                if ident in entries:
                    raise ValueError("Duplicate finished episode: " + uid + "-" + arm)
                logs = records(folder / "turns.jsonl")
                for j,c in enumerate(logs,1):
                    if c["usage"].get("cache_write_input_tokens")!=0 or c["usage"]["input_tokens"]>PRICING["max_input"]:
                        raise ValueError("Price schedule needs verification for cache writes or long context")
                    receipt=read(root/".receipts"/uid/arm/f"{j:03d}.json")
                    if (receipt["key"]["prompt"]!=c["prompt_sha256"] or receipt["key"]["arm"]!=arm
                        or receipt["key"]["episode"]!=uid or receipt["key"]["call"]!=j
                        or receipt["reply"]["receipt"]["usage"]!=c["usage"] or c["receipt"]["usage"]!=c["usage"]
                        or c.get("block_turn") not in range(1,9) or c["receipt"]["type"]!="turn.completed"
                        or receipt["reply"].get("action")!=c.get("action") or tokens(c["usage"])["total_tokens"] is None):
                        raise ValueError(f"Unverified receipt {uid} {arm} {j}")
                if (not logs or len(logs) != r["calls"] or
                    any(c["index"] != n or c.get("requested") != PROFILE for n, c in enumerate(logs, 1))):
                    raise ValueError("Incomplete trial or mixed requests: " + uid + "-" + arm)
                entries[ident] = (sc, arm, r, d, folder)
                prefixes.add(d["signs"]["common_sha256"])
    if len(prefixes) > 1:
        raise ValueError("Multiple instruction hashes in live study")
    return entries, len(errors - entries.keys())


def live_episodes(args, assets):
    entries, errors = verified_runs(args)
    episodes = []
    counts = Counter()
    for k in LEVELS:
        for i in range(args.per_task):
            for arm in ARMS:
                if (k, i, arm) not in entries:
                    continue
                sc, _, r, d, folder = entries[k, i, arm]
                images = assets if counts[k, arm] < args.replays else None
                initial = read(folder / "initial-observation.json")
                obs = folder / "observations"
                steps = [live_step(0, initial, {}, obs, images, plug=k == "plug")]
                logs=records(folder / "turns.jsonl")
                start=min(datetime.fromisoformat(logs[0]["submitted_utc"]).timestamp(),logs[0]["model_request_unix"])
                end=datetime.fromisoformat(logs[-1]["finished_utc"]).timestamp()+logs[-1]["local_s"]
                power_log=folder.parents[1]/".standby.json"
                periods=read(power_log) if power_log.is_file() else []
                overlap=any(start<w["end"] and end>w["start"] for w in periods)
                for n, c in enumerate(logs, 1):
                    steps.append(live_step(n, c["result"], c, obs, images, plug=k == "plug"))
                    steps[-1].update(hint_followup(c,logs[n] if n<len(logs) else None))
                has_media = any(v["frame"] or v["thermal"] or v["audio"] for v in steps)
                if has_media:
                    counts[k, arm] += 1
                hot = sc["settings"]["hot"] if k == "window" else None
                if hot is not None and type(hot) is not bool:
                    raise ValueError("Malformed thermal condition")
                manual = sc["settings"]["manual_lock"] if k == "plug" else None
                if k == "plug" and (type(manual) is not bool or d["physical"].get("manual_lock") is not manual):
                    raise ValueError("Inconsistent plug lock condition")
                ep = dict(id=sc["uid"]+"-"+arm, scene=sc["uid"], task=k, level=LEVELS[k],
                          arm=arm, index=i, seed=int(sc["seed"]), hot=hot, outcome=r["outcome"],
                          manual_lock=manual,elapsed_s=round(end-start,4),
                          restored_calls=sum(s["restored"] for s in steps),
                          standby_overlap=overlap,
                          success=r["outcome"] == "success", reason=reason(r["reason"]),
                          simulation_s=number(r["simulation_s"]), metrics=metrics(d["physical"]),
                          steps=steps, has_media=has_media)
                ep.update(stats([ep]))
                if k=="view":
                    placement=folder.parents[1]/".placements"/(ep["id"]+".json")
                    if placement.is_file():
                        check=read(placement)
                        if check["source_sha256"]!=hashlib.sha256((folder/"turns.jsonl").read_bytes()).hexdigest():
                            raise ValueError("Can placement replay mismatch")
                        distance=number(check["center_error_mm"])
                        if distance is None or distance<0 or (ep["success"] and distance>10.000001):
                            raise ValueError("Invalid can placement")
                        ep["metrics"]["center_error_mm"]=distance
                film=Path("films")/(ep["id"]+".mp4")
                video=args.out/film
                meta=video.with_suffix(".json")
                if video.is_file() and meta.is_file():
                    info=read(meta)
                    if info["source_sha256"]!=hashlib.sha256((folder/"turns.jsonl").read_bytes()).hexdigest():
                        raise ValueError("Replay source mismatch")
                    if info["mp4_sha256"]!=hashlib.sha256(video.read_bytes()).hexdigest():
                        raise ValueError("Replay checksum mismatch")
                    ep["film"]=film.as_posix()
                    ep["fps"]=info["fps"]
                episodes.append(ep)
    return episodes, errors


def summarize(episodes):
    def by_arm(group):
        return {arm: stats([ep for ep in group if ep["arm"] == arm]) for arm in ARMS}
    counts=Counter(e["scene"] for e in episodes)
    return dict(all=stats(episodes), arms=by_arm(episodes),paired=by_arm([e for e in episodes if counts[e["scene"]]==5]),
                tasks={k: by_arm([e for e in episodes if e["task"] == k]) for k in LEVELS},
                levels={str(lv): by_arm([e for e in episodes if e["level"] == lv]) for lv in range(1, 5)},
                window={key: by_arm([e for e in episodes if e["hot"] is hot])
                        for key, hot in (("hot", True), ("dry", False))},
                plug={key: by_arm([e for e in episodes if e["manual_lock"] is manual])
                      for key, manual in (("manual", True), ("auto", False))})


def csv_file(path, keys, items):
    raw = io.StringIO(newline="")
    writer = csv.DictWriter(raw, fieldnames=keys, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(items)
    write_atomic(path, raw.getvalue().encode("utf-8-sig"))


def export_csv(data, out):
    summary = data["summary"]
    groups = [("all", "all", "all", summary["all"])]
    groups.extend(("arm", "all", arm, summary["arms"][arm]) for arm in ARMS)
    groups.extend(("paired", "all", arm, summary["paired"][arm]) for arm in ARMS)
    for scope in ("tasks", "levels", "window", "plug"):
        for key, arms in summary[scope].items():
            groups.extend((scope, key, arm, arms[arm]) for arm in ARMS)
    measures = ["episodes", "successes", "success_rate", "calls", "missing_usage", *TOKENS,
                "after_first_call_fraction", "wall_s","elapsed_s","sim_total_s","mean_elapsed_s","mean_sim_s",
                "mean_model_s","mean_call_s","avg_calls","calls_with_cache","reasoning_tokens",
                "continued_cache_fraction","tokens_per_success","error_calls","tilt_hint_calls",
                "error_episodes","clean_successes","recovered_successes","clean_success_rate",
                "recovered_success_rate","recovery_rate","restored_calls","resumed_episodes",
                "interrupted_episodes","median_uninterrupted_elapsed_s","median_uninterrupted_model_s",
                "next_tilt_matches","next_pose_matches","cache_write_input_tokens",
                *MONEY,"usd_per_call","usd_per_episode","usd_per_success"]
    group_keys = ["scope", "group", "arm"]
    csv_file(out / CSV["summary"], group_keys + measures,
             (dict(scope=scope, group=key, arm=arm, **s) for scope, key, arm, s in groups))
    csv_file(out / CSV["skills"], group_keys + ["episodes", "skill", "requested", "delivered"],
             (dict(scope=scope, group=key, arm=arm, episodes=s["episodes"], skill=v,
                   requested=s["requested"][v], delivered=s["delivered"][v])
              for scope, key, arm, s in groups for v in SKILLS))
    info = ["id", "scene", "task", "level", "arm", "index", "seed", "hot", "manual_lock"]
    eps = data["episodes"]
    csv_file(out / CSV["episodes"],
             info + ["outcome", "success", "reason", "simulation_s", "has_media","film","fps","standby_overlap"] + measures + sorted(PHYSICAL - {"manual_lock"}),
             ({**ep, **ep["metrics"]} for ep in eps))

    def step_rows():
        for e in eps:
            for step in e["steps"]:
                row = {**{key: e[key] for key in info}, **step}
                for key in ("action", "requested", "delivered", "touch_N", "wire_images","taxels","pose","sensor_times","views"):
                    row[key] = compact(row[key]) if row[key] is not None else None
                for key in ("frame", "thermal", "audio"):
                    if (row[key] or "").startswith("data:"):
                        row[key] = None
                yield row
    columns = ["step", "time_s", "simulation_before_s", "action", "requested", "delivered",
               "touch_N", "temperature_C", "thermal_time_s", "had_error", "tilt_hint", "tilt_hint_deg",
               "next_tilt_match","next_pose_match","restored", "frame_source",
               "frame", "thermal", "audio", "wall_s", *TOKENS, "reasoning_tokens", "cache_write_input_tokens",
               *MONEY,"block_turn","wire_sha256","wire_images","views","taxels","pose","sensor_times"]
    csv_file(out / CSV["steps"], info + columns, step_rows())


def export(args):
    assets = Assets(args)
    controls = public_controls(args.controls)
    tasks = task_gallery(args, assets, controls)
    episodes, errors = live_episodes(args, assets)
    coords=[]
    if episodes:
        e=episodes[0]
        policy=next(root/e["scene"]/e["arm"]/"policy.txt" for root in args.live if (root/e["scene"]/e["arm"]/"policy.txt").exists())
        calibration=json.loads(policy.read_text(encoding="utf8").split("Common instrument calibration (JSON)\n",1)[1].splitlines()[0])
        coords=[vec(p,3) for p in calibration["taxel_xyz_mm_in_force_array_order"]]
        if len(coords)!=77 or None in coords:raise ValueError("Unexpected pad calibration")
    data = dict(version=2, taxel_xyz_mm=coords, **PROFILE, target=args.per_task * len(LEVELS) * len(ARMS),
                completed=len(episodes), split=args.split, arms=ARMS, tasks=tasks, controls=controls,
                summary=summarize(episodes), episodes=episodes, csv=CSV, pricing=PRICING, infrastructure_errors=errors)
    export_csv(data, args.out)
    # JSON, not output from the agent. No prompts, tool output, authentication or host paths.
    payload = "window.FIVE_STUDY=" + compact(data).replace("<", "\\u003c") + ";\n"
    write_atomic(args.out / "data.js", payload.encode("utf-8"))
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--live", type=Path, action="append", default=[], help="Optional live run folder, repeat for disjoint runs")
    p.add_argument("--controls", type=Path)
    p.add_argument("--controls-media", type=Path)
    p.add_argument("--smoke", type=Path, help="Fallback for initial development task thumbnails only")
    p.add_argument("--split", choices=("test", "dev"), default="test")
    p.add_argument("--per-task", type=int, default=10)
    p.add_argument("--replays", type=int, default=1, help="First N live runs with photos per task and arm")
    p.add_argument("--inline-assets", action="store_true", help="Embed preview WebP files in data.js")
    p.add_argument("--quality", type=int, default=70)
    p.add_argument("--width", type=int, default=480)
    args = p.parse_args()
    if not 1 <= args.per_task <= 10000 or args.replays < 0:
        p.error("Invalid scene count")
    if not 1 <= args.quality <= 100 or not 96 <= args.width <= 1280:
        p.error("Invalid media settings")
    for folder in [*args.live, args.smoke, args.controls_media]:
        if folder and (args.out.resolve() == folder.resolve() or folder.resolve() in args.out.resolve().parents):
            p.error("Public output must be outside experiment folders")
    data = export(args)
    print(f"{data['completed']}/{data['target']} scored live runs, "
          f"{data['infrastructure_errors']} unresolved infrastructure errors, "
          f"{len(data['controls'])} separate development controls, "
          f"{sum(len(t['steps']) for t in data['tasks'])} development frames. "
          f"data.js: {(args.out / 'data.js').stat().st_size} bytes")


if __name__ == "__main__":
    main()

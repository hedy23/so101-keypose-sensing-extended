"""Update the public research tables from a single verified snapshot."""
from pathlib import Path
from collections import Counter,defaultdict
from statistics import median
from decimal import Decimal
from comparison import paired_text
from keypose import comparison_text, csv_text, study_rows
import argparse,csv,json,hashlib,wave,re
from export_study import ARMS, LEVELS, write_atomic, stats, compact
from scenes import schedule
from PIL import Image

NAMES=dict(zip(LEVELS,["고온 배터리 선별","온도 반응 시험지 침지","가려진 고온 캔 이송","고온 밸브 차단","체결음을 듣고 플러그 잠그기"]))
PAGE="https://hedy23.github.io/so101-keypose-sensing-extended/"
BASE=Path(__file__).resolve().parents[1]
DOCS=BASE/"docs"

def fmt(n):return "—" if n is None else f"{n:,.0f}"
def pct(n):return "—" if n is None else f"{n:.2%}"
def sec(n):return "—" if n is None else f"{n:.1f}"
def label(a):return "A′" if a=="AP" else a
def score(s):return f"{s['successes']}/{s['episodes']}" if s["episodes"] else "—"
def read(f):return json.loads(f.read_bytes())
def write(path,text): write_atomic(path,text.encode("utf-8"))

def dollars(summary):
    total=summary["all"]
    rows=summary["arms"]
    low=min(ARMS,key=lambda a:rows[a]["usd_per_success"])
    saving=1-rows[low]["usd_per_success"]/rows["A"]["usd_per_success"]
    text=f"""## API 단가로 환산하면 얼마일까?

250회 합계는 **${total['usd_equivalent']:.2f}**, 성공 1건당 평균은 **${total['usd_per_success']:.3f}**이다. **{label(low)}**의 성공당 환산액은 **${rows[low]['usd_per_success']:.3f}**로 A보다 {saving:.2%} 낮았다. ChatGPT 구독으로 실행했으며 아래 금액은 사용량을 비교하기 위한 추정치다. 실제 구독 결제액과 추가 청구액은 측정하지 않았다.

| 방식 | 성공 | 일반 입력 | 캐시 입력 | 출력 | 총 환산액 | 실행당 | 성공당 |
|---|---:|---:|---:|---:|---:|---:|---:|
"""
    for name,row in [(label(a),rows[a]) for a in ARMS]+[("전체",total)]:
        text+=f"| {name} | {score(row)} | "+" | ".join(f"${row[k]:.3f}" for k in ("usd_input","usd_cached","usd_output","usd_equivalent","usd_per_episode","usd_per_success"))+" |\n"
    text+=f"""
같은 입력을 전부 일반 입력으로 계산한 금액은 ${total['usd_without_cache']:.2f}이다. 캐시를 반영하면 환산액이 ${total['usd_without_cache']-total['usd_equivalent']:.2f} 낮아진다. 100만 토큰당 일반 입력 8달러, 캐시 읽기 0.40달러, 출력 40달러를 적용했다. [GPT-6.3 Astra 표준 요금표](https://developers.openai.com/api/docs/models/gpt-6.3-astra)

F는 E보다 총토큰을 {fmt(rows['E']['total_tokens']-rows['F']['total_tokens'])}개 적게 썼지만 단가가 높은 출력 토큰은 {fmt(rows['F']['output_tokens']-rows['E']['output_tokens'])}개 더 썼다. 그 결과 총 환산액은 F가 E보다 ${rows['F']['usd_equivalent']-rows['E']['usd_equivalent']:.3f} 높았다. 실패도 비용에 포함하고 추론 토큰은 한 번만 셌다. [계산 방법](METHODS.md) · [과제별 환산액]({PAGE}#cost)

"""
    return text

def physics(episodes):
    rows=[
        ("battery","고온 배터리 양면 파지 상승 높이","bilateral_lift_mm","mm"),
        ("window","가열 시 최초 침지 수온","first_entry_C","°C"),
        ("window","가열 시 최장 연속 침지","longest_dip_s","초"),
        ("view","캔과 트레이 중심의 수평 거리","center_error_mm","mm"),
        ("valve","밸브 최종 회전각","turn_final_deg","°"),
        ("valve","두 버튼을 함께 누른 시간","hold_s","초"),
        ("plug","플러그 최종 삽입 깊이","depth_below_rim_mm","mm"),
        ("plug","플러그와 소켓의 중심 거리","center_error_mm","mm"),
    ]
    table="\n## 목표에 얼마나 가까웠나?\n\n성공했고 측정값이 있는 장면에서 다섯 방식을 합산했다. 시험지는 가열한 경우만 포함했다. 캔의 중심 오차는 기록된 명령을 재생해 검증한 값이다.\n\n"
    table+="| 측정값 | 단위 | 표본 수 | 최솟값 | 중앙값 | 최댓값 |\n|---|---|---:|---:|---:|---:|\n"
    for task,name,key,unit in rows:
        vals=[e["metrics"][key] for e in episodes if e["task"]==task and e["success"]
              and (task!="window" or e["hot"]) and e["metrics"].get(key) is not None]
        if not vals:continue
        table+=f"| {name} | {unit} | {len(vals)} | {min(vals):.2f} | {median(vals):.2f} | {max(vals):.2f} |\n"
    return table

def check(data,root):
    manifest=read(root/"manifest.json")
    assert manifest["cases"]==json.loads(compact([s.manifest() for s in schedule("test",10)]))
    assert manifest["model"]=="gpt-6.3-astra" and manifest["effort"]=="ultra"
    assert len(data["tasks"])==5 and all(t["steps"] for t in data["tasks"])
    assert len(data["controls"])==22 and all(c["success"]!=c["negative"] for c in data["controls"])
    ids={e["id"] for e in data["episodes"]}
    assert len(ids)==data["completed"] and len(ids)<=250
    for e in data["episodes"]:
        assert e["calls"]==len(e["steps"])-1
        assert e["outcome"] in ("success","failed","timeout")
        assert e["input_tokens"]==e["cached_input_tokens"]+e["uncached_input_tokens"]
        assert e["total_tokens"]==e["input_tokens"]+e["output_tokens"]
        assert e["reasoning_tokens"]<=e["output_tokens"]
        assert e["elapsed_s"]>0 and 0<=e["cache_fraction"]<=1
        assert 0 <= e["tilt_hint_calls"] <= e["error_calls"] <= e["calls"]
        assert 0 <= e["next_pose_matches"] <= e["next_tilt_matches"] <= e["tilt_hint_calls"]
        assert sum(s.get("tilt_hint_deg") is not None for s in e["steps"])==e["tilt_hint_calls"]
        assert e["successes"]==e["clean_successes"]+e["recovered_successes"]
        assert bool(e["recovered_successes"])==(e["success"] and e["error_calls"]>0)
        if e["task"]=="plug" and e["success"]:
            m=e["metrics"]
            assert m["audio_received_s"] and m["latched"] and m["depth_below_rim_mm"]>=12
            assert m["click_count"]==(1 if e["manual_lock"] else 2)
        if e["success"]:
            m=e["metrics"]
            if e["task"]=="view":
                assert m["bilateral_lift_s"]>=.09999 and m["lift_mm"]>=11.99999
                if len(ids)==250:assert m["center_error_mm"]<=10.000001
            if e["task"]=="battery":
                assert m["bilateral_lift_mm"]>=9.99999 and m["other_lift_mm"]<=5.00001
            if e["task"]=="valve":
                assert m["turn_final_deg"]>=43.99999 and m["hold_s"]>=.14999
            if e["task"]=="window":
                if e["hot"]:assert m["first_entry_C"]>=34 and m["longest_dip_s"]>=.49999
                else:assert m.get("first_entry_s") is None
    summary=data["summary"]["all"]
    if (DOCS/"so101-plug-overview.json").is_file():
        overview=read(DOCS/"so101-plug-overview.json")
        left=read(DOCS/"films/test-plug-L4-0001-A.json")
        assert all(overview[k]==left[k] for k in ("source_sha256","frames","fps"))
        assert overview["mp4_sha256"]==hashlib.sha256((DOCS/"so101-plug-overview.mp4").read_bytes()).hexdigest()
        for name in ("plug","window"):
            with Image.open(DOCS/f"so101-{name}-overview.png") as view:assert view.size==(1280,768)
    with (DOCS/"steps.csv").open(encoding="utf-8-sig",newline="") as f:rows=[x for x in csv.DictReader(f) if int(x["step"])]
    assert len(rows)==summary["calls"]
    assert sum(x["had_error"]=="True" for x in rows)==summary["error_calls"]
    assert sum(x["tilt_hint"]=="True" for x in rows)==summary["tilt_hint_calls"]
    assert sum(x["restored"]=="True" for x in rows)==summary["restored_calls"]
    assert summary["successes"]==summary["clean_successes"]+summary["recovered_successes"]
    assert sum(int(x["total_tokens"]) for x in rows)==(summary["total_tokens"] or 0)
    assert all(int(x["cache_write_input_tokens"])==0 and int(x["input_tokens"])<=272000 for x in rows)
    expected=(Decimal(summary["uncached_input_tokens"])*8+Decimal(summary["cached_input_tokens"])*Decimal("0.40")+Decimal(summary["output_tokens"])*40)/1000000
    assert expected==sum(Decimal(x["usd_equivalent"]) for x in rows)==Decimal(str(summary["usd_equivalent"]))
    assert expected==sum(Decimal(str(e["usd_equivalent"])) for e in data["episodes"])
    for x in [*data["tasks"],*data["episodes"]]:
        for s in x["steps"]:
            for frame in s.get("views",{}).values():
                assert (DOCS/frame).parent==DOCS/"assets" and (DOCS/frame).is_file()
            if s.get("taxels") is not None:
                for j,pad in enumerate(s["taxels"]):
                    assert all(0<=point[0]<77 and len(point)==4 for point in pad)
                    assert abs(sum(point[3] for point in pad)-s["touch_N"][j])<1.e-4
            for k in ("frame","thermal","audio"):
                if s.get(k):
                    p=DOCS/s[k]
                    assert p.parent==DOCS/"assets" and p.is_file() and p.stat().st_size>0
    for name in ("manual","auto"):
        with wave.open(str(DOCS/(name+".wav"))) as f:assert f.getframerate()==48000 and f.getnframes()==72000
    public={k:manifest[k] for k in ("model","effort","block","history","mujoco","numpy","PIL","gripper","hashes","cases","cli_version","profile_source")}
    write(BASE/"protocol.json",json.dumps(public,ensure_ascii=False,indent=2)+"\n")
    for path in [*DOCS.glob("*.csv"),DOCS/"data.js",BASE/"protocol.json"]:
        s=path.read_text(encoding="utf-8-sig").lower()
        assert not any(x in s for x in ("c:\\","c:/users","/users/","/home/","openai_api_key","authorization:","ghp_","github_pat_","chatgpt-account-id"))

def report(root,stage):
    raw=(DOCS/"data.js").read_text(encoding="utf-8")
    d=json.loads(raw.removeprefix("window.FIVE_STUDY=").strip().removesuffix(";"))
    check(d,root)
    summary=d["summary"]
    all_=summary["all"]
    done=len(d["episodes"])
    pair=summary["paired"]["A"]["episodes"]
    status="완료" if done==250 else ("중간 결과 · 실행 중지" if stage=="paused" else "중간 결과")
    if done==250:
        assert pair==50 and all(s["episodes"]==50 for s in summary["arms"].values())
    text=f"""# SO-101 Keypose Sensing — Extended Benchmarks

*Evaluating Multimodal Sensing Strategies under Thermal, Tactile, and Acoustic Conditions*

*SO-ARM101 / MuJoCo · GPT-6.3 Astra Ultra · 2026.12.27–28*

**{status} · {done}/250회**　[통합 실험 페이지]({PAGE}) · [250개 영상과 모델 관측]({PAGE}#explore) · [장면별 그래프]({PAGE}#paired-scenes) · [달러 환산]({PAGE}#cost) · [이전 실험과 비교]({PAGE}#previous) · [실험의 한계](#실험의-한계) · [플러그 체결음]({PAGE}?task=plug#explore) · [재현 방법](METHODS.md)

로봇은 언제 모든 센서를 보고, 언제 필요한 신호만 요청하면 될까? GPT-6.3 Astra **Ultra**가 MuJoCo에서 같은 장면을 다섯 가지 방식으로 조작한다. 다섯 과제에 각각 10장면을 배정했다. [SO-101 Keypose Sensing](https://github.com/hedy23/so101-keypose-sensing)의 다섯 가지 관측·계획 방식을 새로운 과제에서 평가한 후속 연구다.

완료한 **{done}회 중 {all_['successes']}회 성공**했다. 모델이 판단한 횟수는 {fmt(all_['calls'])}회, 총 사용량은 {fmt(all_['total_tokens'])}토큰이다. 입력 {fmt(all_['input_tokens'])}토큰 중 {fmt(all_['cached_input_tokens'])}토큰({pct(all_['cache_fraction'])})에 캐시가 적용됐다. 각 방식으로 모두 실행한 장면은 **{pair}/50개**다.

"""
    if done<250:text+="완료한 에피소드만 집계했다. 아직 방식마다 과제 구성이 다를 수 있어 전체 순위를 매기지 않는다. 미완료와 실행 오류는 과제 실패에 넣지 않는다.\n\n"
    if done==250:
        full=[a for a in ARMS if summary["arms"][a]["successes"]==50]
        efficient=min(full,key=lambda a:summary["arms"][a]["total_tokens"]) if full else None
        fastest=min(ARMS,key=lambda a:summary["arms"][a]["calls"])
        low=min(ARMS,key=lambda a:summary["arms"][a]["total_tokens"])
        text+="### 성공률이 비슷해도 호출 수와 토큰 사용량은 달랐다\n\n"
        if efficient:
            text+=f"50회 모두 성공한 방식은 {', '.join(map(label,full))}다. 그중 총토큰을 가장 적게 쓴 방식은 **{label(efficient)}**다. "
        text+=f"전체에서 호출 수가 가장 적은 방식은 **{label(fastest)}**({fmt(summary['arms'][fastest]['calls'])}회), 총토큰이 가장 적은 방식은 **{label(low)}**({fmt(summary['arms'][low]['total_tokens'])}토큰, 성공 {score(summary['arms'][low])})다. 토큰은 실제 과금액과 다르다. 방식별 실패가 한두 건 차이인 만큼 성공률 순위를 일반화하기 어렵다.\n\n"
    films=[e for e in d["episodes"] if e.get("film")]
    if films:
        pick=next((e for e in films if e["task"]=="plug" and e["success"]),films[0])
        text+=f"**[실제 명령으로 재현한 영상 {len(films)}편]({PAGE}?case={pick['id']}#explore)**　각 장면에서 연구자 시점과 모델이 받은 관측을 바꿔 볼 수 있다. 영상은 기록된 명령을 다시 실행해 시뮬레이션 시각과 물리 판정을 대조했다.\n\n"
    cohorts=[]
    if done==250:
        cohorts=study_rows(d)
        write(DOCS/"keypose-comparison.csv",csv_text(cohorts))
        text+="**성공률 해석에 주의가 필요하다.** 50개 장면 중 48개에서 다섯 방식이 모두 성공했다. 최종 성공 248건 중 220건은 중간에 오류가 있었다. [실험의 한계](#실험의-한계)에서 성공 기준과 천장 효과를 설명한다.\n\n"
        text+=dollars(summary)
        text+=comparison_text(cohorts,PAGE)
        text+=paired_text(d["episodes"],summary,PAGE,DOCS/"comparison.svg")
    text+="""## 어느 과제에서 성공했나?

칸마다 성공 횟수와 완료 횟수를 표시한다. 난이도는 과제를 설계할 때 예상한 수준이다. 과제 이름을 누르면 시뮬레이션과 센서 기록을 볼 수 있다.

| 과제 | 난이도 | A | C | E | A′ | F |
|---|---|---:|---:|---:|---:|---:|
"""
    for k,name in NAMES.items():
        level=["","쉬움","중간","중상","상"][LEVELS[k]]
        text+=f"| [{name}]({PAGE}?task={k}#explore) | {level} | "+" | ".join(score(summary["tasks"][k][a]) for a in ARMS)+" |\n"
    text+="\n| 같은 배치의 두 조건 | A | C | E | A′ | F |\n|---|---:|---:|---:|---:|---:|\n"
    for task,k,title in [("window","hot","시험지 · 가열"),("window","dry","시험지 · 비가열"),("plug","manual","딸깍 1회 · 추가 압착"),("plug","auto","딸깍 2회 · 즉시 해제")]:
        text+=f"| {title} | "+" | ".join(score(summary[task][k][a]) for a in ARMS)+" |\n"
    text+=f"""
## 중간에 오류가 있었나?

같은 장면에서 모델이 명령을 고쳐 제한 안에 성공하면 최종 성공으로 센다. **오류 기록 없이 {all_['clean_successes']}회({pct(all_['clean_success_rate'])}), 오류 후 {all_['recovered_successes']}회({pct(all_['recovered_success_rate'])}) 성공**했다. 두 비율은 완료한 {done}회가 분모다. 오류가 있었던 {all_['error_episodes']}회 중 성공한 비율은 {pct(all_['recovery_rate'])}다.

오류를 기록한 호출 {all_['error_calls']}건 중 {all_['tilt_hint_calls']}건에는 시뮬레이터가 같은 위치에서 도달 가능한 대체 각도를 제시했다. 다음 명령은 모델이 선택한다. 이 보조 분석은 명령 거부와 응답 형식 오류를 집계하며, 잘못 짚었다가 스스로 위치를 바꾸는 등 모든 시행착오를 잡아내지는 못한다.

바로 다음 명령의 첫 자세에 제시된 각도가 들어간 경우는 {all_['next_tilt_matches']}건이다. 그중 {all_['next_pose_matches']}건은 직전 명령의 위치와 손목 회전까지 일치했다. 각도 안내가 성공에 미친 인과 효과는 이 실험으로 측정하지 않았다.

| 구분 | 완료 | 최종 성공률 | 오류 없이 성공 | 오류 없이 성공한 비율 | 오류 후 성공 | 실패·시간 초과 | 대체 각도 제시 / 오류 호출 |
|---|---:|---:|---:|---:|---:|---:|---:|
"""
    groups=[(label(a),summary["arms"][a]) for a in ARMS]
    groups.extend((name,stats([e for e in d["episodes"] if e["task"]==k])) for k,name in NAMES.items())
    for name,x in groups:
        text+=f"| {name} | {x['episodes']} | {pct(x['success_rate'])} | {x['clean_successes']} | {pct(x['clean_success_rate'])} | {x['recovered_successes']} | {x['episodes']-x['successes']} | {x['tilt_hint_calls']} / {x['error_calls']} |\n"
    text+=f"""
방식별 행과 과제별 행은 같은 결과를 두 관점에서 집계했다. 자세한 오류 정의와 즉시 실패 조건은 [채점 방법](METHODS.md)에서 확인할 수 있다.

[호출 수를 바꿔 누적 성공률 보기]({PAGE}#calls) · 관측된 경로에서 몇 번째 호출까지 성공했는지 비교한다. 모델에 주어진 호출 예산은 그대로였다.
"""
    if done==250:
        text+="\n| 방식 | 10회 이내 | 20회 이내 | 30회 이내 | 최종 성공 |\n|---|---:|---:|---:|---:|\n"
        for a in ARMS:
            row=[e for e in d["episodes"] if e["arm"]==a]
            limits=[sum(e["success"] and e["calls"]<=n for e in row) for n in (10,20,30)]
            text+=f"| {label(a)} | "+" | ".join(str(n)+"/50" for n in limits)+f" | {score(summary['arms'][a])} |\n"
        text+="\nC는 센서 하나를 볼 때마다 호출을 하나 쓰고, A′·F는 한 번에 최대 세 자세를 지시할 수 있다. 이 표는 판단 기회가 몇 번 필요했는지를 보여준다.\n"
    text+="""

## 시간과 토큰은 얼마나 들었나?

평균 시간은 에피소드당 초 단위다. 경과 시간에는 모델 대기와 시뮬레이터 처리, 한도 확인이 포함된다. 실제 기기에서 다섯 과제를 동시에 돌려 각 실행 시간을 더하면 전체 작업 시간과 다르다.

| 방식 | 성공 | 성공률 | 호출 합계 | 평균 경과 | 평균 모델 대기 | 평균 가상 시간 | 총토큰 | 캐시 입력 비율 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
"""
    for a in ARMS:
        x=summary["arms"][a]
        text+=f"| {label(a)} | {score(x)} | {pct(x['success_rate'])} | {x['calls']} | {sec(x['mean_elapsed_s'])} | {sec(x['mean_model_s'])} | {sec(x['mean_sim_s'])} | {fmt(x['total_tokens'])} | {pct(x['cache_fraction'])} |\n"
    if all_["interrupted_episodes"]:
        text+=f"""
### 중단 시간을 제외한 속도 비교

위 평균에는 PC 대기 모드와 한도 조회 중단으로 인한 대기 시간이 포함돼 있다. 아래 중앙값에서는 대기 모드와 겹치거나 저장된 응답을 복원한 {all_['interrupted_episodes']}회를 제외했다. 이 중 {all_['resumed_episodes']}회에서 {all_['restored_calls']}개 응답을 복원했다. 성공률과 토큰 합계에는 모든 에피소드를 포함하며 각 응답은 한 번만 센다.

| 방식 | 중단 없이 완료 | 대기 또는 복원 | 경과 시간 중앙값(초) | 모델 대기 중앙값(초) |
|---|---:|---:|---:|---:|
"""
        for a in ARMS:
            x=summary["arms"][a]
            text+=f"| {label(a)} | {x['episodes']-x['interrupted_episodes']} | {x['interrupted_episodes']} | {sec(x['median_uninterrupted_elapsed_s'])} | {sec(x['median_uninterrupted_model_s'])} |\n"
    text+="""
### 같은 장면에서 다섯 방식을 모두 실행한 결과

실패와 호출 제한 종료도 포함한다. 성공당 토큰은 이 장면들의 총토큰을 성공 수로 나눴다. 성공이 없으면 계산하지 않는다.

| 방식 | 성공 | 입력 | 캐시 입력 | 비캐시 입력 | 출력 | 성공당 토큰 | 캐시 적중 호출 / 전체 호출 |
|---|---:|---:|---:|---:|---:|---:|---:|
"""
    for a in ARMS:
        x=summary["paired"][a]
        text+=f"| {label(a)} | {score(x)} | "+" | ".join(fmt(x[k]) for k in ("input_tokens","cached_input_tokens","uncached_input_tokens","output_tokens","tokens_per_success"))+f" | {x['calls_with_cache']} / {x['calls']} |\n"
    reasons=Counter(r["reason"] for r in d["episodes"] if not r["success"])
    if reasons:
        text+="\n**실패와 호출 제한 종료**　"+" · ".join(f"\x60{k}\x60 {n}건" for k,n in reasons.most_common())+"\n"
        text+="\n| 실패한 장면 | 방식 | 종료 사유 | 호출 수 | 오류 수 |\n|---|---|---|---:|---:|\n"
        for e in d["episodes"]:
            if e["success"]:continue
            why="호출 한도" if e["reason"]=="call_limit" else e["reason"]
            text+=f"| [{NAMES[e['task']]} {e['index']+1:02}]({PAGE}?case={e['id']}#explore) | {label(e['arm'])} | {why} | {e['calls']} | {e['error_calls']} |\n"
    text+=physics(d["episodes"])
    text+=f"""
## 실험 장비

| [기본 배치 · 전체 시점 영상]({PAGE}so101-plug-overview.mp4) | [시험지용 배치]({PAGE}#rig) |
|---|---|
| ![플러그와 SO-101](docs/so101-plug-overview.png) | ![컵을 내려다보는 열화상 카메라](docs/so101-window-overview.png) |

외부 RGB 카메라 두 대와 손목 RGB·깊이 카메라, 열화상 카메라, 마이크, 양쪽 촉각 패드를 사용한다. 시험지 과제에만 열화상 카메라를 컵 바로 위로 옮긴다. 전체 장비를 보여주는 영상과 사진은 모델에 입력하지 않았다.
"""
    if done==250:
        text+="""

## 실험의 한계

**99.2%는 주어진 안내와 호출 한도 안에서 과제를 끝낸 비율이다.** 이 결과만으로 다섯 방식의 조작 능력이 동등하다거나 개별 명령의 정확도가 99.2%라고 결론 내릴 수 없다.

### 성공률의 천장 효과

배터리·시험지·캔·밸브에서는 200회 모두 성공했다. 전체 50개 장면 중 48개는 다섯 방식의 최종 판정이 같았다. 남은 두 장면에서도 플러그를 삽입하기 전에 C와 F가 각각 한 번씩 48회 호출 한도에 도달했다. 두 실패를 체결음 구분 오류로 볼 근거는 없다. 방식별 성공률 98%와 100%의 차이는 단 한 건이다.

같은 성공이라도 과정은 달랐다. A와 E는 모두 50회 성공했지만 기록상 20회 호출 안에 끝낸 횟수는 A 50회, E 31회였다. E는 실행당 환산액이 A보다 16.5% 낮았다. 따라서 이 조건에서는 **최종 성공률, 필요한 호출 수, 비용을 함께 비교**해야 한다. 20회 기준은 기존 기록을 사후 집계한 값이며 한도를 20회로 바꿔 시험하지 않았다.

### 오류 수정과 과제 안내

전체 250회 중 오류 기록 없이 성공한 28회(11.2%)는 모두 시험지 과제였다. 220회(88.0%)는 같은 실행 안에서 오류를 겪은 뒤 성공했다. 오류가 기록된 453개 호출 중 446개에서 시뮬레이터가 도달 가능한 대체 각도를 제시했다. 다음 명령에 그 각도를 쓴 경우는 228건이었다. 안내를 끈 대조군이 없어 안내가 몇 건의 성공으로 이어졌는지 추정할 수 없다.

오류 지표는 중간 결과를 확인한 뒤 추가했다. 거부된 명령과 응답 오류를 집계하므로, 실행 가능한 자세로 잘못 짚는 행동은 놓칠 수 있다. **11.2%를 첫 시도 정확도나 안내가 없을 때의 성공률로 해석할 수 없다.**

모델에 트레이와 컵 좌표, 손목 정렬 각도, 체결음의 주파수와 간격을 알려줬다. 시험지의 가열 구간은 10초였고 밸브는 50°에서 물리적으로 멈췄다. 플러그와 소켓은 정렬 시 한쪽당 4 mm의 여유가 있었다. 이런 조건은 위치 탐색과 정밀 제어의 부담을 줄였을 가능성이 있다.

### 표본과 일반화 범위

- **장면 수와 반복성**　250회는 50개 장면에 다섯 방식을 한 번씩 적용한 결과다. 과제별로 방식당 10회이고, 시험지와 플러그에서는 두 조건이 같은 배치를 공유한다. 동일 장면·방식의 반복 실행이 없어 모델 응답의 변동성을 분리하기 어렵다. 난이도 등급도 설계 단계의 예상치다.
- **센서의 기여도**　플러그의 합성 체결음은 시간·주파수 그림으로 전달했다. 신호를 받은 기록만으로 모델이 그 신호에 의존했다고 판단할 수 없다. 센서별 신호를 가리거나 바꿔 제시한 대조군은 없었다.
- **실물 적용**　MuJoCo의 강체 플러그와 접촉력 기반 잠금 장치는 전선의 휨과 실제 걸쇠 변형을 재현하지 않는다. 실물 로봇에서의 성공률과 안전성은 별도 검증이 필요하다.

후속 검증에서는 별도 장면에서 난도를 먼저 점검하고, 같은 배치에서 각도 안내 유무와 센서 제공 조건을 하나씩 바꿔 반복 측정할 수 있다. 성공 기준과 호출 예산, 오류 지표는 실행 전에 정해 두는 편이 좋다.
"""
    else:
        text=text.replace(f"[이전 실험과 비교]({PAGE}#previous) · [실험의 한계](#실험의-한계) · ","")
    text+="""

## 실행 기록

- [전체·과제·방식·조건별 집계](docs/summary.csv)와 [장면별 판정과 물리량](docs/episodes.csv)
- [각 판단의 명령과 토큰 사용량](docs/steps.csv)과 [센서별 요청·전달 횟수](docs/skills.csv)
- [고정한 시드와 실행 환경](protocol.json) 및 [시뮬레이션 코드](bench)
- [직접 듣기 · 한 번](docs/manual.wav)과 [두 번](docs/auto.wav) · 두 음원은 개발 장면에서 시뮬레이터가 합성한 소리다.

A는 모든 센서를 받고 C는 따로 요청한다. E는 동작 후 받을 센서를 선택한다. A′와 F는 한 번에 최대 세 자세를 계획한 다음 각각 전체 관측과 선택 관측을 받는다. 장면과 방식 사이에 대화 기록을 공유하지 않는다. 모델 입력에는 관측만 전달하고 내부 정답은 채점에만 쓴다.

로봇팔은 이전 연구의 SO-101과 같다. 이번 다섯 방식 모두 이전 A′·F와 같은 공개 근사형 그리퍼를 사용했다. 이전 A·C·E는 연구실 R4 정밀 CAD 외형을 썼다. [파일 대조 및 차이점](METHODS.md)

개발용 정상 동작 10건, 의도한 실패 12건과 센서 전달 검사 50건은 성적에서 제외했다. 물리 시뮬레이션의 결과이며 실제 로봇에서의 성능을 보장하지 않는다.
"""
    assert "{PAGE}" not in text
    write(BASE/"README.md",text)
    index=DOCS/"index.html"
    html=index.read_text(encoding="utf-8")
    # Inline the same numeric rows for offline use and file:// previews.
    payload=json.dumps(cohorts,separators=(",",":"),allow_nan=False)
    html, count=re.subn(r'(<script id="previous-data" type="application/json">).*?(</script>)',
                       lambda m: m[1]+payload+m[2],html,flags=re.S)
    assert count==1
    for name in ("style.css","data.js","study.js"):
        digest=hashlib.sha256((DOCS/name).read_bytes()).hexdigest()[:14]
        html=re.sub(r'\./'+re.escape(name)+r'(?:\?v=[a-f0-9]+)?',f"./{name}?v={digest}",html)
    ids=re.findall(r' id="([^"]+)"',html)
    assert len(ids)==len(set(ids))
    write(index,html)
    print(status,done,"episodes",all_["calls"],"calls",pair,"fully paired scenes")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("--stage",choices=["running","paused"],default="running")
    args=p.parse_args()
    report(args.root,args.stage)

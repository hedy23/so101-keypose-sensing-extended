"""Paired comparisons from the frozen 50 x 5 episode table."""
from xml.sax.saxutils import escape
from export_study import ARMS, write_atomic


def label(a):
    return "A′" if a=="AP" else a


def draw(summary, dest):
    rows=summary["arms"]
    svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 455" width="1100" height="455" role="img">',
         '<title>SO-101 Keypose Sensing — Extended Benchmarks · 50개 장면의 방식별 평균 호출과 성공당 API 환산액</title>',
         '<rect width="1100" height="455" rx="20" fill="#102831"/>',
         '<g font-family="Pretendard,Malgun Gothic,Apple SD Gothic Neo,sans-serif">']
    def t(x,y,s,size=17,c="#f6fcfb",weight=500,anchor="start"):
        svg.append(f'<text x="{x}" y="{y}" fill="{c}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">{escape(s)}</text>')
    def rect(x,y,w,h,c,r=5):
        svg.append(f'<rect x="{x}" y="{y}" width="{w:.3f}" height="{h}" rx="{r}" fill="{c}"/>')
    mint,amber,dim="#72e6be","#ffca78","#bad0d5"
    t(38,44,"SO-101 Keypose Sensing — Extended Benchmarks",14,mint,700)
    t(1060,44,"GPT-6.3 Astra   ·   Ultra    /    250 episodes",15,dim,500,"end")
    t(38,86,"같은 50개 장면에서 다섯 방식의 호출 수와 성공당 환산액",27,weight=700)
    t(38,133,"방식",16,dim)
    t(126,133,"성공",16,dim)
    t(253,133,"장면당 호출 수",16,mint,700)
    t(594,133,"성공당 API 환산액",16,amber,700)
    t(1060,133,"캐시 비율",16,dim,500,"end")
    rect(38,149,1022,1,"#43616a",0)
    for i,a in enumerate(ARMS):
        v=rows[a]
        y=185+i*46
        t(39,y,label(a),23,weight=700)
        t(126,y,f"{v['successes']} / {v['episodes']}",18)
        for x,w,value,limit,c in ((253,202,v["avg_calls"],30,mint),(594,212,v["usd_per_success"],.5,amber)):
            rect(x,y-14,w,13,"#334c54")
            rect(x,y-14,w*value/limit,13,c)
        t(528,y,f"{v['avg_calls']:.1f}",18,mint,700,"end")
        t(912,y,f"${v['usd_per_success']:.3f}",18,amber,700,"end")
        t(1060,y,f"{v['cache_fraction']:.1%}",18,weight=600,anchor="end")
    rect(38,396,1022,1,"#43616a",0)
    t(38,430,"성공당 환산액은 실패를 포함한 전체 사용량에 표준 단가를 적용해 성공 수로 나눈 값이다. 실제 구독 결제액과 다르다.",15,dim)
    svg.append("</g></svg>")
    write_atomic(dest,("\n".join(svg)+"\n").encode())


def paired_text(episodes, summary, page, dest):
    by={(e["scene"],e["arm"]):e for e in episodes}
    scenes=sorted({e["scene"] for e in episodes})
    if len(scenes)!=50 or len(by)!=250:
        raise ValueError("Paired report requires exactly 50 complete scenes")
    draw(summary,dest)
    text=f"""[![장면별 평균 모델 호출 수와 성공당 API 환산액, 캐시 비율](docs/comparison.svg)]({page}#study)

[다섯 영상 동시 재생]({page}#compare) · [호출 횟수별 성공률]({page}#calls) · [전체 장비 보기]({page}#rig) · [판단별 기록 내려받기](docs/steps.csv)

## 같은 장면에서 동작을 묶으면 어떻게 달라질까?

A와 A′는 모든 센서를 자동으로 받는다. E와 F는 동작 뒤 확인할 센서를 고른다. A′와 F는 한 번에 최대 세 자세를 지시할 수 있다. C는 센서를 하나씩 별도로 요청한다. 동작을 묶을 수 있는 방식이 같은 장면에서 호출과 토큰을 얼마나 줄였는지 비교했다.

| 비교 | 호출 감소 / 동일 / 증가 | 총호출 변화 | 토큰 감소 / 동일 / 증가 | 총토큰 변화 |
|---|---:|---:|---:|---:|
"""
    for a,b in (("A","AP"),("E","F")):
        text+=f"| {label(a)} → {label(b)} "
        for key in ("calls","total_tokens"):
            diffs=[by[s,b][key]-by[s,a][key] for s in scenes]
            base=sum(by[s,a][key] for s in scenes)
            text+=f"| {sum(x<0 for x in diffs)} / {diffs.count(0)} / {sum(x>0 for x in diffs)} | {sum(diffs):+,} ({sum(diffs)/base:+.1%}) "
        text+="|\n"
    scene="test-battery-L1-0000"
    e,f=by[scene,"E"],by[scene,"F"]
    if e["calls"]>=19 and f["calls"]>=14 and e["steps"][18]["action"]["skill"]=="move" and e["steps"][19]["action"].get("gap_mm")==48 and len(f["steps"][14]["action"].get("keyposes",[]))==2:
        text+=f"""
### 배터리 01 · 내려놓고 손을 떼는 순간

E는 [18번째 호출]({page}?case={scene}-E&step=18#explore)에서 배터리를 트레이로 내렸다. 관측을 확인한 뒤 [19번째 호출]({page}?case={scene}-E&step=19#explore)에서 그리퍼를 48 mm까지 벌렸다. F는 [14번째 호출]({page}?case={scene}-F&step=14#explore)에서 두 자세를 한 번에 지시했다.

~~~mermaid
flowchart TD
    S["고온 배터리를 트레이 위로 옮김"] --> E["E · 18번째 판단에서 내리기"]
    S --> F["F · 14번째 판단에서 내리기와 열기 지시"]
    E --> O["촉각과 카메라 확인"]
    O --> G["E · 19번째 판단에서 48 mm 열기"]
    F --> H["내린 뒤 48 mm 열기"]
    G --> T["촉각과 카메라 확인"]
    H --> T
    style O fill:#ffedc9,stroke:#c38c32,color:#4a320b
    style F fill:#d7faee,stroke:#258965,color:#104236
~~~

두 방식 모두 성공했다. 장면 전체에서 E는 {e["calls"]}회 호출하고 {e["total_tokens"]:,}토큰을 썼다. F는 {f["calls"]}회 호출하고 {f["total_tokens"]:,}토큰을 썼다. 두 방식의 이전 동작도 달라서 전체 차이를 이 구간만으로 설명할 수는 없다.

"""
    return text

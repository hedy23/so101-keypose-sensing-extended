"""Read-only progress panel. Closing it leaves the workers running."""
import json,sys,time
from pathlib import Path
from tkinter import Tk, Label, Frame, Canvas, Checkbutton, BooleanVar
from scenes import TASKS, ARMS

root=Path(sys.argv[1]).resolve()
names=("배터리 선별","시험지 침지","가려진 캔","밸브 차단","플러그 체결음")
bg="#102333"; white="#ecf6fc"; dim="#a5bbc9"; green="#6af0c1"; gold="#ffcc7a"
app=Tk()
app.title("SO-101 Keypose Sensing — Extended Benchmarks")
app.configure(bg=bg)
app.resizable(False,False)
pin=BooleanVar(value=True)
app.attributes("-topmost",True)
def label(parent,txt,color=white,size=10,bold=False):
    v=Label(parent,text=txt,bg=bg,fg=color,font=("Malgun Gothic",size,"bold" if bold else "normal"),anchor="w")
    v.pack(fill="x")
    return v
main=Frame(app,bg=bg,padx=14,pady=11)
main.pack(fill="both",expand=True)
label(main,"SO-101     /     MUJOCO     •     GPT-6.3 ULTRA",green,9,True)
title=label(main,"본실험 준비 중",white,15,True)
summary=label(main,"실측 로그를 확인합니다",dim,9)
bar=Canvas(main,width=346,height=7,bg="#294657",highlightthickness=0)
bar.pack(fill="x",pady=(9,8))
label(main,"성공 / 완료    ·    각 칸 목표 10회",green,9,True)
grid=Frame(main,bg=bg)
grid.pack(fill="x",pady=(5,12))
cells={}
for i,k in enumerate(["head",*TASKS,"all"]):
    for j,a in enumerate(["name",*ARMS,"sum"]):
        txt=["과제","A","C","E","A′","F","전체"][j] if not i else ["","배터리","시험지","캔","밸브","플러그","합계"][i] if not j else "—"
        c=Label(grid,text=txt,bg="#1b384b" if i in (0,6) else ("#12293a" if i%2 else bg),
                fg=green if i==6 else dim if not i else white,anchor="center",
                font=("Malgun Gothic",9,"bold" if not i or not j or i==6 else "normal"),
                width=7 if j in (0,6) else 5,pady=4)
        grid.columnconfigure(j,weight=1)
        c.grid(row=i,column=j,sticky="ew")
        cells[k,a]=c
label(main,"현재 실험    ·    진행 중인 호출은 위 표에서 제외",green,9,True)
rows=[label(main,"대기 중",white,9) for _ in names]
quota=label(main,"",green,10,True)
extra=label(main,"",dim,9)
check=Checkbutton(main,text="항상 위에 표시",variable=pin,bg=bg,fg=dim,activebackground=bg,activeforeground=white,
    selectcolor=bg,command=lambda:app.attributes("-topmost",pin.get()),highlightthickness=0,font=("Malgun Gothic",9))
check.pack(anchor="w")
cache={}
def read(p):
    try:
        stamp=p.stat().st_mtime_ns
        if p in cache and cache[p][0]==stamp:return cache[p][1]
        data=json.loads(p.read_bytes())
        cache[p]=(stamp,data)
        return data
    except (OSError,ValueError):return {}
def refresh():
    total=success=calls=inp=hit=out=0
    windows=[]; stopped=(root/"STOP.json").exists()
    error=False
    tally={(k,a):[0,0] for k in (*TASKS,"all") for a in (*ARMS,"sum")}
    for k,name,one in zip(TASKS,names,rows):
        p=read(root/f"progress-{k}.json")
        w=read(root/f"weekly-{k}.json")
        if w:windows.append((w["checked"],w["remaining"]))
        results=[read(x.parent/"result.json") for x in root.glob(f"test-{k}-*/*/diagnostics.json")]
        for r in results:
            if r.get("outcome") not in ("success","failed","timeout"):continue
            for key in ((k,r["condition"]),(k,"sum"),("all",r["condition"]),("all","sum")):
                tally[key][0]+=int(r["outcome"]=="success")
                tally[key][1]+=1
        done=sum(r.get("outcome") in ("success","failed","timeout") for r in results)
        wins=sum(r.get("outcome")=="success" for r in results)
        total+=done;success+=wins
        receipts=[read(x) for x in (root/".receipts").glob(f"test-{k}-*/*/*.json")]
        uses=[r["reply"]["usage"] for r in receipts if r]
        for u in uses:
            inp+=u["input_tokens"];hit+=u["cached_input_tokens"];out+=u["output_tokens"]
        calls+=len(uses)
        stage=p.get("stage")
        active=stage=="running"
        warn=stage in ("paused","needs_chatgpt_login") or (active and w and time.time()-w["checked"]>900)
        arm=p.get("arm","").replace("AP","A′")
        err=root.parent/f"v2-{k}.err"
        if err.exists() and err.stat().st_size:warn=True
        error=error or bool(warn)
        status=("완료" if done==50 else "저장 후 정지" if stopped else "점검 필요" if warn else
                f'{arm}  ·  {w.get("call","–")}번째 판단' if active else "대기 중")
        one.config(text=f"{name}    {status}   ·   누적 {len(uses)}회 호출",fg=gold if warn or stopped else white)
    for key,(w,n) in tally.items():
        cells[key].config(text=f"{w}/{n}" if n else "—",fg=gold if w<n else green if key[0]=="all" else white)
    title.config(text=f"{total} / 250 완료    ·    성공 {success}회")
    summary.config(text=f"모델 호출 {calls:,}회   ·   누적 {inp+out:,} 토큰")
    bar.delete("all");bar.create_rectangle(0,0,bar.winfo_width()*total/250,8,fill=green,width=0)
    left=f"{max(windows)[1]:g}%" if windows else "조회 중"
    ratio=f"{100*hit/inp:.1f}%" if inp else "–"
    quota.config(text=f"\n주간 잔여 {left}    캐시 입력 {ratio}",fg=gold if stopped else green)
    state="정지" if stopped else "점검" if error else "종료" if total==250 else "갱신"
    extra.config(text=time.strftime("%H:%M:%S")+f" {state}    ·    잔여 40% 이하 자동 정지")
    app.after(4000,refresh)
refresh()
app.update_idletasks()
width=max(384,app.winfo_reqwidth())
height=app.winfo_reqheight()
app.geometry(f"{width}x{height}+{max(0,app.winfo_screenwidth()-width-22)}+{max(0,min(56,app.winfo_screenheight()-height-90))}")
app.mainloop()

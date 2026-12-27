"""Read-only progress panel. Closing it leaves the workers running."""
import json,sys,time
from pathlib import Path
from tkinter import Tk, Label, Frame, Canvas, Checkbutton, BooleanVar
from scenes import TASKS

root=Path(sys.argv[1]).resolve()
names=("배터리 선별","시험지 침지","가려진 캔","밸브 차단","플러그 체결음")
bg="#102333"; white="#ecf6fc"; dim="#a5bbc9"; green="#6af0c1"; gold="#ffcc7a"
app=Tk()
app.title("SO-101  ·  MuJoCo")
app.configure(bg=bg)
app.resizable(False,False)
pin=BooleanVar(value=True)
app.attributes("-topmost",True)
def label(parent,txt,color=white,size=10,bold=False):
    v=Label(parent,text=txt,bg=bg,fg=color,font=("Malgun Gothic",size,"bold" if bold else "normal"),anchor="w")
    v.pack(fill="x")
    return v
main=Frame(app,bg=bg,padx=18,pady=14)
main.pack(fill="both",expand=True)
label(main,"SO-101     /     MUJOCO     •     GPT-6.3 ULTRA",green,9,True)
title=label(main,"본실험 준비 중",white,15,True)
summary=label(main,"실측 로그를 확인합니다",dim,9)
bar=Canvas(main,width=325,height=7,bg="#294657",highlightthickness=0)
bar.pack(fill="x",pady=(9,8))
rows=[]
for name in names:
    f=Frame(main,bg=bg)
    f.pack(fill="x",pady=(7,0))
    rows.append((label(f,name,white,11,True),label(f,"대기 중",dim,9)))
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
    for k,name,(one,two) in zip(TASKS,names,rows):
        p=read(root/f"progress-{k}.json")
        w=read(root/f"weekly-{k}.json")
        if w:windows.append((w["checked"],w["remaining"]))
        results=[read(x) for x in root.glob(f"test-{k}-*/*/result.json")]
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
        one.config(text=f"{name}    {done}/50    {status}",fg=gold if warn or stopped else white)
        two.config(text=f"성공 {wins}회    모델 호출 {len(uses)}회    장면 {p.get('scene','').split('-')[-1] or '–'}")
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
width=max(370,app.winfo_reqwidth())
app.geometry(f"{width}x{app.winfo_reqheight()}+{max(0,app.winfo_screenwidth()-width-22)}+56")
app.mainloop()

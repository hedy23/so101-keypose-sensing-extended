"""Privileged controls for evaluating mechanics only. Excluded from all policy scores."""
import sys,json,tempfile
from pathlib import Path
from setup_env import setup
from scenes import Scene,TASKS,LEVEL

def exercise(sc,negative=False,offset=0.,wrong_lock=False,skip_audio=False):
    from adapt import open_case
    import numpy as np
    with tempfile.TemporaryDirectory() as wd:
        b,book=open_case(sc,Path(wd),"E")
        try:
            book.greeting()
            def step(k,**kw):return book.step({"skill":k,**kw})
            def move(x,y,z,t=0,r=-87.2):return step("move",xyz_m=[float(x),float(y),z],tilt_deg=t,roll_deg=r)
            def grip(v):return step("set_grip",gap_mm=v)
            touches=[]
            def check_contact():
                p=b.packet(("touch_left","touch_right"))
                loads=[round(float(np.asarray(p[n]["xyz_N"])[:,2].sum()),4) for n in ("touch_left","touch_right")]
                touches.append(loads)
            def report():
                ans=step("finish")
                print(json.dumps(dict(case=sc.uid,negative=negative,offset_mm=1000*offset,**ans,metrics=b.metrics(),pad_loads_N=touches),default=float),flush=True)
            if sc.kind in ("battery","plug"):
                plug=sc.kind=="plug"
                slot=sc.spec()["hot_slot"]
                if negative and not offset and not wrong_lock and not skip_audio:slot=3-slot
                x,y,_=b.data.body(f"canister_{slot}").xpos.copy()
                X,Y,_=b.data.body("socket" if plug else "receiving_tray").xpos.copy()
                X-=offset
                move(x,y,.080,-20)
                move(x,y,.032 if plug else .018,-5)
                grip(22)
                check_contact()
                move(x,y,.066,-12)
                move(X,Y,.066,-12)
                move(X,Y,(.052 if offset else .036) if plug else .025)
                if plug and (not negative or wrong_lock):
                    from latch_audio import count_clicks
                    obs=step("listen")["sensors"]["audio"]
                    n=count_clicks(obs["image"])
                    if n not in (1,2):raise RuntimeError(f"Unexpected clicks in recorded packet: {n}")
                    if (n==1)^wrong_lock:
                        grip(15)
                        check_contact()
                grip(52)
                move(X,Y,.084,-30 if offset>.05 else -22)
            elif sc.kind=="valve":
                hot=sc.spec()["hot_slot"]
                slot=3-hot if negative else hot
                x,y,_=b.data.body(f"valve_{slot}").xpos.copy()
                X,Y,_=b.data.body("latch").xpos.copy()
                angle=sc.spec()["angle"]-87.2+5
                move(x,y,.085,-26)
                move(x,y,.044)
                grip(16)
                check_contact()
                move(x,y,.044,0,angle)
                grip(48)
                move(x,y,.085,-26,angle)
                move(X,Y,.087,-26)
                move(X,Y,.046)
                grip(30)
                check_contact()
                grip(50)
            elif sc.kind=="view":
                x,y,_=b.data.body(b.mission.warm_body).xpos.copy()
                move(x,y,.076,-16)
                move(x,y,.024,-6)
                grip(19 if negative else 30.5)
                check_contact()
                move(x,y,.054,-7)
                move(.205,-.076,.054,-7)
                move(.205,-.076,.028,0)
                grip(58)
                move(.205,-.076,.077,-18)
            else:
                move(.190,.046,.025,-4)
                grip(15)
                check_contact()
                move(.190,.046,.062,-11)
                move(.174,-.057,.063,-13)
                if negative:
                    step("sense_heat",at_s=12)
                else:
                    step("sense_heat",at_s=12,roi_at_least_C=34)
                if sc.spec()["hot"] or negative:
                    move(.204,-.029,.063,-13)
                    move(.204,-.029,.021,-4)
                    for _ in range(3):step("feel_contact")
                    move(.204,-.029,.063,-13)
            report()
        finally:b.camera.close()

if __name__=="__main__":
    setup(sys.argv[1])
    for task in sys.argv[2:] or TASKS:
        if task not in TASKS:raise ValueError(task)
        level=LEVEL[task]
        for i in range(2):exercise(Scene(task,level,i))
        exercise(Scene(task,level,0),negative=True)
        if task=="window":exercise(Scene(task,level,1),negative=True)
        if task=="plug":
            exercise(Scene(task,level,0),negative=True,offset=.014)
            exercise(Scene(task,level,1),negative=True,offset=.055)
            for j in range(2):
                exercise(Scene(task,level,j),negative=True,wrong_lock=True)
                exercise(Scene(task,level,j),negative=True,skip_audio=True)

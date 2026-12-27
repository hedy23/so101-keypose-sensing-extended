"""Benchmark adapter. No access to the model or the original experiment logs."""
from pathlib import Path
import numpy as np
from PIL import Image
import run_astra_study as base
from pilot_console import Bench as Original
from skillbook import Skillbook
from lab_tasks import ThermalWindow
from pilot import terminal_grade

def key_for(scene):
    if scene.kind=="window":
        return base.ThermalKey(scene.seed,"late_hot" if scene.spec()["hot"] else "late_near")
    return base.EpisodeKey(scene.seed,"thermal_only","open","can" if scene.kind=="view" else "fixture")

GOALS={
    "battery":("두 배터리 모형 중 뜨거운 쪽만 양쪽 패드로 잡아 10 mm 이상 들어 올려 줘. "
               "그 배터리를 트레이 안에 세우고 손을 떼 줘. 다른 배터리는 5 mm 넘게 들면 안 돼."),
    "window":("12초까지 컵 표면이 34 °C 이상이 될 때만 시험지를 처음 담가 줘. "
              "첫 침지 순간의 실제 수온이 34 °C 이상이어야 해. 연속 0.5초 이상 유지한 다음 양쪽 패드로 잡은 채 꺼내 줘. "
              "끝까지 34 °C에 도달하지 않으면 12초까지 마른 채로 두고 완료해 줘."),
    "view":("뜨거운 캔만 양쪽 패드로 잡고 바닥에서 12 mm 이상 띄운 채 0.10초 이상 유지한 뒤 트레이에 세워 줘. "
            "어느 캔도 찌그러뜨리면 안 돼. 완료 시 중심 오차는 수평으로 10 mm 이하여야 해. 외부 RGB의 검은 부분은 가려진 영역이야."),
    "valve":("두 주황색 밸브 중 뜨거운 쪽만 양쪽 패드로 잡아 위에서 봤을 때 반시계로 50도 돌려 닫아 줘. "
             "양면을 잡은 채 끝까지 돌린 뒤 놓고, 청록색 스위치의 양쪽 버튼을 각각 2 mm 이상 동시에 "
             "0.15초간 누른 다음 놓아 줘. 다른 밸브를 5도 넘게 돌리거나 먼저 확인하면 실패야."),
    "plug":("두 플러그 중 뜨거운 플러그만 양쪽 패드로 잡아 10 mm 이상 들어 올린 다음 청록색 소켓 안에 "
            "아래쪽 핀을 12 mm 이상 끼워 줘. 핀이 바닥에 닿고 곧게 선 채로 손을 뗀 뒤 0.25초 이상 안정적으로 유지해야 해. "
            "다른 플러그는 5 mm 넘게 들면 안 돼. 삽입 뒤 잡은 채로 0.15~1.49초 사이의 소리 관측을 받은 다음에만 추가 압착 또는 해제를 해 줘. "
            "한 번이면 수동 잠금이니 양쪽 패드 각각 2.5 N 이상으로 0.10초 이상 더 조이고 놓아 줘. "
            "두 번이면 자동 잠금이니 추가로 조이지 말고 놓아 줘. 자동 잠금에서 같은 힘을 0.10초 이상 가하면 실패야.")
}
FIXTURES={
    "battery":("배터리 몸체는 30 × 26 × 44 mm이며 두 단자가 위에 있다. 중심 높이는 약 14.4 mm이다. "
                "트레이 중심은 (0.205, -0.076) m, 바닥 윗면 높이는 -3.63 mm이다. 온도는 색으로 표시되지 않는다."),
    "window":("시험지 손잡이 초기 중심은 (0.190, 0.046, 0.0386) m 부근이다. 손잡이 폭은 18 mm이고 시험지 끝은 중심 아래 약 33 mm에 있다. "
              "컵 중심은 (0.204, -0.029) m, 수면 높이는 약 6.8 mm이다. 가열될 경우 34 °C 이상인 구간이 10초간 지속된다."),
    "valve":("손잡이 42 × 20 mm, 중심 높이 44 mm. 확인 버튼 외폭 40 mm, 중심 높이 46 mm. "
             "방사 방향 손잡이는 수직 자세에서 roll_deg=-87.2에 맞고, 롤 증가가 반시계 회전이다."),
    "plug":("노란 몸체는 30 × 26 × 40 mm이며 그 아래로 16 × 10 mm 직사각형 핀이 15 mm 나와 있다. "
            "윗줄은 핀의 긴 방향이다. 소켓 구멍은 24 × 18 mm, 윗면 높이는 11.37 mm, 소켓 깊이는 15 mm이다. "
            "몸체와 소켓의 긴 방향은 각각 로봇 기준점 (0.0388, 0) m에서 뻗어 나가는 방향이다. "
            "listen은 최근 1.5초의 소리 그림이다. 왼쪽부터 오른쪽으로 시간, 아래에서 위로 0~24 kHz이다. "
            "체결음 한 번은 6 kHz와 9 kHz 대역에 동시에 나타나는 짧은 밝은 신호다. 두 번이면 간격은 0.12초다.")
}

class TimedStrip(ThermalWindow):
    def __init__(self,model,settings,seed):
        super().__init__(model,"late_hot" if settings["hot"] else "late_near",seed)
        self.s=settings
    def celsius(self,t):
        # For the hot branch the true surface crosses 34 C at t0 and t0+width.
        # 0.6 s linear ramps have slopes +/-20 degrees C/s.
        t0=self.s["start_s"]
        end=t0+self.s["duration_s"]
        return max(26.,min(38. if self.s["hot"] else 32.,34.+20*(t-t0),34.+20*(end-t)))
    def grade(self,data):
        if self.first_wet_s is not None:
            if self.first_wet_s > 12. or self.celsius(self.first_wet_s) < 34.:
                return False,"first_entry_not_hot_or_late"
        ok,reason=super().grade(data)
        return ok,("hot_entry_continuous_dip_and_raise" if ok and self.first_wet_s is not None else reason)

class CanGrade:
    def __init__(self,b):
        self.b=b
        self.target=b.model.body(b.mission.warm_body).id
        self.pads={b.model.geom(t+"_skin").id for t in ("left","right")}
        self.roots=b.model.body_rootid[b.model.geom_bodyid]
        self.start=b.data.xpos[self.target,2]
        self.max_lift=self.streak=self.best=0.
    def update(self,data):
        height=data.xpos[self.target,2]-self.start
        self.max_lift=max(self.max_lift,height)
        pads=set()
        for c in data.contact:
            if c.dist>0:continue
            i,j=int(c.geom1),int(c.geom2)
            if j in self.pads:i,j=j,i
            if i in self.pads and self.roots[j]==self.target:pads.add(i)
        self.streak=self.streak+self.b.model.opt.timestep if height>=.012 and pads==self.pads else 0.
        self.best=max(self.best,self.streak)
    def grade(self,data):
        ok,reason=terminal_grade(self.b.model,data,self.b.mission)
        if not ok:return ok,reason
        if self.best<.10-1.e-9:return False,"missing_bilateral_lift"
        a=data.xpos[self.target,:2]
        t=data.geom("tray_base").xpos[:2]
        if np.linalg.norm(a-t)>.010+1.e-9:return False,"off_center"
        return True,reason

class Variant(Original):
    def __init__(self,scene,key,folder,*a,**kw):
        self.scene=scene
        self.ready=False
        super().__init__(key,folder,*a,**kw)

    def advance(self,steps):
        if not self.ready:
            self.ready=True
            sc=self.scene
            if sc.kind=="window":
                self.lab=TimedStrip(self.model,sc.spec(),sc.seed)
                self.lab.configure_thermal(self.heat)
            else:self.lab=CanGrade(self)
        super().advance(steps)

    def packet(self,channels):
        out=super().packet(channels)
        if self.scene.kind=="view":
            for name in self.scene.spec()["masked"]:
                if name not in out:continue
                fn=Path(out[name]["image"])
                with Image.open(fn) as src:im=src.copy()
                w,h=im.size
                x0,x1=(.05,.49) if name=="rgb_left" else (.51,.95)
                im.paste((0,0,0),(round(w*x0),round(h*.32),round(w*x1),round(h*.97)))
                im.save(fn)
        return out

    def metrics(self):
        f=self.lab
        if isinstance(f,TimedStrip):
            return dict(first_entry_s=f.first_wet_s,first_entry_C=None if f.first_wet_s is None else f.celsius(f.first_wet_s),
                        longest_dip_s=f.longest_dip_s,crossing_s=f.first_crossing_s)
        return dict(lift_mm=1000*f.max_lift,bilateral_lift_s=f.best)

class Book(Skillbook):
    def greeting(self):
        g=super().greeting()
        k=self.bench.scene.kind
        g["goal"]=GOALS[k]
        g.pop("indicator_legend",None)
        g.pop("handling_rule",None)
        if k in FIXTURES:
            g["fixture"]=(g.get("fixture","")+" "+FIXTURES[k]).strip()
        return g

def open_case(scene,folder,arm):
    if scene.kind in ("battery","plug"):
        from parts import PartBench
        b=PartBench(scene,folder)
        return b,Book(b,arm)
    if scene.kind=="valve":
        from valve import ValveBench
        b=ValveBench(scene,folder)
        return b,Book(b,arm)
    key=key_for(scene)
    task=getattr(key,"task",None)
    b=Variant(scene,key,folder,task=task,thermal_profile=getattr(key,"thermal_profile",getattr(key,"fixture_profile",None)))
    return b,Book(b,arm,task,"event",task=="thermal_window")

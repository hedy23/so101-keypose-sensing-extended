"""New task inspired by SelectiveAttention and Meta-World. SI units. No imported third-party tasks."""
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
import mujoco as mj
import pilot
from pilot_console import Bench
from sensors import CameraRig,ThermalCamera,AudioMic
from can_shell import CanShell
from kinematics import set_jaw_gap,solve_ik

def build(sc):
    cfg=sc.spec()
    env=Path(pilot.__file__).parent
    xml=ET.parse(env/"so101.xml").getroot()
    xml.find("compiler").set("meshdir",str((env/"meshes").resolve()))
    world=xml.find("worldbody")
    world.extend(ET.parse(env/"rig.xml").find("worldbody"))
    rng=np.random.default_rng([sc.seed,373])
    for i,x0 in enumerate((.177,.248),1):
        x=x0+rng.uniform(-.002,.002)
        y=.041+rng.uniform(-.003,.003)
        yaw=np.arctan2(y,x-.0388353)
        torque=rng.uniform(.009,.018)
        world.extend(ET.fromstring(f"""<parts>
          <geom name="plinth_{i}" type="cylinder" pos="{x} {y} .005" size=".026 .012" rgba=".20 .30 .34 1" contype="1" conaffinity="4"/>
          <body name="valve_{i}" pos="{x} {y} .044" euler="0 0 {yaw}">
            <joint name="turn_{i}" axis="0 0 1" type="hinge" limited="true" range="-.02 {np.deg2rad(cfg['angle'])}" frictionloss="{torque}" damping=".018" armature=".0001"/>
            <geom name="shaft_{i}" type="cylinder" size=".006 .010" pos="0 0 -.018" rgba=".3 .34 .36 1" contype="2" conaffinity="4" mass=".015"/>
            <geom name="handle_{i}" type="box" size=".021 .010 .013" rgba=".79 .36 .12 1" friction=".95 .003 .0002" contype="2" conaffinity="4" mass=".050"/>
            <geom name="line_{i}" type="box" size=".015 .0018 .0002" pos="0 0 .0131" rgba=".95 .93 .8 1" mass="0" contype="0" conaffinity="0"/>
          </body></parts>"""))
    y=-.068
    x=.187
    yaw=np.arctan2(y,x-.0388353)
    node=ET.SubElement(world,"body",name="latch",pos=f"{x} {y} 0",euler=f"0 0 {yaw}")
    ET.SubElement(node,"geom",type="cylinder",pos="0 0 .023",size=".010 .030",rgba=".20 .25 .29 1",contype="1",conaffinity="4")
    for j in (-1,1):
        node.append(ET.fromstring(f"""<body name="tab_{j}" pos="0 {j*.016} .046">
           <joint name="press_{j}" type="slide" axis="0 {-j} 0" limited="true" range="0 .006" damping="2" stiffness="440"/>
           <geom name="confirm_{j}" type="box" size=".009 .004 .009" mass=".015" rgba=".16 .8 .71 1" contype="2" conaffinity="4"/>
        </body>"""))
    model=mj.MjModel.from_xml_string(ET.tostring(xml,encoding="unicode"))
    data=mj.MjData(model)
    data.qpos[:5]=np.radians([0,-47,38,69,-83])
    data.qpos[:5]=data.ctrl[:5]=solve_ik(model,data,[.179,-.043,.096],-31)
    set_jaw_gap(model,data,50.)
    data.qpos[5:7]=data.ctrl[5:7]
    mj.mj_forward(model,data)
    return model,data

class ValveTest:
    def __init__(self,b,sc):
        self.model=m=b.model
        cfg=sc.spec()
        self.angle=cfg["angle"]
        i=cfg["hot_slot"]
        self.q=[m.joint(f"turn_{k}").qposadr[0] for k in (i,3-i)]
        self.buttons=[m.joint(f"press_{k}").qposadr[0] for k in (-1,1)]
        self.pads={m.geom(side+"_skin").id for side in ("left","right")}
        self.handle=m.geom(f"handle_{i}").id
        self.links={m.geom(f"confirm_{j}").id for j in (-1,1)}
        self.grasp=False
        self.rotated=False
        self.confirmed=False
        self.error=None
        self.hold=0.
        self.max_hold=0.
        self.peak=0.
        self.current=0.
        self.moved_other=0.
        self.pressing=False
    def update(self,d):
        ids=set()
        switches=set()
        for c in d.contact:
            if c.dist>0:continue
            i,j=int(c.geom1),int(c.geom2)
            if j in self.pads:i,j=j,i
            if i in self.pads and j==self.handle:ids.add(i)
            if i in self.pads and j in self.links:switches.add(j)
        self.current,other=map(float,np.degrees(d.qpos[self.q]))
        self.peak=max(self.current,self.peak)
        self.moved_other=max(self.moved_other,abs(other))
        if self.moved_other>5:self.error=self.error or "wrong_valve"
        if ids==self.pads and self.current<self.angle*.6:self.grasp=True
        if self.grasp and ids==self.pads and self.current>=self.angle-4:self.rotated=True
        self.pressing=bool(switches)
        if min(d.qpos[self.buttons])>=.002 and switches==self.links:
            if not self.rotated:self.error=self.error or "confirmed_before_turn"
            self.hold+=self.model.opt.timestep
            self.max_hold=max(self.max_hold,self.hold)
            if self.hold>=.15-1.e-9:self.confirmed=True
        else:self.hold=0.
    def grade(self,d):
        if self.error:return False,self.error
        if not self.grasp:return False,"missing_bilateral_grasp"
        if not self.rotated or self.current<self.angle-6:return False,"turn_incomplete"
        if not self.confirmed:return False,"confirm_incomplete"
        if self.pressing or max(d.qpos[self.buttons])>.0005:return False,"still_pressed"
        return True,"closed_and_confirmed"

class ValveBench(Bench):
    def __init__(self,sc,folder):
        self.scene,self.folder=sc,folder
        self.model,self.data=build(sc)
        self.lab=ValveTest(self,sc)
        self.shell=CanShell(self.model)
        self.camera=CameraRig(self.model)
        seed1,seed2=map(int,np.random.SeedSequence(sc.seed).generate_state(2))
        self.heat=ThermalCamera(self.model,seed=seed1)
        hot=sc.spec()["hot_slot"]
        for i in (1,2):
            for p in ("line","handle","shaft"):
                g=self.model.geom(f"{p}_{i}").id
                self.heat.surface_K[g]=273.15+(37.5 if i==hot else 23.)
                self.heat.emissivity[g]=.95
                self.heat.radiance[g]=.95*self.heat.surface_K[g]**4+.05*self.heat.room
        self.mic=AudioMic(self.model,seed2)
        self.hz=round(1/self.model.opt.timestep)
        self.ring=np.zeros((round(.25*self.hz),self.mic.count),dtype=np.float32)
        self.steps=self.seq=0
        self.operator_samples=self.last_thermal=self.thermal_t=None
        self.advance(len(self.ring))
    def metrics(self):
        f=self.lab
        return dict(bilateral=f.grasp,turn_peak_deg=f.peak,turn_final_deg=f.current,
                    other_deg=f.moved_other,hold_s=f.max_hold,violation=f.error,
                    passed_stages=int(f.grasp)+int(f.rotated)+int(f.confirmed and f.rotated)+int(f.grade(self.data)[0]))

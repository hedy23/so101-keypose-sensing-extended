"""Two thermal selection tasks with rigid parts. No flexible cable dynamics."""
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
import mujoco as mj
import pilot
from pilot_console import Bench
from sensors import ThermalCamera,CameraRig,AudioMic,read_taxels
from latch_audio import LatchMic
from can_shell import CanShell
from kinematics import solve_ik,set_jaw_gap

FLOOR=-.00763
def angle(x,y):
    return np.arctan2(y,x-.0388353)

def make_scene(sc):
    plug=sc.kind=="plug"
    env=Path(pilot.__file__).parent
    xml=ET.parse(env/"so101.xml").getroot()
    xml.find("compiler").set("meshdir",str((env/"meshes").resolve()))
    world=xml.find("worldbody")
    world.extend(ET.parse(env/"rig.xml").find("worldbody"))
    rng=np.random.default_rng([sc.seed,315])
    if plug:
        x,y=np.array([.205,-.076])+rng.uniform(-.003,.003,2)
        # Four solid lips, 24 x 18 mm opening, floor at -3.63 mm, rim at 11.37 mm.
        socket=ET.SubElement(world,"body",name="socket",pos=f"{x} {y} {FLOOR}",euler=f"0 0 {angle(x,y)}")
        def fixed(name,pos,size,color):
            ET.SubElement(socket,"geom",name=name,type="box",pos=pos,size=size,
                          rgba=color,contype="1",conaffinity="14")
        fixed("socket_floor","0 0 .002",".027 .024 .002",".08 .15 .2 1")
        for i in (-1,1):
            fixed(f"rim_x{i}",f"{i*.0195} 0 .0115",".0075 .024 .0075",".05 .58 .56 1")
            fixed(f"rim_y{i}",f"0 {i*.0165} .0115",".012 .0075 .0075",".08 .72 .69 1")
    else:
        world.append(ET.parse(env/"warm_scene.xml").find("worldbody/body[@name='receiving_tray']"))
    for j,x0 in enumerate((.181,.243),1):
        x,y=np.array([x0,.040])+rng.uniform(-.0025,.0025,2)
        z=FLOOR+(.035 if plug else .022)
        body=ET.SubElement(world,"body",name=f"canister_{j}",pos=f"{x} {y} {z}",euler=f"0 0 {angle(x,y)}")
        ET.SubElement(body,"freejoint")
        def box(name,pos,size,color,mass=0):
            ET.SubElement(body,"geom",type="box",name=f"{name}_{j}",size=size,pos=pos,rgba=color,
                    mass=str(mass),contype="2" if mass else "0",conaffinity="15" if mass else "0",
                    friction=".92 .003 .0002")
        if plug:
            box("wall","0 0 0",".015 .013 .020",".81 .65 .30 1",.024)
            box("stem","0 0 -.0275",".008 .005 .0075",".22 .29 .34 1",.005)
            box("stripe","0 0 .0201",".012 .0015 .0002",".94 .94 .82 1")
        else:
            box("wall","0 0 0",".015 .013 .022",".13 .32 .45 1",.031)
            box("lid","0 0 .0221",".015 .013 .0002",".18 .21 .25 1")
            for sign in (-1,1):
                box(f"terminal{sign}",f"{.007*sign} 0 .023",".0028 .003 .001",".88 .74 .36 1")
                box(f"band{sign}",f"{.007*sign} 0 .000",".001 .01305 .022",".12 .58 .63 1")
    m=mj.MjModel.from_xml_string(ET.tostring(xml,encoding="unicode"))
    d=mj.MjData(m)
    d.qpos[:5]=np.radians([0,-47,38,69,-83])
    d.qpos[:5]=d.ctrl[:5]=solve_ik(m,d,[.179,-.043,.096],-31)
    set_jaw_gap(m,d,50.)
    d.qpos[5:7]=d.ctrl[5:7]
    mj.mj_forward(m,d)
    return m,d

class Grader:
    def __init__(self,b):
        self.b=b
        m,d=b.model,b.data
        self.plug=b.scene.kind=="plug"
        hot=b.mission.warm_index
        self.target=m.body(b.mission.warm_body).id
        self.other=m.body(f"canister_{3-hot}").id
        self.start=d.xpos[[self.target,self.other]].copy()
        self.pads={m.geom(k+"_skin").id for k in ("left","right")}
        self.grip={m.geom(f"wall_{hot}").id}
        self.roots=m.body_rootid[m.geom_bodyid]
        self.raised=self.other_lift=self.max_lift=self.dwell=self.best_dwell=0.
        self.depth=self.error_mm=self.yaw=0.
        self.held=False
        if self.plug:
            self.socket=m.body("socket").id
            self.stem=m.geom(f"stem_{hot}").id
            self.floor=m.geom("socket_floor").id
            self.grip.add(self.stem)
            self.half=m.geom_size[self.stem].copy()
            self.goal=b.scene.spec()
            self.insert_s=None
            self.squeeze=self.best_squeeze=self.peak=0.
            self.latched=False
            self.overpressed=False
            self.heard_s=None
            self.premature_unlock=False
            self.squeeze_after_audio=0.
            self.dof=int(m.body_dofadr[self.target])
    def update(self,d):
        pads=set()
        base=False
        for c in d.contact:
            if c.dist>0:continue
            a,g=int(c.geom1),int(c.geom2)
            if g in self.pads:a,g=g,a
            if a in self.pads and g in self.grip:pads.add(a)
            if self.plug and (a==self.floor and g==self.stem or g==self.floor and a==self.stem):
                base=True
        lift=d.xpos[self.target,2]-self.start[0,2]
        self.max_lift=max(self.max_lift,lift)
        self.other_lift=max(self.other_lift,d.xpos[self.other,2]-self.start[1,2])
        self.held=bool(pads)
        if pads==self.pads:self.raised=max(self.raised,lift)
        if not self.plug:return
        R=d.xmat[self.socket].reshape(3,3).T
        p=R@(d.geom_xpos[self.stem]-d.xpos[self.socket])
        rot=R@d.geom_xmat[self.stem].reshape(3,3)
        ext=np.abs(rot)@self.half
        below_rim=1000*(.019-(p[2]-ext[2]))
        self.error_mm=1000*np.linalg.norm(p[:2])
        self.yaw=float(np.degrees(np.arctan2(rot[1,0],rot[0,0])))
        inside=np.all(np.abs(p[:2])+ext[:2] <= np.array([.012,.009])+.0001)
        self.depth=max(0.,below_rim) if inside else 0.
        inserted=inside and self.depth>=self.goal["depth_mm"] and rot[2,2]>=np.cos(np.radians(8))
        if inserted and self.raised>=.010 and self.insert_s is None and pads==self.pads:
            self.insert_s=float(d.time)
            self.latched=not self.goal["manual_lock"]
            self.heard_s=None
            self.squeeze_after_audio=0.
        if self.insert_s is not None:
            if not self.held and self.heard_s is None:
                self.premature_unlock=True
            if not inserted and self.depth<5.:
                self.latched=False
                self.insert_s=None
                self.squeeze=0.
            elif inserted and pads==self.pads:
                force=float(min(read_taxels(self.b.model,d)[:,:,2].sum(axis=1)))
                self.peak=max(self.peak,force)
                self.squeeze=self.squeeze+self.b.model.opt.timestep if force>=2.5 else 0.
                self.squeeze_after_audio=(self.squeeze_after_audio+self.b.model.opt.timestep
                    if self.heard_s is not None and force>=2.5 else 0.)
                self.best_squeeze=max(self.best_squeeze,self.squeeze)
                if self.squeeze>=.10-1.e-9:
                    if not self.goal["manual_lock"]:self.overpressed=True
                    elif self.squeeze_after_audio>=.10-1.e-9:self.latched=True
                    else:self.premature_unlock=True
            else:self.squeeze=self.squeeze_after_audio=0.
        stable=(not self.held and base and inside and self.depth>=self.goal["depth_mm"] and
                rot[2,2]>=np.cos(np.radians(8)) and np.linalg.norm(d.qvel[self.dof:self.dof+3])<.01
                and np.linalg.norm(d.qvel[self.dof+3:self.dof+6])<.2)
        self.dwell=(self.dwell+self.b.model.opt.timestep) if stable else 0.
        self.best_dwell=max(self.best_dwell,self.dwell)
    def grade(self,d):
        if self.other_lift>.005:return False,"lifted_other"
        if self.raised<.010:return False,"missing_bilateral_lift"
        if not self.plug:return pilot.terminal_grade(self.b.model,d,self.b.mission)
        if self.held:return False,"still_held"
        if self.depth<self.goal["depth_mm"]:return False,"insertion_too_shallow"
        if self.dwell+1e-9<self.goal["dwell_s"]:return False,"not_seated_and_stable"
        if self.heard_s is None or self.premature_unlock:return False,"no_audio_before_lock_or_release"
        if self.overpressed:return False,"auto_latch_overpressed"
        if not self.latched:return False,"manual_latch_unlocked"
        return True,"seated_and_released"

class PartBench(Bench):
    def __init__(self,sc,folder):
        self.scene,self.folder=sc,folder
        self.model,self.data=make_scene(sc)
        self.mission=pilot.Mission(sc.spec()["hot_slot"],37.5,22.)
        self.lab=Grader(self)
        self.shell=CanShell(self.model)
        self.camera=CameraRig(self.model)
        seed1,seed2=map(int,np.random.SeedSequence(sc.seed).generate_state(2))
        self.heat=ThermalCamera(self.model,seed=seed1,surface_overrides=self.mission.surface_overrides)
        self.mic=LatchMic(self.model,seed2,self.lab) if self.lab.plug else AudioMic(self.model,seed2)
        self.hz=round(1/self.model.opt.timestep)
        self.ring=np.zeros((round(.25*self.hz),self.mic.count),dtype=np.float32)
        self.steps=self.seq=0
        self.operator_samples=self.last_thermal=self.thermal_t=None
        self.advance(len(self.ring))
    def packet(self,channels):
        out=super().packet(channels)
        if self.lab.plug and "audio" in out:
            self.mic.render(out["audio"]["image"])
            out["audio"]["span_s"]=1.5
            # Both branches require the same listening window. No click labels enter the prompt.
            g=self.lab
            if (g.insert_s is not None and g.heard_s is None and g.held
                and .15 <= self.data.time-g.insert_s <= 1.49):
                g.heard_s=float(self.data.time)
        return out
    def metrics(self):
        g=self.lab
        out=dict(lift_mm=1000*g.max_lift,bilateral_lift_mm=1000*g.raised,other_lift_mm=1000*g.other_lift)
        if g.plug:
            out.update(manual_lock=g.goal["manual_lock"],insert_s=g.insert_s,
                       audio_received_s=g.heard_s,click_count=self.mic.played,squeeze_s=g.best_squeeze,latched=g.latched,
                       peak_squeeze_N=g.peak,
                       depth_below_rim_mm=g.depth,center_error_mm=g.error_mm,yaw_error_deg=g.yaw,
                       seated_s=g.dwell,longest_seated_s=g.best_dwell)
        return out

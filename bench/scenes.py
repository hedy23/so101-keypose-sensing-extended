"""One predeclared difficulty per task. Never put the manifest in the agent prompt."""
from dataclasses import dataclass, asdict
import random, json, argparse

ARMS=("A","C","E","AP","F")
LEVEL={"battery":1,"window":1,"view":2,"valve":3,"plug":4}
TASKS=tuple(LEVEL)
LABEL={1:"easy",2:"medium",3:"upper_medium",4:"hard"}
BASE={"battery":"battery","window":"thermal_window","view":"can_transfer","valve":"valve","plug":"plug"}

@dataclass(frozen=True)
class Scene:
    kind: str
    level: int
    index: int
    split: str="dev"

    def __post_init__(self):
        if self.kind not in LEVEL or self.split not in ("dev","test"):
            raise ValueError("Unknown task or split")
        if self.level!=LEVEL[self.kind] or not 0<=self.index<10000:
            raise ValueError("Use the assigned level and a valid index")

    @property
    def uid(self):
        return f"{self.split}-{self.kind}-L{self.level}-{self.index:04d}"

    @property
    def seed(self):
        # Reserve disjoint blocks per task and split. Dry and hot share the same rig/noise seed.
        start=721000000 if self.split=="dev" else 821000000
        idx=self.index//2 if self.kind in ("window","plug") else self.index
        return start+100000*TASKS.index(self.kind)+idx

    @property
    def bit(self):
        pair=self.seed if self.kind=="window" else self.seed-self.index%2
        return (self.index%2)^random.Random(pair+20823).randrange(2)

    @property
    def order(self):
        offset=(self.index+TASKS.index(self.kind))%5
        order=ARMS if (self.index//5)%2==0 else ARMS[::-1]
        return order[offset:]+order[:offset]

    def spec(self):
        if self.kind=="window":
            # Start early, retain a long plateau, and keep the entire event within 12 seconds.
            return dict(hot=bool(self.bit),duration_s=10.,
                        start_s=round(random.Random(self.seed+13).uniform(1.,1.65),3))
        if self.kind=="view":
            # Alternate camera blocks independently of the random hot target.
            return dict(masked=[("rgb_left","rgb_right")[self.index%2]],center_mm=10)
        s={"hot_slot":1+self.bit}
        if self.kind=="valve":s["angle"]=50
        if self.kind=="plug":
            # Same hot side, geometry, sensor noise and visual state in each audio twin.
            s.update(hot_slot=1+(self.index//2+random.Random(self.seed-self.index//2+381).randrange(2))%2,
                     manual_lock=bool((self.index%2)^random.Random(self.seed+1).randrange(2)),
                     depth_mm=12.,dwell_s=.25)
        return s

    def manifest(self):
        return dict(**asdict(self),uid=self.uid,difficulty=LABEL[self.level],seed=self.seed,
                    settings=self.spec(),order=self.order)

def schedule(split="dev",n=2):
    if not 2<=n<=10000 or n%2:
        raise ValueError("Use a positive even count for paired scenes")
    cases=[Scene(k,LEVEL[k],i,split) for i in range(n) for k in TASKS]
    random.Random(727 if split=="dev" else 307).shuffle(cases)
    return cases

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--split",choices=("dev","test"),default="dev")
    ap.add_argument("--count",type=int,default=2)
    args=ap.parse_args()
    for scene in schedule(args.split,args.count):print(json.dumps(scene.manifest()))

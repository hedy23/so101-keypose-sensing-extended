"""Offline invariants, accounting tests. No dependency on the MuJoCo runtime."""
import unittest
from collections import Counter
from scenes import Scene, schedule, ARMS, TASKS, LEVEL
from summarize import measure

class Design(unittest.TestCase):
    def test_model_profile(self):
        from types import SimpleNamespace
        from model_profile import configure, MODEL, EFFORT
        for arm in ARMS:
            agent=SimpleNamespace(command=["codex","exec","-m",MODEL,"-c",'model_reasoning_effort="xhigh"',
                                           "--output-schema",arm+".json"])
            self.assertEqual(configure(agent),{"model":"gpt-6.3-astra","effort":"ultra"})
            self.assertEqual(agent.command[agent.command.index("--effort")+1],EFFORT)
            self.assertNotIn('model_reasoning_effort="xhigh"',agent.command)
            self.assertIn(arm+".json",agent.command)
            with self.assertRaises(ValueError):configure(agent)
        with self.assertRaises(ValueError):
            configure(SimpleNamespace(command=["codex","exec","-m","gpt-6.2-astra","-c",'model_reasoning_effort="high"']))

    def test_split_and_order(self):
        a,b=schedule("dev",10),schedule("test",10)
        self.assertFalse({s.seed for s in a}&{s.seed for s in b})
        self.assertEqual(len(b),50)
        self.assertEqual(len({s.uid for s in b}),50)
        self.assertEqual(Counter(s.level for s in b),Counter({1:20,2:10,3:10,4:10}))
        for kind in TASKS:
            block=[s for s in b if s.kind==kind]
            self.assertEqual(len(block),10)
            for i in range(5):
                self.assertEqual(Counter(s.order[i] for s in block),Counter({k:2 for k in ARMS}))
            if kind in ("valve","battery"):
                self.assertEqual(sum(s.spec()["hot_slot"]==1 for s in block),5)
            if kind=="plug":
                for j in range(0,10,2):
                    a,b=[Scene(kind,4,i,"test") for i in (j,j+1)]
                    self.assertEqual(a.seed,b.seed)
                    self.assertEqual(a.spec()["hot_slot"],b.spec()["hot_slot"])
                    self.assertNotEqual(a.spec()["manual_lock"],b.spec()["manual_lock"])
            if kind=="window":
                for j in range(0,10,2):
                    twins=[Scene(kind,LEVEL[kind],i,"test") for i in (j,j+1)]
                    self.assertEqual({s.spec()["hot"] for s in twins},{False,True})
                    self.assertEqual(len({s.seed for s in twins}),1)
                    self.assertEqual(len({s.spec()["start_s"] for s in twins}),1)
                    self.assertLess(twins[0].spec()["start_s"]+10,12)
    def test_dev(self):
        self.assertEqual(len(schedule())*len(ARMS),50)
        with self.assertRaises(ValueError):schedule(n=3)
        with self.assertRaises(ValueError):Scene("battery",2,0)
        self.assertEqual([LEVEL[k] for k in TASKS],[1,1,2,3,4])
    def test_usage(self):
        d={"signs":{"schema":"example"}}
        r={"outcome":"success","reason":"ok"}
        def call(n,cache):
            return dict(usage=dict(input_tokens=n,cached_input_tokens=cache,output_tokens=8),
                        result={"sensors":{"touch_left":{},"touch_right":{}}},wall_s=.2)
        pair=[call(100,0),call(300,150)]
        records=[(d,r,pair,{})]
        result=measure(records,True)
        self.assertEqual(result["usage"]["cache_fraction"],.375)
        self.assertEqual(result["usage"]["after_first_call_fraction"],.5)
        self.assertEqual(result["usage"]["total_tokens"],416)
        self.assertEqual(result["sensor_packets"]["touch"],2)
        self.assertIsNone(measure(records,False)["policy"])
        pair[1]["usage"]=None
        self.assertIsNone(measure(records,True)["usage"])

if __name__=="__main__":unittest.main()

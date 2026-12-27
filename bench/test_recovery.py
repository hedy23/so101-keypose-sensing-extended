"""Accounting for command rejection, without changing the simulator's outcome."""
import unittest
from export_study import live_step, stats, hint_followup, equivalent


def episode(success, errors):
    steps=[live_step(0,{}, {},None,None)]
    for i, err in enumerate(errors,1):
        call=dict(action={"skill":"look_left"},wall_s=1,block_turn=i,
                  usage=dict(input_tokens=12,cached_input_tokens=4,output_tokens=2))
        if err=="format":
            call["failure"]="invalid_action_format"
        steps.append(live_step(i,{"error":err if err!="format" else None},call,None,None))
    return dict(steps=steps,success=success,elapsed_s=2,simulation_s=1)


class Recovery(unittest.TestCase):
    def test_usd_equivalent(self):
        paid=equivalent(dict(input_tokens=1000000,cached_input_tokens=500000,output_tokens=100000))
        self.assertEqual(paid["usd_equivalent"],8.2)
        self.assertEqual(paid["usd_without_cache"],12)
        r=stats([episode(True,[None]),episode(False,[None])])
        self.assertEqual(r["usd_per_success"],r["usd_equivalent"])
        self.assertEqual(r["usd_per_episode"],.0001456)
        self.assertIsNone(stats([episode(False,[None])])["usd_per_success"])
    def test_hint_followup(self):
        call={"action":{"keyposes":[{"xyz_m":[1,2,3],"roll_deg":30}]},
              "result":{"error":"Same XYZ/roll is reachable at tilt_deg=-20. Arm stationary."}}
        self.assertFalse(hint_followup(call,None)["next_tilt_match"])
        pose={"xyz_m":[1,2,3],"tilt_deg":-20,"roll_deg":30}
        self.assertTrue(hint_followup(call,{"action":pose})["next_pose_match"])
        self.assertFalse(hint_followup(call,{"action":dict(pose,roll_deg=0)})["next_pose_match"])
        self.assertFalse(hint_followup(call,{"action":{"keyposes":[{},pose]}})["next_tilt_match"])
        call["action"]["keyposes"][0].pop("roll_deg")
        self.assertTrue(hint_followup(call,{"action":dict(pose,roll_deg=-87.2)})["next_pose_match"])

    def test_partition_and_rates(self):
        hint="Same XYZ/roll is reachable at tilt_deg=5. Arm stationary."
        r=stats([episode(True,[None]),episode(True,[hint,hint,None]),
                 episode(False,["format"]),episode(False,[None])])
        self.assertEqual((r["episodes"],r["calls"],r["error_episodes"],r["error_calls"],r["tilt_hint_calls"]),(4,6,2,3,2))
        self.assertEqual((r["successes"],r["clean_successes"],r["recovered_successes"]),(2,1,1))
        self.assertEqual((r["success_rate"],r["clean_success_rate"],r["recovered_success_rate"],r["recovery_rate"]),(.5,.25,.25,.5))
        self.assertEqual(r["total_tokens"],6*14)

    def test_missing_denominators(self):
        self.assertIsNone(stats([])["clean_success_rate"])
        self.assertIsNone(stats([episode(True,[None])])["recovery_rate"])

    def test_restored_counts_once(self):
        paused=dict(episode(True,[None,None]),restored_calls=1,elapsed_s=999)
        r=stats([paused,episode(False,[None])])
        self.assertEqual((r["episodes"],r["resumed_episodes"],r["restored_calls"]),(2,1,1))
        self.assertEqual((r["wall_s"],r["elapsed_s"],r["total_tokens"]),(3,1001,42))
        self.assertEqual((r["median_uninterrupted_model_s"],r["median_uninterrupted_elapsed_s"]),(1,2))
        sleeping=dict(episode(False,[None]),standby_overlap=True,elapsed_s=600)
        both=stats([paused,sleeping])
        self.assertEqual((both["resumed_episodes"],both["interrupted_episodes"]),(1,2))
        self.assertIsNone(both["median_uninterrupted_model_s"])

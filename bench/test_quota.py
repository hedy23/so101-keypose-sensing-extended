"""No network, subscription, or model requests."""
from unittest import TestCase,main
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from campaign import Checkpoint,read
from scenes import schedule
import quota
from session_policy import incremental
import json,time

def window(used,minutes=10080):
    return dict(windowDurationMins=minutes,usedPercent=used,resetsAt=time.time()+2000)

class Safeguards(TestCase):
    @patch("quota.time.sleep")
    def test_transient_read_only(self,sleep):
        with patch("quota._read_once",side_effect=[quota.Hold("usage_read_error"),40,55]) as fetch:
            with self.assertRaisesRegex(quota.Hold,"weekly_floor"):
                quota.check(quota.read())
            self.assertEqual(fetch.call_count,2)
        with patch("quota._read_once",side_effect=quota.Hold("usage_read_incomplete")) as fetch:
            with self.assertRaises(quota.Hold):quota.read()
            self.assertEqual(fetch.call_count,5)
        with patch("quota._read_once",side_effect=quota.Hold("usage_blocked")) as fetch:
            with self.assertRaises(quota.Hold):quota.read()
            self.assertEqual(fetch.call_count,1)

    def test_select_weekly(self):
        self.assertEqual(quota.remaining({"rateLimitsByLimitId":{"codex":{"primary":window(98,300),"secondary":window(59)}}}),41)
        self.assertEqual(quota.remaining({"rateLimits":{"primary":window(60)}}),40)
        for bad in [None,-1,105,True,float("nan")]:
            with self.assertRaises(quota.Hold):quota.remaining({"rateLimits":{"primary":window(bad)}})
        for x in [{},{"rateLimits":{"primary":window(4,300)}},{"rateLimits":{"primary":dict(window(10),resetsAt=2)}}]:
            with self.assertRaises(quota.Hold):quota.remaining(x)
        self.assertEqual(quota.check(41),41)
        for left in [0,39,40]:
            with self.assertRaises(quota.Hold):quota.check(left)

    def test_no_next_request(self):
        for value in (39,40,quota.Hold("unknown")):
            with TemporaryDirectory() as d,patch("quota.read",side_effect=[value]) as query:
                p=Path(d)
                (p/"policy.txt").write_text("policy")
                driver=SimpleNamespace(decide=lambda *a:self.fail("model invoked"))
                Checkpoint(p).bind(driver,p,schedule()[0],"F",SimpleNamespace(schema_sha256="test"))
                for _ in range(2):
                    with self.assertRaises(quota.Hold):driver.decide("observation",[])
                self.assertTrue((p/"STOP.json").is_file())
                self.assertEqual(query.call_count,1)

    def test_delta(self):
        payload={"earlier_public_turns":[{"attachment":1}],"latest_observation":{"sensors":[{"attachment":2},{"attachment":3}]}}
        text,images=incremental(json.dumps(payload),["old","heat","audio"])
        self.assertEqual(images,["heat","audio"])
        self.assertEqual(json.loads(text),{"latest_observation":{"sensors":[{"attachment":1},{"attachment":2}]}})

if __name__=="__main__":main()

"""Temporary, offline tests only. No Codex, network or live episode writes."""
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace
from campaign import Checkpoint, read
from scenes import schedule

def fake_reply():
    usage={"input_tokens":50,"cached_input_tokens":20,"output_tokens":2}
    return dict(action={"skill":"finish"},usage=usage,receipt={"usage":usage,"type":"turn.completed"})

class Resume(unittest.TestCase):
    def setUp(self):
        mock=patch("quota.read",return_value=90)
        mock.start()
        self.addCleanup(mock.stop)
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)
        (self.folder/"policy.txt").write_text("test")
        self.scene=schedule("test",10)[0]
        self.ck=Checkpoint(self.folder)
        self.actions=[]
    def new(self,arm="F",reply=None):
        def remote(prompt,images):
            self.actions.append((arm,prompt))
            return fake_reply() if reply is None else reply
        driver=SimpleNamespace(decide=remote)
        self.ck.bind(driver,self.folder,self.scene,arm,SimpleNamespace(schema_sha256="s"))
        return driver
    def test_restore(self):
        before=self.new().decide("same",[])
        after=self.new().decide("same",[])
        self.assertTrue(after.pop("restored_from_checkpoint"))
        self.assertEqual(before,after)
        self.assertEqual(len(self.actions),1)
        self.new("AP").decide("same",[])
        self.assertEqual(len(self.actions),2)
        with self.assertRaises(ValueError):self.new().decide("other",[])
        self.assertEqual(len(self.actions),2)
    def test_image_change(self):
        img=self.folder/"frame.png"
        img.write_bytes(b"one")
        self.new().decide("same",[img])
        img.write_bytes(b"two")
        with self.assertRaises(ValueError):self.new().decide("same",[img])
    def test_restored_order(self):
        action={"skill":"execute_sequence","keyposes":[{"xyz_m":[1,2,3],"tilt_deg":0}]}
        raw='{"skill":"execute_sequence","keyposes":[{"xyz_m":[1,2,3],"tilt_deg":0,"gap_mm":null}]}'
        self.new(reply=dict(fake_reply(),action=action,response=raw)).decide("same",[])
        after=self.new().decide("same",[])["action"]
        self.assertEqual(repr(after),repr(action))
    def test_transport(self):
        first=self.new(reply={"failure":"decision_wall_timeout"}).decide("same",[])
        self.assertEqual(first["failure"],"transport_timeout")
        self.new().decide("same",[])
        self.assertEqual(len(self.actions),2)
    def test_no_receipt(self):
        with self.assertRaises(RuntimeError):self.new(reply={"action":{"skill":"finish"}}).decide("same",[])
        self.assertFalse((self.folder/".receipts").exists())
    def test_prefix(self):
        self.new().decide("same",[])
        (self.folder/"policy.txt").write_text("different")
        with self.assertRaises(RuntimeError):self.new().decide("same",[])

if __name__=="__main__":unittest.main()

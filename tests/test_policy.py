import json
import os
import tempfile
import unittest
import tomllib
from pathlib import Path
from unittest.mock import patch
from studio.cli import approve, validate, execute, current, save, load, POLICY, ROOT

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/"run.json"
        self.state = {"brief":"Sistema ficticio","history":[],"attempts":[]}
        save(self.path,self.state)

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_approval(self):
        with self.assertRaises(ValueError):
            execute(self.path,self.state,"demo")

    def test_approval_consumed_and_stage_progresses(self):
        approve(self.state,"demo","Facundo")
        self.assertIn("SIMULACIÓN",execute(self.path,self.state,"demo"))
        self.assertEqual(current(load(self.path))["id"],"requirements")
        with self.assertRaises(ValueError):
            execute(self.path,self.state,"demo")

    def test_changed_brief_invalidates_grant(self):
        approve(self.state,"demo","Facundo")
        self.state["brief"]="Otro proyecto"
        with self.assertRaises(ValueError):
            validate(self.state,"demo")

    def test_demo_never_authorizes_live(self):
        approve(self.state,"demo","Facundo")
        with self.assertRaises(ValueError):
            validate(self.state,"live","test",True)

    def test_cost_flag_and_model_required(self):
        approve(self.state,"live","Facundo","test")
        for model,flag in [("test",False),("other",True)]:
            with self.assertRaises(ValueError):
                validate(self.state,"live",model,flag)
        validate(self.state,"live","test",True)

    def test_no_api_key_blocks(self):
        approve(self.state,"live","Facundo","test")
        with patch.dict(os.environ,{"OPENAI_API_KEY":""}):
            with self.assertRaises(ValueError):
                execute(self.path,self.state,"live","test",True)

    def test_failed_live_attempt_consumes_grant(self):
        async def fail(*args):
            raise RuntimeError("fake network failure")
        approve(self.state,"live","Facundo","test")
        with patch.dict(os.environ,{"OPENAI_API_KEY":"fake"}):
            with self.assertRaises(RuntimeError):
                execute(self.path,self.state,"live","test",True,runner=fail)
        self.assertNotIn("approval",load(self.path))
        self.assertEqual(len(load(self.path)["attempts"]),1)
        self.assertEqual(load(self.path)["history"],[])

    def test_demo_completes_without_deployment(self):
        for _ in POLICY["stages"]:
            approve(self.state,"demo","Facundo")
            execute(self.path,self.state,"demo")
        self.assertIsNone(current(self.state))
        with self.assertRaises(ValueError):
            approve(self.state,"demo","Facundo")

    def test_five_custom_agents_and_network_disabled(self):
        project = ROOT.parent
        config = tomllib.loads((project/".codex/config.toml").read_text())
        self.assertEqual(config["sandbox_mode"],"workspace-write")
        self.assertFalse(config["sandbox_workspace_write"]["network_access"])
        agents = [tomllib.loads(f.read_text()) for f in (project/".codex/agents").glob("*.toml")]
        self.assertEqual({a["name"] for a in agents},set(POLICY["roles"]))
        for a in agents:
            self.assertTrue(a["developer_instructions"])
        self.assertFalse(list((project/".github/workflows").glob("*.yml")))

if __name__=="__main__":
    unittest.main()

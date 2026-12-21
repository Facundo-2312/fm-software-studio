import json
import os
import subprocess
import sys
import tempfile
import unittest
import tomllib
from pathlib import Path
from unittest.mock import patch
from studio.cli import approve, validate, execute, current, new_state, qa_result, POLICY, ROOT
from studio.store import Store

PASSWORD = "frase ficticia para test"
PASS = json.dumps({"verdict":"pass","findings":[],"evidence":"Evidencia ficticia revisada"})
CRITICAL = json.dumps({"verdict":"pass","findings":[{"severity":"critical","description":"Fallo ficticio"}],"evidence":"Prueba ficticia"})

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/"run.sqlite3"
        self.store = Store(self.path)
        self.store.init(new_state("Sistema ficticio","demo","Facundo",PASSWORD))

    def tearDown(self):
        self.tmp.cleanup()

    def live(self):
        store = Store(Path(self.tmp.name)/"live.sqlite3")
        store.init(new_state("Sistema ficticio","live","Facundo",PASSWORD))
        return store

    def test_no_approval(self):
        with self.assertRaises(ValueError):
            execute(self.store,"demo")

    def test_approval_consumed_and_stage_progresses(self):
        approve(self.store,"demo",PASSWORD)
        self.assertIn("SIMULACIÓN",execute(self.store,"demo"))
        self.assertEqual(current(self.store.read())["id"],"requirements")
        with self.assertRaises(ValueError):
            execute(self.store,"demo")

    def test_changed_brief_invalidates_grant(self):
        approve(self.store,"demo",PASSWORD)
        with self.store.transaction() as state:
            state["brief"]="Otro proyecto"
        with self.assertRaises(ValueError):
            execute(self.store,"demo")

    def test_modes_immutable_both_directions(self):
        live = self.live()
        for store,wrong in [(self.store,"live"),(live,"demo")]:
            with self.assertRaisesRegex(ValueError,"Modalidad"):
                approve(store,wrong,PASSWORD,"test" if wrong=="live" else None)
            with self.assertRaisesRegex(ValueError,"Modalidad"):
                execute(store,wrong)

    def test_mode_immutable_after_demo_stage(self):
        approve(self.store,"demo",PASSWORD)
        execute(self.store,"demo")
        with self.assertRaises(ValueError):
            approve(self.store,"live",PASSWORD,"test")

    def test_cost_flag_and_model_required(self):
        live = self.live()
        approve(live,"live",PASSWORD,"test")
        for model,flag in [("test",False),("other",True)]:
            with self.assertRaises(ValueError):
                validate(live.read(),"live",model,flag)
        validate(live.read(),"live","test",True)

    def test_no_api_key_blocks(self):
        live = self.live()
        approve(live,"live",PASSWORD,"test")
        with patch.dict(os.environ,{"OPENAI_API_KEY":""}):
            with self.assertRaises(ValueError):
                execute(live,"live","test",True)
        self.assertIn("approval",live.read())

    def test_failed_live_attempt_consumes_grant(self):
        async def fail(*args):
            raise RuntimeError("fake network failure")
        live = self.live()
        approve(live,"live",PASSWORD,"test")
        with patch.dict(os.environ,{"OPENAI_API_KEY":"fake"}):
            with self.assertRaises(RuntimeError):
                execute(live,"live","test",True,runner=fail)
        state=live.read()
        self.assertNotIn("approval",state)
        self.assertEqual(state["attempts"][0]["status"],"failed")
        self.assertEqual(state["history"],[])
        self.assertIsNone(state["inflight"])

    def test_demo_completes_without_deployment(self):
        with patch("studio.cli.sdk_run",side_effect=AssertionError("SDK no permitido")):
            for _ in POLICY["stages"]:
                approve(self.store,"demo",PASSWORD)
                execute(self.store,"demo")
        state=self.store.read()
        self.assertIsNone(current(state))
        self.assertEqual([h["stage"] for h in state["history"]],[s["id"] for s in POLICY["stages"]])
        self.assertEqual(state["history"][4]["qa_report"]["verdict"],"simulated")
        with self.assertRaises(ValueError):
            approve(self.store,"demo",PASSWORD)

    def test_identity_requires_secret_and_cannot_replace_name(self):
        with self.assertRaisesRegex(ValueError,"Autenticación"):
            approve(self.store,"demo","identidad arbitraria")
        self.assertNotIn("approval",self.store.read())
        approve(self.store,"demo",PASSWORD)
        self.assertEqual(self.store.read()["approval"]["person"],"Facundo")

    def test_secret_not_stored_in_plain_text(self):
        self.assertNotIn(PASSWORD,self.path.read_bytes().decode("utf-8",errors="ignore"))
        owner = self.store.read()["owner"]
        self.assertEqual(len(owner["verifier"]),64)
        self.assertNotEqual(owner["verifier"],PASSWORD)

    def test_invalid_init_and_no_overwrite(self):
        for brief, mode, person, pw in [("","demo","Facu",PASSWORD),("a"*12001,"demo","Facu",PASSWORD),
                ("ok","unknown","Facu",PASSWORD),("ok","demo","",PASSWORD),("ok","demo","Facu","short")]:
            with self.assertRaises(ValueError):
                new_state(brief,mode,person,pw)
        with self.assertRaises(FileExistsError):
            self.store.init(new_state("nuevo","demo","otro",PASSWORD))
        self.assertEqual(self.store.read()["brief"],"Sistema ficticio")

    def test_cross_process_only_one_can_consume(self):
        approve(self.store,"demo",PASSWORD)
        cmd=[sys.executable,"-m","studio.cli","--state",str(self.path),"run"]
        env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1"}
        p1=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,cwd=ROOT.parent)
        p2=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,cwd=ROOT.parent)
        p1.communicate(timeout=15)
        p2.communicate(timeout=15)
        self.assertEqual(sorted([p1.returncode,p2.returncode]),[0,1])
        state=self.store.read()
        self.assertEqual(len(state["attempts"]),1)
        self.assertEqual(len(state["history"]),1)

    def test_inflight_disallows_new_approval_and_execution(self):
        approve(self.store,"demo",PASSWORD)
        with self.store.transaction() as state:
            state["inflight"]="claim-persisted"
        with self.assertRaises(ValueError):
            approve(self.store,"demo",PASSWORD)
        with self.assertRaises(ValueError):
            execute(self.store,"demo")

    def test_qa_fail_closed(self):
        blocked=json.dumps({"verdict":"blocked","findings":[],"evidence":"Test fallido"})
        high=json.dumps({"verdict":"pass","findings":[{"severity":"high","description":"Fallo"}],"evidence":"Test"})
        for output in ["QA: bloqueado", "{}", blocked, high, CRITICAL,
                       json.dumps({"verdict":"pass","findings":[],"evidence":""}),
                       json.dumps({"verdict":"pass","findings":[{"severity":"unknown","description":"x"}],"evidence":"test"})]:
            with self.subTest(output=output):
                with self.assertRaises(ValueError):
                    qa_result(output,"live")
        self.assertEqual(qa_result(PASS,"live")["verdict"],"pass")

    def test_qa_blocks_real_stage_and_requires_new_human_approval(self):
        live=self.live()
        async def safe_runner(snapshot,model):
            self.assertEqual(set(snapshot),{"brief","history"})
            return "Propuesta ficticia"
        async def blocked_runner(*args):
            return CRITICAL
        async def pass_runner(*args):
            return PASS
        with patch.dict(os.environ,{"OPENAI_API_KEY":"fake"}):
            for _ in range(4):
                approve(live,"live",PASSWORD,"test")
                execute(live,"live","test",True,runner=safe_runner)
            approve(live,"live",PASSWORD,"test")
            with self.assertRaisesRegex(ValueError,"QA bloqueado"):
                execute(live,"live","test",True,runner=blocked_runner)
            state=live.read()
            self.assertEqual(current(state)["id"],"review")
            self.assertEqual(state["attempts"][-1]["status"],"blocked")
            self.assertIn("critical",state["attempts"][-1]["qa_output"])
            self.assertNotIn("approval",state)
            with self.assertRaises(ValueError):
                execute(live,"live","test",True,runner=pass_runner)
            approve(live,"live",PASSWORD,"test")
            execute(live,"live","test",True,runner=pass_runner)
            self.assertEqual(current(live.read())["id"],"release_plan")
            with self.assertRaises(ValueError):
                execute(live,"live","test",True,runner=safe_runner)

    @unittest.skipUnless(os.name=="posix","POSIX file permissions")
    def test_private_state_permissions(self):
        self.assertEqual(self.path.stat().st_mode & 0o777,0o600)
        self.path.chmod(0o644)
        with self.assertRaisesRegex(ValueError,"privados"):
            self.store.read()

    def test_five_custom_agents_and_network_disabled(self):
        project=ROOT.parent
        config=tomllib.loads((project/".codex/config.toml").read_text())
        self.assertEqual(config["sandbox_mode"],"workspace-write")
        self.assertFalse(config["sandbox_workspace_write"]["network_access"])
        agents=[tomllib.loads(f.read_text()) for f in (project/".codex/agents").glob("*.toml")]
        self.assertEqual({a["name"] for a in agents},set(POLICY["roles"]))
        for a in agents:
            self.assertTrue(a["developer_instructions"])
        self.assertFalse(list((project/".github/workflows").glob("*.yml")))

if __name__=="__main__":
    unittest.main()

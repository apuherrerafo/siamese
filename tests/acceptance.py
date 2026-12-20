"""Pruebas de aceptación externas. Ejecutar desde la raíz de la distribución."""
from pathlib import Path
import json, sys, subprocess, os, unittest
sys.path.insert(0,str(Path.cwd()))
from tests import test_flow as fixture
class Audit(unittest.TestCase):
    def start(self,mode="siamese",limit=3):
        d=fixture.Demo()
        d.setUp()
        self.addCleanup(d.doCleanups)
        d.limit_reviews(limit)
        key=d.pin(mode)
        d.run_test(key)
        return d,key
    def pending(self,category,action):
        d,k=self.start()
        d.cli("note",k,"Hallazgo determinante", "--author","QA","--category",category,
              "--evidence","Referencia sintética 1","--next","Informar")
        route=json.loads(d.cli("check",k))["route"]["action"]
        result=d.cli("reserve",k,"--role","perspective","--author","A","--model","sim",
                     "--question","¿Continuar?","--next","Leer",code=2 if route==action else 0)
        self.assertEqual((route,bool(result)),(action,False))
    def test_missing_evidence_stops_spending(self):
        self.pending("pending","collect_evidence")
    def test_reproduced_failure_stops_spending(self):
        self.pending("reproduced","resolve_failure")
    def test_unanswered_cannot_open_extra_round(self):
        d,k=self.start("profundo",6)
        for name in ("A","B","J"):
            slot=d.book(k,name,"judge" if name=="J" else "perspective")["slot"]
            d.answer(k,slot,name,name,"unanswered" if name=="J" else "blind")
        self.assertEqual(json.loads(d.cli("check",k))["report"]["independence"],"incomplete")
        d.book(k,"A","perspective","--new-evidence","Nueva observación local",code=2)
    def test_launch_fail_keeps_original_clean(self):
        d,k=self.start("focused",1)
        work=d.book(k,"A")["workspace"]
        r=subprocess.run([sys.executable,"-B","-c",
            "from pathlib import Path\nfor i in range(3): Path(str(i)).write_text('test')\nraise SystemExit(7)"],
            cwd=work)
        self.assertEqual(r.returncode,7)
        self.assertEqual(len(list(Path(work).iterdir())),3)
        self.assertEqual(d.git("status","--porcelain"),"")
        self.assertFalse(json.loads(d.cli("check",k))["report"]["budget"]["remaining"])
        d.close(k,code=2)
    def test_risk_and_missing_differ_in_handoff(self):
        d,k=self.start("check",0)
        for kind in ("pending","risk","reproduced"):
            d.cli("note",k,"Caso "+kind,"--category",kind,"--author","manual","--evidence","ref-"+kind,"--next","decidir")
        d.close(k,code=2)
        d.cli("close",k,"insufficient","Evidencia incompleta","--next","Informar")
        result=json.loads(d.cli("handoff",k))
        self.assertEqual(result["verdict"],"insufficient")
        self.assertEqual(result["required_checks"]["status"],"passed")
        for kind in ("pending","risk","reproduced"):
            self.assertEqual(result["report"]["findings"][kind][0]["evidence"],"ref-"+kind)
    def test_judge_exposed_even_different_model(self):
        d,k=self.start()
        for name in ("A","B","J"):
            slot=d.book(k,name,"judge" if name=="J" else "perspective")["slot"]
            d.cli("note",k,"Nota","--source","agent","--author",name,"--slot",slot,
                  "--model","modelo-"+name,"--session",name,"--inputs","guía e informes" if name=="J" else "guía",
                  "--exposure","informed" if name=="J" else "blind","--evidence","caso","--impact","prueba","--next","fin")
        summary=json.loads(d.cli("check",k))["report"]
        self.assertFalse(summary["repeated_model"])
        self.assertEqual(summary["independence"],"shared_context")
        d.close(k,code=2)
    def test_one_reservation_per_slot_and_key(self):
        d,k=self.start("focused",1)
        slot=d.book(k,"A")["slot"]
        second,key2=self.start("focused",1)
        second.book(key2,"A")
        second.answer(key2,slot,"A","A",code=2)
        d.answer(k,slot,"A","A")
        d.answer(k,slot,"A","A",code=2)
        d.close(k)
        self.assertEqual(json.loads(d.cli("handoff",k))["report"]["budget"]["reserved"],1)
if __name__=="__main__": unittest.main(verbosity=2)

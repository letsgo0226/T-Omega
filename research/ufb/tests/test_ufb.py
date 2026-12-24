import pathlib,sys,unittest,tempfile,random,itertools,concurrent.futures,subprocess
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
from routes import *
from ledger import *
from mock_adapter import normalize_mock
class Graph(unittest.TestCase):
    def test_public_graph(self):
        g=actual_graph();x=evidence_route("BINANCE_SETTLED","PAYPAL_TW_BALANCE",g["edges"])
        self.assertEqual(x["status"],"NO_VERIFIED_PATH");self.assertEqual(len(x["candidates"]),4);self.assertFalse(x["live_execution"])
    def test_one_unknown_blocks(self):
        for k in FIELDS:
            d={x:"verified" for x in FIELDS};d.update(id="e",source="A",target="B");d[k]="unknown"
            self.assertEqual(evidence_route("A","B",[d])["verified"],[])
    def test_documented_not_verified(self):
        d={x:"verified" for x in FIELDS};d.update(id="e",source="A",target="B",support="documented")
        self.assertEqual(evidence_route("A","B",[d])["status"],"NO_VERIFIED_PATH")
    def test_synthetic_pareto(self):
        e=[Edge("fast","A","C",40,1,1,5,4),Edge("cheap","A","C",10,1,1,20,1),Edge("blocked","A","C",0,1,1,0,0,False),Edge("bad","A","C",100,1,1,30,5)]
        r=search(e,"A","C",1000);self.assertEqual({tuple(x["edges"]) for x in r["pareto"]},{("fast",),("cheap",)})
    def test_no_path(self):
        self.assertEqual(search([Edge("e","A","B",0,1,1,1,1,False)],"A","B",100)["routes"],[])
    def test_independent_enumeration(self):
        rng=random.Random(1317)
        nodes="ABCD"
        for _ in range(120):
            es=[]
            for a,b in itertools.permutations(nodes,2):
                if rng.randrange(2):es.append(Edge(a+b,a,b,rng.randrange(0,12),rng.randrange(1,4),rng.randrange(1,4),rng.randrange(10),rng.randrange(10),bool(rng.randrange(2))))
            got=search(es,"A","D",100,max_hops=3)
            by={e.id:e for e in es};want=[]
            for k in range(1,4):
                for route in itertools.permutations(es,k):
                    if route[0].src!="A" or route[-1].dst!="D" or any(not e.eligible for e in route):continue
                    if any(x.dst!=y.src for x,y in zip(route,route[1:])):continue
                    if len({"A"}|{e.dst for e in route})!=k+1:continue
                    v=100
                    for e in route:
                        v=(v-e.fee)*e.num//e.den
                        if v<=0:break
                    if v>0:want.append((tuple(e.id for e in route),v,sum(e.minutes for e in route),sum(e.risk for e in route)))
            actual=[(tuple(x["edges"]),x["amount"],x["minutes"],x["risk"]) for x in got["routes"]]
            self.assertEqual(sorted(actual),sorted(want))
            frontier={x for x in want if not any(y[1]>=x[1] and y[2]<=x[2] and y[3]<=x[3] and y[1:]!=x[1:] for y in want)}
            self.assertEqual(frontier,{(tuple(x["edges"]),x["amount"],x["minutes"],x["risk"]) for x in got["pareto"]})
    def test_bounds(self):
        with self.assertRaises(ValueError):search([],"A","B",0)
        with self.assertRaises(ValueError):search([Edge("a","A","B",0,1,0,0,0)],"A","B",10)
        with self.assertRaises(Incomplete):search([Edge(str(i),"A","B",0,1,1,0,0) for i in range(65)],"A","B",10)
    def test_budget(self):
        # 5 parallel choices at each of 6 hops: 15,625 paths exceed budget.
        e=[Edge(str(i)+":"+str(j),str(i),str(i+1),0,1,1,1,1) for i in range(6) for j in range(5)]
        r=search(e,"0","6",10)
        self.assertEqual(r,{"status":"SEARCH_INCOMPLETE","pareto":[]})
class LedgerTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.db=pathlib.Path(self.tmp.name)/"virtual.db";self.c=connect(self.db)
    def tearDown(self):self.c.close();self.tmp.cleanup()
    def test_commit_replay(self):
        self.assertEqual(transfer(self.c,"x",100,2)["status"],"COMMITTED"); b=balances(self.c)
        self.assertEqual(transfer(self.c,"x",100,2)["status"],"REPLAY");self.assertEqual(b,balances(self.c));self.assertTrue(independent_audit(self.c))
    def test_collision(self):
        transfer(self.c,"x",100,2);b=balances(self.c)
        with self.assertRaises(Conflict):transfer(self.c,"x",101,2)
        self.assertEqual(b,balances(self.c))
    def test_before_commit(self):
        with self.assertRaises(LostAck):transfer(self.c,"x",100,2,fault="before_commit")
        self.assertEqual(balances(self.c),INITIAL);self.assertTrue(independent_audit(self.c))
        self.assertEqual(transfer(self.c,"x",100,2)["status"],"COMMITTED")
    def test_after_commit(self):
        with self.assertRaises(LostAck):transfer(self.c,"x",100,2,fault="after_commit")
        self.c.close();self.c=connect(self.db);b=balances(self.c)
        self.assertEqual(transfer(self.c,"x",100,2)["status"],"REPLAY");self.assertEqual(b,balances(self.c));self.assertTrue(independent_audit(self.c))
    def test_overdraw(self):
        transfer(self.c,"x",99999,1)
        with self.assertRaises(Rejected):transfer(self.c,"y",1,0)
        self.assertTrue(independent_audit(self.c))
    def test_real_mode_rejected(self):
        with self.assertRaises(Rejected):transfer(self.c,"x",1,0,mode="LIVE")
        self.assertEqual(balances(self.c),INITIAL)
    def test_concurrent_replay(self):
        def f(_):
            c=connect(self.db)
            try:return transfer(c,"parallel",100,1)["status"]
            finally:c.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:status=list(ex.map(f,range(4)))
        self.assertEqual(status.count("COMMITTED"),1);self.assertEqual(status.count("REPLAY"),3);self.assertTrue(independent_audit(self.c))
    def test_abrupt_process_exit(self):
        code="import sqlite3,os,sys; c=sqlite3.connect(sys.argv[1], isolation_level=None); c.execute(\"BEGIN IMMEDIATE\"); c.execute(\"UPDATE balances SET units=units-99 WHERE account='virtual_source'\"); os._exit(77)"
        r=subprocess.run([sys.executable,"-I","-c",code,str(self.db)],timeout=5)
        self.assertEqual(r.returncode,77);self.assertEqual(balances(self.c),INITIAL);self.assertTrue(independent_audit(self.c))
    def test_deleted_account_no_repair(self):
        self.c.execute("DELETE FROM balances WHERE account='virtual_destination'")
        with self.assertRaises(Rejected):connect(self.db)
        self.assertNotIn("virtual_destination",balances(self.c))
    def test_tamper_detected(self):
        transfer(self.c,"x",100,1)
        self.c.execute("UPDATE balances SET units=units+1 WHERE account='virtual_destination'")
        self.assertFalse(independent_audit(self.c))
class Adapter(unittest.TestCase):
    def test_pending(self):self.assertEqual(normalize_mock({"mode":"MOCK","id":"x","units":10,"item_status":"PENDING"},"x",10),"PENDING_NO_SETTLEMENT")
    def test_success_needs_receipt(self):
        a={"mode":"MOCK","id":"x","units":10,"item_status":"SUCCESS"}
        self.assertEqual(normalize_mock(a,"x",10),"ABSTAIN")
        a["independent_receipt"]=True;self.assertEqual(normalize_mock(a,"x",10),"VIRTUAL_SETTLEMENT_CANDIDATE")
        a["mode"]="LIVE";self.assertEqual(normalize_mock(a,"x",10),"ABSTAIN")
    def test_mismatch(self):
        self.assertEqual(normalize_mock({"mode":"MOCK","id":"x","units":11,"item_status":"SUCCESS","independent_receipt":True},"x",10),"ABSTAIN")
if __name__=="__main__":unittest.main()

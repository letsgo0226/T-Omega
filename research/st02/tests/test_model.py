import pathlib,sys,unittest,random,math
from decimal import Decimal,getcontext
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
from model import *
getcontext().prec=45
class Independent(unittest.TestCase):
    def test_data(self):
        for s in ('BTCUSDT','ETHUSDT'):
            b,_,raw=load(s)
            self.assertEqual(len(raw),2193)
            p=P/'data'/f'{s}-direct-sample.json'
            self.assertEqual(json.loads(p.read_text()),json.loads((P/'data'/f'{s}-2024.json').read_text())[:2])
    def test_rebalance_decimal(self):
        rng=random.Random(1317)
        for _ in range(1000):
            c=Decimal(str(rng.uniform(0,1)));q=Decimal(str(rng.uniform(0,1)));p=Decimal(str(rng.uniform(.1,100)))
            f=Decimal(str(rng.choice([0,.25,.5,1])));cost=Decimal(str(rng.choice([.001,.0025,.005])))
            E=c+q*p
            # Independent bisection on actual post-fee exposure; no shared algebra formula.
            lo=-q*p;hi=c/(1+cost)
            for j in range(130):
                x=(lo+hi)/2;after=E-cost*abs(x);weight=(q*p+x)/after
                if weight<f:lo=x
                else:hi=x
            sol=(lo+hi)/2
            got=rebalance(float(c),float(q),float(p),float(f),float(cost))
            self.assertAlmostEqual(got[0],float(c-sol-cost*abs(sol)),places=9)
            self.assertAlmostEqual(got[1],float(q+sol/p),places=9)
            self.assertAlmostEqual(got[2],float(cost*abs(sol)),places=9)
    def test_buyhold_closed_form(self):
        for s in ['BTCUSDT','ETHUSDT']:
            bars,_,_=load(s);idx={b.time:b.op for b in bars}
            for cb in [10,25,50]:
                cost=cb/10000
                m,_=simulate(bars,'buy_hold_full','2024-01-01','2026-01-01',cb)
                expected=idx[msec('2026-01-01')]/idx[msec('2024-01-01')]*(1-cost)/(1+cost)
                self.assertAlmostEqual(m['ending_index'],expected,places=10)
    def test_cash_zero(self):
        b,_,_=load('BTCUSDT');m,_=simulate(b,'CASH','2024-01-01','2026-01-01',25)
        self.assertEqual(m['ending_index'],1.);self.assertEqual(m['max_drawdown'],0.);self.assertEqual(m['transactions'],0)
    def test_no_future(self):
        b,_,_=load('BTCUSDT');c=[x.close for x in b]
        for i in range(100,len(c),31):
            changed=c[:i]+[x*12345 for x in c[i:]]
            for n in CANDIDATES:self.assertEqual(signal(n,c,i),signal(n,changed,i))
    def test_no_leverage_and_stop(self):
        b,_,_=load('BTCUSDT')
        for n in CANDIDATES:
            m,ps=simulate(b,n,'2020-04-01','2023-01-01',25)
            self.assertTrue(all(0<=x[1]<=.25 for x in ps))
            first=next((i for i,x in enumerate(ps) if x[3]),None)
            if first is not None:self.assertTrue(all(x[3] and x[1]==0 for x in ps[first:]))
    def test_gap_stop_not_guaranteed(self):
        # Prior trend opens exposure, then 90% gap demonstrates no hard realized-loss guarantee.
        t0=msec("2020-01-01");bars=[]
        for i in range(105):
            p=100+i if i<101 else 10.
            bars.append(Bar(t0+i*DAY,p,p,p,p,1))
        start=dt.datetime.fromtimestamp(bars[100].time/1000,UTC).date().isoformat()
        end=dt.datetime.fromtimestamp(bars[-1].time/1000,UTC).date().isoformat()
        m,ps=simulate(bars,'MOM20',start,end,25)
        self.assertTrue(m['stopped'])
        self.assertGreater(m['max_drawdown'],.15)
        self.assertEqual(ps[-1][1],0)
    def test_cost_monotone_single_trade(self):
        for f in [0,.25,1]:
            a=rebalance(1.,0.,100.,f,.001);b=rebalance(1.,0.,100.,f,.005)
            self.assertLessEqual(b[0]+b[1]*100,a[0]+a[1]*100)
    def test_invalid_exposure(self):
        for x in [-1,1.01,math.nan]:
            with self.assertRaises(ValueError):rebalance(1,0,100,x,.0025)
if __name__=="__main__":unittest.main()

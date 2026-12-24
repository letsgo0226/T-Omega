import math,pathlib,sys,unittest,itertools
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
from risk_control import guard
class Risk(unittest.TestCase):
    def test_bounded_grid(self):
        count=0
        for x,e,p,stop in itertools.product((-1,0,.1,.25,.26,1,math.nan),(0,.5,.85,1,math.nan),(0,1,1.5,math.inf),(False,True)):
            q,l,r=guard(x,e,p,stop);self.assertIn(type(l),(bool,));self.assertTrue(0<=q<=.25)
            if stop or not all(math.isfinite(v) for v in (x,e,p)) or e<=0 or p<=0 or p<e or x<0 or x>.25 or 1-e/p>=.15:
                self.assertTrue(l);self.assertEqual(q,0)
            else:self.assertFalse(l);self.assertEqual(q,x)
            count+=1
        self.assertEqual(count,280)
    def test_latched(self):
        self.assertEqual(guard(.25,1,1,True),(0.,True,"stop_latched"))
    def test_bad_types(self):
        for args in [(True,1,1,False),(.25,1,1,None),(.25,"1",1,False)]:
            self.assertEqual(guard(*args)[0],0);self.assertTrue(guard(*args)[1])
if __name__=="__main__":unittest.main()

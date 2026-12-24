"""Cross-environment reproducibility: exact structure/labels, numerical tolerance."""
import json,math,sys
def compare(a,b):
    if type(a) is not type(b):return False
    if isinstance(a,dict):return a.keys()==b.keys() and all(compare(a[k],b[k]) for k in a)
    if isinstance(a,list):return len(a)==len(b) and all(compare(x,y) for x,y in zip(a,b))
    if type(a) is float:return math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-12)
    return a==b
if __name__=="__main__":
    assert len(sys.argv)==3
    assert compare(json.load(open(sys.argv[1])),json.load(open(sys.argv[2])))
    print("reproduced report matches within explicit numerical tolerance")

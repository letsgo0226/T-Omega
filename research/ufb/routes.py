"""UFB bounded route analysis; no financial transport. Only synthetic edges are executable in a model."""
import json,pathlib,itertools,dataclasses
from collections import defaultdict
P=pathlib.Path(__file__).resolve().parent
MAX_NODES=32;MAX_EDGES=64;MAX_HOPS=6;MAX_EXPANSIONS=10000;MAX_UNITS=10**12
FIELDS=("support","legal","account","authorization","cost")
ALLOWED={"verified","documented","unknown","blocked"}
class Incomplete(Exception):pass
def actual_graph():
    d=json.loads((P/"evidence.json").read_text())
    assert d["live_execution"] is False and d["github_is_funds_node"] is False
    edges=d["edges"];assert len(edges)<=MAX_EDGES
    ids=set()
    for e in edges:
        assert e["id"] not in ids;ids.add(e["id"])
        assert all(e[k] in ALLOWED for k in FIELDS)
        assert all(r in d["sources"] for r in e["source_refs"])
    return d
def evidence_route(source,target,edges):
    # Bounded structural candidate search distinct from verified eligibility.
    nodes={source,target}|{e["source"] for e in edges}|{e["target"] for e in edges}
    if len(nodes)>MAX_NODES or len(edges)>MAX_EDGES:raise Incomplete("graph bound")
    a=defaultdict(list)
    for e in edges:a[e["source"]].append(e)
    candidates=[];verified=[];n=0
    def walk(u,seen,es):
        nonlocal n
        n+=1
        if n>MAX_EXPANSIONS:raise Incomplete("search budget")
        if u==target:
            failed=[(e["id"],k,e[k]) for e in es for k in FIELDS if e[k]!="verified"]
            candidates.append({"edges":[e["id"] for e in es],"unverified":failed})
            if not failed:verified.append([e["id"] for e in es])
            return
        if len(es)==MAX_HOPS:return
        for e in a[u]:
            if e["target"] not in seen:walk(e["target"],seen|{e["target"]},es+[e])
    try:walk(source,{source},[])
    except Incomplete:return {"status":"SEARCH_INCOMPLETE","verified":[],"live_execution":False}
    # In the real model even a verified path would not authorize a transfer.
    return {"status":"VERIFIED_RESEARCH_PATH_ONLY" if verified else "NO_VERIFIED_PATH","candidates":candidates,"verified":verified,"explored":n,"live_execution":False}

@dataclasses.dataclass(frozen=True)
class Edge:
    id:str; src:str; dst:str; fee:int; num:int; den:int; minutes:int; risk:int
    eligible:bool=True
def apply(amount,e):
    v=amount-e.fee
    if v<=0:return None
    out=v*e.num//e.den
    if not 0<out<=MAX_UNITS:return None
    return out
def pareto(routes):
    def dominates(x,y):
        a,t,r=x["amount"],x["minutes"],x["risk"];b,u,s=y["amount"],y["minutes"],y["risk"]
        return a>=b and t<=u and r<=s and (a>b or t<u or r<s)
    return [x for x in routes if not any(dominates(y,x) for y in routes)]
def search(edges,src,dst,amount,max_hops=MAX_HOPS):
    """Synthetic units; per-node currency is implicit in typed node name.
    Amount is target units, delay and risk additive synthetic scores, not probabilities.
    """
    if type(amount)!=int or not 0<amount<=MAX_UNITS or type(max_hops)!=int or not 0<=max_hops<=MAX_HOPS:raise ValueError("input bound")
    if len(edges)>MAX_EDGES or len({src,dst}|{u for e in edges for u in (e.src,e.dst)})>MAX_NODES:raise Incomplete("graph bound")
    if len({e.id for e in edges})!=len(edges):raise ValueError("duplicate edge")
    a=defaultdict(list)
    for e in edges:
        if type(e.eligible)!=bool or not all(type(v)==int for v in (e.fee,e.num,e.den,e.minutes,e.risk)) or min(e.fee,e.minutes,e.risk)<0 or not 0<e.num<=10**6 or not 0<e.den<=10**6:raise ValueError("edge domain")
        if e.eligible:a[e.src].append(e)
    routes=[];n=0
    def walk(u,seen,es,v,minutes,risk):
        nonlocal n
        n+=1
        if n>MAX_EXPANSIONS:raise Incomplete("budget")
        if u==dst:
            routes.append({"edges":es,"amount":v,"minutes":minutes,"risk":risk});return
        if len(es)>=max_hops:return
        for e in a[u]:
            if e.dst in seen:continue
            w=apply(v,e)
            if w is not None:walk(e.dst,seen|{e.dst},es+[e.id],w,minutes+e.minutes,risk+e.risk)
    try:walk(src,{src},[],amount,0,0)
    except Incomplete:return {"status":"SEARCH_INCOMPLETE","pareto":[]}
    return {"status":"SYNTHETIC_ONLY","routes":routes,"pareto":pareto(routes),"explored":n}
def main():
    d=actual_graph()
    r=evidence_route("BINANCE_SETTLED","PAYPAL_TW_BALANCE",d["edges"])
    print(json.dumps(r,indent=2))
if __name__=="__main__":main()

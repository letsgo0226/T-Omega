"""T-Omega offline finite comparison. No network/account/order functionality."""
import pathlib, json, hashlib, math, statistics, datetime as dt, sys
from decimal import Decimal
from dataclasses import dataclass
P=pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(P))
from risk_control import guard
DAY=86400000; UTC=dt.timezone.utc
def msec(s):return int(dt.datetime.fromisoformat(s).replace(tzinfo=UTC).timestamp()*1000)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
@dataclass(frozen=True)
class Bar:
    time:int; op:float; hi:float; lo:float; close:float; volume:float
def load(symbol):
    assert symbol in ("BTCUSDT","ETHUSDT")
    raw=[];files=[]
    for y in range(2020,2027):
        p=P/"data"/f"{symbol}-{y}.json";rows=json.loads(p.read_text());assert isinstance(rows,list)
        raw+=rows;files.append({"file":p.name,"sha256":sha(p),"rows":len(rows)})
    want=range(msec("2020-01-01"),msec("2026-01-02"),DAY)
    assert len(raw)==len(want)
    bars=[]
    for v,t in zip(raw,want):
        assert isinstance(v,list) and len(v)==12 and type(v[0])==int and v[0]==t and v[6]==t+DAY-1 and type(v[8])==int and v[8]>=0
        o,h,l,c,vol=map(Decimal,v[1:6]);assert all(x.is_finite() for x in (o,h,l,c,vol))
        assert 0<l<=min(o,c)<=max(o,c)<=h and vol>=0
        bars.append(Bar(t,*map(float,(o,h,l,c,vol))))
    return bars,files,raw
CANDIDATES=("SMA20_60","SMA20_90","SMA10_30","MOM20","MOM60","MOM90","CASH")
BENCH=("buy_hold_full","constant_25pct_rebalanced")
def signal(name,closes,i):
    """Decision at open i uses only closes[0:i]."""
    if name=="CASH":return 0.
    if name.startswith("SMA"):
        a,b=map(int,name[3:].split("_"));assert i>=b
        return .25 if sum(closes[i-a:i])/a>sum(closes[i-b:i])/b else 0.
    if name.startswith("MOM"):
        n=int(name[3:]);assert i>n
        return .25 if closes[i-1]>closes[i-1-n] else 0.
    raise ValueError("unknown strategy")
def rebalance(cash,qty,price,target,cost):
    if not (math.isfinite(cash) and math.isfinite(qty) and price>0 and 0<=target<=1 and 0<=cost<.1 and cash>=-1e-12 and qty>=-1e-12):raise ValueError("unsafe parameter")
    eq=cash+qty*price;h=qty*price;v=target*eq-h
    amount=v/(1+target*cost if v>=0 else 1-target*cost)
    fee=cost*abs(amount);cash2=cash-amount-fee;qty2=qty+amount/price
    # Exact target after modeled fees, tolerances only for float arithmetic.
    assert cash2>=-1e-10 and qty2>=-1e-10
    eq2=cash2+qty2*price
    if eq2>0:assert abs(qty2*price/eq2-target)<1e-8
    assert abs(eq2-(eq-fee))<=1e-9*max(1,eq)
    return max(cash2,0.),max(qty2,0.),fee,abs(amount)
def simulate(bars,name,start,end,cost_bps):
    idx={b.time:i for i,b in enumerate(bars)};i0=idx[msec(start)];i1=idx[msec(end)];assert i0<i1
    cost=cost_bps/10000;closes=[b.close for b in bars]
    cash=1.;qty=0.;peak=1.;maxdd=0.;stopped=False;stop_day=None
    values=[1.];turnover=fees=0.;trades=0;positions=[];candidate=name in CANDIDATES
    for i in range(i0,i1):
        px=bars[i].op;pre=cash+qty*px;peak=max(peak,pre);dd=1-pre/peak;maxdd=max(maxdd,dd)
        if name=="buy_hold_full":
            target=1. if i==i0 else None
        elif name=="constant_25pct_rebalanced":target=.25
        elif candidate:
            proposed=signal(name,closes,i)
            target,new_stop,reason=guard(proposed,pre,peak,stopped)
            if new_stop and not stopped:stop_day=dt.datetime.fromtimestamp(bars[i].time/1000,UTC).date().isoformat()
            stopped=new_stop
        else:raise ValueError("unknown strategy")
        if target is not None:
            cash,qty,fee,amount=rebalance(cash,qty,px,target,cost);fees+=fee;turnover+=amount/pre
            if amount>1e-10:trades+=1
            if candidate:
                eq=cash+qty*px;assert qty*px<=.25*eq+1e-9
                if stopped:assert qty<=1e-12
        post=cash+qty*px;peak=max(peak,post);maxdd=max(maxdd,1-post/peak);values.append(post)
        positions.append([bars[i].time,target,post,stopped])
    px=bars[i1].op;pre=cash+qty*px;peak=max(peak,pre);maxdd=max(maxdd,1-pre/peak)
    cash,qty,fee,amount=rebalance(cash,qty,px,0,cost);fees+=fee;turnover+=amount/pre
    if amount>1e-10:trades+=1
    values.append(cash);maxdd=max(maxdd,1-cash/peak)
    # Start-day opening costs belong to the first day, not an extra daily observation.
    daily=[values[0]]+values[2:]
    rets=[y/x-1 for x,y in zip(daily,daily[1:])]
    assert len(rets)==i1-i0
    days=i1-i0; cagr=cash**(365.25/days)-1
    sd=statistics.pstdev(rets);sr=statistics.mean(rets)/sd*math.sqrt(365.25) if sd>1e-12 else None
    return {"start":start,"end_exclusive":end,"name":name,"cost_bps":cost_bps,"ending_index":cash,"total_return":cash-1,"cagr":cagr,"max_drawdown":maxdd,
            "sharpe_zero_rf":sr,"annualized_daily_volatility":sd*math.sqrt(365.25),"fees_index_units":fees,"turnover_equity_units":turnover,"transactions":trades,
            "stopped":stopped,"stop_date":stop_day,"score":cagr-2*maxdd,"days":days},positions
def main():
    spec=json.loads((P/"research-spec.json").read_text());results=[];locked={};manifest=[]
    # Only training/validation metrics available to selection logic.
    for symbol in spec["symbols"]:
        bars,files,raw=load(symbol);manifest.extend(files)
        train=[];val=[]
        for name in CANDIDATES:
            train.append(simulate(bars,name,*spec["splits_utc"]["training"],25)[0])
        shortlist=sorted(train,key=lambda d:(-d["score"],d["name"]))[:3]
        for d in shortlist:val.append(simulate(bars,d["name"],*spec["splits_utc"]["validation"],25)[0])
        winner=sorted(val,key=lambda d:(-d["score"],d["name"]))[0]["name"]
        locked[symbol]={"selected":winner,"training_shortlist":[x["name"] for x in shortlist],"training_metrics":train,"validation_shortlist_metrics":val}
    (P/"reports"/"selection-lock.json").write_text(json.dumps(locked,indent=2)+"\n")
    # Report every candidate after lock; never use this table to change selection.
    for symbol in spec["symbols"]:
        bars,_,_=load(symbol)
        for split,(start,end) in spec["splits_utc"].items():
            for name in CANDIDATES+BENCH:
                for cb in spec["cost_scenarios_bps"]:
                    m,_=simulate(bars,name,start,end,cb);m.update(symbol=symbol,split=split,selected=(name==locked[symbol]["selected"]));results.append(m)
    (P/"reports"/"data-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    (P/"reports"/"all-results.json").write_text(json.dumps(results,indent=2,allow_nan=False)+"\n")
    print("datasets",len(manifest),"records",sum(x["rows"] for x in manifest),"comparisons",len(results))
    for s in spec["symbols"]:
        print("locked",s,locked[s]["selected"])
        print("holdout baseline 25 bps:")
        for d in results:
            if d["symbol"]==s and d["split"]=="holdout" and d["cost_bps"]==25 and (d["selected"] or d["name"] in BENCH or d["name"]=="CASH"):
                print(d["name"],round(d["total_return"]*100,2),round(d["max_drawdown"]*100,2),d["stopped"])
if __name__=="__main__":main()

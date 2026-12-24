"""Offline synthetic-data experiment; no broker or network interface."""
import hashlib, pathlib, random, json
def main():
    b=pathlib.Path("core/G-Omega.sh").read_bytes()
    assert len(b)==1317
    assert hashlib.sha1(b"blob 1317\0"+b).hexdigest()=="592fe64bd5be2d785df035249272f3e1dc52dad5"
    r=random.Random(int.from_bytes(hashlib.sha256(b).digest(),"big"))
    prices=[100.]
    for _ in range(250):
        prices.append(prices[-1]*(1+r.uniform(-.02,.02)))
    equity=10000.
    benchmark=equity*prices[-1]/prices[20]
    position=0
    peak=equity
    drawdown=0.
    for i in range(20,len(prices)-1):
        target=int(sum(prices[i-4:i+1])/5>sum(prices[i-19:i+1])/20)
        equity*=1-.001*abs(target-position)
        equity*=1+target*(prices[i+1]/prices[i]-1)
        position=target
        peak=max(peak,equity)
        drawdown=max(drawdown,1-equity/peak)
    equity*=1-.001*position
    drawdown=max(drawdown,1-equity/peak)
    assert equity>0 and 0<=drawdown<=1
    print(json.dumps({"synthetic":True,"real_capital":0,"real_orders":0,"core_sha256":hashlib.sha256(b).hexdigest(),"virtual_initial":10000,"virtual_final":equity,"benchmark_before_costs":benchmark,"max_drawdown":drawdown},indent=2))
if __name__=="__main__":
    main()

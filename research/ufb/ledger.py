"""Virtual-only local settlement experiment. No accounts, API endpoints, or real funds."""
import sqlite3,hashlib,json,re
INITIAL={"virtual_source":100000,"virtual_destination":0,"virtual_fee_pool":0}
MAX_TRANSFER=100000
MAX_RECEIPTS=1000
class Conflict(Exception):pass
class Rejected(Exception):pass
class LostAck(Exception):pass
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def connect(path):
    c=sqlite3.connect(path,timeout=2,isolation_level=None)
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("CREATE TABLE IF NOT EXISTS balances(account TEXT PRIMARY KEY, units INTEGER NOT NULL CHECK(units>=0))")
    c.execute("CREATE TABLE IF NOT EXISTS receipts(id TEXT PRIMARY KEY, digest TEXT NOT NULL, amount INTEGER NOT NULL, fee INTEGER NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    c.execute("BEGIN IMMEDIATE")
    try:
        init=c.execute("SELECT value FROM metadata WHERE key='initialized'").fetchone()
        if init is None:
            if c.execute("SELECT COUNT(*) FROM balances").fetchone()[0] or c.execute("SELECT COUNT(*) FROM receipts").fetchone()[0]:raise Rejected("uninitialized nonempty database")
            for k,v in INITIAL.items():c.execute("INSERT INTO balances VALUES(?,?)",(k,v))
            c.execute("INSERT INTO metadata VALUES('initialized','VIRTUAL_ONLY')")
        elif init!=("VIRTUAL_ONLY",) or not independent_audit(c):raise Rejected("damaged ledger; no automatic repair")
        c.commit()
    except BaseException:c.rollback();c.close();raise
    return c
def balances(c):return dict(c.execute("SELECT account,units FROM balances"))
def transfer(c,request_id,amount,fee,*,mode="VIRTUAL_ONLY",fault=None):
    if mode!="VIRTUAL_ONLY" or type(request_id)!=str or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",request_id):
        raise Rejected("virtual request only")
    if type(amount)!=int or type(fee)!=int or not 0<amount<=MAX_TRANSFER or not 0<=fee<=MAX_TRANSFER or amount+fee>MAX_TRANSFER:
        raise Rejected("amount bounds")
    if fault not in (None,"before_commit","after_commit"):raise Rejected("unknown failure simulation")
    body={"id":request_id,"amount":amount,"fee":fee,"mode":mode}
    h=hashlib.sha256(canonical(body)).hexdigest()
    c.execute("BEGIN IMMEDIATE")
    try:
        if not independent_audit(c):raise Rejected("ledger inconsistent; no payment or replay")
        prior=c.execute("SELECT digest,amount,fee FROM receipts WHERE id=?",(request_id,)).fetchone()
        if prior:
            if prior!=(h,amount,fee):raise Conflict("same id with different payload")
            c.commit()
            return {"status":"REPLAY","id":request_id,"digest":h,"mode":mode}
        if c.execute("SELECT COUNT(*) FROM receipts").fetchone()[0]>=MAX_RECEIPTS:raise Rejected("ledger bound")
        b=balances(c)
        if set(b)!=set(INITIAL) or sum(b.values())!=sum(INITIAL.values()) or min(b.values())<0:raise Rejected("ledger inconsistent")
        if b["virtual_source"]<amount+fee:raise Rejected("insufficient virtual units")
        for account,delta in (("virtual_source",-(amount+fee)),("virtual_destination",amount),("virtual_fee_pool",fee)):
            c.execute("UPDATE balances SET units=units+? WHERE account=?",(delta,account))
        c.execute("INSERT INTO receipts VALUES(?,?,?,?)",(request_id,h,amount,fee))
        if sum(balances(c).values())!=sum(INITIAL.values()):raise Rejected("conservation failed")
        if fault=="before_commit":raise LostAck("simulated failure before commit")
        c.commit()
        if fault=="after_commit":raise LostAck("simulated lost acknowledgement after durable commit")
        return {"status":"COMMITTED","id":request_id,"digest":h,"mode":mode}
    except BaseException:
        if c.in_transaction:c.rollback()
        raise
def independent_audit(c):
    if c.execute("SELECT COUNT(*) FROM receipts").fetchone()[0]>MAX_RECEIPTS:return False
    b=INITIAL.copy()
    for rid,h,amount,fee in c.execute("SELECT id,digest,amount,fee FROM receipts ORDER BY rowid"):
        if type(rid)!=str or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",rid) or type(amount)!=int or type(fee)!=int or not 0<amount<=MAX_TRANSFER or not 0<=fee<=MAX_TRANSFER or amount+fee>MAX_TRANSFER:return False
        expected=hashlib.sha256(canonical({"id":rid,"amount":amount,"fee":fee,"mode":"VIRTUAL_ONLY"})).hexdigest()
        if h!=expected:return False
        b["virtual_source"]-=amount+fee;b["virtual_destination"]+=amount;b["virtual_fee_pool"]+=fee
        if min(b.values())<0:return False
    return b==balances(c) and sum(b.values())==sum(INITIAL.values())

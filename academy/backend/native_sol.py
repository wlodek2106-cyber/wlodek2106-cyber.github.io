"""Native SOL checkout primitives. No production invoice issuance or funds movement."""
from decimal import Decimal, InvalidOperation, ROUND_CEILING
from datetime import datetime, timezone, timedelta
from urllib.parse import urlencode
from payment_policy import TREASURY, course_amount
import re

LAMPORTS=10**9
SYSTEM="11111111111111111111111111111111"
MAINNET_GENESIS="5eykt4UsFv8P8NJdTREpY1vzqKqZKvdpKuc147dw2N9d"
ALPHABET="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

def decode58(value):
    if not isinstance(value,str) or not value or len(value)>128: raise ValueError("Invalid base58")
    n=0
    for ch in value: n=n*58+ALPHABET.index(ch)
    return bytes(len(value)-len(value.lstrip("1")))+n.to_bytes((n.bit_length()+7)//8,"big")

def price(value):
    if not isinstance(value,(str,Decimal)) or len(str(value))>64: raise ValueError("Invalid quote price")
    try: p=Decimal(value)
    except InvalidOperation: raise ValueError("Invalid quote price")
    if not p.is_finite() or not Decimal("0.01")<=p<=Decimal("1000000"):
        raise ValueError("Invalid quote price")
    return p

def quote_lamports(plan,discount,observations,now=None):
    """Two independent trusted server-side SOL/USDC observations, never client input."""
    now=now or datetime.now(timezone.utc)
    if not isinstance(observations,(list,tuple)) or len(observations)!=2:
        raise ValueError("Two trusted price observations required")
    values=[];sources=set()
    for source,value,stamp in observations:
        if not isinstance(source,str) or not source or source in sources: raise ValueError("Independent sources required")
        if not isinstance(stamp,datetime) or stamp.tzinfo is None or not timedelta(0)<=now-stamp<=timedelta(seconds=60):
            raise ValueError("Stale quote")
        sources.add(source);values.append(price(value))
    if max(values)/min(values)>Decimal("1.01"): raise ValueError("Price sources disagree")
    rate=sum(values)/2
    usdc_atomic=course_amount(plan,discount)
    amount=int((Decimal(usdc_atomic)*1000/rate).to_integral_value(rounding=ROUND_CEILING))
    return {"asset":"SOL","amount_atomic":amount,"usdc_equivalent_atomic":usdc_atomic,
            "sol_usdc_rate":str(rate),"quoted_at":now.isoformat(),
            "expires_at":(now+timedelta(minutes=5)).isoformat()}

def payment_url(reference,lamports):
    if len(decode58(reference))!=32 or reference==TREASURY or type(lamports) is not int or not 0<lamports<2**63:
        raise ValueError("Invalid SOL invoice")
    return "solana:"+TREASURY+"?"+urlencode({"amount":format(Decimal(lamports)/LAMPORTS,"f"),
          "reference":reference,"label":"ZER0LIFE Academy","message":"Academy SOL payment"})

def matches(tx,signature,expected,reference,created_at,expires_at):
    """Match a finalized raw RPC transaction against an immutable SOL invoice."""
    try:
        if type(expected) is not int or not 0<expected<2**63 or len(decode58(signature))!=64 or len(decode58(reference))!=32 or reference in (TREASURY,SYSTEM):
            return False
        if not tx or tx["meta"]["err"] is not None or not int(created_at.timestamp())<=tx["blockTime"]<=int(expires_at.timestamp()):
            return False
        if tx["transaction"]["signatures"][0]!=signature:return False
        message=tx["transaction"]["message"];meta=tx["meta"]
        static=message["accountKeys"];loaded=meta.get("loadedAddresses") or {}
        keys=static+loaded.get("writable",[])+loaded.get("readonly",[])
        if len(set(keys))!=len(keys):return False
        h=message["header"];r=keys.index(reference);dest=keys.index(TREASURY)
        if not (0<h["numRequiredSignatures"]<=len(static) and 0<=h["numReadonlySignedAccounts"]<h["numRequiredSignatures"] and 0<=h["numReadonlyUnsignedAccounts"]<=len(static)-h["numRequiredSignatures"]):return False
        if len(meta["postBalances"])!=len(keys) or len(meta["preBalances"])!=len(keys):return False
        # Reference must be readonly and not a signer.
        if r<len(static):
            if r<h["numRequiredSignatures"] or r<len(static)-h["numReadonlyUnsignedAccounts"]:return False
        elif r<len(static)+len(loaded.get("writable",[])):return False
        if dest==0:return False
        ix=message["instructions"][-1]
        if type(ix["programIdIndex"]) is not int or not 0<=ix["programIdIndex"]<len(keys) or keys[ix["programIdIndex"]]!=SYSTEM:return False
        accounts=ix["accounts"]
        if any(type(i) is not int or not 0<=i<len(keys) for i in accounts) or len(set(accounts))!=len(accounts):return False
        if len(accounts)<3 or accounts[1]!=dest or r not in accounts[2:] or not 0<=accounts[0]<h["numRequiredSignatures"]:return False
        data=decode58(ix["data"])
        if len(data)!=12 or int.from_bytes(data[:4],"little")!=2 or int.from_bytes(data[4:],"little")!=expected:return False
        return meta["postBalances"][dest]-meta["preBalances"][dest]==expected
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,OverflowError):
        return False

def rpc_call(method,params,timeout=8):
    import json,os
    from urllib.request import Request,build_opener,HTTPRedirectHandler
    from urllib.parse import urlsplit
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):raise RuntimeError("RPC redirect refused")
    url=os.environ.get("ACADEMY_SOLANA_RPC","https://api.mainnet-beta.solana.com")
    if urlsplit(url).scheme!="https":raise RuntimeError("HTTPS RPC required")
    payload={"jsonrpc":"2.0","id":1,"method":method,"params":params}
    with build_opener(NoRedirect()).open(Request(url,data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"}),timeout=timeout) as response:
        raw=response.read(2097153)
    if len(raw)>2097152:raise RuntimeError("RPC response too large")
    result=json.loads(raw)
    if not isinstance(result,dict) or result.get("id")!=1 or "error" in result or "result" not in result:
        raise RuntimeError("RPC unavailable")
    return result["result"]

def mainnet_ready():
    try:return rpc_call("getGenesisHash",[])==MAINNET_GENESIS
    except (OSError,ValueError,TypeError,RuntimeError,AttributeError):return False

def verify_sol(signature,expected,reference,created_at,expires_at):
    if len(decode58(signature))!=64:raise ValueError("Invalid signature")
    if not mainnet_ready():raise RuntimeError("Solana mainnet verification unavailable")
    result=rpc_call("getTransaction",[signature,{"encoding":"json","commitment":"finalized","maxSupportedTransactionVersion":0}],15)
    return matches(result,signature,expected,reference,created_at,expires_at)

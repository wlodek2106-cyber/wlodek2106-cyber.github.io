"""Read-only public SOL/USDC market observations; no credentials or trading."""
from datetime import datetime,timezone
from decimal import Decimal
import json
from urllib.request import Request,urlopen,build_opener,HTTPRedirectHandler
from native_sol import quote_lamports,price

BINANCE="https://data-api.binance.vision/api/v3/aggTrades?symbol=SOLUSDC&limit=1"
KRAKEN="https://api.kraken.com/0/public/PostTrade?symbol=SOL%2FUSDC&count=1"
COINBASE="https://api.exchange.coinbase.com/products/SOL-USDC/ticker"
BITVAVO="https://api.bitvavo.com/v2/SOL-USDC/trades?limit=1"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise RuntimeError("Market data redirect refused")

def read_json(url):
    if url not in (BINANCE,KRAKEN,COINBASE,BITVAVO):raise ValueError("Invalid market source")
    with build_opener(NoRedirect()).open(Request(url,headers={"Accept":"application/json","User-Agent":"Zer0LifeAcademy/1.0"}),timeout=4) as response:
        payload=response.read(65537)
        if len(payload)>65536:raise RuntimeError("Market response too large")
    return json.loads(payload)

def parse_binance(data):
    if not isinstance(data,list) or len(data)!=1:raise ValueError("Invalid Binance trade")
    item=data[0]
    if type(item["T"]) is not int:raise ValueError("Invalid timestamp")
    return ("binance",str(price(item["p"])),datetime.fromtimestamp(item["T"]/1000,timezone.utc))

def parse_kraken(data):
    if data.get("error"):raise ValueError("Kraken response error")
    rows=data["result"]["trades"]
    if not isinstance(rows,list) or len(rows)!=1:raise ValueError("Invalid Kraken trade")
    item=rows[0]
    if item["symbol"]!="SOL/USDC":raise ValueError("Wrong market")
    stamp=datetime.fromisoformat(item["trade_ts"].replace("Z","+00:00"))
    if stamp.tzinfo is None:raise ValueError("Missing timezone")
    return ("kraken",str(price(item["price"])),stamp)

def parse_coinbase(data):
    if type(data["trade_id"]) is not int or data["trade_id"]<=0:
        raise ValueError("Invalid Coinbase trade")
    stamp=datetime.fromisoformat(data["time"].replace("Z","+00:00"))
    if stamp.tzinfo is None:raise ValueError("Missing timezone")
    return ("coinbase",str(price(data["price"])),stamp)

def parse_bitvavo(data):
    if not isinstance(data,list) or len(data)!=1:raise ValueError("Invalid Bitvavo trade")
    item=data[0]
    if type(item["timestamp"]) is not int or not isinstance(item["id"],str) or not item["id"]:
        raise ValueError("Invalid trade identity or timestamp")
    return ("bitvavo",str(price(item["price"])),datetime.fromtimestamp(item["timestamp"]/1000,timezone.utc))

def collect(fetch=read_json,clock=lambda:datetime.now(timezone.utc)):
    """Use a reserve exchange only when a primary exchange is unavailable or stale."""
    from datetime import timedelta
    from urllib.error import HTTPError,URLError
    quotes=[];statuses={}
    def read(name,url,parse):
        try:
            q=parse(fetch(url));quotes.append(q);statuses[name]="received"
        except HTTPError as exc:
            statuses[name]="rate_limited" if exc.code==429 else "access_denied" if exc.code in (401,403,451) else "http_"+str(exc.code) if 400<=exc.code<=599 else "http_error"
        except (URLError,OSError):
            statuses[name]="unreachable"
        except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,OverflowError,IndexError):
            statuses[name]="invalid_response"
    def fresh(now):
        for name,value,stamp in quotes:
            statuses[name]="ok" if timedelta(0)<=now-stamp<=timedelta(seconds=60) else "stale"
        return [q for q in quotes if statuses[q[0]]=="ok"]
    read("binance",BINANCE,parse_binance)
    read("kraken",KRAKEN,parse_kraken)
    now=clock();usable=fresh(now)
    if len(usable)<2:
        read("coinbase",COINBASE,parse_coinbase)
        now=clock();usable=fresh(now)
    else:
        statuses["coinbase"]="standby"
    if len(usable)<2:
        read("bitvavo",BITVAVO,parse_bitvavo)
        now=clock();usable=fresh(now)
    else:
        statuses["bitvavo"]="standby"
    return usable,statuses,now

def observations(fetch=read_json):
    usable,statuses,now=collect(fetch)
    # No cherry-picking when fresh independent observations disagree.
    quote_lamports("starter",False,usable,now)
    return usable

def invoice_observations():
    """Only trusted, fixed server-side sources; network errors fail closed."""
    try:
        return observations()
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RuntimeError,OverflowError,IndexError) as exc:
        raise RuntimeError("SOL market data unavailable") from exc

def preflight(fetch=read_json,clock=lambda:datetime.now(timezone.utc)):
    quotes,statuses,now=collect(fetch,clock)
    result={"available":False,"invoice_issuance_enabled":False,"source_status":statuses}
    if len(quotes)!=2:
        return {**result,"reason":"market_data_unavailable"}
    try:
        q=quote_lamports("starter",False,quotes,now)
    except (ValueError,TypeError,OverflowError):
        return {**result,"reason":"market_data_inconsistent"}
    return {**result,"available":True,"rate":q["sol_usdc_rate"],"observed_at":q["quoted_at"],
            "sources":[{"name":n,"rate":p,"trade_at":t.isoformat()} for n,p,t in quotes]}

def release_diagnostic():
    """Bounded, read-only checks from the deployment environment."""
    from native_sol import mainnet_ready
    result=preflight()
    result["mainnet_rpc_verified"]=mainnet_ready()
    from sdk_payment_diagnostics import usdc_account_status
    result["usdc_token_account_status"]=usdc_account_status(result["mainnet_rpc_verified"])
    result["wallet_compatibility_verified"]=False
    result["live_settlement_verified"]=False
    try:
        from sol_owner_pilot import release_evidence
        result["owner_pilot_verified"]=release_evidence()
    except Exception:
        result["owner_pilot_verified"]=False
    return result

def log_release_diagnostic():
    # Report booleans only. Never log the RPC URL, credentials or payment details.
    try:
        result=release_diagnostic()
        print("SOL preflight: market_data="+("ok" if result["available"] else "unavailable")+
              " mainnet_rpc="+("ok" if result["mainnet_rpc_verified"] else "unavailable")+
              " binance="+result.get("source_status",{}).get("binance","unknown")+
              " kraken="+result.get("source_status",{}).get("kraken","unknown")+
              " coinbase="+result.get("source_status",{}).get("coinbase","unknown")+
              " bitvavo="+result.get("source_status",{}).get("bitvavo","unknown")+
              " owner_pilot="+("verified" if result.get("owner_pilot_verified") is True else "not_verified")+
              " issuance=closed",flush=True)
    except Exception:
        print("SOL preflight: diagnostic unavailable; issuance=closed",flush=True)

def owner_preflight(token):
    from partners import owner
    owner(token)
    return release_diagnostic()

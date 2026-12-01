"""Read-only public SOL/USDC market observations; no credentials or trading."""
from datetime import datetime,timezone
from decimal import Decimal
import json
from urllib.request import Request,urlopen,build_opener,HTTPRedirectHandler
from native_sol import quote_lamports,price

BINANCE="https://data-api.binance.vision/api/v3/aggTrades?symbol=SOLUSDC&limit=1"
KRAKEN="https://api.kraken.com/0/public/Trades?pair=SOLUSDC&count=1"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise RuntimeError("Market data redirect refused")

def read_json(url):
    if url not in (BINANCE,KRAKEN):raise ValueError("Invalid market source")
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
    result=data["result"]
    pairs=[key for key in result if key!="last"]
    if pairs!=["SOLUSDC"]:raise ValueError("Wrong or ambiguous market")
    rows=result["SOLUSDC"]
    if not isinstance(rows,list) or len(rows)!=1:raise ValueError("Invalid Kraken trade")
    item=rows[0]
    if not isinstance(item,list) or len(item)<6 or type(item[2]) not in (int,float):
        raise ValueError("Invalid Kraken trade timestamp")
    stamp=datetime.fromtimestamp(item[2],timezone.utc)
    return ("kraken",str(price(item[0])),stamp)

def observations(fetch=read_json):
    return [parse_binance(fetch(BINANCE)),parse_kraken(fetch(KRAKEN))]

def invoice_observations():
    """Only trusted, fixed server-side sources; network errors fail closed."""
    try:
        return observations()
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RuntimeError,OverflowError,IndexError) as exc:
        raise RuntimeError("SOL market data unavailable") from exc

def preflight(fetch=read_json,clock=lambda:datetime.now(timezone.utc)):
    """Inspect both providers even when one fails. Never issue a payment."""
    from datetime import timedelta
    from urllib.error import HTTPError,URLError
    quotes=[];statuses={}
    for name,url,parse in (("binance",BINANCE,parse_binance),("kraken",KRAKEN,parse_kraken)):
        try:
            q=parse(fetch(url));quotes.append(q);statuses[name]="received"
        except HTTPError as exc:
            statuses[name]="rate_limited" if exc.code==429 else "http_error"
        except (URLError,OSError):
            statuses[name]="unreachable"
        except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,OverflowError,IndexError):
            statuses[name]="invalid_response"
    now=clock()
    for name,value,stamp in quotes:
        statuses[name]="ok" if timedelta(0)<=now-stamp<=timedelta(seconds=60) else "stale"
    result={"available":False,"invoice_issuance_enabled":False,"source_status":statuses}
    if any(v!="ok" for v in statuses.values()):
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
    result["wallet_compatibility_verified"]=False
    result["live_settlement_verified"]=False
    return result

def log_release_diagnostic():
    # Report booleans only. Never log the RPC URL, credentials or payment details.
    try:
        result=release_diagnostic()
        print("SOL preflight: market_data="+("ok" if result["available"] else "unavailable")+
              " mainnet_rpc="+("ok" if result["mainnet_rpc_verified"] else "unavailable")+
              " binance="+result.get("source_status",{}).get("binance","unknown")+
              " kraken="+result.get("source_status",{}).get("kraken","unknown")+
              " issuance=closed",flush=True)
    except Exception:
        print("SOL preflight: diagnostic unavailable; issuance=closed",flush=True)

def owner_preflight(token):
    from partners import owner
    owner(token)
    return release_diagnostic()

"""Optional developer-only CCXT market diagnostic, never used to issue invoices.
No private API keys, no account access, no orders, no writes. The production
quote engine retains its fixed endpoints and bounded responses.
"""
from datetime import datetime,timezone,timedelta
from native_sol import price,quote_lamports

SOURCES=("kraken","bitvavo")
PAIR="SOL/USDC"

def normalize_trade(source,trade,now):
    if source not in SOURCES or trade.get("symbol")!=PAIR:
        raise ValueError("Wrong spot market")
    stamp=trade.get("timestamp")
    if type(stamp) is not int or not trade.get("id"):
        raise ValueError("Missing trade identity or timestamp")
    observed=datetime.fromtimestamp(stamp/1000,timezone.utc)
    if not timedelta(0)<=now-observed<=timedelta(seconds=60):
        raise ValueError("Stale trade")
    return (source,str(price(str(trade["price"]))),observed)

def probe(source,exchange_factory,clock=lambda:datetime.now(timezone.utc)):
    if source not in SOURCES:raise ValueError("Unsupported exchange")
    exchange=exchange_factory(source)
    if exchange.id!=source:raise ValueError("Wrong exchange")
    exchange.load_markets()
    market=exchange.market(PAIR)
    if market.get("spot") is not True or market.get("base")!="SOL" or market.get("quote")!="USDC" or market.get("active") is False:
        raise ValueError("Wrong spot market")
    trades=exchange.fetch_trades(PAIR,limit=1)
    if not isinstance(trades,list) or len(trades)!=1:raise ValueError("Expected one public trade")
    return normalize_trade(source,trades[0],clock())

def audit(exchange_factory,clock=lambda:datetime.now(timezone.utc)):
    observations=[];statuses={}
    for source in SOURCES:
        try:
            observations.append(probe(source,exchange_factory,clock))
            statuses[source]="received"
        except Exception:
            statuses[source]="unavailable_or_invalid"
    now=clock()
    for name,value,stamp in observations:
        statuses[name]="ok" if timedelta(0)<=now-stamp<=timedelta(seconds=60) else "stale"
    result={"diagnostic_only":True,"available":False,"source_status":statuses}
    if any(v!="ok" for v in statuses.values()):return result
    try:
        q=quote_lamports("starter",False,observations,now)
    except ValueError:return {**result,"reason":"market_data_inconsistent"}
    return {**result,"available":True,"rate":q["sol_usdc_rate"],"observed_at":q["quoted_at"]}

def public_exchange(source):
    import ccxt
    if ccxt.__version__!="4.5.95":raise RuntimeError("Unexpected CCXT version")
    adapters={"kraken":ccxt.kraken,"bitvavo":ccxt.bitvavo}
    return adapters[source]({"timeout":4000,"enableRateLimit":True,
                              "options":{"fetchCurrencies":False}})

if __name__=="__main__":
    import json
    print(json.dumps(audit(public_exchange)))

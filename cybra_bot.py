"""CYBRA legacy Bybit strategy: bounded public observation and offline replay.
No credentials, order submission, account or wallet operations in this candidate.
"""
import argparse
from collections import deque
from decimal import Decimal, InvalidOperation
import json
import time
from urllib.error import URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlencode

HOSTS = {"testnet": "https://api-testnet.bybit.com", "mainnet": "https://api.bybit.com"}
SYMBOL = "BTCUSDT"
WINDOW = 8
BUY_THRESHOLD = Decimal("1.00025")
SELL_THRESHOLD = Decimal("0.99975")

class ObservationError(ValueError):
    pass

class RefuseRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ObservationError("REDIRECT")

def price_value(value):
    if not isinstance(value, str) or len(value) > 24:
        raise ObservationError("PRICE")
    try:
        x = Decimal(value)
    except InvalidOperation:
        raise ObservationError("PRICE") from None
    if not x.is_finite() or not Decimal("0") < x <= Decimal("1000000000000") or x.as_tuple().exponent < -10:
        raise ObservationError("PRICE")
    return x

def parse_ticker(data, now_ms):
    if not isinstance(data, dict) or type(data.get("retCode")) is not int or data["retCode"] != 0:
        raise ObservationError("API_REJECTED")
    ts = data.get("time")
    if type(ts) is not int or abs(now_ms-ts)>120000:
        raise ObservationError("STALE_RESPONSE")
    result = data.get("result")
    if not isinstance(result, dict) or result.get("category") != "spot":
        raise ObservationError("CATEGORY")
    rows = result.get("list")
    if not isinstance(rows,list) or len(rows)!=1 or not isinstance(rows[0],dict) or rows[0].get("symbol") != SYMBOL:
        raise ObservationError("SYMBOL")
    return price_value(rows[0].get("lastPrice")), ts

def public_ticker(mode, opener=None, clock=time.time):
    if mode not in HOSTS:
        raise ObservationError("MODE")
    url = HOSTS[mode] + "/v5/market/tickers?" + urlencode({"category":"spot","symbol":SYMBOL})
    req = Request(url,method="GET",headers={"Accept":"application/json"})
    opener = opener if opener is not None else build_opener(RefuseRedirect())
    try:
        with opener.open(req,timeout=5) as response:
            if response.status != 200 or response.geturl()!=url or response.headers.get_content_type()!="application/json":
                raise ObservationError("HTTP_OR_TYPE")
            raw=response.read(32769)
            if len(raw)>32768:
                raise ObservationError("SIZE")
            data=json.loads(raw)
    except (URLError, TimeoutError, OSError, ValueError) as e:
        if isinstance(e, ObservationError):
            raise
        raise ObservationError("NETWORK_OR_PARSE") from None
    return parse_ticker(data,int(clock()*1000))

class CybraStrategy:
    def __init__(self):
        self.buf=deque(maxlen=WINDOW)
        self.last_ts=None
    def signal(self,price,ts):
        if not isinstance(price,Decimal) or not price.is_finite() or price<=0 or type(ts) is not int or ts<0:
            raise ObservationError("OBSERVATION")
        if self.last_ts is not None:
            if ts<=self.last_ts:
                raise ObservationError("DUPLICATE_OR_OUT_OF_ORDER")
            if ts-self.last_ts>120000:
                self.buf.clear()
        self.last_ts=ts
        self.buf.append(price)
        if len(self.buf)<WINDOW:
            return "Hold"
        avg=sum(self.buf)/WINDOW
        return "Buy" if price>avg*BUY_THRESHOLD else "Sell" if price<avg*SELL_THRESHOLD else "Hold"

def replay(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=1000:
        raise ObservationError("REPLAY_LIMIT")
    strategy=CybraStrategy()
    output=[]
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"price","time"}:
            raise ObservationError("REPLAY_SCHEMA")
        x=price_value(row["price"])
        output.append({"time":row["time"],"price":str(x),"signal":strategy.signal(x,row["time"])})
    return output

def run(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode",choices=["testnet","mainnet","replay"],required=True)
    parser.add_argument("--samples",type=int,default=8)
    parser.add_argument("--file")
    args=parser.parse_args(argv)
    base={"mode":args.mode,"symbol":SYMBOL,"live_order":False,"financial_posting":False}
    try:
        if args.mode=="replay":
            if not args.file or args.samples!=8:
                raise ObservationError("REPLAY_ARGUMENTS")
            with open(args.file,"rb") as file:
                raw=file.read(65537)
            if len(raw)>65536:
                raise ObservationError("REPLAY_SIZE")
            rows=replay(json.loads(raw))
            print(json.dumps({**base,"status":"REPLAY_PASS","observations":rows}))
        else:
            if args.file or not 1<=args.samples<=60:
                raise ObservationError("SAMPLE_LIMIT")
            strategy=CybraStrategy()
            for i in range(args.samples):
                p,ts=public_ticker(args.mode)
                print(json.dumps({**base,"status":"PUBLIC_READ","time":ts,"price":str(p),"signal":strategy.signal(p,ts)}),flush=True)
                if i+1<args.samples:
                    time.sleep(2)
        return 0
    except (ObservationError, OSError, ValueError, KeyboardInterrupt) as e:
        print(json.dumps({**base,"status":"STOPPED","reason":str(e) if isinstance(e,ObservationError) else "INPUT_OR_STOP"}))
        return 2

if __name__=="__main__":
    raise SystemExit(run())

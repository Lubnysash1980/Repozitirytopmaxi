import unittest, json
from decimal import Decimal
from email.message import Message
from cybra_bot import *
from unittest.mock import patch

NOW=1798130000000
def ticker(**changes):
    return {"retCode":0,"time":NOW,"result":{"category":"spot","list":[{"symbol":"BTCUSDT","lastPrice":"90000.25"}]},**changes}

class Response:
    status=200
    def __init__(self,url,raw):
        self.url=url;self.raw=raw
        self.headers=Message();self.headers["Content-Type"]="application/json"
    def geturl(self):return self.url
    def read(self,n):return self.raw[:n]
    def __enter__(self):return self
    def __exit__(self,*a):pass
class Opener:
    def __init__(self,raw=None):self.raw=json.dumps(ticker()).encode() if raw is None else raw
    def open(self,req,timeout):
        self.req=req;self.timeout=timeout;return Response(req.full_url,self.raw)

class BotTests(unittest.TestCase):
    def test_mainnet(self):
        o=Opener();self.assertEqual(public_ticker("mainnet",o,lambda:NOW/1000),(Decimal("90000.25"),NOW));self.assertTrue(o.req.full_url.startswith(HOSTS["mainnet"]+"/"));self.assertEqual(o.req.get_method(),"GET");self.assertFalse(o.req.has_header("Authorization"))
    def test_testnet(self):
        o=Opener();public_ticker("testnet",o,lambda:NOW/1000);self.assertTrue(o.req.full_url.startswith(HOSTS["testnet"]+"/"));self.assertEqual(o.timeout,5)
    def test_modes(self):
        with self.assertRaises(ObservationError):public_ticker("live",Opener())
    def test_response_validation(self):
        for value in [None,[],ticker(retCode=10003),ticker(retCode=False),ticker(time=NOW-120001),ticker(time=True),ticker(result={}),ticker(result={"category":"linear","list":[]}),ticker(result={"category":"spot","list":[{"symbol":"ETHUSDT","lastPrice":"1"}]})]:
            with self.subTest(value=value), self.assertRaises(ObservationError):parse_ticker(value,NOW)
    def test_prices(self):
        for val in ["0","-1","NaN","Infinity","1e99999","0.00000000001",1,None,"1"*25]:
            with self.subTest(val=val),self.assertRaises(ObservationError):price_value(val)
    def test_unparseable(self):
        for raw in [b"<html>",b"x"*32769]:
            with self.subTest(raw=raw[:10]),self.assertRaises(ObservationError):public_ticker("testnet",Opener(raw),lambda:NOW/1000)
    def test_fresh_window(self):
        s=CybraStrategy()
        for i in range(7):self.assertEqual(s.signal(Decimal("100"),NOW+i),"Hold")
        self.assertEqual(s.signal(Decimal("102"),NOW+7),"Buy")
        self.assertEqual(s.signal(Decimal("90"),NOW+8),"Sell")
        self.assertEqual(s.signal(Decimal("100"),NOW+200000),"Hold")
    def test_duplicate_and_order(self):
        s=CybraStrategy();s.signal(Decimal("100"),NOW)
        for ts in (NOW,NOW-1):
            with self.assertRaises(ObservationError):s.signal(Decimal("100"),ts)
        self.assertEqual(len(s.buf),1)
    def test_replay(self):
        rows=[{"price":"100","time":NOW+i} for i in range(7)]+[{"price":"102","time":NOW+7}]
        self.assertEqual(replay(rows)[-1]["signal"],"Buy")
    def test_replay_invalid(self):
        for rows in [[],[{"price":"100","time":True}],[{"price":"100","time":NOW,"extra":"x"}],[{"price":"NaN","time":NOW}]]:
            with self.subTest(rows=rows),self.assertRaises(ObservationError):replay(rows)
    def test_explicit_no_order_mode(self):
        with patch("cybra_bot.public_ticker") as call:
            self.assertEqual(run(["--mode","mainnet","--samples","0"]),2);call.assert_not_called()
    def test_no_infinite_retry(self):
        with patch("cybra_bot.public_ticker",side_effect=ObservationError("NETWORK")) as call:
            self.assertEqual(run(["--mode","testnet","--samples","8"]),2);call.assert_called_once()
if __name__=="__main__":unittest.main()

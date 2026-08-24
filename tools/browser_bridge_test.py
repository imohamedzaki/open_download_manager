from __future__ import annotations
import argparse, json
from urllib.request import Request, urlopen

parser=argparse.ArgumentParser()
parser.add_argument('url',nargs='?',default='https://example.com/test.zip')
parser.add_argument('--port',type=int,default=17654)
args=parser.parse_args()
payload=json.dumps({'url':args.url,'browser':'ODM test','referrer':'https://example.com/'}).encode()
req=Request(f'http://127.0.0.1:{args.port}/capture',data=payload,method='POST',headers={'Content-Type':'application/json','X-ODM-Client':'browser-extension','Origin':'chrome-extension://odm-test'})
with urlopen(req,timeout=5) as response:print(response.read().decode())

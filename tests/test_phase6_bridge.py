from __future__ import annotations
import json, time
from urllib.request import Request, urlopen
from odm.integration.browser_bridge import BrowserBridgeServer


def test_browser_bridge_accepts_extension_capture():
    received=[]
    bridge=BrowserBridgeServer(lambda payload: received.append(payload),port=0)
    assert bridge.start()
    try:
        payload=json.dumps({"url":"https://example.com/file.zip","browser":"test"}).encode()
        request=Request(
            bridge.endpoint+"/capture",
            data=payload,
            method="POST",
            headers={
                "Content-Type":"application/json",
                "X-ODM-Client":"browser-extension",
                "Origin":"chrome-extension://odm-test",
            },
        )
        with urlopen(request,timeout=3) as response:
            result=json.loads(response.read())
        assert result["accepted"] is True
        deadline=time.time()+2
        while not received and time.time()<deadline:time.sleep(.05)
        assert received and received[0]["url"].endswith("file.zip")
    finally:
        bridge.stop()

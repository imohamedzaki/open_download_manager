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


def test_browser_bridge_probes_media_and_accepts_selected_format():
    probed=[]
    selected=[]
    bridge=BrowserBridgeServer(
        port=0,
        probe_handler=lambda payload: probed.append(payload) or {
            "ok":True,
            "variants":[{"id":"137","resolution":"1080p"}],
            "audio_tracks":[{"id":"140","label":"129kbps"}],
        },
        format_capture_handler=lambda payload: selected.append(payload) or {
            "accepted":True,
            "media_job_id":"media-1",
        },
    )
    assert bridge.start()
    headers={
        "Content-Type":"application/json",
        "X-ODM-Client":"browser-extension",
        "Origin":"chrome-extension://odm-test",
    }
    try:
        probe=Request(
            bridge.endpoint+"/probe",
            data=json.dumps({"url":"https://www.youtube.com/watch?v=test"}).encode(),
            method="POST",
            headers=headers,
        )
        with urlopen(probe,timeout=3) as response:
            probe_result=json.loads(response.read())
        assert probe_result["ok"] is True
        assert probe_result["variants"][0]["resolution"] == "1080p"
        assert probed[0]["url"].startswith("https://www.youtube.com/")

        capture=Request(
            bridge.endpoint+"/capture",
            data=json.dumps({
                "url":"https://www.youtube.com/watch?v=test",
                "format_id":"137",
            }).encode(),
            method="POST",
            headers=headers,
        )
        with urlopen(capture,timeout=3) as response:
            capture_result=json.loads(response.read())
        assert capture_result == {
            "ok":True,
            "accepted":True,
            "media_job_id":"media-1",
        }
        assert selected[0]["format_id"] == "137"
    finally:
        bridge.stop()

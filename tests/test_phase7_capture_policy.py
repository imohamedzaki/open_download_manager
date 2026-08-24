from odm.integration.capture_policy import CapturePolicy,classify_resource

def test_types():
    assert classify_resource('https://x/video.mp4')=='Video'
    assert classify_resource('https://x/master.m3u8')=='Manifest'

def test_rules():
    p=CapturePolicy(extensions={'zip'},excluded_domains=['blocked.example'])
    assert p.evaluate({'url':'https://ok.example/a.zip'}).intercept
    assert not p.evaluate({'url':'https://blocked.example/a.zip'}).intercept
    assert p.evaluate({'url':'https://x/a.bin'},site_action='intercept').intercept

from odm.integration.capture_policy import CapturePolicy,RepeatDownloadGuard,classify_resource

def test_types():
    assert classify_resource('https://x/video.mp4')=='Video'
    assert classify_resource('https://x/master.m3u8')=='Manifest'

def test_rules():
    p=CapturePolicy(extensions={'zip'},excluded_domains=['blocked.example'])
    assert p.evaluate({'url':'https://ok.example/a.zip'}).intercept
    assert not p.evaluate({'url':'https://blocked.example/a.zip'}).intercept
    assert p.evaluate({'url':'https://x/a.bin'},site_action='intercept').intercept

def test_repeat_guard_blocks_browser_retry_storm_and_expires():
    now=[100.0]
    guard=RepeatDownloadGuard(clock=lambda:now[0])
    payload={'url':'https://example.com/download?token=one','filename':'report.pdf'}
    assert not guard.check(payload,max_attempts=3,window_seconds=30,block_seconds=60).blocked
    assert not guard.check(payload,max_attempts=3,window_seconds=30,block_seconds=60).blocked
    assert not guard.check(payload,max_attempts=3,window_seconds=30,block_seconds=60).blocked
    blocked=guard.check({**payload,'filename':'report (1).pdf'},max_attempts=3,window_seconds=30,block_seconds=60)
    assert blocked.blocked and blocked.retry_after_seconds==60
    now[0]+=61
    assert not guard.check(payload,max_attempts=3,window_seconds=30,block_seconds=60).blocked

def test_repeat_guard_can_be_disabled():
    guard=RepeatDownloadGuard(clock=lambda:100.0)
    payload={'url':'https://example.com/a.zip','filename':'a.zip'}
    for _ in range(10):
        assert not guard.check(payload,enabled=False,max_attempts=2).blocked

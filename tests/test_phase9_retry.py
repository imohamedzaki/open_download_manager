from odm.core.retry import RetryPolicy

def test_retry_statuses_and_retry_after():
    p=RetryPolicy(max_retries=5,jitter=0)
    assert p.should_retry_status(429)
    assert p.should_retry_status(503)
    assert not p.should_retry_status(404)
    assert p.delay(1,{'Retry-After':'2'})>=2

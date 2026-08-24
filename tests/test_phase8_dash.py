from odm.media.dash import parse_mpd,DASHProtectedError


def test_static_dash_segment_template():
    mpd='''<?xml version="1.0"?>
    <MPD type="static" mediaPresentationDuration="PT6S" xmlns="urn:mpeg:dash:schema:mpd:2011">
      <Period>
        <AdaptationSet contentType="video" mimeType="video/mp4">
          <SegmentTemplate timescale="1" duration="2" startNumber="1" initialization="init-$RepresentationID$.mp4" media="seg-$RepresentationID$-$Number$.m4s"/>
          <Representation id="v1" bandwidth="1000000" width="1280" height="720" codecs="avc1"/>
        </AdaptationSet>
      </Period>
    </MPD>'''
    reps,duration=parse_mpd(mpd,'https://example.com/manifest.mpd')
    assert duration==6
    assert len(reps)==1
    assert len(reps[0].segment_urls)==3
    assert reps[0].segment_urls[0].endswith('seg-v1-1.m4s')


def test_dash_content_protection_rejected():
    mpd='''<MPD xmlns="urn:mpeg:dash:schema:mpd:2011"><Period><AdaptationSet><ContentProtection schemeIdUri="x"/></AdaptationSet></Period></MPD>'''
    try:
        parse_mpd(mpd,'https://example.com/manifest.mpd')
    except DASHProtectedError:
        return
    raise AssertionError('protected DASH should be rejected')

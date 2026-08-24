from odm.media.hls import parse_master,parse_media,HLSEncryptedError


def test_hls_master_and_media():
    master=parse_master('''#EXTM3U
#EXT-X-STREAM-INF:BANDWIDTH=1000000,RESOLUTION=640x360,CODECS="avc1"
360.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=3000000,RESOLUTION=1920x1080
1080.m3u8
''','https://example.com/master.m3u8')
    assert len(master.variants)==2
    assert master.variants[1].height==1080

    media=parse_media('''#EXTM3U
#EXT-X-TARGETDURATION:5
#EXTINF:5,
a.ts
#EXTINF:4,
b.ts
#EXT-X-ENDLIST
''','https://example.com/v/playlist.m3u8')
    assert len(media.segments)==2
    assert media.total_duration==9


def test_encrypted_hls_rejected():
    try:
        parse_media('#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="key"\n#EXTINF:1,\na.ts\n','https://example.com/x.m3u8')
    except HLSEncryptedError:
        return
    raise AssertionError('encrypted HLS should be rejected')

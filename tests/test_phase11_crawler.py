from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from threading import Thread
from odm.grabber.crawler import GrabberCrawler,GrabberOptions


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        pages={
            '/robots.txt':b'User-agent: *\nDisallow: /private\n',
            '/':b'<a href="/page2.html">next</a><a href="/files/a.zip">A</a><a href="/private/secret.pdf">secret</a>',
            '/page2.html':b'<a href="/files/manual.pdf">manual</a><img src="/images/picture.png">',
        }
        body=pages.get(self.path)
        if body is None:
            self.send_response(404);self.end_headers();return
        self.send_response(200);self.send_header('Content-Type','text/plain' if self.path=='/robots.txt' else 'text/html; charset=utf-8');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)


def test_local_crawler_discovers_resources_and_respects_depth():
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        url=f'http://127.0.0.1:{server.server_address[1]}/'
        result=GrabberCrawler(GrabberOptions(start_url=url,max_depth=2,max_pages=10,same_domain=True,respect_robots=True,resource_extensions={'zip','pdf','png'})).crawl()
        urls={r.url for r in result.resources}
        assert any(x.endswith('/files/a.zip') for x in urls)
        assert any(x.endswith('/files/manual.pdf') for x in urls)
        assert any(x.endswith('/images/picture.png') for x in urls)
        assert not any('/private/' in x for x in urls)
        assert result.pages_scanned>=2
    finally:
        server.shutdown();server.server_close()

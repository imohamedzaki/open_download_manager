from __future__ import annotations

import argparse
from .batch import expand_numbered_pattern,export_urls,import_urls,parse_url_text
from odm.core.manager import DownloadManager


def parser():
    p=argparse.ArgumentParser(prog='odm-batch',description='ODM batch URL generator/importer')
    p.add_argument('--database',default='odm.db')
    sub=p.add_subpar(dest='command',required=True)
    gen=sub.add_parser('generate');gen.add_argument('template');gen.add_argument('--start',type=int,required=True);gen.add_argument('--end',type=int,required=True)
    gen.add_argument('--step',type=int,default=1);gen.add_argument('--width',type=int,default=0);gen.add_argument('--export')
    queue=sub.add_parser('queue');queue.add_argument('file');queue.add_argument('-o','--output',default='downloads');queue.add_argument('-c','--connections',type=int,default=8);queue.add_argument('--paused',action='store_true')
    return p


def main():
    args=parser().parse_args()
    if args.command=='generate':
        urls=expand_numbered_pattern(args.template,args.start,args.end,step=args.step,width=args.width)
        if args.export:export_urls(urls,args.export)
        else:
            for url in urls:print(url)
        return
    urls=import_urls(args.file);dm=DownloadManager(args.database);created=0;failed=0
    for i,url in enumerate(urls,1):
        try:
            dm.add_download(url,args.output,args.connections,auto_start=not args.paused,source='batch',description='Batch import',auto_category=True);created+=1
        except Exception as exc:
            failed+=1;print(f"[{i}/{len(urls)}] FAILED {url}: {exc}")
        else:print(f"[{i}/{len(urls)}] queued {url}")
    print(f"Created: {created} | Failed: {failed}")

if __name__=='__main__':main()

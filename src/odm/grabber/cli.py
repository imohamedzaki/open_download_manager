from __future__ import annotations

import argparse
from pathlib import Path
import sys

from odm.core.manager import DownloadManager
from .crawler import DEFAULT_RESOURCE_EXTENSIONS
from .manager import GrabberManager


def parser() -> argparse.ArgumentParser:
    p=argparse.ArgumentParser(prog='odm-grabber',description='ODM website resource grabber')
    p.add_argument('--database',default='odm.db')
    sub=p.add_subparsers(dest='command',required=True)
    crawl=sub.add_parser('crawl',help='Crawl a site and save discovered downloadable resources')
    crawl.add_argument('url');crawl.add_argument('--name',default='CLI Grabber Project');crawl.add_argument('-o','--output',default='downloads')
    crawl.add_argument('--depth',type=int,default=2);crawl.add_argument('--pages',type=int,default=100)
    crawl.add_argument('--extensions',default=','.join(sorted(DEFAULT_RESOURCE_EXTENSIONS)))
    crawl.add_argument('--include',action='append',default=[]);crawl.add_argument('--exclude',action='append',default=[])
    crawl.add_argument('--allow-external',action='store_true');crawl.add_argument('--ignore-robots',action='store_true');crawl.add_argument('--export')
    listing=sub.add_parser('list',help='List grabber projects')
    resources=sub.add_parser('resources',help='List project resources');resources.add_argument('id')
    export=sub.add_parser('export',help='Export project URLs to a text file');export.add_argument('id');export.add_argument('path')
    return p


def main():
    args=parser().parse_args();dm=DownloadManager(args.database);gm=GrabberManager(dm.database,dm)
    if args.command=='list':
        for project in gm.database.list_grabber_projects():
            print(f"{project['id'][:8]}  {project['status']:<10} {project['resources_found']:>5} resources  {project['name']}")
        return
    if args.command=='resources':
        project=gm.database.load_grabber_project(args.id)
        if not project:raise SystemExit('Project not found.')
        for row in gm.database.list_grabber_resources(project['id']):print(row['url'])
        return
    if args.command=='export':
        project=gm.database.load_grabber_project(args.id)
        if not project:raise SystemExit('Project not found.')
        print(gm.export_project_urls(project['id'],args.path));return
    extensions={x.strip().lower().lstrip('.') for x in args.extensions.split(',') if x.strip()}
    project=gm.create_project(name=args.name,start_url=args.url,destination=args.output,max_depth=args.depth,max_pages=args.pages,
        same_domain=not args.allow_external,respect_robots=not args.ignore_robots,extensions=extensions,include_patterns=args.include,exclude_patterns=args.exclude)
    def progress(pages,resources,url):
        if url:print(f"\rPages {pages} | Resources {resources} | {url[:70]:70}",end='',flush=True)
    project,rows,errors=gm.scan_project(project['id'],progress_callback=progress);print()
    print(f"Project: {project['id']}\nPages scanned: {project['pages_scanned']}\nResources: {len(rows)}")
    if args.export:print(f"Exported: {gm.export_project_urls(project['id'],args.export)}")
    if errors:print(f"Warnings: {len(errors)}",file=sys.stderr)

if __name__=='__main__':main()

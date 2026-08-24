from __future__ import annotations
import argparse, getpass, sys
from pathlib import Path
from time import sleep

from .core.download_task import DownloadPriority
from .core.manager import DownloadManager
from .core.probe import ProbeError


def fmt(value):
    value=float(value)
    for unit in ('B','KB','MB','GB','TB'):
        if value<1024 or unit=='TB': return f'{value:.0f} {unit}' if unit=='B' else f'{value:.2f} {unit}'
        value/=1024


def checksum_value(text):
    if not text:return ('','')
    if ':' not in text:raise argparse.ArgumentTypeError('Use ALGORITHM:HEX, for example sha256:abc123...')
    algo,digest=text.split(':',1);return algo.strip().lower(),digest.strip()


def parser():
    p=argparse.ArgumentParser(prog='odm',description='Open Download Manager 0.9 - advanced download engine')
    p.add_argument('--database',default='odm.db');p.add_argument('--proxy',default='');p.add_argument('--proxy-username',default='')
    s=p.add_subparsers(dest='command',required=True)
    a=s.add_parser('add');a.add_argument('url');a.add_argument('-o','--output',default='downloads');a.add_argument('-c','--connections',type=int,default=8);a.add_argument('--priority',choices=['low','normal','high'],default='normal');a.add_argument('--paused',action='store_true');a.add_argument('--fixed-segments',action='store_true');a.add_argument('--no-preallocate',action='store_true');a.add_argument('--no-resume-validation',action='store_true');a.add_argument('--checksum',default='');a.add_argument('--username',default='')
    s.add_parser('list')
    info=s.add_parser('info');info.add_argument('id')
    for name in ('start','pause','resume','cancel','retry'):
        q=s.add_parser(name);q.add_argument('id')
    q=s.add_parser('remove');q.add_argument('id');q.add_argument('--delete-files',action='store_true')
    q=s.add_parser('run');q.add_argument('--max-active',type=int,default=3)
    return p


def main():
    args=parser().parse_args();manager=DownloadManager(args.database,getattr(args,'max_active',3))
    proxy_password=getpass.getpass('Proxy password: ') if args.proxy and args.proxy_username else ''
    manager.configure_network(args.proxy,args.proxy_username,proxy_password)
    try:
        if args.command=='add':
            if not 1<=args.connections<=32:raise ValueError('--connections must be between 1 and 32')
            pri={'low':DownloadPriority.LOW,'normal':DownloadPriority.NORMAL,'high':DownloadPriority.HIGH}[args.priority]
            algo,digest=checksum_value(args.checksum);password=getpass.getpass('HTTP Basic password: ') if args.username else ''
            task=manager.add_download(args.url,Path(args.output),args.connections,pri,not args.paused,adaptive_connections=not args.fixed_segments,preallocate_output=not args.no_preallocate,verify_resume_identity=not args.no_resume_validation,checksum_algorithm=algo,checksum_expected=digest,auth_username=args.username,auth_password=password)
            print(f'Added: {task.filename}\nID: {task.id}\nStatus: {task.status.value}\nStrategy: {"adaptive" if task.adaptive_connections else "fixed"}')
        elif args.command=='list':
            tasks=manager.list_downloads()
            if not tasks:print('No downloads.');return
            print(f"{'ID':8}  {'STATUS':12} {'PROGRESS':9} {'SIZE':10} {'SPEED':12} {'CONN':6} FILE");print('-'*96)
            for t in tasks:print(f"{t.id[:8]:8}  {t.status.value:12} {t.progress:8.2f}% {fmt(t.total_size):10} {(fmt(t.speed)+'/s' if t.speed else '--'):12} {t.effective_connections or t.max_connections:6} {t.filename}")
        elif args.command=='info':
            t=manager.get_download(args.id)
            if t is None:raise KeyError(args.id)
            print(f'File: {t.filename}\nURL: {t.final_url or t.url}\nStatus: {t.status.value}\nConnections requested/effective: {t.max_connections}/{t.effective_connections or "--"}\nAdaptive: {t.adaptive_connections}\nPreallocation: {t.preallocate_output}\nResume identity validation: {t.verify_resume_identity}\nChecksum: {t.checksum_algorithm or "--"} {t.checksum_status or "--"}\nChecksum actual: {t.checksum_actual or "--"}')
        elif args.command in {'start','pause','resume','cancel','retry'}:
            t=getattr(manager,args.command)(args.id);print(f'{args.command.title()}: {t.filename}')
        elif args.command=='remove':print('Removed.' if manager.remove(args.id,args.delete_files) else 'Not found.')
        elif args.command=='run':
            manager.start_scheduler();print(f'ODM queue manager running. Max active downloads: {manager.max_active_downloads}\nPress Ctrl+C to stop.')
            while True:sleep(1)
    except KeyboardInterrupt:
        manager.stop_scheduler();print('\nODM manager stopped.')
    except Exception as exc:
        print(f'ODM error: {exc}',file=sys.stderr);raise SystemExit(1)

if __name__=='__main__':main()

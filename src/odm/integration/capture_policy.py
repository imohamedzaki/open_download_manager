from __future__ import annotations
from collections import defaultdict,deque
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path
import re
from threading import Lock
from time import monotonic
from urllib.parse import unquote,urlparse,urlunparse

MEDIA_EXTENSIONS={"mp4","mkv","webm","mov","avi","wmv","m4v","flv","mp3","m4a","aac","flac","wav","ogg","opus"}
VIDEO_EXTENSIONS={"mp4","mkv","webm","mov","avi","wmv","m4v","flv"}
AUDIO_EXTENSIONS={"mp3","m4a","aac","flac","wav","ogg","opus"}
MANIFEST_EXTENSIONS={"m3u8","mpd"}
ARCHIVE_EXTENSIONS={"zip","rar","7z","tar","gz","bz2","xz","iso"}
PROGRAM_EXTENSIONS={"exe","msi","msix","appx","dmg","pkg","deb","rpm"}
DOCUMENT_EXTENSIONS={"pdf","doc","docx","xls","xlsx","ppt","pptx","txt","csv","rtf","odt","ods","odp","epub"}
DEFAULT_INTERCEPT_EXTENSIONS=sorted(MEDIA_EXTENSIONS|ARCHIVE_EXTENSIONS|PROGRAM_EXTENSIONS|DOCUMENT_EXTENSIONS)

def normalized_extension(url:str='',filename:str='')->str:
    candidate=filename.strip() or Path(unquote(urlparse(url).path)).name
    return Path(candidate).suffix.lower().lstrip('.')

def hostname(url:str)->str:return (urlparse(url).hostname or '').lower().strip('.')

def domain_matches(host:str,pattern:str)->bool:
    pattern=pattern.lower().strip()
    if not pattern:return False
    if pattern.startswith('*.'):
        base=pattern[2:];return host==base or host.endswith('.'+base)
    if '*' in pattern or '?' in pattern:return fnmatch(host,pattern)
    return host==pattern or host.endswith('.'+pattern)

def classify_resource(url:str,*,filename:str='',mime_type:str='',source:str='')->str:
    ext=normalized_extension(url,filename);mime=mime_type.lower();source=source.lower()
    if ext in MANIFEST_EXTENSIONS:return 'Manifest'
    if ext in VIDEO_EXTENSIONS or mime.startswith('video/') or source=='video':return 'Video'
    if ext in AUDIO_EXTENSIONS or mime.startswith('audio/') or source=='audio':return 'Audio'
    if ext in ARCHIVE_EXTENSIONS:return 'Archive'
    if ext in PROGRAM_EXTENSIONS:return 'Program'
    if ext in DOCUMENT_EXTENSIONS:return 'Document'
    return 'Other'

@dataclass(slots=True)
class CaptureDecision:
    intercept:bool;reason:str;resource_type:str;extension:str
    def to_dict(self):return {'ok':True,'intercept':self.intercept,'reason':self.reason,'resource_type':self.resource_type,'extension':self.extension}

class CapturePolicy:
    def __init__(self,*,extensions=None,excluded_domains=None,min_size_bytes=0,intercept_unknown=False,intercept_media=True,intercept_manifests=True):
        self.extensions={str(x).lower().lstrip('.').strip() for x in (extensions or DEFAULT_INTERCEPT_EXTENSIONS) if str(x).strip()}
        self.excluded_domains=[str(x).lower().strip() for x in (excluded_domains or []) if str(x).strip()]
        self.min_size_bytes=max(0,int(min_size_bytes));self.intercept_unknown=bool(intercept_unknown);self.intercept_media=bool(intercept_media);self.intercept_manifests=bool(intercept_manifests)
    def evaluate(self,payload:dict,*,site_action=None):
        url=str(payload.get('url','') or '').strip();filename=str(payload.get('filename') or payload.get('suggested_filename') or '').strip();mime=str(payload.get('mime_type') or payload.get('mime') or '').strip();source=str(payload.get('resource_source') or '').strip()
        size=0
        for key in ('size_bytes','file_size','size'):
            try:
                if payload.get(key) is not None:size=max(0,int(payload.get(key)));break
            except (TypeError,ValueError):pass
        ext=normalized_extension(url,filename);kind=classify_resource(url,filename=filename,mime_type=mime,source=source);host=hostname(url)
        if not url.startswith(('http://','https://')):return CaptureDecision(False,'unsupported-url',kind,ext)
        if site_action=='ignore':return CaptureDecision(False,'site-rule-ignore',kind,ext)
        if site_action=='intercept':
            if size>0 and size<self.min_size_bytes:return CaptureDecision(False,'below-minimum-size',kind,ext)
            return CaptureDecision(True,'site-rule-intercept',kind,ext)
        if any(domain_matches(host,p) for p in self.excluded_domains):return CaptureDecision(False,'excluded-domain',kind,ext)
        if size>0 and size<self.min_size_bytes:return CaptureDecision(False,'below-minimum-size',kind,ext)
        if ext in MANIFEST_EXTENSIONS:return CaptureDecision(self.intercept_manifests,'media-manifest' if self.intercept_manifests else 'manifest-disabled',kind,ext)
        if kind in {'Video','Audio'}:return CaptureDecision(self.intercept_media,'media-resource' if self.intercept_media else 'media-disabled',kind,ext)
        if ext and ext in self.extensions:return CaptureDecision(True,'configured-extension',kind,ext)
        if self.intercept_unknown:return CaptureDecision(True,'unknown-enabled',kind,ext)
        return CaptureDecision(False,'not-matched',kind,ext)

@dataclass(slots=True)
class RepeatDecision:
    blocked:bool;attempts:int=0;retry_after_seconds:int=0

class RepeatDownloadGuard:
    """Thread-safe, in-memory protection against retry storms from browser pages."""
    def __init__(self,clock=monotonic):
        self._clock=clock;self._events=defaultdict(deque);self._blocked_until={};self._lock=Lock()

    @staticmethod
    def fingerprint(payload:dict)->str:
        url=str(payload.get('url','') or '').strip();parsed=urlparse(url)
        filename=str(payload.get('filename') or payload.get('suggested_filename') or '').replace('\\','/').rsplit('/',1)[-1].strip().lower()
        # Browsers add " (1)", " (2)", ... to duplicate filenames. Treat
        # those as the same file so a retry storm cannot bypass the guard.
        filename=re.sub(r' \(\d+\)(?=\.[^.]+$)', '', filename)
        stable_url=urlunparse((parsed.scheme.lower(),parsed.netloc.lower(),parsed.path,'',parsed.query if not filename else '',''))
        return f'{stable_url}|{filename}'

    def check(self,payload:dict,*,enabled=True,max_attempts=3,window_seconds=30,block_seconds=300)->RepeatDecision:
        if not enabled:return RepeatDecision(False)
        limit=max(1,int(max_attempts));window=max(1,int(window_seconds));block_for=max(1,int(block_seconds));now=float(self._clock());key=self.fingerprint(payload)
        with self._lock:
            blocked_until=self._blocked_until.get(key,0.0)
            if blocked_until>now:return RepeatDecision(True,limit+1,max(1,int(blocked_until-now)))
            self._blocked_until.pop(key,None)
            events=self._events[key]
            while events and events[0]<=now-window:events.popleft()
            events.append(now)
            if len(events)>limit:
                self._blocked_until[key]=now+block_for;events.clear()
                return RepeatDecision(True,limit+1,block_for)
            return RepeatDecision(False,len(events),0)

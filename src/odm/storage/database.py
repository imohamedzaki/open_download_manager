from __future__ import annotations
from datetime import datetime
from pathlib import Path
import json
import sqlite3
from threading import RLock

from odm.core.download_task import DownloadPriority,DownloadSegment,DownloadStatus,DownloadTask
from odm.core.request_headers import persistent_headers


class Database:
    def __init__(self,path:str|Path='odm.db'):
        self.path=Path(path);self._lock=RLock();self.initialize()

    def connect(self):
        db=sqlite3.connect(self.path,timeout=30);db.row_factory=sqlite3.Row
        db.execute('PRAGMA journal_mode=WAL');db.execute('PRAGMA foreign_keys=ON');return db

    def initialize(self):
        with self._lock,self.connect() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS downloads(
                id TEXT PRIMARY KEY,url TEXT NOT NULL,original_url TEXT NOT NULL,final_url TEXT,
                filename TEXT NOT NULL,destination TEXT NOT NULL,mime_type TEXT,total_size INTEGER NOT NULL DEFAULT 0,
                downloaded_size INTEGER NOT NULL DEFAULT 0,supports_range INTEGER NOT NULL DEFAULT 0,resumable INTEGER NOT NULL DEFAULT 0,
                max_connections INTEGER NOT NULL DEFAULT 8,status TEXT NOT NULL,priority INTEGER NOT NULL DEFAULT 20,
                queue_position INTEGER NOT NULL DEFAULT 0,http_status INTEGER,etag TEXT,last_modified TEXT,content_disposition TEXT,server TEXT,
                speed REAL NOT NULL DEFAULT 0,average_speed REAL NOT NULL DEFAULT 0,eta_seconds REAL,error_message TEXT,
                retry_count INTEGER NOT NULL DEFAULT 0,max_retries INTEGER NOT NULL DEFAULT 3,created_at TEXT NOT NULL,
                started_at TEXT,paused_at TEXT,completed_at TEXT,updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_downloads_status ON downloads(status);
            CREATE INDEX IF NOT EXISTS idx_downloads_queue ON downloads(priority DESC,queue_position ASC);
            CREATE TABLE IF NOT EXISTS download_segments(
                download_id TEXT NOT NULL,segment_index INTEGER NOT NULL,start_byte INTEGER NOT NULL,end_byte INTEGER NOT NULL,
                downloaded_bytes INTEGER NOT NULL DEFAULT 0,temp_file TEXT,completed INTEGER NOT NULL DEFAULT 0,failed INTEGER NOT NULL DEFAULT 0,
                retry_count INTEGER NOT NULL DEFAULT 0,error TEXT,PRIMARY KEY(download_id,segment_index),
                FOREIGN KEY(download_id) REFERENCES downloads(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
            CREATE TABLE IF NOT EXISTS scheduled_downloads(
                id INTEGER PRIMARY KEY AUTOINCREMENT,url TEXT NOT NULL,destination TEXT NOT NULL,
                connections INTEGER NOT NULL DEFAULT 8,priority INTEGER NOT NULL DEFAULT 20,start_at TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,status TEXT NOT NULL DEFAULT 'scheduled',created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS browser_resources(
                id INTEGER PRIMARY KEY AUTOINCREMENT,page_url TEXT NOT NULL DEFAULT '',page_title TEXT NOT NULL DEFAULT '',
                url TEXT NOT NULL,filename TEXT NOT NULL DEFAULT '',mime_type TEXT NOT NULL DEFAULT '',resource_type TEXT NOT NULL DEFAULT 'Other',
                size_bytes INTEGER NOT NULL DEFAULT 0,resource_source TEXT NOT NULL DEFAULT '',source_browser TEXT NOT NULL DEFAULT '',
                discovered_at TEXT NOT NULL,download_task_id TEXT NOT NULL DEFAULT '',UNIQUE(page_url,url)
            );
            CREATE INDEX IF NOT EXISTS idx_browser_resources_type ON browser_resources(resource_type);
            CREATE INDEX IF NOT EXISTS idx_browser_resources_page ON browser_resources(page_url);
            CREATE TABLE IF NOT EXISTS browser_site_rules(
                id INTEGER PRIMARY KEY AUTOINCREMENT,domain TEXT NOT NULL UNIQUE,action TEXT NOT NULL DEFAULT 'ignore',created_at TEXT NOT NULL,updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS media_jobs(
                id TEXT PRIMARY KEY,manifest_url TEXT NOT NULL,format TEXT NOT NULL DEFAULT '',title TEXT NOT NULL DEFAULT '',
                destination TEXT NOT NULL,output_name TEXT NOT NULL DEFAULT '',variant_id TEXT NOT NULL DEFAULT '',audio_id TEXT NOT NULL DEFAULT '',
                quality_label TEXT NOT NULL DEFAULT '',connections INTEGER NOT NULL DEFAULT 8,status TEXT NOT NULL DEFAULT 'queued',
                progress REAL NOT NULL DEFAULT 0,segments_total INTEGER NOT NULL DEFAULT 0,segments_done INTEGER NOT NULL DEFAULT 0,
                bytes_downloaded INTEGER NOT NULL DEFAULT 0,output_path TEXT NOT NULL DEFAULT '',video_path TEXT NOT NULL DEFAULT '',audio_path TEXT NOT NULL DEFAULT '',
                error_message TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,started_at TEXT,completed_at TEXT,updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_media_jobs_status ON media_jobs(status);
            CREATE TABLE IF NOT EXISTS grabber_projects(
                id TEXT PRIMARY KEY,name TEXT NOT NULL,start_url TEXT NOT NULL,destination TEXT NOT NULL,
                max_depth INTEGER NOT NULL DEFAULT 2,max_pages INTEGER NOT NULL DEFAULT 100,same_domain INTEGER NOT NULL DEFAULT 1,
                respect_robots INTEGER NOT NULL DEFAULT 1,extensions_json TEXT NOT NULL DEFAULT '[]',include_patterns_json TEXT NOT NULL DEFAULT '[]',
                exclude_patterns_json TEXT NOT NULL DEFAULT '[]',status TEXT NOT NULL DEFAULT 'new',pages_scanned INTEGER NOT NULL DEFAULT 0,
                resources_found INTEGER NOT NULL DEFAULT 0,error_message TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS grabber_resources(
                id INTEGER PRIMARY KEY AUTOINCREMENT,project_id TEXT NOT NULL,url TEXT NOT NULL,source_page TEXT NOT NULL DEFAULT '',
                filename TEXT NOT NULL DEFAULT '',extension TEXT NOT NULL DEFAULT '',resource_type TEXT NOT NULL DEFAULT 'Other',
                download_task_id TEXT NOT NULL DEFAULT '',discovered_at TEXT NOT NULL,
                UNIQUE(project_id,url),FOREIGN KEY(project_id) REFERENCES grabber_projects(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_grabber_resources_project ON grabber_resources(project_id);
            CREATE INDEX IF NOT EXISTS idx_grabber_projects_status ON grabber_projects(status);
            ''')
            self._ensure_column(db,'downloads','speed_limit_bps','INTEGER NOT NULL DEFAULT 0')
            self._ensure_column(db,'downloads','description',"TEXT NOT NULL DEFAULT ''")
            self._ensure_column(db,'downloads','referrer',"TEXT NOT NULL DEFAULT ''")
            self._ensure_column(db,'downloads','request_headers_json',"TEXT NOT NULL DEFAULT '{}'")
            self._ensure_column(db,'downloads','source',"TEXT NOT NULL DEFAULT 'manual'")
            self._ensure_column(db,'downloads','source_browser',"TEXT NOT NULL DEFAULT ''")
            self._ensure_column(db,'downloads','adaptive_connections','INTEGER NOT NULL DEFAULT 1')
            self._ensure_column(db,'downloads','effective_connections','INTEGER NOT NULL DEFAULT 0')
            self._ensure_column(db,'downloads','preallocate_output','INTEGER NOT NULL DEFAULT 1')
            self._ensure_column(db,'downloads','verify_resume_identity','INTEGER NOT NULL DEFAULT 1')
            self._ensure_column(db,'downloads','checksum_algorithm',"TEXT NOT NULL DEFAULT ''")
            self._ensure_column(db,'downloads','checksum_expected',"TEXT NOT NULL DEFAULT ''")
            self._ensure_column(db,'downloads','checksum_actual',"TEXT NOT NULL DEFAULT ''")
            self._ensure_column(db,'downloads','checksum_status',"TEXT NOT NULL DEFAULT ''")
            self._ensure_column(db,'downloads','auth_username',"TEXT NOT NULL DEFAULT ''")

    @staticmethod
    def _ensure_column(db,table,column,definition):
        cols={r['name'] for r in db.execute(f'PRAGMA table_info({table})').fetchall()}
        if column not in cols: db.execute(f'ALTER TABLE {table} ADD COLUMN {column} {definition}')

    def save_task(self,t:DownloadTask):
        safe_headers=json.dumps(persistent_headers(t.request_headers),ensure_ascii=False)
        values=(t.id,t.url,t.original_url,t.final_url,t.filename,t.destination,t.mime_type,t.total_size,t.downloaded_size,
            int(t.supports_range),int(t.resumable),t.max_connections,t.speed_limit_bps,t.description,t.referrer,safe_headers,t.source,t.source_browser,
            t.status.value,int(t.priority.value),t.queue_position,t.http_status,t.etag,t.last_modified,t.content_disposition,t.server,t.speed,t.average_speed,
            t.eta_seconds,t.error_message,t.retry_count,t.max_retries,t.created_at.isoformat(),t.started_at.isoformat() if t.started_at else None,
            t.paused_at.isoformat() if t.paused_at else None,t.completed_at.isoformat() if t.completed_at else None,t.updated_at.isoformat())
        with self._lock,self.connect() as db:
            db.execute('''INSERT INTO downloads(
            id,url,original_url,final_url,filename,destination,mime_type,total_size,downloaded_size,supports_range,resumable,max_connections,
            speed_limit_bps,description,referrer,request_headers_json,source,source_browser,status,priority,queue_position,http_status,etag,last_modified,
            content_disposition,server,speed,average_speed,eta_seconds,error_message,retry_count,max_retries,created_at,started_at,paused_at,completed_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
            url=excluded.url,original_url=excluded.original_url,final_url=excluded.final_url,filename=excluded.filename,destination=excluded.destination,
            mime_type=excluded.mime_type,total_size=excluded.total_size,downloaded_size=excluded.downloaded_size,supports_range=excluded.supports_range,
            resumable=excluded.resumable,max_connections=excluded.max_connections,speed_limit_bps=excluded.speed_limit_bps,description=excluded.description,
            referrer=excluded.referrer,request_headers_json=excluded.request_headers_json,source=excluded.source,source_browser=excluded.source_browser,
            status=excluded.status,priority=excluded.priority,queue_position=excluded.queue_position,http_status=excluded.http_status,etag=excluded.etag,
            last_modified=excluded.last_modified,content_disposition=excluded.content_disposition,server=excluded.server,speed=excluded.speed,
            average_speed=excluded.average_speed,eta_seconds=excluded.eta_seconds,error_message=excluded.error_message,retry_count=excluded.retry_count,
            max_retries=excluded.max_retries,started_at=excluded.started_at,paused_at=excluded.paused_at,completed_at=excluded.completed_at,updated_at=excluded.updated_at''',values)
            db.execute('DELETE FROM download_segments WHERE download_id=?',(t.id,))
            for s in t.segments:
                db.execute('''INSERT INTO download_segments(download_id,segment_index,start_byte,end_byte,downloaded_bytes,temp_file,completed,failed,retry_count,error)
                VALUES(?,?,?,?,?,?,?,?,?,?)''',(t.id,s.index,s.start_byte,s.end_byte,s.downloaded_bytes,s.temp_file,int(s.completed),int(s.failed),s.retry_count,s.error))
            db.execute('''UPDATE downloads SET
                adaptive_connections=?,effective_connections=?,preallocate_output=?,verify_resume_identity=?,
                checksum_algorithm=?,checksum_expected=?,checksum_actual=?,checksum_status=?,auth_username=?
                WHERE id=?''',(
                int(t.adaptive_connections),int(t.effective_connections),int(t.preallocate_output),int(t.verify_resume_identity),
                t.checksum_algorithm,t.checksum_expected,t.checksum_actual,t.checksum_status,t.auth_username,t.id
            ))

    def load_task(self,identifier:str):
        with self._lock,self.connect() as db:
            r=db.execute('SELECT * FROM downloads WHERE id=? OR id LIKE ? ORDER BY created_at DESC LIMIT 1',(identifier,f'{identifier}%')).fetchone()
            if r is None:return None
            t=self._row_to_task(r)
            rows=db.execute('SELECT * FROM download_segments WHERE download_id=? ORDER BY segment_index',(t.id,)).fetchall()
            t.segments=[DownloadSegment(index=x['segment_index'],start_byte=x['start_byte'],end_byte=x['end_byte'],downloaded_bytes=x['downloaded_bytes'],temp_file=x['temp_file'],completed=bool(x['completed']),failed=bool(x['failed']),retry_count=x['retry_count'],error=x['error']) for x in rows]
            return t

    def list_tasks(self):
        with self._lock,self.connect() as db:
            ids=[r[0] for r in db.execute("SELECT id FROM downloads ORDER BY CASE WHEN status IN ('downloading','connecting','merging','verifying') THEN 0 WHEN status IN ('queued','waiting') THEN 1 ELSE 2 END,priority DESC,queue_position ASC,created_at DESC").fetchall()]
        return [t for i in ids if (t:=self.load_task(i)) is not None]

    def queued_tasks(self):
        with self._lock,self.connect() as db:
            ids=[r[0] for r in db.execute("SELECT id FROM downloads WHERE status IN ('queued','waiting') ORDER BY priority DESC,queue_position ASC").fetchall()]
        return [t for i in ids if (t:=self.load_task(i)) is not None]

    def next_queue_position(self):
        with self._lock,self.connect() as db:return int(db.execute('SELECT COALESCE(MAX(queue_position),0)+1 FROM downloads').fetchone()[0])

    def delete_task(self,identifier):
        t=self.load_task(identifier)
        if t is None:return False
        with self._lock,self.connect() as db:return db.execute('DELETE FROM downloads WHERE id=?',(t.id,)).rowcount>0

    def move_queue(self,identifier:str,direction:int):
        t=self.load_task(identifier)
        if t is None:return False
        with self._lock,self.connect() as db:
            rows=db.execute("SELECT id,queue_position FROM downloads WHERE status IN ('queued','waiting','paused') ORDER BY queue_position ASC").fetchall()
            ids=[r['id'] for r in rows]
            if t.id not in ids:return False
            i=ids.index(t.id);j=i+(-1 if direction<0 else 1)
            if j<0 or j>=len(ids):return False
            other_id=ids[j];p1=rows[i]['queue_position'];p2=rows[j]['queue_position']
            db.execute('UPDATE downloads SET queue_position=? WHERE id=?',(p2,t.id));db.execute('UPDATE downloads SET queue_position=? WHERE id=?',(p1,other_id));return True

    def add_schedule(self,url,destination,connections,priority,start_at):
        with self._lock,self.connect() as db:
            cur=db.execute('''INSERT INTO scheduled_downloads(url,destination,connections,priority,start_at,enabled,status,created_at) VALUES(?,?,?,?,?,1,'scheduled',?)''',(url,destination,connections,int(priority),start_at.isoformat(),datetime.now().isoformat()))
            return int(cur.lastrowid)

    def list_schedules(self):
        with self._lock,self.connect() as db:return [dict(r) for r in db.execute('SELECT * FROM scheduled_downloads ORDER BY start_at ASC').fetchall()]

    def due_schedules(self,now:datetime|None=None):
        now=now or datetime.now()
        with self._lock,self.connect() as db:return [dict(r) for r in db.execute("SELECT * FROM scheduled_downloads WHERE enabled=1 AND status='scheduled' AND start_at<=? ORDER BY start_at ASC",(now.isoformat(),)).fetchall()]

    def mark_schedule_started(self,schedule_id:int,status='started'):
        with self._lock,self.connect() as db:db.execute('UPDATE scheduled_downloads SET status=?,enabled=0 WHERE id=?',(status,schedule_id))

    def delete_schedule(self,schedule_id:int):
        with self._lock,self.connect() as db:return db.execute('DELETE FROM scheduled_downloads WHERE id=?',(schedule_id,)).rowcount>0


    def add_browser_resources(self,page_url,page_title,browser,resources):
        now=datetime.now().isoformat();added=0
        with self._lock,self.connect() as db:
            for resource in resources[:500]:
                if not isinstance(resource,dict):continue
                url=str(resource.get('url','') or '').strip()
                if not url.startswith(('http://','https://')):continue
                filename=str(resource.get('filename','') or '').strip();mime=str(resource.get('mime_type') or resource.get('mime') or '').strip();rtype=str(resource.get('resource_type','Other') or 'Other').strip();source=str(resource.get('resource_source') or resource.get('source') or '').strip()
                try:size=max(0,int(resource.get('size_bytes') or resource.get('size') or 0))
                except (TypeError,ValueError):size=0
                cur=db.execute('''INSERT INTO browser_resources(page_url,page_title,url,filename,mime_type,resource_type,size_bytes,resource_source,source_browser,discovered_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(page_url,url) DO UPDATE SET
                    page_title=excluded.page_title,filename=CASE WHEN excluded.filename<>'' THEN excluded.filename ELSE browser_resources.filename END,
                    mime_type=CASE WHEN excluded.mime_type<>'' THEN excluded.mime_type ELSE browser_resources.mime_type END,
                    resource_type=excluded.resource_type,size_bytes=CASE WHEN excluded.size_bytes>0 THEN excluded.size_bytes ELSE browser_resources.size_bytes END,
                    resource_source=excluded.resource_source,source_browser=excluded.source_browser,discovered_at=excluded.discovered_at''',
                    (str(page_url or ''),str(page_title or ''),url,filename,mime,rtype,size,source,str(browser or ''),now))
                if cur.rowcount:added+=1
        return added

    def list_browser_resources(self,limit=2000):
        with self._lock,self.connect() as db:return [dict(r) for r in db.execute('SELECT * FROM browser_resources ORDER BY discovered_at DESC,id DESC LIMIT ?',(max(1,min(10000,int(limit))),)).fetchall()]

    def browser_resource(self,resource_id):
        with self._lock,self.connect() as db:
            r=db.execute('SELECT * FROM browser_resources WHERE id=?',(int(resource_id),)).fetchone();return dict(r) if r else None

    def mark_browser_resource_downloaded(self,resource_id,task_id):
        with self._lock,self.connect() as db:db.execute('UPDATE browser_resources SET download_task_id=? WHERE id=?',(str(task_id),int(resource_id)))

    def clear_browser_resources(self):
        with self._lock,self.connect() as db:db.execute('DELETE FROM browser_resources')

    def upsert_site_rule(self,domain,action):
        domain=str(domain or '').lower().strip().strip('.');action=str(action or '').lower().strip()
        if not domain:raise ValueError('Domain is required.')
        if action not in {'intercept','ignore'}:raise ValueError('Site rule action must be intercept or ignore.')
        now=datetime.now().isoformat()
        with self._lock,self.connect() as db:db.execute('''INSERT INTO browser_site_rules(domain,action,created_at,updated_at) VALUES(?,?,?,?) ON CONFLICT(domain) DO UPDATE SET action=excluded.action,updated_at=excluded.updated_at''',(domain,action,now,now))

    def list_site_rules(self):
        with self._lock,self.connect() as db:return [dict(r) for r in db.execute('SELECT * FROM browser_site_rules ORDER BY domain ASC').fetchall()]

    def delete_site_rule(self,rule_id):
        with self._lock,self.connect() as db:return db.execute('DELETE FROM browser_site_rules WHERE id=?',(int(rule_id),)).rowcount>0

    def site_rule_for_url(self,url):
        from urllib.parse import urlparse
        host=(urlparse(str(url or '')).hostname or '').lower().strip('.')
        if not host:return None
        matches=[]
        for rule in self.list_site_rules():
            domain=str(rule['domain']).lower().strip().strip('.')
            if host==domain or host.endswith('.'+domain):matches.append((len(domain),rule))
        if not matches:return None
        matches.sort(key=lambda x:x[0],reverse=True);return matches[0][1]

    def save_media_job(self,job):
        from odm.media.models import MediaFormat,MediaJobStatus
        fmt=job.format.value if job.format else ''
        with self._lock,self.connect() as db:
            db.execute('''INSERT INTO media_jobs(
                id,manifest_url,format,title,destination,output_name,variant_id,audio_id,quality_label,connections,status,progress,
                segments_total,segments_done,bytes_downloaded,output_path,video_path,audio_path,error_message,created_at,started_at,completed_at,updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
                manifest_url=excluded.manifest_url,format=excluded.format,title=excluded.title,destination=excluded.destination,
                output_name=excluded.output_name,variant_id=excluded.variant_id,audio_id=excluded.audio_id,quality_label=excluded.quality_label,
                connections=excluded.connections,status=excluded.status,progress=excluded.progress,segments_total=excluded.segments_total,
                segments_done=excluded.segments_done,bytes_downloaded=excluded.bytes_downloaded,output_path=excluded.output_path,
                video_path=excluded.video_path,audio_path=excluded.audio_path,error_message=excluded.error_message,
                started_at=excluded.started_at,completed_at=excluded.completed_at,updated_at=excluded.updated_at''',(
                job.id,job.manifest_url,fmt,job.title,job.destination,job.output_name,job.variant_id,job.audio_id,job.quality_label,
                job.connections,job.status.value,job.progress,job.segments_total,job.segments_done,job.bytes_downloaded,job.output_path,
                job.video_path,job.audio_path,job.error_message,job.created_at.isoformat(),job.started_at.isoformat() if job.started_at else None,
                job.completed_at.isoformat() if job.completed_at else None,job.updated_at.isoformat()
            ))

    def load_media_job(self,identifier):
        from odm.media.models import MediaFormat,MediaJob,MediaJobStatus
        with self._lock,self.connect() as db:
            r=db.execute('SELECT * FROM media_jobs WHERE id=? OR id LIKE ? ORDER BY created_at DESC LIMIT 1',(identifier,f'{identifier}%')).fetchone()
            if r is None:return None
            return MediaJob(
                id=r['id'],manifest_url=r['manifest_url'],destination=r['destination'],format=MediaFormat(r['format']) if r['format'] else None,
                title=r['title'],output_name=r['output_name'],variant_id=r['variant_id'],audio_id=r['audio_id'],quality_label=r['quality_label'],
                connections=r['connections'],status=MediaJobStatus(r['status']),progress=r['progress'],segments_total=r['segments_total'],
                segments_done=r['segments_done'],bytes_downloaded=r['bytes_downloaded'],output_path=r['output_path'],video_path=r['video_path'],
                audio_path=r['audio_path'],error_message=r['error_message'],created_at=self._dt(r['created_at']) or datetime.now(),
                started_at=self._dt(r['started_at']),completed_at=self._dt(r['completed_at']),updated_at=self._dt(r['updated_at']) or datetime.now()
            )

    def list_media_jobs(self,limit=200):
        with self._lock,self.connect() as db:
            ids=[r['id'] for r in db.execute('SELECT id FROM media_jobs ORDER BY created_at DESC LIMIT ?',(max(1,min(2000,int(limit))),)).fetchall()]
        return [job for ident in ids if (job:=self.load_media_job(ident)) is not None]

    def delete_media_job(self,identifier):
        job=self.load_media_job(identifier)
        if job is None:return False
        with self._lock,self.connect() as db:return db.execute('DELETE FROM media_jobs WHERE id=?',(job.id,)).rowcount>0


    def save_grabber_project(self,project):
        now=datetime.now().isoformat()
        project=dict(project)
        project.setdefault('created_at',now);project['updated_at']=project.get('updated_at') or now
        with self._lock,self.connect() as db:
            db.execute('''INSERT INTO grabber_projects(
                id,name,start_url,destination,max_depth,max_pages,same_domain,respect_robots,extensions_json,include_patterns_json,
                exclude_patterns_json,status,pages_scanned,resources_found,error_message,created_at,updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
                name=excluded.name,start_url=excluded.start_url,destination=excluded.destination,max_depth=excluded.max_depth,max_pages=excluded.max_pages,
                same_domain=excluded.same_domain,respect_robots=excluded.respect_robots,extensions_json=excluded.extensions_json,
                include_patterns_json=excluded.include_patterns_json,exclude_patterns_json=excluded.exclude_patterns_json,status=excluded.status,
                pages_scanned=excluded.pages_scanned,resources_found=excluded.resources_found,error_message=excluded.error_message,updated_at=excluded.updated_at''',(
                project['id'],project['name'],project['start_url'],project['destination'],int(project['max_depth']),int(project['max_pages']),
                int(bool(project['same_domain'])),int(bool(project['respect_robots'])),json.dumps(project.get('extensions',[])),
                json.dumps(project.get('include_patterns',[])),json.dumps(project.get('exclude_patterns',[])),project.get('status','new'),
                int(project.get('pages_scanned',0)),int(project.get('resources_found',0)),project.get('error_message',''),project['created_at'],project['updated_at']))

    def _grabber_project_row(self,r):
        if r is None:return None
        def js(value):
            try:return json.loads(value or '[]')
            except Exception:return []
        return {
            'id':r['id'],'name':r['name'],'start_url':r['start_url'],'destination':r['destination'],'max_depth':r['max_depth'],'max_pages':r['max_pages'],
            'same_domain':bool(r['same_domain']),'respect_robots':bool(r['respect_robots']),'extensions':js(r['extensions_json']),
            'include_patterns':js(r['include_patterns_json']),'exclude_patterns':js(r['exclude_patterns_json']),'status':r['status'],
            'pages_scanned':r['pages_scanned'],'resources_found':r['resources_found'],'error_message':r['error_message'],
            'created_at':r['created_at'],'updated_at':r['updated_at']}

    def load_grabber_project(self,identifier):
        with self._lock,self.connect() as db:
            r=db.execute('SELECT * FROM grabber_projects WHERE id=? OR id LIKE ? ORDER BY created_at DESC LIMIT 1',(identifier,f'{identifier}%')).fetchone()
            return self._grabber_project_row(r)

    def list_grabber_projects(self):
        with self._lock,self.connect() as db:
            rows=db.execute('SELECT * FROM grabber_projects ORDER BY updated_at DESC,created_at DESC').fetchall()
            return [self._grabber_project_row(r) for r in rows]

    def delete_grabber_project(self,identifier):
        p=self.load_grabber_project(identifier)
        if p is None:return False
        with self._lock,self.connect() as db:return db.execute('DELETE FROM grabber_projects WHERE id=?',(p['id'],)).rowcount>0

    def clear_grabber_resources(self,project_id):
        with self._lock,self.connect() as db:db.execute('DELETE FROM grabber_resources WHERE project_id=?',(project_id,))

    def add_grabber_resources(self,project_id,resources):
        now=datetime.now().isoformat();added=0
        with self._lock,self.connect() as db:
            for resource in resources:
                if not isinstance(resource,dict):continue
                url=str(resource.get('url','') or '').strip()
                if not url.startswith(('http://','https://')):continue
                cur=db.execute('''INSERT INTO grabber_resources(project_id,url,source_page,filename,extension,resource_type,discovered_at)
                    VALUES(?,?,?,?,?,?,?) ON CONFLICT(project_id,url) DO UPDATE SET
                    source_page=excluded.source_page,filename=excluded.filename,extension=excluded.extension,resource_type=excluded.resource_type,
                    discovered_at=excluded.discovered_at''',(
                    project_id,url,str(resource.get('source_page','') or ''),str(resource.get('filename','') or ''),
                    str(resource.get('extension','') or ''),str(resource.get('resource_type','Other') or 'Other'),now))
                if cur.rowcount:added+=1
        return added

    def list_grabber_resources(self,project_id,limit=10000):
        with self._lock,self.connect() as db:return [dict(r) for r in db.execute(
            'SELECT * FROM grabber_resources WHERE project_id=? ORDER BY resource_type,filename,url LIMIT ?',
            (project_id,max(1,min(50000,int(limit))))).fetchall()]

    def grabber_resource(self,resource_id):
        with self._lock,self.connect() as db:
            r=db.execute('SELECT * FROM grabber_resources WHERE id=?',(int(resource_id),)).fetchone();return dict(r) if r else None

    def mark_grabber_resource_queued(self,resource_id,task_id):
        with self._lock,self.connect() as db:db.execute('UPDATE grabber_resources SET download_task_id=? WHERE id=?',(str(task_id),int(resource_id)))

    @staticmethod
    def _dt(value): return datetime.fromisoformat(value) if value else None

    def _row_to_task(self,r):
        try: headers=json.loads(r['request_headers_json'] or '{}')
        except Exception: headers={}
        return DownloadTask(
            id=r['id'],url=r['url'],original_url=r['original_url'],final_url=r['final_url'] or '',filename=r['filename'],destination=r['destination'],
            mime_type=r['mime_type'],total_size=r['total_size'],downloaded_size=r['downloaded_size'],supports_range=bool(r['supports_range']),
            resumable=bool(r['resumable']),max_connections=r['max_connections'],speed_limit_bps=r['speed_limit_bps'],description=r['description'],
            referrer=r['referrer'],request_headers=headers,source=r['source'],source_browser=r['source_browser'],
            adaptive_connections=bool(r['adaptive_connections']),effective_connections=r['effective_connections'],
            preallocate_output=bool(r['preallocate_output']),verify_resume_identity=bool(r['verify_resume_identity']),
            checksum_algorithm=r['checksum_algorithm'],checksum_expected=r['checksum_expected'],checksum_actual=r['checksum_actual'],
            checksum_status=r['checksum_status'],auth_username=r['auth_username'],status=DownloadStatus(r['status']),
            priority=DownloadPriority(r['priority']),queue_position=r['queue_position'],http_status=r['http_status'],etag=r['etag'],last_modified=r['last_modified'],
            content_disposition=r['content_disposition'],server=r['server'],speed=r['speed'],average_speed=r['average_speed'],eta_seconds=r['eta_seconds'],
            error_message=r['error_message'],retry_count=r['retry_count'],max_retries=r['max_retries'],created_at=self._dt(r['created_at']) or datetime.now(),
            started_at=self._dt(r['started_at']),paused_at=self._dt(r['paused_at']),completed_at=self._dt(r['completed_at']),updated_at=self._dt(r['updated_at']) or datetime.now()
        )

from odm.storage.database import Database
from odm.grabber.manager import GrabberManager


def test_grabber_project_and_resources(tmp_path):
    db=Database(tmp_path/'odm.db');gm=GrabberManager(db)
    project=gm.create_project(name='Docs',start_url='https://example.com/',destination=str(tmp_path),extensions={'pdf','zip'})
    restored=db.load_grabber_project(project['id'][:8])
    assert restored is not None and restored['name']=='Docs'
    assert db.add_grabber_resources(project['id'],[{'url':'https://example.com/a.pdf','source_page':'https://example.com/','filename':'a.pdf','extension':'pdf','resource_type':'Document'}])==1
    rows=db.list_grabber_resources(project['id'])
    assert len(rows)==1 and rows[0]['filename']=='a.pdf'

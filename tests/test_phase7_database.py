from odm.storage.database import Database

def test_resources_and_rules(tmp_path):
    db=Database(tmp_path/'odm.db')
    assert db.add_browser_resources('https://example.com','Example','Chrome',[{'url':'https://cdn.example/a.mp4','filename':'a.mp4','resource_type':'Video'}])>=1
    assert db.list_browser_resources()[0]['resource_type']=='Video'
    db.upsert_site_rule('example.com','ignore')
    assert db.site_rule_for_url('https://sub.example.com/a.zip')['action']=='ignore'

import os
from app import create_app
def test_daily_analytics_cookie_count_and_token(tmp_path,monkeypatch):
 monkeypatch.setenv('ANALYTICS_TOKEN','secret-test-token');app=create_app({'TESTING':True,'DATABASE_PATH':str(tmp_path/'a.db')});c=app.test_client();c.get('/');c.get('/history')
 assert c.get('/analytics').status_code==403
 r=c.get('/analytics?token=secret-test-token');assert r.status_code==200;assert b'<td>1</td><td>2</td>' in r.data

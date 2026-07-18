from unittest.mock import patch
from app import create_app
def test_readiness_failure(tmp_path):
    c=create_app({"TESTING":True,"DATABASE_PATH":str(tmp_path/"r.db")}).test_client()
    with patch("api_v1.database_ready",return_value=False):
        response=c.get("/api/v1/readiness")
    assert response.status_code==503 and response.get_json()["data"]["status"]=="not_ready"

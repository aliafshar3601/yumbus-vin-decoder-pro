from app import create_app
def test_openapi_and_docs(tmp_path):
    c=create_app({"TESTING":True,"DATABASE_PATH":str(tmp_path/"o.db")}).test_client();doc=c.get("/api/v1/openapi.json").get_json()
    assert doc["openapi"].startswith("3.0") and "/api/v1/decode" in doc["paths"] and "Vehicle" in doc["components"]["schemas"]
    page=c.get("/api/docs");assert page.status_code==200 and b"/api/v1/openapi.json" in page.data and "Content-Security-Policy" in page.headers

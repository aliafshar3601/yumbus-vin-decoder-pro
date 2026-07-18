import csv,io
from exports import export_csv,export_document

def vehicle():
    return {"id":1,"vin":"1HGCM82633A004352","year":"2003","make":"HONDA","model":"Accord","trim":"EX","series":"","manufacturer":"Honda","created_at":"x","updated_at":"x"}

def test_json_document_normalized():
    doc=export_document(vehicle(),[],[]);assert doc["vehicle"]["vin"].startswith("1HG") and "specifications" in doc and "exported_at" in doc

def test_csv_sections_and_injection():
    body=export_csv(vehicle(),[{"title":"=CMD","price":1}],[{"campaign_number":"+BAD"}])
    rows=list(csv.DictReader(io.StringIO(body)));assert {r["record_type"] for r in rows}>={"vehicle","specification","listing","recall"}
    assert "'=CMD" in body and "'+BAD" in body

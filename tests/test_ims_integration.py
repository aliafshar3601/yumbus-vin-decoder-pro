from unittest.mock import patch
from app import create_app
from models import Vehicle
VIN="1HGCM82633A004352"
def test_ims_and_price_validation(tmp_path):
    c=create_app({"TESTING":True,"DATABASE_PATH":str(tmp_path/"i.db")}).test_client()
    with patch("services.decode_vin",return_value=Vehicle(VIN,"2003","H","A","T","","B","T",{})):
        response=c.post("/api/v1/integrations/ims-next/enrich",json={"vin":VIN,"stock_number":"A1","asking_price":12995,"source_record_id":"X","options":{"enqueue_refresh":False}})
    data=response.get_json()["data"];assert data["integration"]["stock_number"]=="A1" and data["integration"]["source_record_id"]=="X"
    assert c.post("/api/v1/integrations/ims-next/enrich",json={"vin":VIN,"asking_price":False}).status_code==400

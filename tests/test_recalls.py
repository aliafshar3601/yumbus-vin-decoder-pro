from unittest.mock import MagicMock,patch
import requests
from recalls import normalize_recalls,lookup_recalls,RecallSearchResult
from database import init_db,save_vehicle,replace_vehicle_recalls,get_vehicle_recalls
from models import Vehicle

def test_normalize_and_alternate_keys():
    items=normalize_recalls([{"NHTSACampaignNumber":"A1","Manufacturer":" Honda ","Summary":"a\n b","parkIt":"yes"},{"nhtsacampaignnumber":"A2","reportreceiveddate":"2024-01-01"}])
    assert items[0]["campaign_number"]=="A2" and items[1]["park_it"] is True and items[1]["summary"]=="a b"

def test_duplicates_and_malformed():
    items=normalize_recalls([None,{"NHTSACampaignNumber":"A"},{"NHTSACampaignNumber":"A"},{"bad":{"x":1}}])
    assert len([x for x in items if x["campaign_number"]=="A"])==1

def result(error=None,status_error=None,payload=None):
    response=MagicMock();response.json.return_value=payload if payload is not None else {"results":[]}
    if error:response.json.side_effect=error
    if status_error:response.raise_for_status.side_effect=status_error
    with patch("recalls.requests.get",return_value=response):
        return lookup_recalls("VIN",2020,"Honda","Accord")

def test_no_results_model_label():assert result().status=="no_results" and result().lookup_type=="year_make_model"
def test_success():assert result(payload={"Results":[{"NHTSACampaignNumber":"A"}]}).status=="success"
def test_timeout(): 
    with patch("recalls.requests.get",side_effect=requests.Timeout()):assert lookup_recalls("VIN",2020,"H","A").status=="service_error"
def test_connection():
    with patch("recalls.requests.get",side_effect=requests.ConnectionError()):assert lookup_recalls("VIN",2020,"H","A").status=="service_error"
def test_non_2xx():assert result(status_error=requests.HTTPError()).status=="service_error"
def test_invalid_json():assert result(error=ValueError()).status=="service_error"
def test_invalid_vehicle():assert lookup_recalls("VIN",None,None,None).status=="invalid_vehicle"

def test_recall_replace_and_clear(tmp_path):
    path=str(tmp_path/"x.db");init_db(path);v=Vehicle("1HGCM82633A004352","2003","H","A","T","","B","T",{})
    vehicle_id=save_vehicle(path,v);replace_vehicle_recalls(path,vehicle_id,[{"campaign_number":"A","source":"NHTSA"}],"year_make_model")
    assert len(get_vehicle_recalls(path,vehicle_id))==1
    replace_vehicle_recalls(path,vehicle_id,[],"year_make_model");assert get_vehicle_recalls(path,vehicle_id)==[]

from database import *
from models import Vehicle
def setup(tmp_path):
    path=str(tmp_path/"jobs.db");init_db(path);vid=save_vehicle(path,Vehicle("1HGCM82633A004352","2003","H","A","T","","B","T",{}));return path,vid
def test_enqueue_duplicate_claim_complete(tmp_path):
    path,vid=setup(tmp_path);first,created=enqueue_refresh_job(path,vid,"market_refresh");second,again=enqueue_refresh_job(path,vid,"market_refresh")
    assert created and not again and first["id"]==second["id"]
    claimed=claim_refresh_jobs(path,10);assert claimed[0]["attempts"]==1
    assert complete_refresh_job(path,first["id"],claimed[0]["lock_token"],{"count":1})
    assert get_refresh_job(path,first["id"])["status"]=="succeeded"
def test_retry_and_fail(tmp_path):
    path,vid=setup(tmp_path);job,_=enqueue_refresh_job(path,vid,"recall_refresh",2);claimed=claim_refresh_jobs(path)[0]
    fail_refresh_job(path,job["id"],claimed["lock_token"],"provider_service_error","safe",0,True)
    assert get_refresh_job(path,job["id"])["status"]=="queued"
    claimed=claim_refresh_jobs(path)[0];fail_refresh_job(path,job["id"],claimed["lock_token"],"provider_service_error","safe",0,True)
    assert get_refresh_job(path,job["id"])["status"]=="failed"
def test_job_hides_payload(tmp_path):
    path,vid=setup(tmp_path);job,_=enqueue_refresh_job(path,vid,"market_refresh",payload={"api_key":"secret"})
    assert "secret" not in str(get_refresh_job(path,job["id"]))

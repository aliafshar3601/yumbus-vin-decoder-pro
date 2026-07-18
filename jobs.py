from config import Config
from database import claim_refresh_jobs,complete_refresh_job,fail_refresh_job,get_vehicle_by_id,recover_stale_jobs
from services import refresh_vehicle_market,refresh_vehicle_recalls

def process_refresh_jobs(path,limit=None,provider=None):
    recover_stale_jobs(path);claimed=claim_refresh_jobs(path,min(50,max(1,int(limit or Config.JOB_PROCESS_BATCH_SIZE))))
    counts={"claimed":len(claimed),"succeeded":0,"failed":0,"skipped":0}
    for job in claimed:
        vehicle=get_vehicle_by_id(path,job["decoded_vehicle_id"])
        if not vehicle:
            fail_refresh_job(path,job["id"],job["lock_token"],"vehicle_not_found","Vehicle no longer exists.",retryable=False);counts["failed"]+=1;continue
        try:
            result=refresh_vehicle_market(path,vehicle,provider) if job["job_type"]=="market_refresh" else refresh_vehicle_recalls(path,vehicle)
            if result["status"] in {"service_error","not_configured"}:
                fail_refresh_job(path,job["id"],job["lock_token"],"provider_service_error",result["message"],Config.JOB_RETRY_DELAY_MINUTES,True);counts["failed"]+=1
            else:
                summary={"status":result["status"],"count":len(result.get("listings",result.get("items",[])))}
                complete_refresh_job(path,job["id"],job["lock_token"],summary);counts["succeeded"]+=1
        except Exception:
            fail_refresh_job(path,job["id"],job["lock_token"],"provider_service_error","Provider refresh failed.",Config.JOB_RETRY_DELAY_MINUTES,True);counts["failed"]+=1
    return counts

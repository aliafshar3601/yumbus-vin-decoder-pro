from datetime import UTC,datetime
from flask import Blueprint,current_app,request,jsonify
from config import Config
from database import (database_ready,get_refresh_job,get_vehicle_by_id,list_vehicles,enqueue_refresh_job)
from decoder import normalize_vin,validate_vin,DecodeError
from errors import ApiError,success
from services import (decode_or_get_vehicle,get_vehicle_intelligence,refresh_vehicle_market,refresh_vehicle_recalls,
 build_market_summary,build_recall_summary)
from jobs import process_refresh_jobs
from openapi import build_openapi
from quick_deals import Validation as QuickDealValidation,create as create_quick_deal,listing as list_quick_deals,get as get_quick_deal,save_customer

bp=Blueprint("api_v1",__name__,url_prefix="/api/v1")
def db():return current_app.config["DATABASE_PATH_RESOLVED"]
def body():
    payload=request.get_json(silent=True)
    if payload is None:raise ApiError("invalid_json","A JSON object is required.",400)
    if not isinstance(payload,dict):raise ApiError("invalid_json","JSON body must be an object.",400)
    return payload
def valid_vin(value):
    vin=normalize_vin(value);valid,message=validate_vin(vin)
    if not valid:raise ApiError("invalid_vin",message or "Invalid VIN.",400,{"field":"vin"})
    return vin

@bp.get("")
def root():return success({"service":"Yumbus VIN Decoder Pro","api_version":"v1","application_version":Config.APP_VERSION,"capabilities":["vin_decode","market_comparables","recalls","jobs","ims_next_enrichment"],"links":{"openapi":"/api/v1/openapi.json","docs":"/api/docs"},"timestamp":datetime.now(UTC).isoformat()})
@bp.get("/health")
def health():return success({"status":"ok","service":"Yumbus VIN Decoder Pro"})
@bp.get("/readiness")
def readiness():
    ready=database_ready(db())
    return success({"status":"ready" if ready else "not_ready","checks":{"sqlite":ready,"configuration":True}},status=200 if ready else 503)
@bp.post("/decode")
def decode():
    data=body();vin=valid_vin(data.get("vin"));options=data.get("options",{})
    if not isinstance(options,dict):raise ApiError("validation_error","options must be an object.",400,{"field":"options"})
    allowed={"refresh_market","refresh_recalls","enqueue_refresh"}
    unknown=set(options)-allowed
    if unknown:raise ApiError("validation_error","Unknown decode option.",400,{"field":"options","unknown":sorted(unknown)})
    try:intelligence,created=decode_or_get_vehicle(db(),vin,options.get("enqueue_refresh",True),options.get("refresh_market",False),options.get("refresh_recalls",False))
    except DecodeError as exc:raise ApiError("provider_service_error",str(exc),502)
    return success(intelligence,status=201 if created else 200)
@bp.get("/vehicles")
def vehicles():
    args=request.args
    items,pagination=list_vehicles(db(),args.get("q","").strip(),args.get("make","").strip(),args.get("year","").strip(),args.get("sort","newest"),args.get("page",1),args.get("per_page",25),args.get("vin","").strip().upper(),args.get("model","").strip())
    return success(items,{"pagination":pagination})
@bp.get("/vehicles/<int:vehicle_id>")
def vehicle(vehicle_id):
    data=get_vehicle_intelligence(db(),vehicle_id=vehicle_id)
    if not data:raise ApiError("vehicle_not_found","Vehicle not found.",404)
    return success(data)
@bp.get("/vins/<string:vin>")
def by_vin(vin):
    normalized=valid_vin(vin);data=get_vehicle_intelligence(db(),vin=normalized)
    if not data:raise ApiError("vehicle_not_found","Vehicle not found.",404)
    return success(data)
@bp.post("/vehicles/<int:vehicle_id>/refresh")
def refresh(vehicle_id):
    vehicle=get_vehicle_by_id(db(),vehicle_id)
    if not vehicle:raise ApiError("vehicle_not_found","Vehicle not found.",404)
    data=body();mode=data.get("mode","enqueue")
    if mode not in {"enqueue","synchronous"}:raise ApiError("validation_error","mode must be enqueue or synchronous.",400,{"field":"mode"})
    market=data.get("market",True);recalls=data.get("recalls",True)
    if not isinstance(market,bool) or not isinstance(recalls,bool):raise ApiError("validation_error","market and recalls must be booleans.",400)
    if not market and not recalls:raise ApiError("validation_error","At least one refresh type is required.",400)
    if mode=="synchronous":
        return success({"market":refresh_vehicle_market(db(),vehicle) if market else None,"recalls":refresh_vehicle_recalls(db(),vehicle) if recalls else None})
    jobs=[]
    for enabled,kind in ((market,"market_refresh"),(recalls,"recall_refresh")):
        if enabled:
            job,created=enqueue_refresh_job(db(),vehicle_id,kind,Config.JOB_MAX_ATTEMPTS);jobs.append({"id":job["id"],"type":kind,"created":created})
    return success({"jobs":jobs})
@bp.get("/jobs/<int:job_id>")
def job(job_id):
    item=get_refresh_job(db(),job_id)
    if not item:raise ApiError("job_not_found","Job not found.",404)
    return success(item)
@bp.post("/jobs/process")
def process():
    data=request.get_json(silent=True) or {}
    if not isinstance(data,dict):raise ApiError("invalid_json","JSON body must be an object.",400)
    limit=data.get("limit",Config.JOB_PROCESS_BATCH_SIZE)
    if isinstance(limit,bool) or not isinstance(limit,int) or limit<1:raise ApiError("validation_error","limit must be a positive integer.",400,{"field":"limit"})
    return success(process_refresh_jobs(db(),min(50,limit)))
@bp.post("/integrations/ims-next/enrich")
def ims():
    data=body();vin=valid_vin(data.get("vin"));price=data.get("asking_price")
    if price is not None and (isinstance(price,bool) or not isinstance(price,(int,float)) or price<=0):raise ApiError("validation_error","asking_price must be greater than zero.",400,{"field":"asking_price","reason":"must be greater than zero"})
    options=data.get("options",{})
    if not isinstance(options,dict):raise ApiError("validation_error","options must be an object.",400,{"field":"options"})
    try:intelligence,_=decode_or_get_vehicle(db(),vin,options.get("enqueue_refresh",True))
    except DecodeError as exc:raise ApiError("provider_service_error",str(exc),502)
    integration={"system":"ims-next","stock_number":data.get("stock_number"),"asking_price":price,"source_record_id":data.get("source_record_id")}
    return success({"integration":integration,"vehicle":intelligence["vehicle"],"market_summary":build_market_summary(intelligence["market"]["listings"],price),"recall_summary":build_recall_summary(intelligence["recalls"]["items"]),"jobs":intelligence["jobs_created"]})
@bp.post("/quick-deals")
def quick_deal_create():
 data=body()
 try:item,created=create_quick_deal(db(),data.get("vehicle_id"),data.get("prospect"),data.get("deal"),request.headers.get("Idempotency-Key") or data.get("idempotency_key"))
 except QuickDealValidation as exc:raise ApiError(exc.code,exc.message,exc.status,{"fields":exc.fields})
 return success(item,status=201 if created else 200)
@bp.get("/quick-deals")
def quick_deal_list():
 try:items,pagination=list_quick_deals(db(),request.args)
 except QuickDealValidation as exc:raise ApiError(exc.code,exc.message,exc.status,{"fields":exc.fields})
 return success(items,{"pagination":pagination})
@bp.get("/quick-deals/<int:deal_id>")
def quick_deal_detail(deal_id):
 item=get_quick_deal(db(),deal_id)
 if not item:raise ApiError("quick_deal_not_found","Quick Deal record not found.",404)
 return success(item)
@bp.post("/quick-deals/<int:deal_id>/customer")
def quick_deal_customer(deal_id):
 try:item=save_customer(db(),deal_id,body())
 except QuickDealValidation as exc:raise ApiError(exc.code,exc.message,exc.status,{"fields":exc.fields})
 return success(item)
@bp.get("/openapi.json")
def spec():return jsonify(build_openapi())

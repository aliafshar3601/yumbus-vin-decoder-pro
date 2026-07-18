from datetime import UTC,datetime,timedelta
from config import Config
from database import (get_vehicle_by_id,get_vehicle_by_vin_public,get_market_listings,get_vehicle_recalls,
 latest_cache_timestamps,replace_market_listings,replace_vehicle_recalls,save_vehicle,enqueue_refresh_job,list_vehicle_jobs)
from decoder import decode_vin,group_specifications
from recalls import lookup_recalls
from providers import ProviderRegistry

def _age(timestamp,max_seconds):
    if not timestamp:return {"status":"missing","updated_at":None,"max_age_seconds":max_seconds}
    try:
        parsed=datetime.fromisoformat(timestamp.replace("Z","+00:00"))
        if parsed.tzinfo is None:parsed=parsed.replace(tzinfo=UTC)
        status="fresh" if datetime.now(UTC)-parsed<=timedelta(seconds=max_seconds) else "stale"
    except (ValueError,TypeError):status="stale"
    return {"status":status,"updated_at":timestamp,"max_age_seconds":max_seconds}

def build_freshness_metadata(path,vehicle):
    stamps=latest_cache_timestamps(path,vehicle["id"])
    return {"vin":_age(vehicle.get("updated_at"),Config.VIN_CACHE_MAX_AGE_DAYS*86400),
      "market":_age(stamps["market"],Config.MARKET_CACHE_MAX_AGE_MINUTES*60),
      "recalls":_age(stamps["recalls"],Config.RECALL_CACHE_MAX_AGE_HOURS*3600)}

def get_vehicle_intelligence(path,vehicle_id=None,vin=None):
    vehicle=get_vehicle_by_id(path,vehicle_id) if vehicle_id is not None else get_vehicle_by_vin_public(path,vin)
    if not vehicle:return None
    vehicle["specifications"]=group_specifications(vehicle)
    return {"vehicle":vehicle,"market":{"listings":get_market_listings(path,vehicle["id"],100)},
      "recalls":{"items":get_vehicle_recalls(path,vehicle["id"])},
      "freshness":build_freshness_metadata(path,vehicle),"jobs":list_vehicle_jobs(path,vehicle["id"])}

def refresh_vehicle_market(path,vehicle,provider=None):
    provider=provider or ProviderRegistry().get_default()
    try:year=int(vehicle.get("year"))
    except (TypeError,ValueError):year=0
    result=provider.search_similar_vehicles(year,vehicle.get("make"),vehicle.get("model"),Config.DEFAULT_ZIP,Config.MARKETCHECK_RADIUS,Config.MARKETCHECK_MAX_RESULTS)
    if result.status=="success":replace_market_listings(path,vehicle["id"],result.listings)
    items=result.listings if result.status=="success" else get_market_listings(path,vehicle["id"],100)
    return {"status":result.status,"message":result.message,"cached":result.status!="success" and bool(items),"listings":[{k:v for k,v in x.items() if not k.startswith("_")} for x in items]}

def refresh_vehicle_recalls(path,vehicle):
    try:year=int(vehicle.get("year"))
    except (TypeError,ValueError):year=None
    result=lookup_recalls(vehicle.get("vin",""),year,vehicle.get("make"),vehicle.get("model"))
    if result.status=="success":replace_vehicle_recalls(path,vehicle["id"],result.recalls,result.lookup_type)
    elif result.status=="no_results":replace_vehicle_recalls(path,vehicle["id"],[],result.lookup_type)
    items=result.recalls if result.status in {"success","no_results"} else get_vehicle_recalls(path,vehicle["id"])
    return {"status":result.status,"message":result.message,"lookup_type":result.lookup_type,"cached":result.status=="service_error" and bool(items),"items":items}

def enqueue_stale_refreshes(path,intelligence,market=True,recalls=True):
    jobs=[]
    for enabled,key,kind in ((market,"market","market_refresh"),(recalls,"recalls","recall_refresh")):
        if enabled and intelligence["freshness"][key]["status"]!="fresh":
            job,created=enqueue_refresh_job(path,intelligence["vehicle"]["id"],kind,Config.JOB_MAX_ATTEMPTS)
            jobs.append({"id":job["id"],"type":kind,"created":created})
    return jobs

def decode_or_get_vehicle(path,vin,enqueue_refresh=True,refresh_market=False,refresh_recalls=False,provider=None):
    existing=get_vehicle_by_vin_public(path,vin);created=False
    if not existing:
        decoded=decode_vin(vin);vehicle_id=save_vehicle(path,decoded);created=True
    else:vehicle_id=existing["id"]
    intelligence=get_vehicle_intelligence(path,vehicle_id=vehicle_id)
    jobs=enqueue_stale_refreshes(path,intelligence,refresh_market or enqueue_refresh,refresh_recalls or enqueue_refresh) if enqueue_refresh else []
    if not enqueue_refresh:
        if refresh_market:intelligence["market"]=refresh_vehicle_market(path,intelligence["vehicle"],provider)
        if refresh_recalls:intelligence["recalls"]=refresh_vehicle_recalls(path,intelligence["vehicle"])
        intelligence["freshness"]=build_freshness_metadata(path,intelligence["vehicle"])
    intelligence["jobs_created"]=jobs
    return intelligence,created

def build_market_summary(listings,asking_price=None):
    prices=[float(x["price"]) for x in listings if isinstance(x.get("price"),(int,float)) and not isinstance(x.get("price"),bool)]
    avg=sum(prices)/len(prices) if prices else None
    return {"listing_count":len(prices),"lowest_price":min(prices) if prices else None,"highest_price":max(prices) if prices else None,
      "average_price":avg,"asking_price_difference_from_average":asking_price-avg if asking_price is not None and avg is not None else None,
      "disclaimer":"Comparable listings are not an appraisal or guaranteed value."}

def build_recall_summary(items):
    return {"count":len(items),"park_it":any(x.get("park_it") is True for x in items),"park_outside":any(x.get("park_outside") is True for x in items)}

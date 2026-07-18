import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any
import requests
from config import Config

RECALL_URL="https://api.nhtsa.gov/recalls/recallsByVehicle"
@dataclass(frozen=True)
class RecallSearchResult:
    status:str; message:str; lookup_type:str; recalls:list[dict[str,Any]]

def _clean(value):
    if not isinstance(value,(str,int,float)) or isinstance(value,bool): return None
    return re.sub(r"\s+"," ",str(value)).strip() or None

def _get(data,*keys):
    folded={str(k).casefold():v for k,v in data.items()}
    return next((folded[k.casefold()] for k in keys if k.casefold() in folded),None)

def _bool(value):
    if isinstance(value,bool): return value
    text=str(value or "").strip().casefold()
    if text in {"true","yes","y","1"}: return True
    if text in {"false","no","n","0"}: return False
    return None

def _date(item):
    value=item.get("report_received_date") or ""
    for fmt in ("%m/%d/%Y","%Y-%m-%d","%Y%m%d"):
        try:return datetime.strptime(value[:10],fmt)
        except ValueError: pass
    return datetime.min

def normalize_recalls(items):
    if not isinstance(items,list): return []
    unique={}; anonymous=0
    for raw in items:
        if not isinstance(raw,dict): continue
        try:
            item={"campaign_number":_clean(_get(raw,"NHTSACampaignNumber","campaign_number")),
              "manufacturer":_clean(_get(raw,"Manufacturer")),"component":_clean(_get(raw,"Component")),
              "summary":_clean(_get(raw,"Summary")),"consequence":_clean(_get(raw,"Consequence")),
              "remedy":_clean(_get(raw,"Remedy")),"notes":_clean(_get(raw,"Notes")),
              "report_received_date":_clean(_get(raw,"ReportReceivedDate","report_received_date")),
              "park_it":_bool(_get(raw,"parkIt","park_it")),"park_outside":_bool(_get(raw,"parkOutSide","parkOutside","park_outside")),
              "source":"NHTSA"}
            key=(item["campaign_number"] or "").casefold()
            if not key: anonymous+=1; key=f"anonymous:{anonymous}"
            unique.setdefault(key,item)
        except Exception: continue
    return sorted(unique.values(),key=_date,reverse=True)

def lookup_recalls(vin:str,year:int|None,make:str|None,model:str|None)->RecallSearchResult:
    lookup_type="year_make_model"
    if not year or not str(make or "").strip() or not str(model or "").strip():
        return RecallSearchResult("invalid_vehicle","Year, make, and model are required for a recall lookup.",lookup_type,[])
    try:
        response=requests.get(RECALL_URL,params={"make":make,"model":model,"modelYear":year},
          headers={"Accept":"application/json"},timeout=Config.NHTSA_RECALL_TIMEOUT)
        response.raise_for_status(); payload=response.json()
    except (requests.RequestException,ValueError):
        return RecallSearchResult("service_error","Recall information is temporarily unavailable.",lookup_type,[])
    results=payload.get("results",payload.get("Results")) if isinstance(payload,dict) else None
    if not isinstance(results,list):
        return RecallSearchResult("service_error","Recall information is temporarily unavailable.",lookup_type,[])
    recalls=normalize_recalls(results)
    if not recalls:return RecallSearchResult("no_results","No safety recalls were found for this lookup.",lookup_type,[])
    count=len(recalls); words="One safety recall was" if count==1 else f"{count} safety recalls were"
    return RecallSearchResult("success",f"{words} found.",lookup_type,recalls)

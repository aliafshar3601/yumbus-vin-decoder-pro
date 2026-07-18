import csv,io
from datetime import UTC,datetime
from decoder import group_specifications

def export_document(vehicle,listings,recalls):
    return {"vehicle":vehicle,"specifications":group_specifications(vehicle),"market_listings":listings,
            "recalls":recalls,"exported_at":datetime.now(UTC).isoformat()}

def _safe(value):
    if value is None:return ""
    text=str(value)
    return "'"+text if text.startswith(("=","+","-","@")) else text

def export_csv(vehicle,listings,recalls):
    rows=[]
    rows.append({"record_type":"vehicle",**vehicle})
    for group,values in group_specifications(vehicle).items():
        for name,value in values.items():rows.append({"record_type":"specification","group":group,"field":name,"value":value})
    rows.extend({"record_type":"listing",**x} for x in listings)
    rows.extend({"record_type":"recall",**x} for x in recalls)
    keys=["record_type"]
    for row in rows:
        for key in row:
            if key not in keys:keys.append(key)
    output=io.StringIO();writer=csv.DictWriter(output,fieldnames=keys,extrasaction="ignore");writer.writeheader()
    for row in rows:writer.writerow({k:_safe(v) for k,v in row.items()})
    return output.getvalue()

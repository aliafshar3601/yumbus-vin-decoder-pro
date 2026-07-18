import logging
from pathlib import Path
from flask import Flask,jsonify,render_template,request,Response
from config import BASE_DIR,Config
from database import (get_market_listings,get_vehicle_by_id,init_db,replace_market_listings,
 save_vehicle,replace_vehicle_recalls,get_vehicle_recalls,list_vehicles,vehicle_filters)
from decoder import DecodeError,decode_vin,normalize_vin,validate_vin,group_specifications
from marketcheck import search_similar_vehicles
from recalls import lookup_recalls
from exports import export_document,export_csv

SERVICE_NAME="Yumbus VIN Decoder Pro"
def _database_path(app):
    path=Path(app.config["DATABASE_PATH"]);return str(path if path.is_absolute() else BASE_DIR/path)
def _public_listing(x):return {k:v for k,v in x.items() if not k.startswith("_")}
def _vehicle_payload(vehicle):
    data={k:v for k,v in vehicle.items() if k!="raw_json"};data["specifications"]=group_specifications(data);return data

def _market_response(app,vehicle_id,vehicle):
    search={"year":vehicle.get("year"),"make":vehicle.get("make"),"model":vehicle.get("model"),"zip":app.config["DEFAULT_ZIP"],"radius":app.config["MARKETCHECK_RADIUS"]}
    try:year=int(vehicle.get("year"))
    except (TypeError,ValueError):year=0
    result=search_similar_vehicles(year,vehicle.get("make"),vehicle.get("model"),search["zip"],search["radius"],app.config["MARKETCHECK_MAX_RESULTS"])
    listings=result.listings;cached=False
    if result.status=="success":replace_market_listings(_database_path(app),vehicle_id,listings)
    elif result.status in {"not_configured","service_error"}:
        listings=get_market_listings(_database_path(app),vehicle_id,app.config["MARKETCHECK_MAX_RESULTS"]);cached=bool(listings)
    return {"status":result.status,"message":result.message,"cached":cached,"search":search,"listings":[_public_listing(x) for x in listings]}

def _recall_response(app,vehicle_id,vehicle):
    try:year=int(vehicle.get("year"))
    except (TypeError,ValueError):year=None
    result=lookup_recalls(vehicle.get("vin",""),year,vehicle.get("make"),vehicle.get("model"))
    cached=False;items=result.recalls
    if result.status=="success":replace_vehicle_recalls(_database_path(app),vehicle_id,items,result.lookup_type)
    elif result.status=="no_results":replace_vehicle_recalls(_database_path(app),vehicle_id,[],result.lookup_type)
    elif result.status=="service_error":
        items=get_vehicle_recalls(_database_path(app),vehicle_id);cached=bool(items)
    return {"status":result.status,"message":result.message,"lookup_type":result.lookup_type,"cached":cached,"items":items}

def create_app(test_config=None):
    app=Flask(__name__);app.config.from_object(Config)
    if test_config:app.config.update(test_config)
    (BASE_DIR/"logs").mkdir(exist_ok=True)
    if not app.testing:logging.basicConfig(filename=BASE_DIR/"logs"/"vin_decoder.log",level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    init_db(_database_path(app))

    @app.get("/")
    def index():return render_template("index.html")
    @app.get("/health")
    def health():return jsonify(ok=True,service=SERVICE_NAME)
    @app.post("/api/decode")
    def api_decode():
        payload=request.get_json(silent=True)
        if not isinstance(payload,dict) or "vin" not in payload:return jsonify(error="A VIN is required."),400
        vin=normalize_vin(payload["vin"]);valid,error=validate_vin(vin)
        if not valid:return jsonify(error=error),400
        try:
            decoded=decode_vin(vin);vehicle_id=save_vehicle(_database_path(app),decoded)
        except DecodeError as exc:return jsonify(error=str(exc)),502
        except Exception:app.logger.exception("Unexpected VIN decode error");return jsonify(error="An unexpected error occurred. Please try again."),500
        vehicle={"id":vehicle_id,**decoded.to_dict()};vehicle=_vehicle_payload(vehicle)
        try:market=_market_response(app,vehicle_id,vehicle)
        except Exception:app.logger.exception("Market search failed");market={"status":"service_error","message":"Market inventory is temporarily unavailable.","cached":False,"listings":[]}
        try:recalls=_recall_response(app,vehicle_id,vehicle)
        except Exception:app.logger.exception("Recall search failed");recalls={"status":"service_error","message":"Recall information is temporarily unavailable.","lookup_type":"year_make_model","cached":False,"items":[]}
        return jsonify(vehicle=vehicle,market=market,recalls=recalls)

    @app.post("/api/vehicles/<int:vehicle_id>/market/refresh")
    def market_refresh(vehicle_id):
        vehicle=get_vehicle_by_id(_database_path(app),vehicle_id)
        if not vehicle:return jsonify(error="Vehicle not found."),404
        return jsonify(market=_market_response(app,vehicle_id,vehicle))

    @app.post("/api/vehicles/<int:vehicle_id>/recalls/refresh")
    def recall_refresh(vehicle_id):
        vehicle=get_vehicle_by_id(_database_path(app),vehicle_id)
        if not vehicle:return jsonify(error="Vehicle not found."),404
        return jsonify(recalls=_recall_response(app,vehicle_id,vehicle))

    def history_data():
        return list_vehicles(_database_path(app),request.args.get("q","").strip(),request.args.get("make","").strip(),
          request.args.get("year","").strip(),request.args.get("sort","newest"),request.args.get("page",1),request.args.get("per_page",25))

    @app.get("/history")
    def history():
        items,pagination=history_data();makes,years=vehicle_filters(_database_path(app))
        return render_template("history.html",items=items,pagination=pagination,makes=makes,years=years,filters=request.args)

    @app.get("/api/vehicles")
    def vehicles_api():
        items,pagination=history_data();return jsonify(items=items,pagination=pagination)

    def detail(vehicle_id):
        vehicle=get_vehicle_by_id(_database_path(app),vehicle_id)
        if not vehicle:return None
        return {"vehicle":_vehicle_payload(vehicle),"market":{"listings":get_market_listings(_database_path(app),vehicle_id,100)},
                "recalls":{"items":get_vehicle_recalls(_database_path(app),vehicle_id)}}

    @app.get("/vehicles/<int:vehicle_id>")
    def vehicle_page(vehicle_id):
        data=detail(vehicle_id)
        if not data:return "Vehicle not found.",404
        return render_template("vehicle_detail.html",**data)

    @app.get("/api/vehicles/<int:vehicle_id>")
    def vehicle_api(vehicle_id):
        data=detail(vehicle_id);return (jsonify(data) if data else (jsonify(error="Vehicle not found."),404))

    @app.get("/api/vehicles/<int:vehicle_id>/export.json")
    def json_export(vehicle_id):
        data=detail(vehicle_id)
        if not data:return jsonify(error="Vehicle not found."),404
        doc=export_document(data["vehicle"],data["market"]["listings"],data["recalls"]["items"])
        response=jsonify(doc);response.headers["Content-Disposition"]=f'attachment; filename="{data["vehicle"]["vin"]}_export.json"';return response

    @app.get("/api/vehicles/<int:vehicle_id>/export.csv")
    def csv_download(vehicle_id):
        data=detail(vehicle_id)
        if not data:return jsonify(error="Vehicle not found."),404
        body=export_csv(data["vehicle"],data["market"]["listings"],data["recalls"]["items"])
        return Response(body,mimetype="text/csv",headers={"Content-Disposition":f'attachment; filename="{data["vehicle"]["vin"]}_export.csv"'})
    return app
app=create_app()
if __name__=="__main__":app.run(host=app.config["FLASK_HOST"],port=app.config["FLASK_PORT"],debug=app.config["FLASK_DEBUG"])

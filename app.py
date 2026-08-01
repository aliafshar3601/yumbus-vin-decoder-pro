import logging,time,uuid,os,secrets
from pathlib import Path
from flask import Flask,jsonify,render_template,request,Response,g
from config import BASE_DIR,Config
from database import (get_market_listings,get_vehicle_by_id,init_db,replace_market_listings,
 save_vehicle,replace_vehicle_recalls,get_vehicle_recalls,list_vehicles,vehicle_filters)
from decoder import DecodeError,decode_vin,normalize_vin,validate_vin,group_specifications
from marketcheck import search_similar_vehicles
from recalls import lookup_recalls
from exports import export_document,export_csv
from errors import ApiError,error_response
from api_v1 import bp as api_v1_blueprint
from analytics import record as record_analytics,daily as daily_analytics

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
    result=lookup_recalls(vehicle.get("vin",""),year,vehicle.get("make"),vehicle.get("model"));items=result.recalls;cached=False
    if result.status=="success":replace_vehicle_recalls(_database_path(app),vehicle_id,items,result.lookup_type)
    elif result.status=="no_results":replace_vehicle_recalls(_database_path(app),vehicle_id,[],result.lookup_type)
    elif result.status=="service_error":items=get_vehicle_recalls(_database_path(app),vehicle_id);cached=bool(items)
    return {"status":result.status,"message":result.message,"lookup_type":result.lookup_type,"cached":cached,"items":items}

def create_app(config_overrides=None):
    app=Flask(__name__);app.config.from_object(Config)
    if config_overrides:app.config.update(config_overrides)
    app.config["DATABASE_PATH_RESOLVED"]=_database_path(app)
    (BASE_DIR/"logs").mkdir(exist_ok=True)
    if not app.testing:logging.basicConfig(filename=BASE_DIR/"logs"/"vin_decoder.log",level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    init_db(_database_path(app));app.register_blueprint(api_v1_blueprint)

    @app.before_request
    def request_context():
        incoming=request.headers.get("X-Request-ID","")
        safe=incoming and len(incoming)<=128 and all(32<=ord(c)<=126 for c in incoming)
        g.request_id=incoming if safe else str(uuid.uuid4());g.request_started=time.perf_counter()

    @app.after_request
    def response_context(response):
        response.headers["X-Request-ID"]=getattr(g,"request_id","")
        duration=(time.perf_counter()-getattr(g,"request_started",time.perf_counter()))*1000
        app.logger.info("request_id=%s method=%s route=%s status=%s duration_ms=%.2f",getattr(g,"request_id","-"),request.method,request.path,response.status_code,duration)
        ua=request.headers.get("User-Agent","").lower();track=request.method=="GET" and response.status_code<400 and response.mimetype=="text/html" and not request.path.startswith(("/static/","/api/","/analytics")) and request.path!="/health" and not any(x in ua for x in ("bot","crawler","spider","slurp"))
        visitor=request.cookies.get("yumbus_visitor_id") or str(uuid.uuid4())
        if track:record_analytics(app.config["DATABASE_PATH_RESOLVED"],visitor,request.path)
        if "yumbus_visitor_id" not in request.cookies:response.set_cookie("yumbus_visitor_id",visitor,max_age=31536000,httponly=True,samesite="Lax",secure=request.is_secure)
        return response

    @app.errorhandler(ApiError)
    def api_error(exc):return error_response(exc)
    @app.errorhandler(Exception)
    def unexpected(exc):
        if not request.path.startswith("/api/v1"):raise exc
        app.logger.exception("Unexpected API error request_id=%s",getattr(g,"request_id","-"))
        return error_response(ApiError("internal_error","An unexpected internal error occurred.",500))

    @app.get("/")
    def index():return render_template("index.html")
    @app.get("/health")
    def health():return jsonify(ok=True,service=SERVICE_NAME)
    @app.get("/analytics")
    def analytics_dashboard():
        expected=os.getenv("ANALYTICS_TOKEN","").strip();provided=request.args.get("token","") or request.headers.get("X-Analytics-Token","")
        if not expected or not secrets.compare_digest(expected,provided):return ("Analytics access denied.",403)
        return render_template("analytics.html",rows=daily_analytics(app.config["DATABASE_PATH_RESOLVED"],request.args.get("days",30)),token=provided)
    @app.get("/api/docs")
    def docs():
        html='''<!doctype html><html><head><title>Yumbus API Docs</title><link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css"></head><body><div id="swagger-ui"></div><p><a href="/api/v1/openapi.json">OpenAPI JSON</a></p><script src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js"></script><script>SwaggerUIBundle({url:"/api/v1/openapi.json",dom_id:"#swagger-ui"});</script></body></html>'''
        response=Response(html,mimetype="text/html");response.headers["Content-Security-Policy"]="default-src 'none'; style-src https://unpkg.com; script-src https://unpkg.com 'unsafe-inline'; connect-src 'self'; img-src data:; font-src https://unpkg.com";return response

    @app.post("/api/decode")
    def api_decode():
        payload=request.get_json(silent=True)
        if not isinstance(payload,dict) or "vin" not in payload:return jsonify(error="A VIN is required."),400
        vin=normalize_vin(payload["vin"]);valid,error=validate_vin(vin)
        if not valid:return jsonify(error=error),400
        try:decoded=decode_vin(vin);vehicle_id=save_vehicle(_database_path(app),decoded)
        except DecodeError as exc:return jsonify(error=str(exc)),502
        except Exception:app.logger.exception("Unexpected VIN decode error");return jsonify(error="An unexpected error occurred. Please try again."),500
        vehicle=_vehicle_payload({"id":vehicle_id,**decoded.to_dict()})
        try:market=_market_response(app,vehicle_id,vehicle)
        except Exception:app.logger.exception("Market search failed");market={"status":"service_error","message":"Market inventory is temporarily unavailable.","cached":False,"listings":[]}
        try:recalls=_recall_response(app,vehicle_id,vehicle)
        except Exception:app.logger.exception("Recall search failed");recalls={"status":"service_error","message":"Recall information is temporarily unavailable.","lookup_type":"year_make_model","cached":False,"items":[]}
        return jsonify(vehicle=vehicle,market=market,recalls=recalls)

    @app.post("/api/vehicles/<int:vehicle_id>/market/refresh")
    def market_refresh(vehicle_id):
        vehicle=get_vehicle_by_id(_database_path(app),vehicle_id)
        return (jsonify(market=_market_response(app,vehicle_id,vehicle)) if vehicle else (jsonify(error="Vehicle not found."),404))
    @app.post("/api/vehicles/<int:vehicle_id>/recalls/refresh")
    def recall_refresh(vehicle_id):
        vehicle=get_vehicle_by_id(_database_path(app),vehicle_id)
        return (jsonify(recalls=_recall_response(app,vehicle_id,vehicle)) if vehicle else (jsonify(error="Vehicle not found."),404))
    def history_data():
        return list_vehicles(_database_path(app),request.args.get("q","").strip(),request.args.get("make","").strip(),request.args.get("year","").strip(),request.args.get("sort","newest"),request.args.get("page",1),request.args.get("per_page",25))
    @app.get("/history")
    def history():
        items,pagination=history_data();makes,years=vehicle_filters(_database_path(app));return render_template("history.html",items=items,pagination=pagination,makes=makes,years=years,filters=request.args)
    @app.get("/api/vehicles")
    def vehicles_api():items,pagination=history_data();return jsonify(items=items,pagination=pagination)
    def detail(vehicle_id):
        vehicle=get_vehicle_by_id(_database_path(app),vehicle_id)
        return None if not vehicle else {"vehicle":_vehicle_payload(vehicle),"market":{"listings":get_market_listings(_database_path(app),vehicle_id,100)},"recalls":{"items":get_vehicle_recalls(_database_path(app),vehicle_id)}}
    @app.get("/vehicles/<int:vehicle_id>")
    def vehicle_page(vehicle_id):
        data=detail(vehicle_id);return (render_template("vehicle_detail.html",**data) if data else ("Vehicle not found.",404))
    @app.get("/api/vehicles/<int:vehicle_id>")
    def vehicle_api(vehicle_id):
        data=detail(vehicle_id);return jsonify(data) if data else (jsonify(error="Vehicle not found."),404)
    @app.get("/api/vehicles/<int:vehicle_id>/export.json")
    def json_export(vehicle_id):
        data=detail(vehicle_id)
        if not data:return jsonify(error="Vehicle not found."),404
        response=jsonify(export_document(data["vehicle"],data["market"]["listings"],data["recalls"]["items"]));response.headers["Content-Disposition"]=f'attachment; filename="{data["vehicle"]["vin"]}_export.json"';return response
    @app.get("/api/vehicles/<int:vehicle_id>/export.csv")
    def csv_download(vehicle_id):
        data=detail(vehicle_id)
        if not data:return jsonify(error="Vehicle not found."),404
        return Response(export_csv(data["vehicle"],data["market"]["listings"],data["recalls"]["items"]),mimetype="text/csv",headers={"Content-Disposition":f'attachment; filename="{data["vehicle"]["vin"]}_export.csv"'})
    return app
app=create_app()
if __name__=="__main__":app.run(host=app.config["FLASK_HOST"],port=app.config["FLASK_PORT"],debug=app.config["FLASK_DEBUG"])

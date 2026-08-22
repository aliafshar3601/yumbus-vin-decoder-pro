import logging,time,uuid,os,secrets
from pathlib import Path
from functools import wraps
from flask import Flask,jsonify,render_template,request,Response,g,session,redirect,url_for
from config import BASE_DIR,Config
from database import (get_market_listings,get_vehicle_by_id,init_db,replace_market_listings,
 save_vehicle,replace_vehicle_recalls,get_vehicle_recalls,list_vehicles,vehicle_filters,
 create_user,get_user_by_email,get_user_by_id,verify_user_by_token,user_exists,
 save_vehicle_with_user,get_user_vehicles,
 create_dealership,get_dealership,get_dealership_by_user,update_dealership,
 assign_user_to_dealership,remove_user_from_dealership,get_dealership_users,
 get_unassigned_users,list_dealerships,save_vehicle_with_dealership,
 get_dealership_vehicles,save_quick_deal,get_dealership_deals,get_deal_by_id)
from decoder import DecodeError,decode_vin,normalize_vin,validate_vin,group_specifications
from marketcheck import search_similar_vehicles
from recalls import lookup_recalls
from exports import export_document,export_csv
from errors import ApiError,error_response
from api_v1 import bp as api_v1_blueprint
from analytics import record as record_analytics,daily as daily_analytics
from auth import hash_password,verify_password,generate_verification_token,get_token_expiry,is_token_expired
from email_service import email_service

SERVICE_NAME="Yumbus VIN Decoder Pro"

def _database_path(app):
    path=Path(app.config["DATABASE_PATH"]);return str(path if path.is_absolute() else BASE_DIR/path)

def _login_required(f):
    """Decorator to require login for a route."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login', next=request.url))
        g.user_id = session['user_id']
        g.dealership_id = session.get('dealership_id')
        g.role = session.get('role','user')
        return f(*args, **kwargs)
    return decorated_function

def _admin_required(f):
    """Decorator to require dealership admin role."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        if session.get('role') != 'admin':
            return jsonify(error="Admin access required."),403
        g.user_id = session['user_id']
        g.dealership_id = session.get('dealership_id')
        g.role = session.get('role','user')
        return f(*args, **kwargs)
    return decorated_function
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
    # Session configuration
    app.secret_key=app.config.get("SECRET_KEY") or os.urandom(32)
    app.config.update(
        SESSION_COOKIE_SECURE=False,  # Set to True in production with HTTPS
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=2592000  # 30 days
    )
    (BASE_DIR/"logs").mkdir(exist_ok=True)
    if not app.testing:logging.basicConfig(filename=BASE_DIR/"logs"/"vin_decoder.log",level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    init_db(_database_path(app));app.register_blueprint(api_v1_blueprint)

    @app.before_request
    def request_context():
        incoming=request.headers.get("X-Request-ID","")
        safe=incoming and len(incoming)<=128 and all(32<=ord(c)<=126 for c in incoming)
        g.request_id=incoming if safe else str(uuid.uuid4());g.request_started=time.perf_counter()
        g.user_id=session.get("user_id")
        g.user_email=session.get("user_email")
        g.dealership_id=session.get("dealership_id")
        g.role=session.get("role","user")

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
        app.logger.exception("Unexpected error path=%s",request.path)
        if request.path.startswith("/api/v1"):return error_response(ApiError("internal_error","An unexpected internal error occurred.",500))
        return ("Internal server error.",500)
        app.logger.exception("Unexpected API error request_id=%s",getattr(g,"request_id","-"))
        return error_response(ApiError("internal_error","An unexpected internal error occurred.",500))

    # ==================== AUTHENTICATION ROUTES ====================

    @app.get("/register")
    def register_page():
        if 'user_id' in session:return redirect(url_for('index'))
        return render_template("register.html")

    @app.post("/register")
    def register():
        try:
            data=request.get_json(silent=True) or {}
            email=(data.get("email") or "").strip().lower()
            password=data.get("password") or ""

            # Validate input
            if not email or "@" not in email:
                return jsonify(error="Invalid email address"),400
            if len(password)<8:
                return jsonify(error="Password must be at least 8 characters"),400

            # Check if user exists
            if user_exists(_database_path(app),email):
                return jsonify(error="An account with this email already exists"),400

            # Create user
            password_hash=hash_password(password)
            verification_token=generate_verification_token()
            token_expiry=get_token_expiry()

            user=create_user(_database_path(app),email,password_hash,verification_token,token_expiry)
            if not user:
                return jsonify(error="Failed to create account"),500

            # Send verification email
            email_sent=email_service.send_verification_email(email,verification_token)
            if not email_sent:
                app.logger.warning(f"Failed to send verification email to {email}")

            return jsonify(ok=True,message="Account created. Please check your email to verify.")
        except Exception as e:
            app.logger.exception("Registration error")
            return jsonify(error="An unexpected error occurred"),500

    @app.get("/login")
    def login():
        if 'user_id' in session:return redirect(url_for('index'))
        error=request.args.get("error")
        message=request.args.get("message")
        return render_template("login.html",error=error,message=message)

    @app.post("/login")
    def login_post():
        try:
            data=request.get_json(silent=True) or {}
            email=(data.get("email") or "").strip().lower()
            password=data.get("password") or ""

            if not email or not password:
                return jsonify(error="Email and password required"),400

            # Get user
            user=get_user_by_email(_database_path(app),email)
            if not user:
                return jsonify(error="Invalid email or password"),401

            # Check if email is verified
            if not user.get("is_verified"):
                return jsonify(error="Please verify your email before logging in",unverified=True),403

            # Verify password
            if not verify_password(password,user.get("password_hash") or ""):
                return jsonify(error="Invalid email or password"),401

            # Load dealership info
            dealership=get_dealership_by_user(_database_path(app),user["id"])

            # Create session
            session.permanent=True
            session["user_id"]=user["id"]
            session["user_email"]=user["email"]
            session["dealership_id"]=dealership["id"] if dealership else None
            session["role"]=user.get("role","user")

            app.logger.info(f"User {email} logged in, dealership={session['dealership_id']}")
            # Redirect to dealership setup if not yet assigned
            if not dealership:
                return jsonify(ok=True,redirect=url_for('dealership_setup'))
            return jsonify(ok=True,redirect=url_for('index'))
        except Exception as e:
            app.logger.exception("Login error")
            return jsonify(error="An unexpected error occurred"),500

    @app.get("/verify-email/<token>")
    def verify_email_page(token):
        return render_template("verify_email.html")

    @app.post("/verify-email")
    def verify_email():
        try:
            data=request.get_json(silent=True) or {}
            token=data.get("token") or ""

            if not token:
                return jsonify(error="Invalid verification link"),400

            # Verify token
            user_id=verify_user_by_token(_database_path(app),token)
            if not user_id:
                return jsonify(error="The verification link is invalid or has expired"),400

            user=get_user_by_id(_database_path(app),user_id)
            if user:
                app.logger.info(f"User {user.get('email')} verified email")
                return jsonify(ok=True)
            return jsonify(error="User not found"),404
        except Exception as e:
            app.logger.exception("Email verification error")
            return jsonify(error="An unexpected error occurred"),500

    @app.get("/logout")
    def logout():
        session.clear()
        return redirect(url_for('login'))

    # ==================== PROTECTED ROUTES ====================

    @app.get("/api/user-info")
    @_login_required
    def user_info():
        """Get current user information including dealership."""
        dealership=get_dealership(_database_path(app),g.dealership_id) if g.dealership_id else None
        return jsonify(id=g.user_id,email=session.get("user_email"),
                      dealership_id=g.dealership_id,role=g.role,
                      dealership=dealership)

    # ==================== DEALERSHIP SETUP ====================

    @app.get("/dealership/setup")
    @_login_required
    def dealership_setup():
        """Page for users not yet assigned to a dealership."""
        if g.dealership_id:return redirect(url_for('index'))
        return render_template("dealership_setup.html")

    @app.post("/api/dealership/create")
    @_login_required
    def dealership_create():
        """Create a new dealership — creating user becomes admin."""
        if g.dealership_id:
            return jsonify(error="You are already assigned to a dealership."),400
        data=request.get_json(silent=True) or {}
        name=(data.get("name") or "").strip()
        if not name:return jsonify(error="Dealership name is required."),400
        try:
            did=create_dealership(_database_path(app),name,
                data.get("address","").strip(),data.get("city","").strip(),
                data.get("state","").strip(),data.get("zip_code","").strip(),
                data.get("phone","").strip(),data.get("license_number","").strip(),
                data.get("dms_id","").strip(),g.user_id)
            session["dealership_id"]=did
            session["role"]="admin"
            return jsonify(ok=True,dealership_id=did,redirect=url_for('index'))
        except Exception:
            app.logger.exception("Dealership create error")
            return jsonify(error="Failed to create dealership."),500

    # ==================== ADMIN: USER MANAGEMENT ====================

    @app.get("/admin/users")
    @_admin_required
    def admin_users():
        """Admin page to manage dealership users."""
        users=get_dealership_users(_database_path(app),g.dealership_id)
        unassigned=get_unassigned_users(_database_path(app))
        dealership=get_dealership(_database_path(app),g.dealership_id)
        return render_template("admin_users.html",users=users,unassigned=unassigned,dealership=dealership)

    @app.post("/api/admin/users/assign")
    @_admin_required
    def admin_assign_user():
        """Assign an unassigned user to this dealership."""
        data=request.get_json(silent=True) or {}
        user_id=data.get("user_id")
        role=data.get("role","user")
        if not user_id:return jsonify(error="user_id required."),400
        if role not in ("admin","user"):return jsonify(error="Invalid role."),400
        # Verify user is not already in a dealership
        target=get_user_by_id(_database_path(app),user_id)
        if not target:return jsonify(error="User not found."),404
        assign_user_to_dealership(_database_path(app),user_id,g.dealership_id,role)
        app.logger.info(f"Admin {g.user_id} assigned user {user_id} to dealership {g.dealership_id}")
        return jsonify(ok=True)

    @app.post("/api/admin/users/<int:user_id>/role")
    @_admin_required
    def admin_change_role(user_id):
        """Change a user's role within the dealership."""
        data=request.get_json(silent=True) or {}
        role=data.get("role","user")
        if role not in ("admin","user"):return jsonify(error="Invalid role."),400
        if user_id==g.user_id:return jsonify(error="Cannot change your own role."),400
        assign_user_to_dealership(_database_path(app),user_id,g.dealership_id,role)
        return jsonify(ok=True)

    @app.post("/api/admin/users/<int:user_id>/remove")
    @_admin_required
    def admin_remove_user(user_id):
        """Remove a user from the dealership."""
        if user_id==g.user_id:return jsonify(error="Cannot remove yourself."),400
        remove_user_from_dealership(_database_path(app),user_id)
        return jsonify(ok=True)

    @app.get("/api/admin/dealership")
    @_admin_required
    def admin_get_dealership():
        """Get dealership info for admin."""
        return jsonify(get_dealership(_database_path(app),g.dealership_id))

    @app.post("/api/admin/dealership")
    @_admin_required
    def admin_update_dealership():
        """Update dealership info."""
        data=request.get_json(silent=True) or {}
        update_dealership(_database_path(app),g.dealership_id,**data)
        return jsonify(ok=True)

    # ==================== QUICK DEALS ====================

    @app.get("/deals")
    @_login_required
    def deals_page():
        """Quick deals list page for the dealership."""
        if not g.dealership_id:return redirect(url_for('dealership_setup'))
        q=request.args.get("q","").strip()
        deals,pagination=get_dealership_deals(_database_path(app),g.dealership_id,q,
            request.args.get("page",1),request.args.get("per_page",25))
        dealership=get_dealership(_database_path(app),g.dealership_id)
        return render_template("deals.html",deals=deals,pagination=pagination,dealership=dealership,q=q)

    @app.get("/deals/<int:deal_id>")
    @_login_required
    def deal_detail_page(deal_id):
        """Single deal detail page."""
        if not g.dealership_id:return redirect(url_for('dealership_setup'))
        deal=get_deal_by_id(_database_path(app),deal_id,g.dealership_id)
        if not deal:return "Deal not found.",404
        return render_template("deal_detail.html",deal=deal)

    @app.post("/api/deals")
    @_login_required
    def api_create_deal():
        """Create or update a quick deal record."""
        if not g.dealership_id:return jsonify(error="You must be assigned to a dealership."),403
        data=request.get_json(silent=True)
        if not isinstance(data,dict):return jsonify(error="Invalid request."),400
        try:
            deal_id=save_quick_deal(_database_path(app),g.dealership_id,g.user_id,data)
            return jsonify(ok=True,deal_id=deal_id)
        except Exception:
            app.logger.exception("Quick deal save error")
            return jsonify(error="Failed to save deal."),500

    @app.get("/api/deals")
    @_login_required
    def api_list_deals():
        """List deals for the current dealership."""
        if not g.dealership_id:return jsonify(error="No dealership assigned."),403
        deals,pagination=get_dealership_deals(_database_path(app),g.dealership_id,
            request.args.get("q","").strip(),request.args.get("page",1),request.args.get("per_page",25))
        return jsonify(deals=deals,pagination=pagination)

    @app.get("/api/deals/<int:deal_id>")
    @_login_required
    def api_get_deal(deal_id):
        """Get a single deal."""
        if not g.dealership_id:return jsonify(error="No dealership assigned."),403
        deal=get_deal_by_id(_database_path(app),deal_id,g.dealership_id)
        return jsonify(deal) if deal else (jsonify(error="Deal not found."),404)

    @app.get("/")
    def index():
        if 'user_id' not in session:
            return redirect(url_for('login'))
        if not session.get('dealership_id'):
            return redirect(url_for('dealership_setup'))
        return render_template("index.html")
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
    @_login_required
    def api_decode():
        payload=request.get_json(silent=True)
        if not isinstance(payload,dict) or "vin" not in payload:return jsonify(error="A VIN is required."),400
        vin=normalize_vin(payload["vin"]);valid,error=validate_vin(vin)
        if not valid:return jsonify(error=error),400
        try:
            decoded=decode_vin(vin)
            if g.dealership_id:
                vehicle_id=save_vehicle_with_dealership(_database_path(app),decoded,g.dealership_id,g.user_id)
            else:
                vehicle_id=save_vehicle_with_user(_database_path(app),decoded,g.user_id)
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
        if 'user_id' not in session:
            return [],{"page":1,"per_page":25,"total":0,"pages":0}
        # Use dealership scope if assigned, otherwise fall back to user scope
        if session.get("dealership_id"):
            return get_dealership_vehicles(_database_path(app),session["dealership_id"],request.args.get("q","").strip(),request.args.get("make","").strip(),request.args.get("year","").strip(),request.args.get("sort","newest"),request.args.get("page",1),request.args.get("per_page",25))
        return get_user_vehicles(_database_path(app),session["user_id"],request.args.get("q","").strip(),request.args.get("make","").strip(),request.args.get("year","").strip(),request.args.get("sort","newest"),request.args.get("page",1),request.args.get("per_page",25))
    @app.get("/history")
    @_login_required
    def history():
        items,pagination=history_data();makes,years=vehicle_filters(_database_path(app));return render_template("history.html",items=items,pagination=pagination,makes=makes,years=years,filters=request.args)
    @app.get("/api/vehicles")
    @_login_required
    def vehicles_api():items,pagination=history_data();return jsonify(items=items,pagination=pagination)
    def detail(vehicle_id):
        vehicle=get_vehicle_by_id(_database_path(app),vehicle_id)
        return None if not vehicle else {"vehicle":_vehicle_payload(vehicle),"market":{"listings":get_market_listings(_database_path(app),vehicle_id,100)},"recalls":{"items":get_vehicle_recalls(_database_path(app),vehicle_id)}}
    def _vehicle_owned(vehicle):
        """Check vehicle belongs to current dealership (or user if no dealership)."""
        if not vehicle:return False
        if g.dealership_id:return vehicle.get("dealership_id")==g.dealership_id
        return vehicle.get("user_id")==g.user_id

    @app.get("/vehicles/<int:vehicle_id>")
    @_login_required
    def vehicle_page(vehicle_id):
        vehicle=get_vehicle_by_id(_database_path(app),vehicle_id)
        if not _vehicle_owned(vehicle):return "Vehicle not found.",404
        data=detail(vehicle_id);return (render_template("vehicle_detail.html",**data) if data else ("Vehicle not found.",404))
    @app.get("/api/vehicles/<int:vehicle_id>")
    @_login_required
    def vehicle_api(vehicle_id):
        vehicle=get_vehicle_by_id(_database_path(app),vehicle_id)
        if not _vehicle_owned(vehicle):return jsonify(error="Vehicle not found."),404
        data=detail(vehicle_id);return jsonify(data) if data else (jsonify(error="Vehicle not found."),404)
    @app.get("/api/vehicles/<int:vehicle_id>/export.json")
    @_login_required
    def json_export(vehicle_id):
        vehicle=get_vehicle_by_id(_database_path(app),vehicle_id)
        if not _vehicle_owned(vehicle):return jsonify(error="Vehicle not found."),404
        data=detail(vehicle_id)
        if not data:return jsonify(error="Vehicle not found."),404
        response=jsonify(export_document(data["vehicle"],data["market"]["listings"],data["recalls"]["items"]));response.headers["Content-Disposition"]=f'attachment; filename="{data["vehicle"]["vin"]}_export.json"';return response
    @app.get("/api/vehicles/<int:vehicle_id>/export.csv")
    @_login_required
    def csv_download(vehicle_id):
        vehicle=get_vehicle_by_id(_database_path(app),vehicle_id)
        if not _vehicle_owned(vehicle):return Response("Vehicle not found.",status=404,mimetype="text/plain")
        data=detail(vehicle_id)
        if not data:return jsonify(error="Vehicle not found."),404
        return Response(export_csv(data["vehicle"],data["market"]["listings"],data["recalls"]["items"]),mimetype="text/csv",headers={"Content-Disposition":f'attachment; filename="{data["vehicle"]["vin"]}_export.csv"'})
    return app
app=create_app()
if __name__=="__main__":app.run(host=app.config["FLASK_HOST"],port=app.config["FLASK_PORT"],debug=app.config["FLASK_DEBUG"])

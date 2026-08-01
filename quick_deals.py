import json,re
from datetime import UTC,datetime
from decimal import Decimal,InvalidOperation,ROUND_HALF_UP,localcontext
from database import _connect,get_vehicle_by_id

CENT=Decimal("0.01")
EMAIL=re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ZIP=re.compile(r"^\d{5}(?:-\d{4})?$")
TERMS={24,36,48,60,72,84}
LIMITS={"first_name":100,"last_name":100,"company_name":200,"phone":40,"mobile":40,"email":254,"street_address":200,"address_line_2":200,"city":100,"state":50,"zip_code":10,"notes":2000}

class Validation(Exception):
 def __init__(self,message,fields=None,code="validation_error",status=400):self.message,self.fields,self.code,self.status=message,fields or {},code,status;super().__init__(message)

def prospect(data):
 if not isinstance(data,dict):raise Validation("Customer information is required.",{"customer":"Must be an object."})
 out={};errors={}
 for key,limit in LIMITS.items():
  value=data.get(key,"")
  if value is None:value=""
  if not isinstance(value,str):errors[key]="Must be text.";continue
  value=value.strip()
  if len(value)>limit:errors[key]=f"Must be {limit} characters or fewer."
  out[key]=value
 if not any(out.get(key) for key in ("company_name","first_name","last_name")):
  message="Enter either a company name or contact name before saving."
  errors["customer_name"]=message
 if out.get("email") and not EMAIL.fullmatch(out["email"]):errors["email"]="Enter a valid email address."
 if out.get("zip_code") and not ZIP.fullmatch(out["zip_code"]):errors["zip_code"]="Enter a 5-digit ZIP or ZIP+4."
 if errors:
  message=errors.get("customer_name") or "Correct the highlighted customer fields."
  raise Validation(message,errors)
 out["email"]=out["email"].lower();return out

def number(data,key,maximum):
 value=data.get(key,"0")
 if isinstance(value,bool):raise Validation("Deal information is invalid.",{key:"Enter a valid number."})
 try:value=Decimal(str(value).replace(",","").strip())
 except (InvalidOperation,AttributeError):raise Validation("Deal information is invalid.",{key:"Enter a valid number."})
 if not value.is_finite() or value<0 or value>maximum:raise Validation("Deal information is invalid.",{key:f"Enter a value from 0 to {maximum}."})
 return value

def calculate(data):
 if not isinstance(data,dict):raise Validation("Deal information is required.",{"deal":"Must be an object."})
 cap=Decimal("999999999.99");cash=number(data,"cash_price",cap);down=number(data,"cash_down_payment",cap);trade=number(data,"trade_in_credit",cap);payoff=number(data,"payoff_balance",cap);accessories=number(data,"accessories",cap);dmv=number(data,"dmv_fees",cap);registration=number(data,"registration_fees",cap);taxrate=number(data,"sales_tax_rate",Decimal(100));apr=number(data,"apr",Decimal("29.99"));include=data.get("include_sales_tax",False)
 if not isinstance(include,bool):raise Validation("Deal information is invalid.",{"include_sales_tax":"Must be true or false."})
 try:term=int(data.get("loan_term_months"))
 except (TypeError,ValueError):term=0
 errors={}
 if cash<=0:errors["cash_price"]="Cash price must be greater than zero."
 if down>cash:errors["cash_down_payment"]="Down payment cannot exceed cash price."
 principal=cash-down-trade
 if principal<0:errors["trade_in_credit"]="Down payment and trade-in cannot exceed cash price."
 if term not in TERMS:errors["loan_term_months"]="Select a valid loan term."
 if errors:raise Validation("Correct the highlighted deal fields.",errors)
 # Trade-in sales-tax treatment varies by jurisdiction and should become configurable.
 taxable=max(cash-trade,Decimal(0));tax=taxable*taxrate/100 if include else Decimal(0);financed=principal+registration+payoff+accessories+dmv+tax
 with localcontext() as ctx:
  ctx.prec=36
  if apr==0:monthly=financed/term
  else:rate=apr/12/100;factor=(1+rate)**term;monthly=financed*rate*factor/(factor-1)
 quantize=lambda value:value.quantize(CENT,rounding=ROUND_HALF_UP);monthly=quantize(monthly);total=quantize(monthly*term)
 return {"cash_price":quantize(cash),"cash_down_payment":quantize(down),"trade_in_credit":quantize(trade),"payoff_balance":quantize(payoff),"accessories":quantize(accessories),"dmv_fees":quantize(dmv),"registration_fees":quantize(registration),"sales_tax_rate":taxrate.quantize(Decimal(".0001")),"include_sales_tax":include,"sales_tax_amount":quantize(tax),"amount_financed":quantize(financed),"apr":apr.quantize(Decimal(".0001")),"loan_term_months":term,"estimated_monthly_payment":monthly,"total_of_payments":total,"total_interest_paid":quantize(total-quantize(financed))}

def cents(value):return int((value*100).to_integral_value(rounding=ROUND_HALF_UP))
def money(value):return f"{Decimal(value)/100:.2f}"
def summary(row):return {"quick_deal_id":row["id"],"prospect_id":row["prospect_id"],"vehicle_id":row["vehicle_id"],"estimated_monthly_payment":money(row["estimated_monthly_payment_cents"])}

def create(path,vehicle_id,pdata,ddata,key):
 try:vehicle_id=int(vehicle_id)
 except (TypeError,ValueError):raise Validation("A successfully decoded vehicle is required.",{"vehicle_id":"Decode a vehicle before saving."},"invalid_vehicle")
 vehicle=get_vehicle_by_id(path,vehicle_id)
 if not vehicle or not vehicle.get("vin"):raise Validation("A successfully decoded vehicle is required.",{"vehicle_id":"Decoded vehicle was not found."},"invalid_vehicle")
 customer=prospect(pdata)
 if not isinstance(key,str) or not 8<=len(key.strip())<=100:raise Validation("A valid idempotency key is required.",{"idempotency_key":"Must be 8 to 100 characters."})
 deal=calculate(ddata);now=datetime.now(UTC).isoformat();columns=tuple(LIMITS)
 with _connect(path) as connection:
  old=connection.execute("SELECT * FROM quick_deals WHERE idempotency_key=?",(key.strip(),)).fetchone()
  if old:return summary(old),False
  connection.execute(f"INSERT INTO prospects({','.join(columns)},created_at,updated_at) VALUES({','.join('?' for _ in columns)},?,?)",[customer[key] or None for key in columns]+[now,now])
  prospect_id=connection.execute("SELECT last_insert_rowid()").fetchone()[0]
  raw=vehicle.get("raw_json")
  values=(prospect_id,vehicle_id,key.strip(),vehicle.get("vin"),vehicle.get("year"),vehicle.get("make"),vehicle.get("model"),vehicle.get("style") or vehicle.get("trim"),1,json.dumps(raw,default=str) if raw else None,*[cents(deal[x]) for x in ("cash_price","cash_down_payment","trade_in_credit","registration_fees","payoff_balance","accessories","dmv_fees")],str(deal["sales_tax_rate"]),int(deal["include_sales_tax"]),cents(deal["sales_tax_amount"]),cents(deal["amount_financed"]),str(deal["apr"]),deal["loan_term_months"],cents(deal["estimated_monthly_payment"]),cents(deal["total_of_payments"]),cents(deal["total_interest_paid"]),now,now)
  names="prospect_id,vehicle_id,idempotency_key,vin_snapshot,year_snapshot,make_snapshot,model_snapshot,trim_snapshot,decoded_success,raw_decode_data,cash_price_cents,cash_down_payment_cents,trade_in_credit_cents,registration_fees_cents,payoff_balance_cents,accessories_cents,dmv_fees_cents,sales_tax_rate,include_sales_tax,sales_tax_amount_cents,amount_financed_cents,apr,loan_term_months,estimated_monthly_payment_cents,total_of_payments_cents,total_interest_paid_cents,created_at,updated_at"
  connection.execute(f"INSERT INTO quick_deals({names}) VALUES("+','.join('?' for _ in values)+")",values)
  row=connection.execute("SELECT * FROM quick_deals WHERE id=last_insert_rowid()").fetchone()
 return summary(row),True

def save_customer(path,deal_id,data):
 customer=prospect(data);now=datetime.now(UTC).isoformat();columns=tuple(LIMITS)
 with _connect(path) as connection:
  deal=connection.execute("SELECT prospect_id FROM quick_deals WHERE id=?",(deal_id,)).fetchone()
  if not deal:raise Validation("Quick Deal record not found.",{},"quick_deal_not_found",404)
  prospect_id=deal["prospect_id"]
  if prospect_id:
   assignments=','.join(f"{key}=?" for key in columns)
   connection.execute(f"UPDATE prospects SET {assignments},updated_at=? WHERE id=?",[customer[key] or None for key in columns]+[now,prospect_id])
  else:
   connection.execute(f"INSERT INTO prospects({','.join(columns)},created_at,updated_at) VALUES({','.join('?' for _ in columns)},?,?)",[customer[key] or None for key in columns]+[now,now])
   prospect_id=connection.execute("SELECT last_insert_rowid()").fetchone()[0]
   connection.execute("UPDATE quick_deals SET prospect_id=?,updated_at=? WHERE id=?",(prospect_id,now,deal_id))
 return get(path,deal_id)

PROSPECT_SELECT=','.join(f"p.{key} p_{key}" for key in LIMITS)
SELECT=f"SELECT q.*,q.id deal_id,q.created_at deal_created_at,p.id p_id,{PROSPECT_SELECT} FROM quick_deals q LEFT JOIN prospects p ON p.id=q.prospect_id"

def record(row):
 if not row:return None
 item=dict(row);deal={"sales_tax_rate":str(item["sales_tax_rate"]),"include_sales_tax":bool(item["include_sales_tax"]),"apr":str(item["apr"]),"loan_term_months":item["loan_term_months"]}
 for public,column in (("cash_price","cash_price_cents"),("cash_down_payment","cash_down_payment_cents"),("trade_in_credit","trade_in_credit_cents"),("payoff_balance","payoff_balance_cents"),("accessories","accessories_cents"),("dmv_fees","dmv_fees_cents"),("registration_fees","registration_fees_cents"),("sales_tax_amount","sales_tax_amount_cents"),("amount_financed","amount_financed_cents"),("estimated_monthly_payment","estimated_monthly_payment_cents"),("total_of_payments","total_of_payments_cents"),("total_interest_paid","total_interest_paid_cents")):deal[public]=money(item[column])
 customer=None
 if item.get("p_id"):customer={"id":item["p_id"],**{key:item.get(f"p_{key}") for key in LIMITS}}
 return {"id":item["deal_id"],"quick_deal_id":item["deal_id"],"prospect_id":item["prospect_id"],"vehicle_id":item["vehicle_id"],"decoded_success":bool(item["decoded_success"]),"created_at":item["deal_created_at"],"prospect":customer,"customer":customer,"vehicle":{"vin":item["vin_snapshot"],"year":item["year_snapshot"],"make":item["make_snapshot"],"model":item["model_snapshot"],"trim":item["trim_snapshot"]},"deal":deal}

def listing(path,args):
 try:page=max(1,int(args.get("page",1)));per_page=min(100,max(1,int(args.get("per_page",20))))
 except (TypeError,ValueError):raise Validation("Pagination values are invalid.",{"page":"Use positive integers."})
 where=[];params=[];search=(args.get("search") or args.get("prospect_name") or "").strip()
 if search:
  where.append("(p.first_name LIKE ? OR p.last_name LIKE ? OR p.company_name LIKE ? OR p.phone LIKE ? OR p.email LIKE ? OR q.vin_snapshot LIKE ? OR q.year_snapshot LIKE ? OR q.make_snapshot LIKE ? OR q.model_snapshot LIKE ?)");params += [f"%{search}%"]*9
 for key,column in (("vin","q.vin_snapshot"),("email","p.email"),("phone","p.phone")):
  value=(args.get(key) or "").strip()
  if value:where.append(f"{column} LIKE ?");params.append(f"%{value}%")
 for key,operator in (("date_from",">="),("date_to","<=")):
  value=(args.get(key) or "").strip()
  if value:
   try:datetime.fromisoformat(value)
   except ValueError:raise Validation("Date filter is invalid.",{key:"Use ISO date format."})
   where.append(f"q.created_at {operator} ?");params.append(value+("T23:59:59.999999+00:00" if key=="date_to" and "T" not in value else ""))
 clause=" WHERE "+" AND ".join(where) if where else ""
 with _connect(path) as connection:
  total=connection.execute("SELECT COUNT(*) FROM quick_deals q LEFT JOIN prospects p ON p.id=q.prospect_id"+clause,params).fetchone()[0]
  rows=connection.execute(SELECT+clause+" ORDER BY q.created_at DESC,q.id DESC LIMIT ? OFFSET ?",params+[per_page,(page-1)*per_page]).fetchall()
 return [record(row) for row in rows],{"page":page,"per_page":per_page,"total_items":total,"total_pages":int((total+per_page-1)/per_page)}

def get(path,deal_id):
 with _connect(path) as connection:row=connection.execute(SELECT+" WHERE q.id=?",(deal_id,)).fetchone()
 return record(row)


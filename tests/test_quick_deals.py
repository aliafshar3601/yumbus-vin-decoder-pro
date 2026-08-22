import sqlite3
from decimal import Decimal
import pytest
from app import create_app
from database import save_vehicle
from models import Vehicle
from quick_deals import calculate
VIN="1HGCM82633A004352"
@pytest.fixture
def app(tmp_path):return create_app({"TESTING":True,"DATABASE_PATH":str(tmp_path/"deals.db"),"MARKET_PROVIDER":"none"})
@pytest.fixture
def client(app):return app.test_client()
@pytest.fixture
def vehicle_id(app):return save_vehicle(app.config["DATABASE_PATH_RESOLVED"],Vehicle(VIN,"2003","HONDA","Accord","EX","","Sedan","EX",{}))
def deal(**changes):
 data={"cash_price":"65000.00","cash_down_payment":"5000.00","trade_in_credit":"10000.00","registration_fees":"850.00","payoff_balance":"0","accessories":"0","dmv_fees":"0","sales_tax_rate":"0","include_sales_tax":False,"apr":"7.99","loan_term_months":60};data.update(changes);return data
def customer(**changes):
 data={"first_name":"Jane","last_name":"Smith","company_name":"","phone":"818-555-0100","mobile":"","email":"jane@example.com","street_address":"1 Main St","address_line_2":"Suite 2","city":"Canoga Park","state":"CA","zip_code":"91303","notes":""};data.update(changes);return data
def post(client,vehicle_id,deal_data=None,customer_data=None,key="unique-key-123"):
 return client.post("/api/v1/quick-deals",json={"vehicle_id":vehicle_id,"prospect":customer_data or customer(),"deal":deal_data or deal()},headers={"Idempotency-Key":key})
def test_save_requires_decoded_vehicle_and_customer(client,vehicle_id):
 assert client.post("/api/v1/quick-deals",json={"prospect":customer(),"deal":deal()},headers={"Idempotency-Key":"missing-vehicle"}).status_code==400
 response=client.post("/api/v1/quick-deals",json={"vehicle_id":vehicle_id,"deal":deal()},headers={"Idempotency-Key":"missing-customer"});assert response.status_code==400 and "customer" in response.get_json()["error"]["details"]["fields"]
def test_save_links_vehicle_customer_and_snapshot(client,vehicle_id):
 saved=post(client,vehicle_id).get_json()["data"];detail=client.get(f'/api/v1/quick-deals/{saved["quick_deal_id"]}').get_json()["data"]
 assert detail["vehicle"]=={"vin":VIN,"year":"2003","make":"HONDA","model":"Accord","trim":"EX"};assert detail["customer"]["first_name"]=="Jane" and detail["customer"]["address_line_2"]=="Suite 2"
def test_trade_registration_and_apr_calculation():
 result=calculate(deal());assert result["amount_financed"]==Decimal("50850.00") and result["trade_in_credit"]==Decimal("10000.00") and result["registration_fees"]==Decimal("850.00") and result["estimated_monthly_payment"]==Decimal("1030.81")
def test_zero_apr_and_rounding():
 result=calculate(deal(apr="0"));assert result["estimated_monthly_payment"]==Decimal("847.50") and result["total_of_payments"]==Decimal("50850.00")
def test_tax_uses_cash_less_trade_basis():
 result=calculate(deal(sales_tax_rate="10",include_sales_tax=True));assert result["sales_tax_amount"]==Decimal("5500.00") and result["amount_financed"]==Decimal("56350.00")
@pytest.mark.parametrize("changes,field",[({"cash_price":"-1"},"cash_price"),({"cash_down_payment":"-1"},"cash_down_payment"),({"trade_in_credit":"-1"},"trade_in_credit"),({"registration_fees":"-1"},"registration_fees"),({"cash_down_payment":"60000","trade_in_credit":"10000"},"trade_in_credit"),({"apr":"-1"},"apr"),({"loan_term_months":12},"loan_term_months"),({"sales_tax_rate":"101"},"sales_tax_rate")])
def test_server_validation(client,vehicle_id,changes,field):
 response=post(client,vehicle_id,deal(**changes),key=f"invalid-{field}");assert response.status_code==400 and field in response.get_json()["error"]["details"]["fields"]
def test_persistence_and_detail_return_new_fields(client,app,vehicle_id):
 saved=post(client,vehicle_id).get_json()["data"];detail=client.get(f'/api/v1/quick-deals/{saved["quick_deal_id"]}').get_json()["data"]
 assert detail["deal"]["trade_in_credit"]=="10000.00" and detail["deal"]["registration_fees"]=="850.00"
 with sqlite3.connect(app.config["DATABASE_PATH_RESOLVED"]) as connection:assert connection.execute("SELECT trade_in_credit_cents,registration_fees_cents FROM quick_deals").fetchone()==(1000000,85000)
def test_registration_column_defaults_existing_records_to_zero(app):
 with sqlite3.connect(app.config["DATABASE_PATH_RESOLVED"]) as connection:
  info={row[1]:row for row in connection.execute("PRAGMA table_info(quick_deals)")};assert info["registration_fees_cents"][4]=="0"
def test_idempotency_prevents_duplicate(client,app,vehicle_id):
 first=post(client,vehicle_id);second=post(client,vehicle_id);assert first.status_code==201 and second.status_code==200 and first.get_json()["data"]==second.get_json()["data"]
 with sqlite3.connect(app.config["DATABASE_PATH_RESOLVED"]) as connection:assert connection.execute("SELECT COUNT(*) FROM quick_deals").fetchone()[0]==1 and connection.execute("SELECT COUNT(*) FROM prospects").fetchone()[0]==1
def test_customer_update_and_blank_rejection(client,vehicle_id):
 saved=post(client,vehicle_id).get_json()["data"];url=f'/api/v1/quick-deals/{saved["quick_deal_id"]}/customer';assert client.post(url,json={}).status_code==400;updated=client.post(url,json={"company_name":"Updated Co"}).get_json()["data"];assert updated["customer"]["company_name"]=="Updated Co"
def test_list_search_and_stored_fields(client,vehicle_id):
 post(client,vehicle_id);data=client.get(f"/api/v1/quick-deals?search={VIN}").get_json();assert data["meta"]["pagination"]["total_items"]==1 and data["data"][0]["deal"]["registration_fees"]=="850.00"

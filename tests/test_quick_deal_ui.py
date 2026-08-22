from pathlib import Path
import pytest
from app import create_app
@pytest.fixture
def client(tmp_path):return create_app({"TESTING":True,"DATABASE_PATH":str(tmp_path/"ui.db")}).test_client()
ROOT=Path(__file__).resolve().parents[1]
def src(name):return (ROOT/"static"/name).read_text()
def test_quick_deal_visible_before_vin_or_decode(client):
 html=client.get("/").get_data(as_text=True);assert 'id="quick-deal-toggle"' in html and 'aria-controls="quick-deal-modal" hidden' not in html

def test_quick_deal_opens_and_calculates_without_vehicle():
 js=src("quick-deal.js");assert 'toggle.addEventListener("click",open)' in js and "function open(){if(!currentVehicle)return" not in js
 assert "calc.disabled=!valid" in js and "save.disabled=!valid||saving||!currentVehicle||!currentCustomer" in js

def test_calculator_only_message_and_vehicle_status(client):
 html=client.get("/").get_data(as_text=True);assert "No decoded vehicle attached" in html and "You can calculate a payment now. Decode a VIN before saving the deal." in html

def test_visibility_is_independent_of_decode_success_or_failure():
 app=src("app.js");js=src("quick-deal.js");assert "QuickDealUI?.clearVehicle()" in app and "QuickDealUI?.setVehicle(vehicle)" in app
 assert "toggle.hidden=!currentVehicle" not in js and "toggle.hidden=true" not in js and "toggle.hidden=false" in js
 assert "clearVehicle(){currentVehicle=null;render()}" in js

def test_successful_decode_attaches_and_replacement_resets_deal():
 js=src("quick-deal.js");assert "currentVehicle=vehicle?.id?vehicle:null" in js and "currentVehicle?.id!==vehicle?.id" in js and "resetDeal()" in js

def test_customer_button_and_existing_modal_are_connected_once(client):
 html=client.get("/").get_data(as_text=True);js=src("quick-deal.js");assert 'id="quick-deal-customer"' in html and 'aria-controls="customer-modal"' in html and 'aria-expanded="false"' in html;assert js.count('customerButton.addEventListener("click",openCustomer)')==1 and "function openCustomer()" in js and "customerModal.hidden=false" in js and "saveDeal()" not in js[js.index("function openCustomer()"):js.index("function closeCustomer()") ]
def test_customer_draft_close_focus_summary_and_keyboard(client):
 html=client.get("/").get_data(as_text=True);js=src("quick-deal.js");assert "currentCustomer=customerValues()" in js and "renderCustomer()" in js and "customerButton.focus()" in js and 'e.key==="Escape"' in js;assert "No customer selected" in html and "Edit Customer" in html
def test_customer_fields_are_separate_and_complete(client):
 html=client.get("/").get_data(as_text=True);main=html.split('id="quick-deal-form"',1)[1].split('</form>',1)[0];form=html.split('id="customer-form"',1)[1].split('</form>',1)[0];assert 'id="customer-first-name"' not in main
 for field in ("first-name","last-name","company","phone","email","address","address-2","city","state","zip","notes"):assert f'id="customer-{field}"' in form
def test_new_payment_fields_and_complete_summary(client):
 html=client.get("/").get_data(as_text=True);js=src("quick-deal.js");assert 'id="trade-in"' in html and 'id="registration-fees"' in html and 'id="sales-tax"' in html and 'id="include-sales-tax"' in html
 for label in ("Trade-In Credit","Registration Fees","Sales Tax","Amount Financed","Total of Payments","Total Interest Paid"):assert label in html
 assert "Math.max(v.cashPrice-v.tradeIn,0)" in js and "v.cashPrice-v.cashDown-v.tradeIn+v.registration+tax" in js
def test_stored_records_button_list_and_details(client):
 html=client.get("/").get_data(as_text=True);js=src("quick-deal.js");assert "Stored Quick Deals" in html and 'id="stored-deals-modal"' in html and "Loading saved Quick Deals" in js and "View Details" in js;assert '"Trade-In Credit",fmt' in js and '"Registration Fees",fmt' in js
def test_responsive_wide_layout_without_horizontal_scroll():
 css=src("quick-deal.css");assert "1320px" in css and "overflow-x:hidden" in css and "repeat(3,minmax(0,1fr))" in css and "@media(max-width:760px)" in css and ".quick-deal-layout,.quick-deal-fields,.customer-fields,.stored-list{grid-template-columns:1fr}" in css
def test_decode_recall_market_and_safe_rendering_compatibility():
 app=src("app.js");js=src("quick-deal.js");assert 'fetch("/api/decode"' in app and "displayRecalls" in app and "displayMarket" in app and ".innerHTML" not in js and "document.createElement" in js

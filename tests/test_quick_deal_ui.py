from pathlib import Path
import pytest
from app import create_app

@pytest.fixture
def client(tmp_path):
 return create_app({"TESTING":True,"DATABASE_PATH":str(tmp_path/"quick-deal.db")}).test_client()
ROOT=Path(__file__).resolve().parents[1]
def src(n):return (ROOT/"static"/n).read_text()
def test_quick_deal_hidden_before_decode(client):
 h=client.get("/").get_data(as_text=True);assert 'id="quick-deal-toggle"' in h and 'aria-controls="quick-deal-modal" hidden' in h
def test_modal_opens_closes_and_is_accessible(client):
 h=client.get("/").get_data(as_text=True);j=src("quick-deal.js");assert 'role="dialog"' in h and 'aria-modal="true"' in h;assert 'toggle.addEventListener("click",open)' in j and 'data-deal-close' in h and 'e.key==="Escape"' in j
def test_payment_formulas_tax_and_trade_in():
 j=src("quick-deal.js");assert 'financedAmount/v.term' in j and 'financedAmount*r*p/(p-1)' in j;assert 'v.cashPrice-v.cashDown-v.tradeIn' in j and 'v.includeSalesTax?(v.cashPrice+v.accessories)*v.salesTax/100:0' in j
def test_validation_reset_and_auto_update():
 j=src("quick-deal.js");assert 'Down payment cannot exceed cash price.' in j and 'Trade-in credit cannot exceed cash price.' in j and 'APR must be between 0.00% and 29.99%.' in j;assert 'button.disabled=!valid' in j and 'form.addEventListener("input",render)' in j and 'form.addEventListener("reset"' in j
def test_visibility_close_and_existing_decode_compatibility():
 a=src("app.js");assert 'window.QuickDealUI?.show()' in a and 'window.QuickDealUI?.hide()' in a and 'fetch("/api/decode"' in a
def test_responsive_layout():
 c=src("quick-deal.css");assert '@media(max-width:760px)' in c and '.quick-deal-layout,.quick-deal-fields{grid-template-columns:1fr}' in c

def test_payoff_accessories_and_dmv_are_financed_and_accessories_are_taxable(client):
 h=client.get("/").get_data(as_text=True);j=src("quick-deal.js")
 assert all(f'id="{x}"' in h for x in ("payoff-balance","accessories","dmv-fees"))
 assert 'baseLoanAmount+v.payoffBalance+v.accessories+v.dmvFees+tax' in j
 assert '(v.cashPrice+v.accessories)*v.salesTax/100' in j
 assert '["payoffBalance","accessories","dmvFees"]' in j

def test_new_amounts_reset_format_and_appear_in_summary(client):
 h=client.get("/").get_data(as_text=True);j=src("quick-deal.js")
 assert all(f'id="summary-{x}"' in h for x in ("payoff","accessories","dmv"))
 assert 'f.payoffBalance.value="0.00"' in j and 'f.accessories.value="0.00"' in j and 'f.dmvFees.value="0.00"' in j
 assert '[f.cashPrice,f.cashDown,f.tradeIn,f.payoffBalance,f.accessories,f.dmvFees]' in j

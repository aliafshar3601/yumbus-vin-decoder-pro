from pathlib import Path

import pytest

from app import create_app

ROOT = Path(__file__).resolve().parents[1]

@pytest.fixture
def client(tmp_path):
    app = create_app({"TESTING": True, "DATABASE_PATH": str(tmp_path / "recall-ui.db")})
    return app.test_client()

def test_recall_button_and_panel_are_hidden_before_decode(client):
    html = client.get("/").get_data(as_text=True)
    assert 'id="recall-toggle"' in html
    assert 'aria-expanded="false"' in html
    assert 'aria-controls="recall-results"' in html
    assert 'aria-controls="recall-results" hidden' in html
    assert 'id="recall-results"' in html and 'aria-labelledby="recall-title" hidden' in html

def test_recall_content_is_separate_from_vehicle_summary(client):
    html = client.get("/").get_data(as_text=True)
    summary = html.split('id="results"', 1)[1].split('</section>', 1)[0]
    assert "Safety Recall Data" in summary
    assert 'id="recall-grid"' not in summary
    assert 'id="recall-state"' not in summary

def test_recall_panel_open_close_and_decode_compatibility_are_wired():
    js = (ROOT / "static" / "app.js").read_text()
    assert 'recallToggle.hidden = false' in js
    assert 'recallToggle.addEventListener("click"' in js
    assert 'recallToggle.setAttribute("aria-expanded",String(opening))' in js
    assert 'recallClose.focus()' in js
    assert 'recallClose.addEventListener("click",()=>closeRecalls({restoreFocus:true}))' in js
    assert 'displayRecalls(data.recalls || {status:"service_error",items:[]})' in js
    assert 'fetch("/api/decode"' in js

def test_recall_states_warnings_and_safe_rendering():
    js = (ROOT / "static" / "app.js").read_text()
    assert "No safety recalls were found for this vehicle." in js
    assert "Safety recall data is currently unavailable." in js
    assert "Warning: Park It / Do Not Drive" in js
    assert "Warning: Park Outside" in js
    assert 'addMeta(card,"Manufacturer",x.manufacturer)' in js
    assert 'addMeta(card,"Report received date",x.report_received_date)' in js
    assert 'addMeta(card,"Source",x.source)' in js
    assert "innerHTML" not in js

def test_recall_toggle_does_not_request_recall_data():
    js = (ROOT / "static" / "app.js").read_text()
    toggle_handler = js.split('recallToggle.addEventListener("click"', 1)[1].split(";\n", 1)[0]
    assert "fetch(" not in toggle_handler

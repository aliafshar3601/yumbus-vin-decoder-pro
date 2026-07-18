from datetime import UTC,datetime,timedelta
from services import _age,build_market_summary,build_recall_summary
def test_freshness():assert _age(datetime.now(UTC).isoformat(),60)["status"]=="fresh"
def test_stale_missing_malformed():
    assert _age((datetime.now(UTC)-timedelta(days=2)).isoformat(),60)["status"]=="stale"
    assert _age(None,60)["status"]=="missing" and _age("bad",60)["status"]=="stale"
def test_summaries():
    market=build_market_summary([{"price":10},{"price":20}],25);assert market["average_price"]==15 and market["asking_price_difference_from_average"]==10
    recall=build_recall_summary([{"park_it":True,"park_outside":False}]);assert recall=={"count":1,"park_it":True,"park_outside":False}

from unittest.mock import patch
from providers import ProviderRegistry,MarketCheckProvider
from marketcheck import MarketSearchResult
def test_registry():assert ProviderRegistry("marketcheck").get_default().name=="marketcheck" and ProviderRegistry("none").get_default().name=="none"
def test_unknown_graceful():assert ProviderRegistry("missing").get_default().name=="none"
def test_adapter_delegates():
    with patch("providers.search_similar_vehicles",return_value=MarketSearchResult("success","ok",[])) as fn:
        assert MarketCheckProvider().search_similar_vehicles(2020,"H","A","1",10,5).status=="success"
    fn.assert_called_once()

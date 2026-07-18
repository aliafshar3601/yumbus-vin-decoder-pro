from typing import Protocol
from config import Config
from marketcheck import MarketSearchResult,search_similar_vehicles

class MarketProvider(Protocol):
    name:str
    def is_configured(self)->bool:...
    def search_similar_vehicles(self,year:int,make:str,model:str,zip_code:str,radius:int,limit:int)->MarketSearchResult:...

class MarketCheckProvider:
    name="marketcheck"
    def is_configured(self):return bool(str(Config.MARKETCHECK_API_KEY or "").strip())
    def search_similar_vehicles(self,year,make,model,zip_code,radius,limit):
        return search_similar_vehicles(year,make,model,zip_code,radius,limit)

class NoMarketProvider:
    name="none"
    def is_configured(self):return False
    def search_similar_vehicles(self,*args,**kwargs):
        return MarketSearchResult("not_configured","No market provider is configured.",[])

class ProviderRegistry:
    def __init__(self,provider_name=None):
        self.providers={"marketcheck":MarketCheckProvider(),"none":NoMarketProvider()}
        self.provider_name=(provider_name or Config.MARKET_PROVIDER or "none").lower()
    def get_default(self):return self.providers.get(self.provider_name,self.providers["none"])
    def list_available(self):return [{"name":k,"configured":v.is_configured()} for k,v in self.providers.items()]

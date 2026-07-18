from unittest.mock import patch
import pytest
from recalls import RecallSearchResult

@pytest.fixture(autouse=True)
def block_route_recall_network():
    with patch("app.lookup_recalls",return_value=RecallSearchResult("service_error","Recall information is temporarily unavailable.","year_make_model",[])):
        yield

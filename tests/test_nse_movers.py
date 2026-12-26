"""Breadth and movers: shaping NSE's replies."""

from types import SimpleNamespace

import pytest

from services.market import nse_movers_service as service
from services.market import nse_status_service


def test_gainers_are_read_by_group():
    reply = {"NIFTY": {"data": [{"symbol": "AAA", "ltp": "1,200", "perChange": 2.5}]},
             "legends": [["NIFTY", "NIFTY 50"]]}
    groups = service.variation_groups(reply)
    assert list(groups) == ["NIFTY"]
    assert groups["NIFTY"][0]["price"] == 1200 and groups["NIFTY"][0]["change"] == 2.5


@pytest.mark.parametrize("reply", [{"message": "blocked"}, {"data": [{"name": "x"}]}, None])
def test_an_unfamiliar_reply_is_not_shown_as_empty(reply):
    with pytest.raises(ValueError):
        service.variation_groups(reply)


def test_breadth_falls_back_to_the_index_list(monkeypatch):
    client = SimpleNamespace(
        get_advances_declines=lambda: {},
        get_all_indices=lambda: {"data": [
            {"index": "NIFTY 50", "advances": "30", "declines": "19", "unchanged": "1"},
            {"index": "INDIA VIX"},
        ]},
    )
    monkeypatch.setattr(nse_status_service, "_client", lambda: client)
    assert service.get_breadth() == [
        {"name": "NIFTY 50", "advances": 30, "declines": 19, "unchanged": 1}
    ]

import json
from pathlib import Path

from laptop_tracker.collector_service import load_web_sources, run_periodically

FIXTURE = Path(__file__).parent / "fixtures" / "shop_page.html"


def write_sources(tmp_path, enabled=True):
    cfg = {"websites": [{
        "name": "DemoShop", "enabled": enabled, "pages": [str(FIXTURE)],
        "selectors": {"item": ".product-item", "name": ".product-name", "price": ".price-current"},
    }]}
    p = tmp_path / "sources.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return p


def test_load_web_sources_respects_enabled(tmp_path):
    assert len(load_web_sources(write_sources(tmp_path, True))) == 1
    assert load_web_sources(write_sources(tmp_path, False)) == []
    assert len(load_web_sources(write_sources(tmp_path, False), only_enabled=False)) == 1


def test_run_periodically_collects_each_round(db, tmp_path):
    src = write_sources(tmp_path)
    sleeps, messages = [], []
    n = run_periodically(db, interval_minutes=0.5, times=3, sources_file=src,
                         on_result=messages.append, sleep=sleeps.append)
    assert n == 3
    assert sleeps == [30, 30]  # nghỉ giữa các lần, không nghỉ sau lần cuối
    assert sum("DemoShop" in m for m in messages) == 3
    assert db.counts()["products"] == 4

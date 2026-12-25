import httpx
import pytest

from kirdaar.meter import Metered, OverBudget


def client(tmp_path, monkeypatch, who):
    monkeypatch.setenv("KIRDAAR_METER", str(tmp_path))
    monkeypatch.setenv("KIRDAAR_WHO", who)
    return Metered("k", httpx.MockTransport(lambda r: httpx.Response(200, json={
        "usage": {"prompt_tokens": 1_000_000}, "choices": [{"message": {"content": "hi"}}]})))


def test_nothing_is_spent_without_a_limit(tmp_path, monkeypatch):
    with pytest.raises(OverBudget):
        client(tmp_path, monkeypatch, "a").chat([])


def test_everyone_shares_the_limit(tmp_path, monkeypatch):
    (tmp_path / "limit").write_text("20")
    client(tmp_path, monkeypatch, "a").chat([])  # costs ₹29
    with pytest.raises(OverBudget, match="shared"):
        client(tmp_path, monkeypatch, "b").chat([])


def test_the_public_site_stops_for_the_day_and_starts_again(tmp_path, monkeypatch):
    from kirdaar import meter
    from kirdaar.sarvam import SarvamError
    monkeypatch.setenv("KIRDAAR_METER", str(tmp_path))
    now = [1_000_000.0]
    monkeypatch.setattr(meter.time, "time", lambda: now[0])
    c = meter.Daily(20, "k", httpx.MockTransport(lambda r: httpx.Response(200, json={
        "usage": {"prompt_tokens": 1_000_000}, "choices": [{"message": {"content": "hi"}}]})))
    c.chat([])
    with pytest.raises(SarvamError) as e:
        c.chat([])
    assert e.value.status == 402
    now[0] += 86400
    assert c.chat([]) == "hi"

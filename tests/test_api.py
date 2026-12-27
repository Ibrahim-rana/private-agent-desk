import http.server
import threading

import pytest
from fastapi.testclient import TestClient

from agent import api

from .conftest import URL, ScriptedModel

STAFF, CHANNEL = "staff-key-for-tests-1", "channel-key-for-tests-1"
AS_STAFF = {"X-Staff-Key": STAFF, "X-Staff-Name": "Grace"}
NEW = {"desk": "tutoring", "customer_id": "P-101", "question": "How much is an online lesson?"}


@pytest.fixture
def client(store, monkeypatch):
    for k, v in {"STAFF_KEY": STAFF, "CHANNEL_KEY": CHANNEL, "DATABASE_URL": URL}.items():
        monkeypatch.setenv(k, v)
    api.app.state.store = store
    api.app.state.model = ScriptedModel(("search_documents", {"query": "online price"}), "An online lesson costs QAR 130.")
    with TestClient(api.app) as c:
        yield c
    del api.app.state.store, api.app.state.model


def add(client):
    r = client.post("/enquiries", json=NEW, headers={"X-Channel-Key": CHANNEL})
    assert r.status_code == 201
    return r.json()


def test_the_channel_never_sees_the_draft(client):
    assert set(add(client)) == {"id", "status"}


def test_keys_are_not_interchangeable(client):
    eid = add(client)["id"]
    assert client.post("/enquiries", json=NEW, headers=AS_STAFF).status_code == 401
    assert client.get(f"/enquiries/{eid}", headers={"X-Channel-Key": CHANNEL}).status_code == 401


def test_only_one_person_can_decide(client):
    eid = add(client)["id"]
    assert client.post(f"/enquiries/{eid}/send", json={}, headers=AS_STAFF).status_code == 200
    assert client.post(f"/enquiries/{eid}/reject", headers=AS_STAFF).status_code == 409
    row = client.get(f"/enquiries/{eid}", headers=AS_STAFF).json()
    assert row["final"] == "An online lesson costs QAR 130." and row["decided_by"] == "Grace"


def test_staff_can_change_the_reply(client):
    eid = add(client)["id"]
    client.post(f"/enquiries/{eid}/send", json={"text": "It is QAR 130. See you soon!"}, headers=AS_STAFF)
    assert client.get(f"/enquiries/{eid}", headers=AS_STAFF).json()["final"].endswith("See you soon!")


def test_an_approved_reply_is_delivered_with_a_signature(client, monkeypatch):
    got = {}

    class Hook(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            got["body"], got["sig"] = self.rfile.read(int(self.headers["Content-Length"])), self.headers["X-Signature"]
            self.send_response(200)
            self.end_headers()

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Hook)
    threading.Thread(target=server.handle_request, daemon=True).start()
    s = api.app.state.settings
    api.app.state.settings = type(s)(**{**s.__dict__, "webhook_url": f"http://127.0.0.1:{server.server_port}", "webhook_secret": "shh"})
    client.post(f"/enquiries/{add(client)['id']}/send", json={}, headers=AS_STAFF)
    assert b"QAR 130" in got["body"] and got["sig"] == api.sign("shh", got["body"])


def test_weak_keys_stop_the_server(store, monkeypatch):
    monkeypatch.setenv("STAFF_KEY", "short")
    monkeypatch.setenv("CHANNEL_KEY", CHANNEL)
    with pytest.raises(RuntimeError, match="16 characters"), TestClient(api.app):
        pass

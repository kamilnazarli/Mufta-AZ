"""In-app messages (DESIGN.md §1.1, owner decisions 2026-12-10 and 2026-12-15)."""

import uuid
from typing import Any

import pytest
from sqlalchemy import update

from app.db.session import get_sessionmaker
from app.modules.garages.models import Garage
from tests.market import API, Actor, Market, error, market

__all__ = ["market"]


def _start(actor: Actor, **body: Any) -> Any:
    return actor.post("/conversations", {k: str(v) for k, v in body.items()})


def _send(actor: Actor, conversation_id: str, text: str) -> Any:
    return actor.post(f"/conversations/{conversation_id}/messages", {"body": text})


def _post(market: Market, actor: Actor) -> str:
    body = {
        "category_id": str(market.categories["BRAKES"]),
        "title": "Squeal after rain",
        "body": "My brakes squeal for the first few stops after it rains.",
    }
    post_id: str = actor.post("/community/posts", body).json()["id"]
    return post_id


def test_customer_messages_a_garage_and_its_staff_answer_as_the_garage(market: Market) -> None:
    started = _start(market.customer, garage_id=market.garage_a)
    assert started.status_code == 201, started.text
    conversation = started.json()
    assert conversation["counterpart"]["kind"] == "GARAGE"
    again = _start(market.customer, garage_id=market.garage_a)
    assert (again.status_code, again.json()["id"]) == (200, conversation["id"])

    sent = _send(market.customer, conversation["id"], "  Are you open on Saturday?  ")
    assert sent.status_code == 201, sent.text
    assert sent.json()["messages"][0]["body"] == "Are you open on Saturday?"

    # The garage staff see it, unread, as the garage; they are notified.
    inbox = market.staff_a.get("/conversations").json()["items"]
    assert [(c["id"], c["unread"], c["as_garage"] is not None) for c in inbox] == [
        (conversation["id"], True, True)
    ]
    note = market.staff_a.get("/notifications").json()["items"][0]
    assert note["kind"] == "MESSAGE_RECEIVED"
    assert note["payload"]["conversation_id"] == conversation["id"]

    reply = _send(market.staff_a, conversation["id"], "Yes, 9 to 18.").json()
    assert [(m["sent_by_me"], m["body"]) for m in reply["messages"]] == [
        (False, "Are you open on Saturday?"),
        (True, "Yes, 9 to 18."),
    ]
    assert reply["messages"][1]["sender_name"] == inbox[0]["as_garage"]
    customer_view = market.customer.get(f"/conversations/{conversation['id']}").json()
    assert customer_view["messages"][1]["sender_name"] == conversation["counterpart"]["name"]
    # Opening marks it read.
    assert market.customer.get("/conversations").json()["items"][0]["unread"] is False


def test_contacts_are_never_shown(market: Market) -> None:
    conversation = _start(market.customer, garage_id=market.garage_a).json()
    _send(market.customer, conversation["id"], "Hello")
    for actor in (market.customer, market.staff_a):
        text = actor.get(f"/conversations/{conversation['id']}").text
        assert market.customer.email not in text
        assert market.staff_a.email not in text
        assert "phone" not in text


def test_only_verified_garages_and_not_your_own(market: Market) -> None:
    for garage_id in (market.garage_pending, uuid.uuid4()):
        response = _start(market.customer, garage_id=garage_id)
        assert response.status_code == 404
    own = _start(market.staff_a, garage_id=market.garage_a)
    assert own.status_code == 422
    assert error(own) == "cannot_message_self"


def test_a_suspended_garage_keeps_its_conversations_but_gets_no_new_ones(market: Market) -> None:
    conversation = _start(market.customer, garage_id=market.garage_a).json()
    with get_sessionmaker()() as db:
        db.execute(
            update(Garage)
            .where(Garage.id == market.garage_a)
            .values(verification_status="SUSPENDED")
        )
        db.commit()
    # Existing conversation: both sides can still write (owner decision D-22).
    assert _send(market.staff_a, conversation["id"], "Your car is ready.").status_code == 201
    assert _send(market.customer, conversation["id"], "Thank you.").status_code == 201
    # Nobody new can start one.
    assert _start(market.other_customer, garage_id=market.garage_a).status_code == 404


def test_users_message_each_other_from_a_community_post(market: Market) -> None:
    post_id = _post(market, market.customer)
    started = _start(market.other_customer, via_post_id=post_id)
    assert started.status_code == 201, started.text
    conversation = started.json()
    assert conversation["counterpart"]["kind"] == "USER"
    assert "@" not in conversation["counterpart"]["name"]
    _send(market.other_customer, conversation["id"], "Did it stop squealing?")
    assert market.customer.get("/conversations").json()["items"][0]["id"] == conversation["id"]

    # Writing back from a comment of the other user finds the same conversation.
    comment = market.other_customer.post(
        f"/community/posts/{post_id}/comments", {"body": "Same here."}
    ).json()["comments"][0]
    back = _start(market.customer, via_comment_id=comment["id"])
    assert (back.status_code, back.json()["id"]) == (200, conversation["id"])

    yourself = _start(market.customer, via_post_id=post_id)
    assert yourself.status_code == 422


def test_outsiders_cannot_see_or_write(market: Market) -> None:
    conversation = _start(market.customer, garage_id=market.garage_a).json()
    path = f"/conversations/{conversation['id']}"
    for outsider in (market.other_customer, market.staff_b, market.admin):
        assert outsider.get(path).status_code == 404
        assert _send(outsider, conversation["id"], "Hi").status_code == 404
        assert outsider.post(f"{path}/block").status_code == 404
        assert outsider.get("/conversations").json()["total"] == 0
    anonymous = market.customer.client.__class__(market.customer.client.app)
    assert anonymous.get(f"{API}/conversations").status_code == 401


def test_either_side_can_block_and_only_they_unblock(market: Market) -> None:
    conversation = _start(market.customer, garage_id=market.garage_a).json()
    path = f"/conversations/{conversation['id']}"

    blocked = market.staff_a.post(f"{path}/block")
    assert (blocked.status_code, blocked.json()["blocked_by_me"]) == (200, True)
    assert market.staff_a.post(f"{path}/block").status_code == 200  # safe to repeat
    for actor in (market.customer, market.staff_a):
        refused = _send(actor, conversation["id"], "Hello?")
        assert refused.status_code == 409
        assert error(refused) == "conversation_blocked"
    not_yours = market.customer.post(f"{path}/unblock")
    assert (not_yours.status_code, error(not_yours)) == (409, "not_blocked_by_you")

    assert market.staff_a.post(f"{path}/unblock").json()["blocked"] is False
    assert _send(market.customer, conversation["id"], "Hello again").status_code == 201


def test_message_input_is_validated(market: Market) -> None:
    conversation = _start(market.customer, garage_id=market.garage_a).json()
    for body in ({"body": "   "}, {"body": "x" * 2001}, {}, {"body": "Hi", "to": "x"}):
        response = market.customer.post(f"/conversations/{conversation['id']}/messages", body)
        assert response.status_code == 422, body
    for start in (
        {},
        {"garage_id": str(market.garage_a), "via_post_id": str(uuid.uuid4())},
        {"user_id": str(market.staff_a.user_id)},
    ):
        assert market.customer.post("/conversations", start).status_code == 422, start


def test_long_threads_load_earlier_pages(market: Market, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.modules.messaging.service.THREAD_PAGE_SIZE", 2)
    conversation_id = _start(market.customer, garage_id=market.garage_a).json()["id"]
    for n in range(1, 6):
        _send(market.customer, conversation_id, f"Message {n}")

    latest = market.staff_a.get(f"/conversations/{conversation_id}").json()
    assert [m["body"] for m in latest["messages"]] == ["Message 4", "Message 5"]
    assert latest["has_earlier"] is True
    url = f"/conversations/{conversation_id}/messages"
    middle = market.staff_a.get(f"{url}?before={latest['messages'][0]['id']}").json()
    assert [m["body"] for m in middle["messages"]] == ["Message 2", "Message 3"]
    assert middle["has_earlier"] is True
    first = market.staff_a.get(f"{url}?before={middle['messages'][0]['id']}").json()
    assert ([m["body"] for m in first["messages"]], first["has_earlier"]) == (["Message 1"], False)


def test_earlier_pages_are_private_and_validated(market: Market) -> None:
    conversation_id = _start(market.customer, garage_id=market.garage_a).json()["id"]
    message_id = _send(market.customer, conversation_id, "Hello").json()["messages"][0]["id"]
    url = f"/conversations/{conversation_id}/messages"

    assert market.other_customer.get(f"{url}?before={message_id}").status_code == 404
    assert market.customer.get(f"{url}?before={uuid.uuid4()}").status_code == 404
    assert market.customer.get(url).status_code == 422  # `before` is required
    assert market.customer.get(f"{url}?before=nope").status_code == 422
    other = _start(market.customer, garage_id=market.garage_b).json()["id"]
    assert (
        market.customer.get(f"/conversations/{other}/messages?before={message_id}").status_code
        == 404
    )


def test_contact_details_are_refused_in_every_chat(market: Market) -> None:
    """Owner decision 2026-12-19: no phones, emails, links, handles or addresses in chats.
    The message is not sent, the sender is told what was found, and admins see the attempt
    in the audit log without the details themselves."""
    garage_chat = _start(market.customer, garage_id=market.garage_a).json()["id"]
    post_id = _post(market, market.customer)
    user_chat = _start(market.other_customer, via_post_id=post_id).json()["id"]

    for actor, conversation_id, text, kind in (
        (market.staff_a, garage_chat, "Call us on 050 123 45 67", "phone"),
        (market.customer, garage_chat, "My email is driver@gmail.com", "email"),
        (market.other_customer, user_chat, "Write me on t.me/driver_baku", "link"),
    ):
        refused = _send(actor, conversation_id, text)
        assert refused.status_code == 422, refused.text
        assert error(refused) == "contact_info_not_allowed"
        assert refused.json()["error"]["details"][0]["kind"] == kind

    # Nothing was sent or notified.
    assert market.customer.get(f"/conversations/{garage_chat}").json()["messages"] == []
    assert market.customer.get(f"/conversations/{user_chat}").json()["messages"] == []
    assert market.customer.get("/notifications").json()["items"] == []

    entries = market.admin.get("/admin/audit-log", params={"entity_type": "conversation"}).json()[
        "items"
    ]
    assert len(entries) == 3
    assert {e["action"] for e in entries} == {"message.contact_blocked"}
    assert {tuple(e["details"]["kinds"]) for e in entries} == {("phone",), ("email",), ("link",)}
    # The whole number: "050" alone can also turn up in an ID or a timestamp.
    assert "0501234567" not in str(entries).replace(" ", "")
    assert "gmail" not in str(entries)
    # Admins are also notified of each attempt (2026-12-21), without the details.
    alerts = market.admin.get("/notifications").json()["items"]
    assert [n["payload"]["place"] for n in alerts if n["kind"] == "CONTACT_BLOCKED"] == ["chat"] * 3
    assert "gmail" not in str(alerts)

    # Ordinary repair talk still goes through, prices and mileage included.
    ok = _send(market.staff_a, garage_chat, "Pads are 85 AZN, your car has 150 000 km, 9 to 18.")
    assert ok.status_code == 201, ok.text


def test_opening_a_chat_clears_only_its_own_notifications(market: Market) -> None:
    def unread(actor: Actor) -> int:
        count: int = actor.get("/notifications/unread-count").json()["unread"]
        return count

    chat_a = _start(market.customer, garage_id=market.garage_a).json()["id"]
    chat_b = _start(market.customer, garage_id=market.garage_b).json()["id"]
    _send(market.customer, chat_a, "Are you open today?")
    _send(market.staff_a, chat_a, "Yes, until 18:00.")
    _send(market.staff_b, chat_b, "Hello, how can we help?")
    assert unread(market.customer) == 2

    assert market.customer.get(f"/conversations/{chat_a}").status_code == 200
    assert unread(market.customer) == 1  # the other chat is still unread
    assert unread(market.staff_b) == 0
    _send(market.customer, chat_a, "Thanks!")
    market.customer.get(f"/conversations/{chat_a}")
    assert unread(market.staff_a) == 1  # the garage has not opened this one

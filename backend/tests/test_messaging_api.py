"""In-app messages (DESIGN.md §1.1, owner decisions 2026-12-10 and 2026-12-15)."""

import uuid
from typing import Any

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

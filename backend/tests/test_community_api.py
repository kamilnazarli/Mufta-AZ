"""Community: posts, comments, likes, reports and admin moderation (DESIGN.md §1.1)."""

import uuid
from typing import Any

import pytest

from tests.market import API, Market, error, market

__all__ = ["market"]


def _post(market: Market, actor: Any = None, **overrides: Any) -> Any:
    body = {
        "category_id": str(market.categories["BRAKES"]),
        "title": "  Squeal   after rain  ",
        "body": "My brakes squeal for the first few stops after it rains. Normal?",
        "car_make": "Toyota",
        "car_model": "Corolla",
        "car_year": 2015,
    }
    body.update(overrides)
    return (actor or market.customer).post("/community/posts", body)


def test_customer_posts_and_anyone_can_read(market: Market) -> None:
    response = _post(market)

    assert response.status_code == 201, response.text
    post = response.json()
    assert post["title"] == "Squeal after rain"
    assert post["category"]["code"] == "BRAKES"
    assert post["author_role"] == "CUSTOMER"
    assert post["is_mine"] is True
    assert "@" not in post["author_name"]  # a public name, never the email
    visitor = market.customer.client.__class__(market.customer.client.app)
    listing = visitor.get(f"{API}/community/posts").json()
    assert [p["id"] for p in listing["items"]] == [post["id"]]
    assert listing["items"][0]["is_mine"] is False
    detail = visitor.get(f"{API}/community/posts/{post['id']}").json()
    assert detail["body"].startswith("My brakes squeal")


def test_filter_by_topic_and_search(market: Market) -> None:
    _post(market, title="Brake squeal question")
    _post(
        market,
        category_id=str(market.categories["ENGINE"]),
        title="Engine knocks cold",
        body="A knocking sound for the first minute after a cold start.",
    )

    def titles(query: str) -> list[str]:
        items = market.customer.get(f"/community/posts?{query}").json()["items"]
        return [p["title"] for p in items]

    assert titles(f"category_id={market.categories['ENGINE']}") == ["Engine knocks cold"]
    assert titles("q=SQUEAL") == ["Brake squeal question"]
    assert titles("q=100%25") == []  # LIKE wildcards are literal


def test_comments_notify_the_author_and_garage_answers_are_labelled(market: Market) -> None:
    post_id = _post(market).json()["id"]

    response = market.staff_a.post(
        f"/community/posts/{post_id}/comments", {"body": "Light rust on the discs. Normal."}
    )

    assert response.status_code == 201, response.text
    comments = response.json()["comments"]
    assert [(c["author_role"], c["is_mine"]) for c in comments] == [("GARAGE_STAFF", True)]
    assert response.json()["comment_count"] == 1
    notes = market.customer.get("/notifications").json()["items"]
    assert [(n["kind"], n["payload"]["post_id"]) for n in notes] == [("POST_COMMENTED", post_id)]
    # Commenting on your own post does not notify you.
    market.customer.post(f"/community/posts/{post_id}/comments", {"body": "Thanks!"})
    assert market.customer.get("/notifications").json()["total"] == 1


def test_likes_are_safe_to_repeat(market: Market) -> None:
    post_id = _post(market).json()["id"]
    client = market.other_customer.client
    headers = market.other_customer.csrf()
    path = f"{API}/community/posts/{post_id}/like"

    for _ in range(2):
        liked = client.put(path, headers=headers).json()
    assert (liked["like_count"], liked["liked_by_me"]) == (1, True)
    for _ in range(2):
        unliked = client.delete(path, headers=headers).json()
    assert (unliked["like_count"], unliked["liked_by_me"]) == (0, False)


def test_who_may_write(market: Market) -> None:
    assert _post(market, market.admin).status_code == 403
    anonymous = market.customer.client.__class__(market.customer.client.app)
    assert anonymous.post(f"{API}/community/posts", json={}).status_code in (401, 403)
    missing = market.customer.post(f"/community/posts/{uuid.uuid4()}/comments", {"body": "Hi"})
    assert missing.status_code == 404


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": "abc"},
        {"body": "too short"},
        {"car_year": 1900},
        {"car_year": 2999},
        {"category_id": "not-a-uuid"},
        {"author_role": "GARAGE_STAFF"},
    ],
)
def test_post_input_is_validated(market: Market, overrides: dict[str, Any]) -> None:
    assert _post(market, **overrides).status_code == 422


def test_posts_and_comments_with_contact_details_are_refused(market: Market) -> None:
    for overrides in ({"body": "Write me on WhatsApp 050 123 45 67"}, {"title": "See usta.az"}):
        response = _post(market, **overrides)
        assert (response.status_code, error(response)) == (422, "contact_info_not_allowed")
    post_id = _post(market).json()["id"]
    comment = market.staff_a.post(
        f"/community/posts/{post_id}/comments", {"body": "Mail us: info@usta.az"}
    )
    assert (comment.status_code, error(comment)) == (422, "contact_info_not_allowed")
    assert market.customer.get(f"/community/posts/{post_id}").json()["comment_count"] == 0


def test_unknown_topic_is_refused(market: Market) -> None:
    response = _post(market, category_id=str(uuid.uuid4()))
    assert response.status_code == 422
    assert error(response) == "invalid_category"


def test_reports_go_to_the_admin_who_hides_the_content(market: Market) -> None:
    post_id = _post(market).json()["id"]
    comment = market.staff_a.post(
        f"/community/posts/{post_id}/comments", {"body": "Buy from my cousin, cheap!"}
    ).json()["comments"][0]
    path = f"/community/comments/{comment['id']}/report"

    first = market.customer.post(path, {"reason": "Advertising"})
    again = market.customer.post(path, {"reason": "Spam"})
    market.other_customer.post(path, {"reason": "Spam"})

    assert (first.status_code, again.status_code) == (201, 200)
    queue = market.admin.get("/admin/community-reports").json()
    assert queue["total"] == 2
    report = queue["items"][0]
    assert report["content"]["kind"] == "COMMENT"
    assert report["content"]["text"] == "Buy from my cousin, cheap!"

    hidden = market.admin.post(
        f"/admin/community-reports/{report['id']}/resolve", {"action": "HIDE", "note": "Ads"}
    )

    assert hidden.status_code == 200, hidden.text
    assert hidden.json()["content"]["hidden"] is True
    # Both reports of that comment are decided, and the comment is gone from the post.
    assert market.admin.get("/admin/community-reports").json()["total"] == 0
    post = market.customer.get(f"/community/posts/{post_id}").json()
    assert (post["comments"], post["comment_count"]) == ([], 0)
    # The same decision again is fine; a different one is not.
    url = f"/admin/community-reports/{report['id']}/resolve"
    assert market.admin.post(url, {"action": "HIDE", "note": "Ads"}).status_code == 200
    conflict = market.admin.post(url, {"action": "DISMISS", "note": "Fine"})
    assert conflict.status_code == 409
    assert error(conflict) == "report_resolved"


def test_a_hidden_post_disappears_and_dismissing_keeps_it(market: Market) -> None:
    keep = _post(market, title="Fine question").json()["id"]
    drop = _post(market, title="Rude question").json()["id"]
    market.other_customer.post(f"/community/posts/{keep}/report", {"reason": "Dislike"})
    market.other_customer.post(f"/community/posts/{drop}/report", {"reason": "Insults"})
    for report in market.admin.get("/admin/community-reports").json()["items"]:
        action = "HIDE" if report["content"]["post_id"] == drop else "DISMISS"
        market.admin.post(
            f"/admin/community-reports/{report['id']}/resolve", {"action": action, "note": "Done"}
        )

    titles = [p["title"] for p in market.customer.get("/community/posts").json()["items"]]
    assert titles == ["Fine question"]
    assert market.customer.get(f"/community/posts/{drop}").status_code == 404
    resolved = market.admin.get("/admin/community-reports?status=RESOLVED").json()
    assert sorted(r["resolution"] for r in resolved["items"]) == ["DISMISS", "HIDE"]


def test_admin_shows_hidden_content_again(market: Market) -> None:
    post_id = _post(market, title="Wrongly hidden").json()["id"]
    comment_id = market.staff_a.post(
        f"/community/posts/{post_id}/comments", {"body": "Check the pads first."}
    ).json()["comments"][0]["id"]
    market.other_customer.post(f"/community/posts/{post_id}/report", {"reason": "Spam"})
    market.other_customer.post(f"/community/comments/{comment_id}/report", {"reason": "Spam"})
    reports = market.admin.get("/admin/community-reports").json()["items"]
    for report in reports:
        market.admin.post(
            f"/admin/community-reports/{report['id']}/resolve", {"action": "HIDE", "note": "Ads"}
        )
    assert market.customer.get(f"/community/posts/{post_id}").status_code == 404

    for report in reports:
        url = f"/admin/community-reports/{report['id']}/unhide"
        shown = market.admin.post(url)
        assert shown.status_code == 200, shown.text
        assert shown.json()["content"]["hidden"] is False
        assert shown.json()["resolution"] == "HIDE"  # the recorded decision stays
        assert market.admin.post(url).status_code == 200  # safe to repeat

    post = market.customer.get(f"/community/posts/{post_id}").json()
    assert post["title"] == "Wrongly hidden"
    assert [c["id"] for c in post["comments"]] == [comment_id]

    audit = market.admin.get("/admin/audit-log", params={"entity_type": "community_report"})
    actions = sorted(e["action"] for e in audit.json()["items"])
    assert actions == ["community_report.content_shown"] * 2 + ["community_report.resolved"] * 2


def test_only_admins_unhide(market: Market) -> None:
    post_id = _post(market).json()["id"]
    market.other_customer.post(f"/community/posts/{post_id}/report", {"reason": "Spam"})
    report_id = market.admin.get("/admin/community-reports").json()["items"][0]["id"]
    url = f"/admin/community-reports/{report_id}/unhide"
    for actor in (market.customer, market.staff_a):
        assert actor.post(url).status_code == 403
    missing = market.admin.post(f"/admin/community-reports/{uuid.uuid4()}/unhide")
    assert missing.status_code == 404
    assert market.admin.post("/admin/community-reports/not-a-uuid/unhide").status_code == 422


def test_only_admins_moderate(market: Market) -> None:
    post_id = _post(market).json()["id"]
    market.other_customer.post(f"/community/posts/{post_id}/report", {"reason": "Spam"})
    for actor in (market.customer, market.staff_a):
        assert actor.get("/admin/community-reports").status_code == 403
    report_id = market.admin.get("/admin/community-reports").json()["items"][0]["id"]
    url = f"/admin/community-reports/{report_id}/resolve"
    assert market.customer.post(url, {"action": "HIDE", "note": "x" * 3}).status_code == 403
    assert market.admin.post(url, {"action": "DELETE", "note": "Gone"}).status_code == 422


def test_comments_come_in_pages(market: Market, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.modules.community.service.COMMENTS_PAGE_SIZE", 2)
    post_id = _post(market).json()["id"]
    for n in range(1, 4):
        market.staff_a.post(f"/community/posts/{post_id}/comments", {"body": f"Answer {n}"})

    post = market.customer.client.get(f"{API}/community/posts/{post_id}").json()
    assert [c["body"] for c in post["comments"]] == ["Answer 1", "Answer 2"]
    assert post["comment_count"] == 3
    rest = market.customer.client.get(
        f"{API}/community/posts/{post_id}/comments?offset=2&limit=20"
    ).json()
    assert ([c["body"] for c in rest["items"]], rest["total"]) == (["Answer 3"], 3)
    missing = market.customer.client.get(f"{API}/community/posts/{uuid.uuid4()}/comments")
    assert missing.status_code == 404


# --- Authors delete their own posts and comments (owner decision 2026-12-17) ----------


def _comment(market: Market, post_id: str, actor: Any, body: str) -> dict[str, Any]:
    response = actor.post(f"/community/posts/{post_id}/comments", {"body": body})
    assert response.status_code == 201, response.text
    comment: dict[str, Any] = next(c for c in response.json()["comments"] if c["body"] == body)
    return comment


def test_author_deletes_their_post_with_its_comments(market: Market) -> None:
    keep = _post(market, title="Keep this one").json()["id"]
    post_id = _post(market).json()["id"]
    _comment(market, post_id, market.staff_a, "Probably light rust.")

    deleted = market.customer.delete(f"/community/posts/{post_id}")

    assert deleted.status_code == 204, deleted.text
    listing = market.other_customer.get("/community/posts").json()
    assert [p["id"] for p in listing["items"]] == [keep]
    for actor in (market.customer, market.other_customer, market.staff_a):
        assert actor.get(f"/community/posts/{post_id}").status_code == 404
        assert actor.get(f"/community/posts/{post_id}/comments").status_code == 404
    # Nobody can comment, like or report it any more; deleting again is fine.
    assert (
        market.staff_a.post(
            f"/community/posts/{post_id}/comments", {"body": "Still there?"}
        ).status_code
        == 404
    )
    assert market.other_customer.put(f"/community/posts/{post_id}/like").status_code == 404
    report = market.other_customer.post(f"/community/posts/{post_id}/report", {"reason": "Spam"})
    assert report.status_code == 404
    assert market.customer.delete(f"/community/posts/{post_id}").status_code == 204
    # A conversation cannot be started from it either.
    started = market.other_customer.post("/conversations", {"via_post_id": post_id})
    assert started.status_code == 404, started.text


def test_author_deletes_their_comment(market: Market) -> None:
    post_id = _post(market).json()["id"]
    mine = _comment(market, post_id, market.staff_a, "Light rust, normal.")
    theirs = _comment(market, post_id, market.other_customer, "Same on my car.")

    deleted = market.staff_a.delete(f"/community/comments/{mine['id']}")

    assert deleted.status_code == 204, deleted.text
    post = market.customer.get(f"/community/posts/{post_id}").json()
    assert [c["id"] for c in post["comments"]] == [theirs["id"]]
    assert post["comment_count"] == 1
    assert market.staff_a.delete(f"/community/comments/{mine['id']}").status_code == 204
    reported = market.customer.post(f"/community/comments/{mine['id']}/report", {"reason": "x" * 5})
    assert reported.status_code == 404


def test_only_the_author_deletes(market: Market) -> None:
    post_id = _post(market).json()["id"]
    comment = _comment(market, post_id, market.staff_a, "Light rust, normal.")

    for path, author in (
        (f"/community/posts/{post_id}", market.customer),
        (f"/community/comments/{comment['id']}", market.staff_a),
    ):
        for other in (market.other_customer, market.staff_b):
            refused = other.delete(path)
            assert refused.status_code == 403, path
            assert error(refused) == "not_author"
        assert market.admin.delete(path).status_code == 403  # admins hide, they do not delete
        anonymous = market.customer.client.__class__(market.customer.client.app)
        assert anonymous.delete(f"{API}{path}").status_code == 401
        no_csrf = author.client.delete(f"{API}{path}")
        assert error(no_csrf) == "csrf_failed"
    assert market.customer.get(f"/community/posts/{post_id}").json()["comment_count"] == 1
    assert market.customer.delete(f"/community/posts/{uuid.uuid4()}").status_code == 404
    assert market.customer.delete(f"/community/comments/{uuid.uuid4()}").status_code == 404
    # Someone else's post that is gone looks like any missing post.
    market.customer.delete(f"/community/posts/{post_id}")
    assert market.other_customer.delete(f"/community/posts/{post_id}").status_code == 404


def test_deleted_content_stays_in_the_report_queue(market: Market) -> None:
    post_id = _post(market, title="Cheap parts here").json()["id"]
    market.other_customer.post(f"/community/posts/{post_id}/report", {"reason": "Advertising"})

    market.customer.delete(f"/community/posts/{post_id}")

    queue = market.admin.get("/admin/community-reports").json()
    assert queue["total"] == 1
    report = queue["items"][0]
    assert report["content"]["title"] == "Cheap parts here"
    assert report["content"]["deleted_by_author"] is True
    assert report["content"]["hidden"] is False
    # The admin can still decide it; showing it again does not undo the deletion.
    hidden = market.admin.post(
        f"/admin/community-reports/{report['id']}/resolve", {"action": "HIDE", "note": "Ads"}
    )
    assert hidden.status_code == 200, hidden.text
    shown = market.admin.post(f"/admin/community-reports/{report['id']}/unhide")
    assert shown.json()["content"]["hidden"] is False
    assert shown.json()["content"]["deleted_by_author"] is True
    assert market.other_customer.get(f"/community/posts/{post_id}").status_code == 404


def test_admin_deletes_reports_and_the_audit_log_keeps_a_record(market: Market) -> None:
    post_id = _post(market).json()["id"]
    market.other_customer.post(f"/community/posts/{post_id}/report", {"reason": "Spam"})
    report_id = market.admin.get("/admin/community-reports").json()["items"][0]["id"]
    url = f"/admin/community-reports/{report_id}"

    for actor in (market.customer, market.staff_a):
        assert actor.delete(url).status_code == 403
    no_csrf = market.admin.client.delete(f"/api/v1{url}")
    assert no_csrf.status_code == 403

    assert market.admin.delete(url).status_code == 204
    assert market.admin.delete(url).status_code == 204  # safe to repeat
    for status in ("OPEN", "RESOLVED"):
        queue = market.admin.get(f"/admin/community-reports?status={status}").json()
        assert queue["total"] == 0
    # The post itself is untouched.
    assert market.customer.get(f"/community/posts/{post_id}").status_code == 200
    log = market.admin.get("/admin/audit-log").json()["items"]
    [entry] = [e for e in log if e["action"] == "community_report.deleted"]
    assert entry["entity_id"] == report_id
    assert entry["details"]["reason"] == "Spam"
    assert market.admin.delete("/admin/community-reports/not-a-uuid").status_code == 422


def test_decided_reports_can_be_deleted_too(market: Market) -> None:
    post_id = _post(market).json()["id"]
    market.other_customer.post(f"/community/posts/{post_id}/report", {"reason": "Spam"})
    report_id = market.admin.get("/admin/community-reports").json()["items"][0]["id"]
    resolve = f"/admin/community-reports/{report_id}/resolve"
    assert market.admin.post(resolve, {"action": "HIDE", "note": "Ads"}).status_code == 200

    assert market.admin.delete(f"/admin/community-reports/{report_id}").status_code == 204
    queue = market.admin.get("/admin/community-reports?status=RESOLVED").json()
    assert queue["total"] == 0
    # Deleting the report does not undo the decision: the post stays hidden.
    assert market.customer.get(f"/community/posts/{post_id}").status_code == 404

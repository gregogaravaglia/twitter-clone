"""Feature tests. Each test makes its own app with a temporary database,
so running python -m pytest never changes social.db (the demo data)."""
import re
import sqlite3
from fastapi.testclient import TestClient
from app import create_app


def sign_up(client, username, password="pw123"):
    return client.post("/create_user", data={
        "username": username, "password": password, "confirm": password,
    })


def log_in(client, username, password="pw123"):
    return client.post("/login", data={"username": username, "password": password},
                       follow_redirects=False)


def post(client, text):
    return client.post("/create_message", data={"message": text}, follow_redirects=False)


def article_ids(html):
    return re.findall(r'<article data-message-id="(\d+)"', html)


def newest_article(html):
    return html.split("<article", 2)[1]


# Sign up, log in, and post
def test_sign_up_log_in_and_post(tmp_path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as client:
        sign_up(client, "sagehen")
        assert log_in(client, "sagehen").status_code == 303
        post(client, "Hello from the test")
        newest = newest_article(client.get("/").text)
        assert "Hello from the test" in newest
        assert "sagehen" in newest


# Rejected requests
def test_wrong_password_leaves_visitor_logged_out(tmp_path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as client:
        sign_up(client, "sagehen")
        response = log_in(client, "sagehen", "wrong")
        assert response.status_code == 401
        assert "Login failed" in response.text
        assert "Log out" not in client.get("/").text


def test_logged_out_post_never_reaches_feed(tmp_path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as client:
        assert post(client, "anonymous post").status_code == 401
        assert "anonymous post" not in client.get("/").text


def test_post_after_logout_is_rejected(tmp_path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as client:
        sign_up(client, "sagehen")
        log_in(client, "sagehen")
        client.get("/logout")
        assert post(client, "after logout").status_code == 401
        assert "after logout" not in client.get("/").text


# SQL injection
def test_sql_injection_fails_and_real_credentials_work(tmp_path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as client:
        sign_up(client, "sagehen", "realpassword")
        assert log_in(client, "sagehen", "' OR '1'='1").status_code == 401
        assert log_in(client, "' OR '1'='1' --", "anything").status_code == 401
        assert log_in(client, "sagehen", "realpassword").status_code == 303


# Feature: Edit and delete posts
def test_edit_own_post_is_marked_edited(tmp_path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as client:
        sign_up(client, "sagehen")
        log_in(client, "sagehen")
        post(client, "first draft")
        message_id = article_ids(client.get("/").text)[0]
        client.post(f"/messages/{message_id}/edit", data={"message": "second draft"})
        newest = newest_article(client.get("/").text)
        assert "second draft" in newest and "(edited)" in newest


def test_delete_own_post(tmp_path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as client:
        sign_up(client, "sagehen")
        log_in(client, "sagehen")
        post(client, "delete me")
        message_id = article_ids(client.get("/").text)[0]
        client.post(f"/messages/{message_id}/delete")
        assert "delete me" not in client.get("/").text


def test_cannot_change_someone_elses_post(tmp_path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as client:
        sign_up(client, "owner")
        log_in(client, "owner")
        post(client, "the owner wrote this")
        message_id = article_ids(client.get("/").text)[0]
        client.get("/logout")
        sign_up(client, "intruder")
        log_in(client, "intruder")
        assert client.post(f"/messages/{message_id}/edit", data={"message": "hacked"}).status_code == 403
        assert client.post(f"/messages/{message_id}/delete").status_code == 403
        assert "the owner wrote this" in client.get("/").text


# Feature: Profiles
def test_profile_description_only_owner_can_edit(tmp_path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as client:
        sign_up(client, "sagehen")
        log_in(client, "sagehen")
        post(client, "my profile post")
        client.post("/users/sagehen/bio", data={"bio": "Econ-Finance major"})
        page = client.get("/users/sagehen").text
        assert "Econ-Finance major" in page and "my profile post" in page
        client.get("/logout")
        sign_up(client, "intruder")
        log_in(client, "intruder")
        assert client.post("/users/sagehen/bio", data={"bio": "changed"}).status_code == 403
        assert "changed" not in client.get("/users/sagehen").text


# Feature: Search
def test_search_shows_matches_or_no_results_message(tmp_path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as client:
        sign_up(client, "sagehen")
        log_in(client, "sagehen")
        post(client, "Pizza night at Collins")
        assert "Pizza night at Collins" in client.get("/search", params={"q": "pizza"}).text
        by_other = client.get("/search", params={"q": "pizza", "author": "wren"}).text
        assert "Pizza night at Collins" not in by_other
        assert "No posts matched" in client.get("/search", params={"q": "zzzzzz"}).text


# Feature: Pagination
def test_three_pages_without_skips_or_repeats(tmp_path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as client:
        seen = []
        for page in (1, 2, 3):
            ids = article_ids(client.get("/", params={"page": page}).text)
            assert len(ids) == 50 or page == 3
            seen += ids
        assert len(seen) >= 101
        assert len(seen) == len(set(seen))  # nothing repeated
        with sqlite3.connect(tmp_path / "test.db") as db:
            total = db.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        assert len(seen) == total  # nothing skipped
        assert "Next" in client.get("/", params={"page": 2}).text
        assert "Previous" in client.get("/", params={"page": 2}).text

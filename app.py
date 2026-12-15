"""Server setup is supplied. Add your routes inside create_app."""
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
import math
import secrets
import sqlite3
from fastapi import FastAPI, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from db_create import initialize_database

HERE = Path(__file__).resolve().parent
PAGE_SIZE = 50

# Every post query selects the same columns so all pages can share one post layout.
POST_COLUMNS = (
    "SELECT messages.id AS id, messages.message AS message, "
    "messages.created_at AS created_at, messages.edited_at AS edited_at, "
    "messages.sender_id AS sender_id, users.username AS username, users.age AS age "
    "FROM messages JOIN users ON messages.sender_id = users.id "
)
NEWEST_FIRST = "ORDER BY messages.created_at DESC, messages.id DESC"


@contextmanager
def connect(request):
    """Use with connect(request) as db to save changes and close the connection."""
    connection = sqlite3.connect(request.app.state.database_path)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def create_app(database_path="social.db"):
    # Initialization waits until the server or TestClient starts this app.
    # Importing this module does not open the normal database.
    @asynccontextmanager
    async def lifespan(app):
        initialize_database(app.state.database_path)
        yield

    app = FastAPI(lifespan=lifespan)
    app.state.database_path = Path(database_path).resolve()
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    templates = Jinja2Templates(directory=HERE / "templates")
    sessions = {}  # session token -> username, as in the course reading

    def current_user(request):
        """The logged-in user's row (id, username), or None for a visitor."""
        username = sessions.get(request.cookies.get("session"))
        if username is None:
            return None
        with connect(request) as db:
            return db.execute(
                "SELECT id, username FROM users WHERE username = ?", (username,)
            ).fetchone()

    def render(request, name, context=None, status_code=200):
        context = dict(context or {})
        context["current_user"] = current_user(request)
        return templates.TemplateResponse(request, name, context, status_code=status_code)

    def error_page(request, text, status_code):
        return render(request, "error.html", {"error": text}, status_code)

    @app.get("/health")
    def health():
        return {"status": "ready"}

    # Home feed, with Pagination: 50 posts per page using LIMIT and OFFSET.
    @app.get("/")
    def home(request: Request, page: int = 1):
        with connect(request) as db:
            total = db.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
            pages = max(1, math.ceil(total / PAGE_SIZE))
            page = min(max(page, 1), pages)
            messages = db.execute(
                POST_COLUMNS + NEWEST_FIRST + " LIMIT ? OFFSET ?",
                (PAGE_SIZE, (page - 1) * PAGE_SIZE),
            ).fetchall()
        return render(request, "index.html", {"messages": messages, "page": page, "pages": pages})

    # Sign up
    @app.get("/create_user")
    def create_user(request: Request):
        return render(request, "create_user.html")

    @app.post("/create_user")
    def create_user_submit(
        request: Request,
        username: str = Form(""),
        password: str = Form(""),
        confirm: str = Form(""),
    ):
        if password != confirm:
            return render(request, "create_user.html",
                          {"error": "The passwords don't match. Please type the same password twice."},
                          400)
        try:
            with connect(request) as db:
                db.execute(
                    "INSERT INTO users (username, password) VALUES (?, ?)", (username, password)
                )
        except sqlite3.IntegrityError:
            return render(request, "create_user.html",
                          {"error": "That username is taken. Please choose another one."},
                          400)
        return RedirectResponse("/login", status_code=303)

    # Log in
    @app.get("/login")
    def login(request: Request):
        return render(request, "login.html")

    @app.post("/login")
    def login_submit(request: Request, username: str = Form(""), password: str = Form("")):
        with connect(request) as db:
            user = db.execute(
                "SELECT username FROM users WHERE username = ? AND password = ?",
                (username, password),
            ).fetchone()
        if user is None:
            return render(request, "login.html",
                          {"error": "Login failed. The username or password is incorrect."},
                          401)
        token = secrets.token_urlsafe(32)
        sessions[token] = user["username"]
        response = RedirectResponse("/", status_code=303)
        response.set_cookie("session", token, httponly=True, samesite="lax")
        return response

    # Log out
    @app.get("/logout")
    def logout(request: Request):
        sessions.pop(request.cookies.get("session"), None)
        response = templates.TemplateResponse(request, "logout.html", {"current_user": None})
        response.delete_cookie("session")
        return response

    # Post a message
    @app.get("/create_message")
    def create_message(request: Request):
        if current_user(request) is None:
            return error_page(request, "Please log in to post a message.", 401)
        return render(request, "create_message.html")

    @app.post("/create_message")
    def create_message_submit(request: Request, message: str = Form("")):
        user = current_user(request)
        if user is None:
            return error_page(request, "Please log in to post a message.", 401)
        with connect(request) as db:
            db.execute(
                "INSERT INTO messages (sender_id, message) VALUES (?, ?)", (user["id"], message)
            )
        return RedirectResponse("/", status_code=303)

    # Feature: Edit and delete posts. Ownership is checked on the server.
    def own_message(request, message_id):
        """Return (message, None) if the signed-in member owns it, else (None, error page)."""
        user = current_user(request)
        if user is None:
            return None, error_page(request, "Please log in first.", 401)
        with connect(request) as db:
            message = db.execute(POST_COLUMNS + "WHERE messages.id = ?", (message_id,)).fetchone()
        if message is None:
            return None, error_page(request, "That post doesn't exist.", 404)
        if message["sender_id"] != user["id"]:
            return None, error_page(request, "You can only change your own posts.", 403)
        return message, None

    @app.get("/messages/{message_id}/edit")
    def edit_message(request: Request, message_id: int):
        message, error = own_message(request, message_id)
        if error:
            return error
        return render(request, "edit_message.html", {"post": message})

    @app.post("/messages/{message_id}/edit")
    def edit_message_submit(request: Request, message_id: int, message: str = Form("")):
        post, error = own_message(request, message_id)
        if error:
            return error
        with connect(request) as db:
            db.execute(
                "UPDATE messages SET message = ?, edited_at = current_timestamp "
                "WHERE id = ? AND sender_id = ?",
                (message, message_id, post["sender_id"]),
            )
        return RedirectResponse("/", status_code=303)

    @app.post("/messages/{message_id}/delete")
    def delete_message(request: Request, message_id: int):
        post, error = own_message(request, message_id)
        if error:
            return error
        with connect(request) as db:
            db.execute(
                "DELETE FROM messages WHERE id = ? AND sender_id = ?",
                (message_id, post["sender_id"]),
            )
        return RedirectResponse("/", status_code=303)

    # Feature: Profiles. Recent posts and a short description only the owner can edit.
    @app.get("/users/{username}")
    def profile(request: Request, username: str):
        with connect(request) as db:
            owner = db.execute(
                "SELECT id, username, bio FROM users WHERE username = ?", (username,)
            ).fetchone()
            if owner is None:
                return error_page(request, "No member has that username.", 404)
            messages = db.execute(
                POST_COLUMNS + "WHERE messages.sender_id = ? " + NEWEST_FIRST + " LIMIT 20",
                (owner["id"],),
            ).fetchall()
        user = current_user(request)
        return render(request, "profile.html", {
            "owner": owner,
            "messages": messages,
            "is_owner": user is not None and user["id"] == owner["id"],
        })

    @app.post("/users/{username}/bio")
    def profile_bio(request: Request, username: str, bio: str = Form("")):
        user = current_user(request)
        if user is None:
            return error_page(request, "Please log in first.", 401)
        if user["username"] != username:
            return error_page(request, "You can only edit your own description.", 403)
        with connect(request) as db:
            db.execute("UPDATE users SET bio = ? WHERE id = ?", (bio, user["id"]))
        return RedirectResponse(f"/users/{username}", status_code=303)

    # Feature: Search with SQL LIKE, plus an optional filter by author.
    @app.get("/search")
    def search(request: Request, q: str = "", author: str = ""):
        messages = None
        if q or author:
            with connect(request) as db:
                messages = db.execute(
                    POST_COLUMNS
                    + "WHERE messages.message LIKE '%' || ? || '%' "
                    + "AND users.username LIKE '%' || ? || '%' "
                    + NEWEST_FIRST,
                    (q, author),
                ).fetchall()
        return render(request, "search.html", {"q": q, "author": author, "messages": messages})

    return app


app = create_app()

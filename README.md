# CMC Community Board
is a board for CMC students to make posts.

Render site: https://twitter-clone-02p5.onrender.com/search?q=&author=gg

Features:
| edit and delete posts
| profiles
| search
| pagination /extra

Commands
Install dependencies:

python -m pip install -r requirements.txt

Initialize the database (the server also does this when it starts):

python db_create.py

Run the server:

python -m uvicorn app:app --reload

Run the tests (each test uses its own database in a temporary folder, not social.db):

python -m pytest

Sample accounts and posts:

`schema.sql` creates the demo data whenever the database is missing, so a Render reset recreates it automatically when the server starts. To recreate it locally, delete `social.db` and run `python db_create.py`.

- Accounts: `quail` / `acorn`, `wren` / `thistle`, `finch` / `poppy`
- Posts: the 3 lab posts plus 120 generated sample posts --- 123 posts, 3 pages

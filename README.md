# CMC Community Board

A message board for the Claremont McKenna campus community.

**Render site:** https://YOUR-SERVICE-NAME.onrender.com

## Features to grade

| Feature | Points |
|---|---|
| Edit and delete posts | 5 |
| Profiles | 5 |
| Search | 5 |
| Pagination (additional feature) | up to 4 extra |

## Commands

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Initialize the database (the server also does this when it starts):

```bash
python db_create.py
```

Run the server:

```bash
python -m uvicorn app:app --reload
```

Run the tests (each test uses its own database in a temporary folder, not social.db):

```bash
python -m pytest
```

## Sample accounts and posts

`schema.sql` creates the demo data whenever the database is missing, so a Render reset recreates it automatically when the server starts. To recreate it locally, delete `social.db` and run `python db_create.py`.

- Accounts: `quail` / `acorn`, `wren` / `thistle`, `finch` / `poppy`
- Posts: the 3 lab posts plus 120 generated sample posts (123 posts, 3 pages)

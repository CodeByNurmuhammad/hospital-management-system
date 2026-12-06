# MediCore HMS

A web app for one small outpatient clinic, built as a Software Engineering
course project. It has four roles: Admin, Receptionist, Doctor and Patient
(a read-only portal). It runs on Flask, SQLite and waitress, and it uses
fake data only.

Progress per increment is in [PROGRESS.md](PROGRESS.md), and design
decisions are in [docs/DECISIONS.md](docs/DECISIONS.md).

## Setup (about 10 minutes)

You need **Python 3.14** (3.14.1 or newer) and Git.

1. **Clone** the repo:
   ```
   git clone https://github.com/CodeByNurmuhammad/hospital-management-system.git
   cd hospital-management-system
   ```
2. **Create a virtual environment** and switch it on:
   ```
   python3.14 -m venv .venv
   source .venv/bin/activate        # Windows: .venv\Scripts\activate
   ```
3. **Install the requirements** (every version is pinned):
   ```
   pip install -r requirements.txt
   ```
4. **Copy `.env.example` to `.env`**:
   ```
   cp .env.example .env             # Windows: copy .env.example .env
   ```
5. **Set the key.** Make a random value and put it after `SECRET_KEY=` in `.env`:
   ```
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
6. **Create the first Admin.** It asks for a username, name and password:
   ```
   flask create-admin
   ```
7. **Load the fake data**: two fake doctors and 5,000 fake patients:
   ```
   python seed_fake_data.py
   ```
8. **Start the app with waitress**, then open http://localhost:8080:
   ```
   waitress-serve --port=8080 --call app:create_app
   ```

`medicore.db` and `.env` stay on your machine. Git ignores them.

## Run the checks

```
pytest --cov=models --cov=services --cov=routes
flake8
```

## More

- [docs/setup-guide.md](docs/setup-guide.md): setting up the clinic PC
- [docs/backup-restore.md](docs/backup-restore.md): the daily backup and how to restore it
- [LICENSES.md](LICENSES.md): third-party components and their licences

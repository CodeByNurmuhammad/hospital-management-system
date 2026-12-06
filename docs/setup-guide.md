# Setup guide: the clinic PC

The clinic server is a Windows PC running Python 3.14 and waitress
(documentation Section 6.5). The same code runs on a developer laptop;
only `.env` differs.

## First install

1. Install **Python 3.14** (3.14.1 or newer) from python.org. Tick
   "Add python.exe to PATH".
2. Install Git, then clone the repo into, for example,
   `C:\medicore\hospital-management-system`.
3. In a Command Prompt in that folder:
   ```
   py -3.14 -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   copy .env.example .env
   ```
4. Open `.env` in Notepad and set `SECRET_KEY` to the output of
   `python -c "import secrets; print(secrets.token_hex(32))"`.
   Never share or commit this file.
5. Create the first Admin: `flask create-admin`.
6. On a test or demo PC only, load fake data: `python seed_fake_data.py`.
   **Never run it on the clinic's real database.**
7. Start the app: `waitress-serve --port=8080 --call app:create_app`.
   The staff PCs and the kiosk open `http://<server-name>:8080`.

## Start the app automatically

In Windows Task Scheduler, create a task "MediCore server":
- Trigger: At startup.
- Action: `C:\medicore\hospital-management-system\.venv\Scripts\waitress-serve.exe`
  with the arguments `--port=8080 --call app:create_app`, starting in
  `C:\medicore\hospital-management-system`.

## Update to a new version

```
.venv\Scripts\activate
git pull
pip install -r requirements.txt
```
Then restart the "MediCore server" task. Run a backup first
(see `backup-restore.md`).

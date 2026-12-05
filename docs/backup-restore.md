# Backup and restore

## The daily backup

`scripts/backup.py` copies `medicore.db` with SQLite's online backup API
(Python's `sqlite3` `backup()`). The copy is consistent even while the
server is running. A plain file copy of a live database can come out
damaged, so don't use Explorer to copy it.

Run by hand, from the project folder:
```
.venv\Scripts\activate
python -m scripts.backup E:\medicore-backups
```
This writes `E:\medicore-backups\medicore-YYYY-MM-DD.db` (Korean date).
A second run on the same day overwrites that day's copy.

### Every day, after clinic hours (Windows Task Scheduler)

Create a task "MediCore backup":
- Trigger: Daily, 19:00.
- Action: `C:\medicore\hospital-management-system\.venv\Scripts\python.exe`
  with the arguments `-m scripts.backup E:\medicore-backups`, starting in
  `C:\medicore\hospital-management-system`.
- Check the task's "Last Run Result" once a week. 0x0 means success.

Old copies are not deleted automatically. Delete copies older than
90 days by hand once a month, and keep the external disk in a locked
place, because it holds patient data.

## Restore

1. Stop the "MediCore server" task, so nobody is writing.
2. Rename the current `medicore.db` to `medicore-broken.db` (keep it until
   the restore is checked).
3. Copy the chosen backup, e.g. `medicore-2026-12-07.db`, into the project
   folder and rename it to `medicore.db`.
4. Start the server again, log in as Admin and check that recent
   patients and appointments are there.
5. Anything entered after that backup was made is lost and must be
   entered again from paper notes.

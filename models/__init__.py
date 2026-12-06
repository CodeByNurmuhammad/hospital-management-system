"""Data layer: the SQLAlchemy object, the SQLite set-up and the 7 models.

Safe booking (documentation Section 5.2): the pysqlite driver is put in
manual transaction mode, and every transaction is opened with
BEGIN IMMEDIATE. That takes SQLite's single write lock at the start, so
the overlap check and the insert of a booking can't be interleaved with
another booking's.
"""
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event

db = SQLAlchemy()


def _on_connect(dbapi_connection, connection_record):
    # Manual transactions: pysqlite stops sending its own BEGIN.
    dbapi_connection.isolation_level = None
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")
    cursor.close()


def _on_begin(connection):
    # Our own BEGIN, which takes the write lock at once.
    connection.exec_driver_sql("BEGIN IMMEDIATE")


def setup_sqlite(engine):
    """Attach the two listeners to a SQLite engine (called by create_app)."""
    if engine.dialect.name != "sqlite":
        return
    if not event.contains(engine, "connect", _on_connect):
        event.listen(engine, "connect", _on_connect)
        event.listen(engine, "begin", _on_begin)


# Imported after db exists, because every model file uses it.
from models.user import User  # noqa: E402
from models.doctor import Doctor  # noqa: E402
from models.patient import Patient  # noqa: E402
from models.appointment import Appointment  # noqa: E402
from models.consultation import Consultation, Prescription  # noqa: E402
from models.bill import Bill  # noqa: E402

__all__ = ["db", "setup_sqlite", "User", "Doctor", "Patient", "Appointment",
           "Consultation", "Prescription", "Bill"]

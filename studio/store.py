"""SQLite state store: one transaction per claim or mutation, no external dependencies."""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path


class Store:
    def __init__(self, path):
        self.path = Path(path)

    def _connect(self):
        if not self.path.is_file() or self.path.is_symlink():
            raise ValueError("Estado inexistente o no regular. Inicializa un proyecto nuevo.")
        if os.name == "posix":
            if self.path.stat().st_mode & 0o077:
                raise ValueError("El estado debe tener permisos privados (0600).")
            if self.path.parent.stat().st_mode & 0o022:
                raise ValueError("El directorio del estado no puede admitir escritura de terceros.")
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA busy_timeout=10000")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def init(self, state):
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        if os.name == "posix" and self.path.parent.stat().st_mode & 0o022:
            raise ValueError("Directorio de estado inseguro.")
        fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        db = self._connect()
        try:
            db.execute("CREATE TABLE workflow (id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)")
            db.execute("INSERT INTO workflow VALUES (1,?)", (json.dumps(state, ensure_ascii=False),))
            db.commit()
        finally:
            db.close()

    @contextmanager
    def transaction(self):
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload FROM workflow WHERE id=1").fetchone()
            if row is None:
                raise ValueError("Estado inválido.")
            state = json.loads(row[0])
            if state.get("schema") != 2:
                raise ValueError("Estado incompatible: crea uno nuevo en v1.1.")
            yield state
            db.execute("UPDATE workflow SET payload=? WHERE id=1", (json.dumps(state, ensure_ascii=False),))
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def read(self):
        with self.transaction() as state:
            return state

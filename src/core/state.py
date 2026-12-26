import csv
import json
import sqlite3
from dataclasses import asdict, replace
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

from .model import LABEL, Query, SAVED, ERROR, SKIP, Problem, clean

SCHEMA = """
CREATE TABLE IF NOT EXISTS checkpoint(id INTEGER PRIMARY KEY, data TEXT);
CREATE TABLE IF NOT EXISTS owners(path TEXT PRIMARY KEY, number TEXT);
CREATE TABLE IF NOT EXISTS events(
 id INTEGER PRIMARY KEY, session TEXT, root TEXT, doc_type TEXT, doc_number TEXT,
 symbol TEXT, doc_date TEXT, status TEXT, file_count INTEGER, dest_path TEXT,
 error_reason TEXT, updated_at TEXT, query TEXT, page INTEGER, row_no INTEGER);
CREATE INDEX IF NOT EXISTS idx_session ON events(session);
"""


def summary(counts):
    total = [sum(s) for s in zip(*counts.values())]
    return [f"{label}: Đã lưu {n} văn bản ({f} tệp) | Bỏ qua {s} | Lỗi {e}"
            for label, (n, f, s, e) in
            [*((LABEL[k], v) for k, v in counts.items()), ("Tổng cộng", total)]]


class State:
    def __init__(self, home):
        self.home = Path(home)
        self.home.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.home / "state.db")
        self.db.executescript(SCHEMA)

    def pending(self):
        r = self.db.execute("SELECT data FROM checkpoint WHERE id=1").fetchone()
        return json.loads(r[0]) if r else None

    def save(self, job):
        with self.db:
            self.db.execute("REPLACE INTO checkpoint VALUES(1,?)", (json.dumps(job),))

    def begin(self, root, queries):
        if not queries:
            raise Problem("Không có mục phù hợp để tải")
        for q in queries:
            q.validate()
        job = dict(session=uuid4().hex, root=str(root), queries=list(map(asdict, queries)),
                   index=0, page=queries[0].first, row=0, found=False, anchor=None,
                   counts={k: [0]*4 for k in LABEL})
        self.save(job)
        return job

    def claim(self, dest, number, suffix):
        with self.db:
            for attempt in range(2 if suffix else 1):
                path = dest if not attempt else dest.with_name(clean(dest.name + "_SoDen_" + number))
                key = str(path).casefold()
                self.db.execute("INSERT OR IGNORE INTO owners VALUES(?,?)", (key, number))
                if self.db.execute("SELECT number FROM owners WHERE path=?", (key,)).fetchone()[0] == number:
                    return path
        raise Problem("Trùng số ký hiệu cùng ngày, cần kiểm tra tùy chọn hậu tố")

    def record(self, job, q, doc, dest, status, count, reason):
        row = job["row"]
        stats = job["counts"][q.kind]
        stats[{SAVED: 0, SKIP: 2, ERROR: 3}[status]] += 1
        if status == SAVED:
            stats[1] += count
        job.update(row=row+1, anchor=None, found=True)
        with self.db:
            self.db.execute("""INSERT INTO events VALUES(NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (job["session"], job["root"], q.kind, doc.number, doc.symbol,
                             doc.date(q), status, count, str(dest or ""), reason,
                             datetime.now().isoformat(), json.dumps(asdict(q)), job["page"], row+1))
            self.db.execute("REPLACE INTO checkpoint VALUES(1,?)", (json.dumps(job),))

    def retry(self, kinds, root):
        rows = self.db.execute("""
          SELECT doc_type, doc_number, query FROM events WHERE status=? AND id IN (
            SELECT MAX(id) FROM events WHERE root=? COLLATE NOCASE
            GROUP BY doc_type, doc_number, json_extract(query,'$.year'),
                     json_extract(query,'$.field'), json_extract(query,'$.book'))
          ORDER BY doc_type DESC,id""", (ERROR, str(root)))
        return [replace(Query(**json.loads(data)), number=num, first=1, last=0,
                        start="", end="") for k, num, data in rows if k in kinds and num]

    def finish(self, job):
        folder = self.home / "reports"
        folder.mkdir(exist_ok=True)
        now = datetime.now()
        while True:
            path = folder / f"report_{now:%Y%m%d_%H%M%S}.csv"
            try:
                out = path.open("x", encoding="utf-8-sig", newline="")
                break
            except FileExistsError:
                now += timedelta(seconds=1)
        with out:
            writer = csv.writer(out)
            writer.writerow(["Loại VB", "Số đi/Số đến", "Số ký hiệu", "Ngày", "Trạng thái", "Lý do"])
            for kind, *values in self.db.execute("""SELECT doc_type,doc_number,symbol,doc_date,
                    status,error_reason FROM events WHERE session=? ORDER BY id""", (job["session"],)):
                writer.writerow([LABEL[kind]] + [
                    "'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v for v in values])
        with self.db:
            self.db.execute("DELETE FROM checkpoint")
        return path

from pathlib import Path

from .model import Document, Query, Problem, LoginRequired, LABEL, SAVED, SKIP, ERROR, parse, clean
from .state import summary
from .storage import check_root, existing, staging, publish, quarantine, Supplement


class Paused(Exception):
    pass


def reason(exc):
    if isinstance(exc, Problem):
        return str(exc)
    if isinstance(exc, OSError):
        return f"Lỗi hệ thống tệp ({exc.errno})"
    return f"{type(exc).__name__} • kiểm tra kết nối và cấu hình selector"


class Engine:
    def __init__(self, state, adapters, config, log=print, progress=lambda *args: None,
                 paused=lambda: False):
        self.state, self.adapters, self.config = state, adapters, config
        self.log, self.progress, self.paused = log, progress, paused

    def check(self):
        if self.paused():
            raise Paused

    def plan(self, root, q, rows):
        plans = []
        for doc in rows:
            dest, count, error = None, 0, ""
            try:
                clean(doc.number)
                dest = doc.folder(root, q, self.config["fallback_number"])
                if q.kind == "vbden":
                    dest = self.state.claim(dest, doc.number, self.config["suffix_collision"])
                if not dest.resolve().is_relative_to(root.resolve()):
                    raise Problem("Đường dẫn nằm ngoài thư mục gốc")
                count = existing(dest)
            except Exception as exc:
                error = reason(exc)
            plans.append((doc, dest, count, error))
        return plans

    def run(self, job):
        root = Path(job["root"])
        check_root(root)
        queries = [Query(**q) for q in job["queries"]]
        while job["index"] < len(queries):
            self.check()
            q = queries[job["index"]]
            adapter = self.adapters[q.kind]
            self.log(f"{LABEL[q.kind]} • Năm {q.year} • {q.number or q.start + ' – ' + q.end}")
            if q.supplement:
                self.log("Kiểm tra và tải bổ sung • đối chiếu từng tên tệp")
            adapter.search(q)
            while True:
                self.check()
                page = job["page"]
                rows, total = adapter.read(page)
                self.progress(q.kind, page, total, job["counts"])
                self.log(f"{LABEL[q.kind]} • Trang {page}/{total}")
                if q.number:
                    rows = [d for d in rows if d.matches(q)]
                plans = self.plan(root, q, rows)
                if job["row"] > len(rows):
                    raise Problem("Danh sách đã thay đổi, cần tra cứu lại")
                if job["anchor"] is not None and (job["row"] >= len(rows) or
                        self.identity(rows[job["row"]]) != job["anchor"]):
                    raise Problem("Dòng đang tải đã thay đổi, cần tra cứu lại")
                for doc, dest, count, error in plans[job["row"]:]:
                    job["anchor"] = self.identity(doc)
                    self.state.save(job)
                    self.check()
                    notes = []
                    if not error and not q.number and not parse(q.start) <= parse(doc.date(q)) <= parse(q.end):
                        notes.append("Lệch ngày so với khoảng lọc")
                    if error:
                        status = ERROR
                        notes.append(error)
                    elif count and not q.supplement:
                        status = SKIP
                    else:
                        stage = None
                        try:
                            stage = staging(self.state.home, q.kind, doc.number)
                            if q.supplement:
                                plan = Supplement(dest)
                                expected = adapter.collect_missing(doc, q, stage, notes, plan)
                                count = plan.commit(stage, expected)
                                status = SAVED if count else SKIP
                                notes.append(f"Đối chiếu {len(plan.seen)} tên • Đã có {len(plan.seen)-count} • Bổ sung {count}")
                            else:
                                count = adapter.collect(doc, q, stage, notes)
                                publish(stage, dest, count)
                                status = SAVED
                        except (LoginRequired, Paused):
                            if stage and stage.exists():
                                quarantine(self.state.home, q.kind, stage)
                            raise
                        except Exception as exc:
                            if stage and stage.exists():
                                quarantine(self.state.home, q.kind, stage)
                            page_tab = getattr(adapter, "page", None)
                            if page_tab is not None and page_tab.is_closed():
                                raise Paused("Tab tra cứu đã đóng. Mở lại trình duyệt rồi bấm Tiếp tục.") from None
                            if hasattr(adapter, "restore_list"):
                                self.log(f"Chưa tải đủ {doc.number} • {reason(exc)}")
                                adapter.restore_list(q, page, rows)
                            notes.append(reason(exc))
                            status, count = ERROR, 0
                    message = " • ".join(notes)
                    self.state.record(job, q, doc, dest, status, count, message)
                    self.log(f"{LABEL[q.kind]} {doc.number} • {doc.symbol} • {status} ({count}) {message}")
                    self.progress(q.kind, page, total, job["counts"])
                if page >= (min(q.last, total) if q.last else total):
                    if q.number and not job["found"]:
                        self.state.record(job, q, Document(q.number, "", ""), None,
                                          ERROR, 0, "Không khớp chính xác số và năm")
                        self.log(f"Không tìm thấy {LABEL[q.kind]} {q.number}/{q.year}")
                        self.progress(q.kind, page, total, job["counts"])
                    break
                job.update(page=page+1, row=0)
                self.state.save(job)
            i = job["index"] + 1
            job.update(index=i, page=queries[i].first if i < len(queries) else 1,
                       row=0, found=False, anchor=None)
            self.state.save(job)
        path = self.state.finish(job)
        for line in summary(job["counts"]):
            self.log(line)
        self.log(f"Báo cáo • {path}")
        return path

    @staticmethod
    def identity(doc):
        return [doc.number, doc.symbol, doc.issued, doc.received]

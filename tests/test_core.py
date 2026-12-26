import json
from pathlib import Path

import pytest
from src.core.engine import Engine
from src.core.model import Problem, clean, Query, Document, LABEL
from src.core.state import State, summary
from src.core.storage import check_root, existing, staging, publish, audit
from src.settings import CONFIG

Q = Query("vbden",2025,"01/01/2025","31/01/2025",field="received")


@pytest.mark.parametrize("value,expected", [
    (" 6190/SYT-BHYT&CNTT ","6190.SYT-BHYT&CNTT"),
    ('a/\\:*?"<>|z',"a.........z"),
    ("A&B-C","A&B-C")])
def test_names(value, expected):
    assert clean(value)==expected


@pytest.mark.parametrize("value", ["..","../","", "NUL", "con.pdf", ".","a\x00x"])
def test_reject(value):
    with pytest.raises(Problem):
        clean(value)


def test_incoming_trailing_dot(tmp_path):
    doc = Document("30530","647/TTr-SXD.","30/09/2026","01/10/2026")
    assert doc.folder(tmp_path,Q) == tmp_path/"VB đến năm 2026/Tháng 10/01/647.TTr-SXD"
    assert doc.symbol == "647/TTr-SXD."
    with pytest.raises(Problem):
        clean("file.pdf.")


def test_folders(tmp_path):
    doc = Document("09","  ","02/02/2024","01/10/2025")
    assert doc.folder(tmp_path,Q)==tmp_path/"VB đến năm 2025/Tháng 10/01/SoDen_09"
    with pytest.raises(Problem):
        doc.folder(tmp_path,Q,False)
    with pytest.raises(Problem):
        Document("1","A","", "").folder(tmp_path,Q)
    with pytest.raises(Problem):
        Query("vbdi",2025,"02/02/2025","01/01/2025").validate()


def test_audit(tmp_path):
    day=tmp_path/"VB đến năm 2025/Tháng 01/02"
    folder=day/"A"
    folder.mkdir(parents=True)
    (day/"B").mkdir()
    (folder/"zero.pdf").touch()
    for name in ("x.tmp","a.crdownload"):
        (folder/name).write_bytes(b"x")
    assert not existing(folder)
    report="\n".join(audit(tmp_path,LABEL,2025,1))
    for item in ("2 thư mục, 3 tệp", "Thư mục rỗng", "0 byte", "zero.pdf", "x.tmp"):
        assert item in report


def test_group_atomicity(tmp_path):
    with pytest.raises(Problem):
        check_root(tmp_path/"missing")
    check_root(tmp_path)
    stage=staging(tmp_path,"vbdi","1")
    (stage/"a").write_bytes(b"abc")
    dest=tmp_path/"final"
    with pytest.raises(Problem):
        publish(stage,dest,2)
    assert not dest.exists()
    dest.mkdir()
    (dest/"a").write_bytes(b"old")
    with pytest.raises(Problem):
        publish(stage,dest,1)
    assert (dest/"a").read_bytes()==b"old"
    (dest/"a").write_bytes(b"")
    with pytest.raises(Problem):
        publish(stage,dest,1)
    assert (dest/"a").read_bytes()==b"" and not list(tmp_path.glob(".egov-*"))


def test_mid_copy_error(tmp_path,monkeypatch):
    stage=staging(tmp_path,"vbdi","2")
    for f in ("a","b"):
        (stage/f).write_bytes(b"x")
    def fail(*args):
        raise OSError("I/O")
    monkeypatch.setattr("shutil.copyfileobj",fail)
    with pytest.raises(OSError):
        publish(stage,tmp_path/"result",2)
    assert len(list(stage.iterdir()))==2
    assert not (tmp_path/"result").exists()
    assert not list(tmp_path.glob(".egov-*"))


def test_claim_restart(tmp_path):
    path=tmp_path/"99.CV"
    state=State(tmp_path)
    assert state.claim(path,"1",True)==path
    state.db.close()
    state=State(tmp_path)
    assert state.claim(path,"2",True).name=="99.CV_SoDen_2"
    with pytest.raises(Problem):
        state.claim(path,"3",False)
    state.db.close()


def test_csv_mismatch_and_reopen(tmp_path):
    class Fake:
        def search(self,q):
            pass
        def read(self,page):
            return [Document("1","=A","","02/02/2025")],1
        def collect(self,doc,q,stage,notes):
            (stage/"a").write_bytes(b"data")
            return 1
    db=State(tmp_path)
    job=db.begin(tmp_path,[Q])
    db.db.close()
    db=State(tmp_path)
    assert db.pending()==job
    engine=Engine(db,{"vbden":Fake()},json.loads(CONFIG.read_text("utf8")))
    report=engine.run(db.pending()).read_text("utf-8-sig")
    assert "Lệch ngày" in report and "'=A" in report
    assert (tmp_path/"VB đến năm 2025/Tháng 02/02/=A/a").exists()
    db.db.close()


def test_totals():
    assert summary({"vbdi":[1,4,2,0],"vbden":[2,6,3,1]})[-1] == (
        "Tổng cộng: Đã lưu 3 văn bản (10 tệp) | Bỏ qua 5 | Lỗi 1")


def test_supplement_new_document_dedup_and_zero(tmp_path):
    from src.core.storage import Supplement
    dest=tmp_path/"destination"
    stage=tmp_path/"stage"
    stage.mkdir()
    plan=Supplement(dest)
    assert plan.need("hồ sơ.pdf")
    assert not plan.need("HỒ SƠ.PDF")
    (stage/"hồ sơ.pdf").write_bytes(b"test")
    assert plan.commit(stage,2)==1
    assert [f.name for f in dest.iterdir()]==["hồ sơ.pdf"]
    (dest/"zero.pdf").touch()
    with pytest.raises(Problem,match="0 byte"):
        Supplement(dest).need("zero.pdf")
    assert (dest/"zero.pdf").stat().st_size==0


def test_supplement_race_no_overwrite(tmp_path):
    from src.core.storage import Supplement
    dest=tmp_path/"destination"
    stage=tmp_path/"stage"
    dest.mkdir()
    stage.mkdir()
    plan=Supplement(dest)
    assert plan.need("a.pdf")
    (stage/"a.pdf").write_bytes(b"download")
    (dest/"a.pdf").write_bytes(b"external")
    with pytest.raises(Problem,match="vừa xuất hiện"):
        plan.commit(stage,1)
    assert (dest/"a.pdf").read_bytes()==b"external"
    assert (stage/"a.pdf").read_bytes()==b"download"


def test_supplement_rollback(tmp_path,monkeypatch):
    from src.core.storage import Supplement
    dest=tmp_path/"destination"
    stage=tmp_path/"stage"
    dest.mkdir()
    stage.mkdir()
    (dest/"keep").write_bytes(b"old")
    plan=Supplement(dest)
    for n in ["a.pdf","b.pdf"]:
        assert plan.need(n)
        (stage/n).write_bytes(b"new")
    scan=plan.scan
    def simulate_io_error():
        if (dest/"b.pdf").exists():
            raise OSError("failed verification")
        return scan()
    monkeypatch.setattr(plan,"scan",simulate_io_error)
    with pytest.raises(OSError):
        plan.commit(stage,2)
    assert [p.name for p in dest.iterdir()]==["keep"]
    assert (dest/"keep").read_bytes()==b"old"
    assert len(list(stage.iterdir()))==2

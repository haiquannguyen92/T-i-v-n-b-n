from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.core.engine import Paused
from src.core.model import Problem
from src.core.storage import Supplement
from .test_browser import page, env, arrivals, IN, IN_LIST, IN_DETAIL


def test_drive_slow_size(tmp_path,monkeypatch):
    dest = tmp_path/"drive"
    stage = tmp_path/"stage"
    dest.mkdir()
    stage.mkdir()
    (dest/"keep.txt").write_bytes(b"keep")
    plan = Supplement(dest)
    assert plan.need("new.pdf")
    (stage/"new.pdf").write_bytes(b"new")
    original = Path.stat
    delayed = []
    def lag(path,*args,**kwargs):
        if path.parent.name.startswith(".egov-") and path.name=="new.pdf" and not delayed:
            delayed.append(True)
            return SimpleNamespace(st_size=0)
        return original(path,*args,**kwargs)
    monkeypatch.setattr(Path,"stat",lag)
    assert plan.commit(stage,1)==1
    assert delayed and (dest/"new.pdf").read_bytes()==b"new"
    assert (dest/"keep.txt").read_bytes()==b"keep"


@pytest.mark.parametrize("limit",[1,2,3,9])
def test_parallel_cap(arrivals,limit):
    tab,adapter,srv,db,root,engine=arrivals
    srv.goal=min(limit,3)
    adapter.cfg.update(parallel=limit,timeout_seconds=18,retries=0)
    tab.goto(adapter.s["url"])
    tab.set_content("".join(f'<a download href="/file/51/parallel/{i}.docx">{i}.docx</a>' for i in range(7)))
    adapter.fetch_many(tab.locator("a").all(),root)
    assert srv.peak==srv.goal
    assert len(srv.downloads)==7
    assert all((root/f"{i}.docx").read_bytes()==f"51-{i}.docx".encode()+b"x"*131072 for i in range(7))


def test_popup_download_and_unrelated_tab(arrivals):
    tab,adapter,srv,db,root,engine = arrivals
    adapter.search(IN)
    other = tab.context.new_page()
    try:
        tab.set_content("""<button onclick="let p=window.open('about:blank'); setTimeout(()=>p.location.href='/file/51/ok/sample.pdf',300)">Download</button>""")
        adapter.fetch(tab.locator("button"),root)
        assert (root/"sample.pdf").is_file()
        assert other in tab.context.pages
        assert not [p for p in tab.context.pages if p not in (tab,other) and not p.url.startswith("edge:")]
    finally:
        other.close()


def test_pdf_toolbar_download(arrivals):
    from .test_pdf_save import make_pdf
    from base64 import b64encode
    tab,adapter,srv,db,root,engine=arrivals
    data=make_pdf()
    viewer=tab.context.new_page()
    try:
        viewer.set_content('<pdf-viewer><a id="download" download="original.pdf" href="data:application/pdf;base64,'+
                           b64encode(data).decode()+'">Download</a></pdf-viewer>')
        assert adapter.single_pdf("https://example.invalid/sample.pdf",viewer,root)==1
        assert (root/"sample.pdf").read_bytes()==data
    finally:
        viewer.close()


def test_failed_popup_closed(arrivals):
    tab,adapter,srv,db,root,engine = arrivals
    adapter.cfg.update(timeout_seconds=1,retries=0)
    tab.set_content("""<button onclick="window.open('about:blank')">Open</button>""")
    with pytest.raises(Problem):
        adapter.fetch(tab.locator("button"),root)
    assert not [p for p in tab.context.pages if p != tab and not p.url.startswith("edge:")]


def test_detail_missing_view_uses_list(arrivals):
    tab,adapter,srv,db,root,engine = arrivals
    adapter.cfg["ui_timeout_ms"]=1800
    tab.context.route("**/van-ban-den/xem-van-ban-den-chi-tiet",lambda route:route.fulfill(
        content_type="text/html; charset=utf-8",body=IN_DETAIL.replace("fa-eye","missing")))
    job = db.begin(root,[replace(IN,last=1,supplement=True)])
    report = engine.run(job).read_text("utf-8-sig")
    assert job["counts"]["vbden"] == [1,2,0,0],report
    assert "Chỉ kiểm tra tệp chính" in report
    assert len(srv.downloads)==2


def test_list_missing_dialog_uses_detail(arrivals):
    tab,adapter,srv,db,root,engine = arrivals
    tab.set_default_timeout(1800)
    try:
        tab.route(adapter.s["url"],lambda route:route.fulfill(
            content_type="text/html; charset=utf-8",body=IN_LIST.replace("md_xem_vb.hidden=false","void(0)")))
        job=db.begin(root,[replace(IN,last=1,extra=False)])
        report=engine.run(job).read_text("utf-8-sig")
        assert job["counts"]["vbden"]==[1,2,0,0],report
        assert len(srv.downloads)==2
    finally:
        tab.set_default_timeout(3500)


def test_title_for_short_name(arrivals):
    tab,adapter,*_=arrivals
    tab.set_content('<table><tr><td>1</td><td><a title="Toàn bộ.pdf">Toàn…pdf</a></td><td><span><a id="download">Tải</a></span></td></tr></table>')
    assert adapter.remote_name(tab.locator("#download"))=="Toàn bộ.pdf"


def test_lost_main_pauses(arrivals,monkeypatch):
    tab,adapter,srv,db,root,engine=arrivals
    def lost(*args):
        monkeypatch.setattr(adapter,"page",SimpleNamespace(is_closed=lambda:True))
        raise Problem("Trình duyệt đã đóng")
    monkeypatch.setattr(adapter,"collect",lost)
    job=db.begin(root,[replace(IN,last=1)])
    with pytest.raises(Paused):
        engine.run(job)
    assert db.pending()["row"]==0
    assert not srv.downloads


@pytest.mark.parametrize("mode",["pdf","bad","direct"])
def test_column_four_34344(arrivals,mode):
    from .test_pdf_save import make_pdf
    tab,adapter,srv,db,root,engine=arrivals
    srv.preview=make_pdf() if mode!="bad" else b"bad pdf"
    book="SỔ VĂN BẢN ĐẾN 2026"
    html=(IN_LIST.replace("2025","2026").replace("50+n","34343+n")
          .replace("10/02/2026","04/11/2026").replace("Sổ khác",book+"</option><option>"+book+"_1")
          .replace("md_xem_vb.hidden=false","window.open(&quot;/api/file/read-file/view/Ho%CC%82%CC%80%20so%CC%9B.pdf?valid=private&quot;)"
                   if mode!="direct" else "location.href=&quot;/file/34344/ok/sample.docx&quot;"))
    tab.route(adapter.s["url"],lambda route:route.fulfill(content_type="text/html; charset=utf-8",body=html))
    tab.goto(adapter.s["url"])
    assert adapter.book_names(2026)==["Tất cả",book,book+"_1"]
    q=replace(IN,year=2026,number="34344",start="",end="",book=book+"_1",last=1,extra=False,supplement=True)
    other=tab.context.new_page()
    try:
        job=db.begin(root,[q])
        report=engine.run(job).read_text("utf-8-sig")
        assert tab.locator("#loai_so").evaluate("s=>s.selectedOptions[0].label")==book+"_1"
        assert [p for p in tab.context.pages if not p.url.startswith("edge:")]==[tab,other]
        folder=root/"VB đến năm 2026/Tháng 11/04/99.CV"
        assert "valid=private" not in report
        if mode=="bad":
            assert job["counts"]["vbden"]==[0,0,0,1] and not folder.exists(),report
        else:
            assert job["counts"]["vbden"]==[1,1,0,0],report
            if mode=="pdf":
                assert (folder/"Hồ sơ.pdf").read_bytes()==srv.preview
                job=db.begin(root,[q])
                engine.run(job)
                assert job["counts"]["vbden"]==[0,0,1,0]
                assert len(list(folder.iterdir()))==1
            else:
                assert (folder/"sample.docx").is_file()
    finally:
        other.close()

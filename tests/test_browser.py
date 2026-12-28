import json
from pathlib import Path
from dataclasses import replace

import pytest
from playwright.sync_api import sync_playwright

from src.core.engine import Engine, Paused
from src.core.model import Query, LoginRequired
from src.core.state import State
from src.egov.browser import launch
from src.egov.vbdi_adapter import VBDiAdapter
from src.egov.base import Adapter
from src.egov.vbden_adapter import VBDenAdapter
from src.settings import CONFIG
from .mock_egov import server

OUT = Query("vbdi", 2025, "01/01/2025", "31/01/2025")
IN = Query("vbden", 2025, "01/02/2025", "28/02/2025", field="received", extra=True)


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    cfg = json.loads(CONFIG.read_text("utf8"))
    cfg.update(ui_timeout_ms=3500, popup_timeout_ms=350, retries=1, timeout_seconds=5)
    with sync_playwright() as pw:
        ctx, tab = launch(pw, tmp_path_factory.mktemp("profile"), cfg, headless=True)
        try:
            yield tab, cfg
        finally:
            ctx.close()


class SimpleIncoming(Adapter):
    kind = "vbden"

    def additional_filters(self, q):
        if self.s.get("date_field"):
            self.set_value("date_field", self.s["date_labels"][q.field])

    def extras(self, detail, q):
        if q.extra and self.s.get("extra"):
            return detail.locator(self.s["extra"]).all()
        return []


class SimpleOutgoing(Adapter):
    kind = "vbdi"

    def additional_filters(self, q):
        pass


@pytest.fixture
def env(page, tmp_path):
    tab, _ = page
    cfg = json.loads(CONFIG.read_text("utf8"))
    cfg.update(ui_timeout_ms=3500, popup_timeout_ms=350, retries=1, timeout_seconds=5)
    # Biểu mẫu HTML cũ chỉ dùng cho kiểm thử lõi. Hai giao diện CMU
    # có các ca riêng dùng đúng cấu hình phát hành.
    cfg["vbden"] = {
        "url": "https://egov.phutho.vn/tra-cuu-van-ban/tra-cuu-vbde-cmu?page=1",
        "year": "#year",
        "book": "#book",
        "start": "#from",
        "end": "#to",
        "search": "#search",
        "ready": "#results",
        "empty": "#empty",
        "rows": "#results tbody tr",
        "current": "#current",
        "total": "#total",
        "next": "#next",
        "open": ".open",
        "detail": "#detail",
        "main": "#main-files .download",
        "summary": ".summary",
        "popup": "#related-popup",
        "related_files": ".download",
        "close_popup": ".close-popup",
        "close": ".close-detail",
        "loading": ".loading:visible",
        "number": "#soDen",
        "date_field": "#date-field",
        "date_labels": {
            "issued": "Ngày ban hành",
            "received": "Ngày đến"
        },
        "columns": {
            "number": ".number",
            "symbol": ".symbol",
            "issued": ".issued",
            "received": ".received",
            "year": ".year",
            "agency": ".agency",
            "related": ".related"
        },
        "extra": "#extra-files .download"
    }
    cfg["vbdi"] = {**cfg["vbden"], "number":"#soDi",
                   "preview":cfg["vbdi"]["preview"], "close_preview":cfg["vbdi"]["close_preview"]}
    state = State(tmp_path / "local")
    root = tmp_path / "drive"
    root.mkdir()
    with server() as srv:
        for kind in ("vbdi", "vbden"):
            cfg[kind]["url"] = f"http://127.0.0.1:{srv.server_port}/tra-cuu-{kind}-cmu"
        engine = Engine(state, {"vbdi": SimpleOutgoing(tab, cfg), "vbden": SimpleIncoming(tab, cfg)}, cfg)
        yield srv, state, root, engine
        state.db.close()


def test_paging_skip_related_both(env, page):
    srv, db, root, engine = env
    srv.values["vbdi"] = [(str(i), "ok") for i in range(1,21)] + [("21","linked"), ("22","broken")]
    srv.values["vbden"] = [("1","ok"), ("2","ok"), ("3","ok")]
    day = root / "VB đi năm 2025/Tháng 01/01"
    for i in range(1,20):
        d = day / f"{i}.SYT-BHYT&CNTT"
        d.mkdir(parents=True)
        (d / "existing.pdf").write_bytes(b"old")
    job = db.begin(root, [OUT, IN])
    report = engine.run(job).read_text("utf-8-sig")
    assert job["counts"] == {"vbdi":[3,7,19,0], "vbden":[3,9,0,0]}
    assert "Không mở được popup" in report
    assert (day / "21.SYT-BHYT&CNTT/ref.zip").read_bytes() == b"21-ref.zip"
    for i in range(20,23):
        assert (day / f"{i}.SYT-BHYT&CNTT/chung.docx").read_bytes() == f"{i}-chung.docx".encode()
    day = root / "VB đến năm 2025/Tháng 02/10"
    for i, name in enumerate(["SoDen_1", "99.CV", "99.CV_SoDen_3"], 1):
        assert (day / name / "extra.xls").read_bytes() == f"{i}-extra.xls".encode()
    # Edge exposes its own download flyout as an internal page.
    assert [p for p in page[0].context.pages if not p.url.startswith("edge://")] == [page[0]]
    assert all(int(n) >= 20 or int(n) <= 3 for n, _ in srv.downloads)
    assert len(srv.downloads) == 16
    assert db.pending() is None
    again = db.begin(root, [IN])
    engine.run(again)
    assert again["counts"]["vbden"] == [0,0,3,0]


def test_zero_retry_and_filter(env):
    srv, db, root, engine = env
    srv.values["vbdi"] = [("7","zero"), ("8","retry")]
    job = db.begin(root, [OUT])
    engine.run(job)
    assert job["counts"]["vbdi"] == [1,2,0,1]
    failed = db.home / "failed_staging/vbdi/7"
    assert (failed / "signed-a.pdf").stat().st_size == 0
    assert (failed / "chung.docx").exists()
    assert not list(root.rglob("7.*"))
    assert db.retry(["vbden"],root) == []
    srv.values["vbdi"] = [("7","ok"), ("77","ok")]
    retry = db.begin(root, db.retry(["vbdi"],root))
    engine.run(retry)
    assert retry["counts"]["vbdi"] == [1,2,0,0]
    assert srv.searches[-1]["start"] == srv.searches[-1]["end"] == [""]
    assert db.retry(["vbdi"],root) == []


def test_login_resume(env):
    srv, db, root, engine = env
    srv.values["vbdi"] = [("4","ok"), ("5","login")]
    with pytest.raises(LoginRequired):
        engine.run(db.begin(root, [OUT]))
    saved = db.pending()
    assert saved["row"] == 1 and saved["page"] == 1
    srv.values["vbdi"][1] = ("5","ok")
    engine.run(saved)
    assert saved["counts"]["vbdi"] == [2,4,0,0]
    assert len(srv.downloads) == 4


def test_number_year_and_date(env):
    srv, db, root, engine = env
    srv.values["vbden"] = [("6","ok"), ("66","ok")]
    srv.values["vbdi"] = [("555","ok")]
    job = db.begin(root, [replace(OUT, number="555"), replace(IN, number="6", field="issued", extra=False)])
    engine.run(job)
    assert job["counts"] == {"vbdi":[0,0,0,1], "vbden":[1,2,0,0]}
    assert (root/"VB đến năm 2025/Tháng 01/01/99.CV/signed-a.pdf").exists()


def test_pause_range(env):
    srv, db, root, engine = env
    srv.size = 1
    srv.values["vbdi"] = [("1","ok"),("2","ok"),("3","ok"),("4","ok")]
    job = db.begin(root, [replace(OUT, first=2, last=3)])
    engine.paused = lambda: bool(srv.downloads)
    with pytest.raises(Paused):
        engine.run(job)
    assert db.pending()["page"] == 3
    engine.paused = lambda: False
    engine.run(db.pending())
    assert {n for n,_ in srv.downloads} == {"2","3"}


def test_slow_timeout(env, monkeypatch):
    srv, db, root, engine = env
    srv.values["vbdi"] = [("9","slow")]
    monkeypatch.setitem(engine.config,"timeout_seconds",1)
    monkeypatch.setitem(engine.config,"retries",0)
    job = db.begin(root,[OUT])
    engine.run(job)
    assert job["counts"]["vbdi"] == [0,0,0,1]
    assert not list(root.iterdir())


def test_large_file(env, monkeypatch):
    srv, db, root, engine = env
    monkeypatch.setitem(engine.config,"timeout_seconds",60)
    srv.values["vbdi"] = [("10","large")]
    job = db.begin(root,[OUT])
    engine.run(job)
    assert job["counts"]["vbdi"] == [1,2,0,0]
    assert next(root.rglob("signed-a.pdf")).stat().st_size == 50*1024*1024


def test_anonymous_dom(page):
    from tools.inspect_egov_dom import snapshot
    tab, _ = page
    tab.set_content("""<form><input name="secret-id" value="PRIVATE">
        <input type="password" value="SECRET"><label>Ngày đến</label></form>
        <table id="results"><tbody><tr><td class="number">451978</td>
        <td id="nguyenvana"><a href="/token" download="SECRET.pdf">PRIVATE</a></td></tr></tbody></table>""")
    data = json.dumps(snapshot(tab), ensure_ascii=False)
    for term in ("PRIVATE","SECRET","451978","nguyenvana","secret-id","token","password"):
        assert term not in data
    assert "ngày đến" in data and "results" in data and "number" in data


def test_preview_vs_detail(env,page):
    from src.core.model import Problem, Document
    from tools.inspect_egov_dom import metrics, snapshot
    tab, cfg = page
    srv, db, root, engine = env
    tab.set_content("""<table id="results"><tbody><tr><td class="number">42</td>
        <td><button class="open" onclick="document.querySelector('.modal').hidden=false">PDF</button>
        </td></tr></tbody></table>
        <div class="modal" role="dialog" hidden><div class="modal-dialog">
        <div class="modal-content"><div class="modal-header">
        <button id="btn_close" class="close" onclick="document.querySelector('.modal').hidden=true">×</button></div>
        <div class="modal-body"><iframe id="pdf"></iframe></div></div></div></div>""")
    assert metrics(snapshot(tab))["pdf"] == 0
    tab.locator(".open").click()
    assert metrics(snapshot(tab))["pdf"] == 1
    tab.locator("#btn_close").click()
    with pytest.raises(Problem,match="xem trước PDF"):
        engine.adapters["vbdi"].collect(Document("42","42/A","01/01/2025"),OUT,root,[])
    assert not tab.locator(".modal").is_visible()
    assert not list(root.iterdir())


def test_capture_guard(page, tmp_path, monkeypatch):
    from tools.inspect_egov_dom import choose, next_path, snapshot
    from types import SimpleNamespace
    tab, cfg = page
    monkeypatch.chdir(tmp_path)
    first = next_path("vbdi")
    first.write_text("old")
    assert next_path("vbdi").name == "dom_snapshot_vbdi_v2.json"
    assert first.read_text() == "old"
    shell = SimpleNamespace(url=cfg["vbden"]["url"])
    actual = SimpleNamespace(url=cfg["vbden"]["url"])
    shell.frames = [{"tag":"body","children":[{"tag":"iframe","id":"pdf"}]}]
    context = SimpleNamespace(pages=[shell])
    monkeypatch.setattr("tools.inspect_egov_dom.inspect_tab",lambda tab,cfg:tab.frames)
    assert choose(context,cfg,"vbden",[]) is None
    shell.frames[0]["children"][0]["hidden"]=True
    assert choose(context,cfg,"vbden",[]) is None
    tab.set_content("""<div id="wrapper"></div><script>
        document.querySelector('#wrapper').attachShadow({mode:'open'}).innerHTML=
        '<input placeholder="Số đi" value="PRIVATE"><table><tbody><tr><td>SECRET</td></tr></tbody></table>'
        </script>""")
    actual.frames = snapshot(tab)
    context.pages = [actual,shell]
    frames,stats = choose(context,cfg,"vbden",[])
    assert stats["rows"] == stats["inputs"] == 1
    assert "SECRET" not in str(frames) and "PRIVATE" not in str(frames)
    assert choose(context,cfg,"vbden",[dict(frames=frames)]) is None
    actual.frames=[{"tag":"dialog","children":[{"tag":"button"}]}]
    assert choose(context,cfg,"vbden",[dict(frames=frames)])[1]["dialogs"] == 1


def test_frame_filter(page):
    from tools.inspect_egov_dom import inspect_tab, snapshot, metrics
    tab,cfg=page
    tab.set_content("""<iframe srcdoc="<table><tr><td>PRIVATE</td></tr></table>"></iframe>""")
    assert inspect_tab(tab,cfg) is None
    captured=snapshot(tab)
    assert metrics(captured)["rows"] == 1
    assert "PRIVATE" not in str(captured)

# Mô hình 10 cột của VB đi. Các nhãn năm/sổ và phân trang là dữ liệu kiểm thử.
LIVE_HTML = """
<!DOCTYPE html><meta charset="UTF-8">
<style>i:before {content:"+"} .modal {position:fixed;inset:10px;background:white}</style>
<header class="main-header"><div><select class="form-control"><option>2024</option>
<option>2025</option></select></div></header>
<div class="content-wrapper"><section class="content">
<div class="box" id="box_form_tim_kiem"><div class="box-body">
<div class="form-group"><label>Sổ văn bản đi</label>
<select id="loai_so" class="select2 form-control" hidden><option>Khác</option><option>-- Tất cả --</option></select></div>
<div class="form-group"><label>Loại</label>
<select class="select2 form-control" hidden><option>Giữ nguyên</option><option>Tất cả</option></select></div>
<div class="form-group"><label>Số đi</label><input type="number"></div>
<input id="tu_ngay" value="old"><input id="den_ngay" value="old">
<button class="btn-primary" onclick="render(1)"><i class="fa-search"></i></button>
</div></div>
<div class="tab-content"><div class="box-body"><div>
<table id="tb_vbdi_cmu" class="table"><thead><tr>
<th>STT</th><th>Số đi</th><th>Số ký hiệu</th><th></th><th>Trích yếu</th>
<th></th><th></th><th>Ngày ban hành</th><th>Phúc đáp cho VB</th><th></th>
</tr></thead><tbody id="data"></tbody></table>
<div class="container"><div id="info"></div><ul class="pagination" id="pages"></ul></div>
</div></div></div></section></div>
<div class="modal" role="dialog" hidden><button id="btn_close">Khác</button></div>
<div class="modal" role="dialog" id="md_xem_vb" hidden>
<div class="modal-header"><button id="btn_close" class="close" onclick="md_xem_vb.hidden=true">×</button></div>
<table id="tb_file_vb" class="table-file"><thead><tr><th></th><th>Văn bản</th><th></th></tr></thead>
<tbody id="files"></tbody></table></div>
<div class="modal" role="dialog" id="related" hidden>
<div class="modal-header"><button class="close" onclick="related.hidden=true">×</button></div>
<h4>Danh sách văn bản liên quan</h4>
<table class="table-file"><tbody id="refs"></tbody></table></div>
<script>
function render(n) {
  const num=40+n;
  data.innerHTML='<tr><td>1</td><td>'+num+'</td><td>'+num+'/SYT-AT&amp;TT</td>'+
  '<td title="Xem file đính kèm"><i class="fa fa-file-text-o text-yellow" onclick="showFiles('+num+')"></i></td>'+
  '<td><a href="#" onclick="showRelated('+num+');return false">Chi tiết</a></td>'+
  '<td></td><td></td><td>01/01/2025</td><td><a href="#">'+(n==1?'Có':'')+'</a></td>'+
  '<td><a><i class="fa fa-edit"></i></a><span><i class="fa"></i></span></td></tr>';
  info.textContent='Trang '+n+'/2';
  pages.innerHTML='<li class="active">'+n+'</li>'+
    (n==1?'<li><a href="#" onclick="render(2);return false">2</a></li>':'');
}
function file(n,name){
  let url='/file/'+n+'/ok/'+name;
  return '<tr><td>1</td><td><a download href="'+url+'">'+name+'</a></td>'+
   '<td><a download href="'+url+'"><i class="fa fa-download"></i></a></td></tr>';
}
function showFiles(n) {
  files.innerHTML=file(n,'chung.docx')+file(n,'signed-a.pdf')+file(n,'signed-signed-a.pdf');
  for (const a of files.querySelectorAll('tr:not(:first-child) td:nth-child(2) a')) a.removeAttribute('download');
  md_xem_vb.hidden=false;
}
function showRelated(n) {
  refs.innerHTML=file(n,'ref.zip');
  related.hidden=false;
}
</script>
"""


@pytest.fixture
def outgoing(page,env):
    tab, config = page
    srv, db, root, engine = env
    cfg = {**config, "vbdi":{**config["vbdi"],"url":engine.config["vbdi"]["url"]}}
    url = cfg["vbdi"]["url"]
    tab.route(url,lambda route:route.fulfill(content_type="text/html; charset=utf-8",body=LIVE_HTML))
    adapter = VBDiAdapter(tab,cfg)
    engine.adapters["vbdi"] = adapter
    try:
        yield tab,adapter,srv,db,root,engine
    finally:
        tab.unroute(url)


def test_ten_column_table(outgoing):
    tab, adapter, srv, db, root, engine = outgoing
    job = db.begin(root,[OUT])
    engine.run(job)
    assert tab.locator("#tu_ngay").input_value() == OUT.start
    assert tab.locator("#den_ngay").input_value() == OUT.end
    assert tab.locator("select").evaluate_all("els=>els.map(e=>e.selectedIndex)") == [1,1,0]
    assert job["counts"]["vbdi"] == [2,7,0,0]
    assert len(srv.downloads) == len(set(srv.downloads)) == 7
    assert (root/"VB đi năm 2025/Tháng 01/01/41.SYT-AT&TT/ref.zip").is_file()
    assert not (root/"VB đi năm 2025/Tháng 01/01/42.SYT-AT&TT/ref.zip").exists()


def test_exact_search_and_unknown_icon(outgoing):
    from src.core.model import Problem
    tab, adapter, srv, db, root, engine = outgoing
    q=replace(OUT,number="41")
    adapter.search(q)
    assert tab.locator("#tu_ngay").input_value() == tab.locator("#den_ngay").input_value() == ""
    assert tab.locator("input[type=number]").input_value() == "41"
    documents,total = adapter.read(1)
    assert total==2 and documents[0].related
    tab.locator(".fa-file-text-o").evaluate("el=>{el.className='fa';el.parentElement.title=''}")
    with pytest.raises(Problem,match="duy nhất"):
        adapter.collect(replace(documents[0],related=False),q,root,[])
    assert not srv.downloads
    tab.locator("thead th").nth(1).evaluate("el=>el.textContent='Số đến'")
    with pytest.raises(Problem,match="10 cột"):
        adapter.read(1)


def test_incomplete_file_list(outgoing):
    from src.core.model import Problem
    tab, adapter, srv, db, root, engine = outgoing
    adapter.search(OUT)
    tab.evaluate("showFiles(41)")
    tab.locator("#files tr:last-child td:last-child a").evaluate("el=>el.remove()")
    with pytest.raises(Problem,match="Thiếu hoặc trùng"):
        adapter.main_files(adapter.loc("detail"),root)
    assert not srv.downloads


def test_outgoing_capture_steps(outgoing):
    from tools.inspect_egov_dom import matches_outgoing, snapshot, record_column
    tab, adapter, *_ = outgoing
    assert not matches_outgoing([{"tag":"table","children":[{"tag":"tr","children":[
        {"tag":"td"},{"tag":"td"}]}]}],0)
    adapter.search(OUT)
    first=snapshot(tab)
    assert matches_outgoing(first,0)
    assert not matches_outgoing(first,1)
    record_column(tab,0,first)
    tab.locator(".fa-file-text-o").click()
    files=snapshot(tab)
    record_column(tab,1,files)
    assert files[0]["fileButton"]=={"column":4,"tagName":"i"}
    assert matches_outgoing(files,1)
    assert not matches_outgoing(files,0)
    assert not matches_outgoing(files,2)
    tab.locator("#md_xem_vb .close").click()
    tab.locator("td:nth-child(5) > a").click()
    assert matches_outgoing(snapshot(tab),2)
    for secret in ("SYT-AT","signed-a.pdf","01/01/2025","showFiles","/file/"):
        assert secret not in json.dumps(files,ensure_ascii=False)


def test_guided_open_reuses_verified_icon(outgoing):
    tab, adapter, srv, db, root, engine = outgoing
    adapter.search(OUT)
    tab.evaluate("""() => {
        const old=window.render;
        window.render=n=>{
            old(n);
            document.querySelector('td:nth-child(4) i').className='fa';
            document.querySelector('td:nth-child(4)').title='';
        };
        window.render(1);
    }""")
    requested=[]
    def choose(message):
        requested.append(message)
        assert tab.locator("#egov-file-help").is_visible()
        tab.locator("td:nth-child(4) i").click()
    adapter.on_guidance = choose
    for n, expected in ((1,4),(2,3)):
        docs,_=adapter.read(n)
        stage=root/str(n)
        stage.mkdir()
        assert adapter.collect(docs[0],OUT,stage,[]) == expected
        assert not tab.locator("#egov-file-help").count()
    assert len(requested)==1
    assert len(srv.downloads)==7


def test_guidance_wrong_row_no_files(outgoing):
    from src.core.engine import Paused
    tab, adapter, srv, db, root, engine = outgoing
    adapter.search(OUT)
    tab.evaluate("""() => {
        const tr=document.querySelector('#data tr');
        tr.querySelector('i').className='fa';
        tr.children[3].title='';
        tr.children[8].innerHTML='';
        const other=tr.cloneNode(true);
        other.children[1].innerText='99';
        tr.parentNode.appendChild(other);
    }""")
    adapter.on_guidance = lambda _: tab.locator('#data tr').last.locator('td:nth-child(4) i').click()
    docs,_=adapter.read(1)
    with pytest.raises(Paused,match='chưa khớp'):
        adapter.collect(docs[0],OUT,root,[])
    assert not tab.locator("#egov-file-help").count()
    assert not adapter.learned_button and not srv.downloads


def test_guidance_checkpoint(outgoing,monkeypatch):
    from src.core.engine import Paused
    tab, adapter, srv, db, root, engine = outgoing
    monkeypatch.setattr(adapter, "file_button", lambda row:None)
    original_read=adapter.read
    def without_related(page):
        docs,total=original_read(page)
        return [replace(d,related=False) for d in docs],total
    monkeypatch.setattr(adapter, "read", without_related)
    from threading import Event
    paused = Event()
    adapter.on_guidance = lambda _:paused.set()
    adapter.is_paused = paused.is_set
    with pytest.raises(Paused):
        engine.run(db.begin(root,[OUT]))
    job=db.pending()
    assert job["page"] == 1 and job["row"] == 0 and job["anchor"][0] == "41"
    assert not srv.downloads and not list(root.iterdir())
    assert not tab.locator("#egov-file-help").count()


def test_single_page_with_20_rows_and_no_pagination_links(outgoing):
    tab, adapter, *_ = outgoing
    adapter.search(OUT)
    tab.evaluate("""() => {
        const data=document.querySelector('#data');
        data.innerHTML=data.innerHTML.repeat(20);
        document.querySelector('.container').innerHTML=
          '<div class="row"><i>Trang: <span>1</span> / <span>1</span></i></div><div class="row"></div>';
    }""")
    rows,total=adapter.read(1)
    assert len(rows)==20 and total==1


def test_background_request_does_not_block_results(outgoing):
    tab, adapter, srv, db, root, engine = outgoing
    stalled=[]
    tab.route("**/background-wait",lambda route:stalled.append(route))
    try:
        adapter.search(OUT)
        tab.evaluate("""() => {
          document.querySelector('.btn-primary').onclick=()=>{
            fetch('/background-wait').catch(()=>{});
            setTimeout(()=>render(2),950);
          }
        }""")
        adapter.s["result_timeout_ms"]=4000
        adapter.change(adapter.loc("search"))
        assert stalled and tab.locator('#data td:nth-child(2)').inner_text()=="42"
    finally:
        for route in stalled:
            route.abort()
        tab.unroute("**/background-wait")


def test_never_use_stale_search_results(outgoing):
    from src.core.model import Problem
    tab,adapter,*_=outgoing
    adapter.search(OUT)
    tab.evaluate("() => {document.querySelector('.btn-primary').onclick=()=>{}}")
    adapter.s["result_timeout_ms"]=1250
    with pytest.raises(Problem,match="kết quả cũ"):
        adapter.change(adapter.loc("search"))


def test_observed_file_dialog(outgoing):
    tab,adapter,srv,db,root,engine=outgoing
    adapter.search(OUT)
    tab.evaluate("""() => {
        info.innerText='Tìm thấy 7 kết quả trên 1 trang';
        pages.innerHTML='';
        data.querySelector('td:nth-child(9) a').textContent='';
    }""")
    rows,total=adapter.read(1)
    assert total==1 and not rows[0].related
    assert adapter.collect(rows[0],OUT,root,[])==3
    assert [f for _,f in srv.downloads]==["chung.docx","signed-a.pdf","signed-signed-a.pdf"]
    assert not adapter.loc('detail').is_visible()


def test_egov_page_count(outgoing):
    tab,adapter,*_=outgoing
    adapter.search(OUT)
    tab.locator("#info").evaluate("el=>el.innerText='Tìm thấy 451 kết quả trên 23 trang'")
    assert adapter.pagination(1)[0]==23


def test_pause_during_result_wait(outgoing):
    from src.core.engine import Paused
    tab, adapter, srv, db, root, engine = outgoing
    adapter.is_paused = lambda:True
    with pytest.raises(Paused):
        engine.run(db.begin(root,[OUT]))
    job=db.pending()
    assert job["page"]==1 and job["row"]==0 and job["anchor"] is None
    assert not srv.downloads and not list(root.iterdir())


def setup_detail(outgoing, *, wrong=False, zero=False, supplement=False):
    tab,adapter,srv,db,root,engine=outgoing
    endpoint=adapter.s["detail_tab"]["path"]
    listing=LIVE_HTML.replace("showRelated('+num+')", "window.open(\\'"+endpoint+"\\',\\'_blank\\')")
    url=adapter.s["url"]
    tab.unroute(url)
    tab.route(url,lambda route:route.fulfill(content_type="text/html; charset=utf-8",body=listing))
    def item(i):
        flag="zero" if zero and i==9 else "ok"
        return f"""<span><a href="/file/41/{flag}/f{i}.pdf"><i class="fa fa-download icon_download">↓</i></a>
          <a href="/preview"><i>👁</i></a><a href="/preview">f{i}.pdf</a></span>"""
    html=f"""<!doctype html><meta charset="UTF-8">
    <div class="form-group"><label>Số ký hiệu:</label><span class="ng-binding">{'99' if wrong else '41'}/SYT-AT&amp;TT</span></div>
    <div class="form-group"><label>Ngày ban hành:</label><span class="ng-binding">01/01/2025</span></div>
    <div class="form-group"><label>Văn bản:</label>{''.join(item(i) for i in range(1,5))}</div>
    <div class="form-group"><label>Danh sách văn bản liên quan:</label><span>
    {''.join(item(i) for i in range(5,10))}</span></div>
    <table><tr><td>Quá trình xử lý</td><td>{item(10)}</td></tr></table>"""
    pattern="**"+endpoint
    tab.context.route(pattern,lambda route:route.fulfill(content_type="text/html; charset=utf-8",body=html))
    adapter.cfg["popup_timeout_ms"]=3500
    try:
        job=db.begin(root,[replace(OUT,last=1,supplement=supplement)])
        report=engine.run(job)
        assert [p for p in tab.context.pages if not p.url.startswith("edge://")]==[tab]
        assert adapter.loc("rows").count()==1
        return job,report.read_text("utf-8-sig")
    finally:
        tab.context.unroute(pattern)


def test_detail_tab_4_plus_5_same_folder(outgoing):
    tab,adapter,srv,db,root,engine=outgoing
    job,report=setup_detail(outgoing)
    assert job["counts"]["vbdi"]==[1,9,0,0],report
    dest=root/"VB đi năm 2025/Tháng 01/01/41.SYT-AT&TT"
    assert sorted(f.name for f in dest.iterdir())==[f"f{i}.pdf" for i in range(1,10)]
    assert len(srv.downloads)==9


def test_detail_tab_wrong_document(outgoing):
    tab,adapter,srv,db,root,engine=outgoing
    job,report=setup_detail(outgoing,wrong=True)
    assert "không khớp" in report and not srv.downloads
    assert not list(root.iterdir())


def test_detail_tab_incomplete_group(outgoing):
    tab,adapter,srv,db,root,engine=outgoing
    job,report=setup_detail(outgoing,zero=True)
    assert job["counts"]["vbdi"]==[0,0,0,1]
    assert not list(root.iterdir())
    group=db.home/"failed_staging/vbdi/41"
    assert len(list(group.iterdir()))==9 and (group/"f9.pdf").stat().st_size==0


def test_supplement_4_of_9_repeat_and_normal(outgoing):
    tab,adapter,srv,db,root,engine=outgoing
    dest=root/"VB đi năm 2025/Tháng 01/01/41.SYT-AT&TT"
    dest.mkdir(parents=True)
    for i in range(1,5):
        (dest/f"F{i}.PDF").write_bytes(b"keep")
    (dest/"personal.txt").write_bytes(b"extra")
    before={p.name:(p.read_bytes(),p.stat().st_mtime_ns) for p in dest.iterdir()}
    job,report=setup_detail(outgoing)
    assert not srv.downloads and job["counts"]["vbdi"]==[0,0,1,0]
    job,report=setup_detail(outgoing,supplement=True)
    assert job["counts"]["vbdi"]==[1,5,0,0],report
    assert [n for _,n in srv.downloads]==[f"f{i}.pdf" for i in range(5,10)]
    assert "Đã có 4 • Bổ sung 5" in report
    assert len(list(dest.iterdir()))==10
    for name,original in before.items():
        path=dest/name
        assert (path.read_bytes(),path.stat().st_mtime_ns)==original
    srv.downloads.clear()
    job,report=setup_detail(outgoing,supplement=True)
    assert not srv.downloads and job["counts"]["vbdi"]==[0,0,1,0],report


def test_supplement_failure_preserves_old_files(outgoing):
    tab,adapter,srv,db,root,engine=outgoing
    dest=root/"VB đi năm 2025/Tháng 01/01/41.SYT-AT&TT"
    dest.mkdir(parents=True)
    for i in range(1,8):
        (dest/f"f{i}.pdf").write_bytes(b"keep")
    job,report=setup_detail(outgoing,supplement=True,zero=True)
    assert job["counts"]["vbdi"]==[0,0,0,1],report
    assert len(list(dest.iterdir()))==7
    assert all(p.read_bytes()==b"keep" for p in dest.iterdir())
    assert (db.home/"failed_staging/vbdi/41/f8.pdf").is_file()
    assert db.retry(["vbdi"],root)[0].supplement


def test_supplement_dialog(outgoing):
    tab,adapter,srv,db,root,engine=outgoing
    dest=root/"VB đi năm 2025/Tháng 01/01/42.SYT-AT&TT"
    dest.mkdir(parents=True)
    (dest/"chung.docx").write_bytes(b"keep")
    (dest/"signed-a.pdf").write_bytes(b"keep")
    job=db.begin(root,[replace(OUT,first=2,last=2,supplement=True)])
    assert db.pending()["queries"][0]["supplement"]
    engine.run(job)
    assert srv.downloads==[("42","signed-signed-a.pdf")]
    assert job["counts"]["vbdi"]==[1,1,0,0]


def test_supplement_incoming_with_extra(env):
    srv,db,root,engine=env
    srv.values["vbden"]=[("1","linked")]
    dest=root/"VB đến năm 2025/Tháng 02/10/SoDen_1"
    dest.mkdir(parents=True)
    (dest/"chung.docx").write_bytes(b"keep")
    (dest/"ref.zip").write_bytes(b"keep")
    job=db.begin(root,[replace(IN,supplement=True)])
    engine.run(job)
    assert srv.downloads==[("1","signed-a.pdf"),("1","extra.xls")]
    assert job["counts"]["vbden"]==[1,2,0,0]


IN_MODAL = """
<div id="md_xem_vb" hidden>
<div class="modal-header"><button id="btn_close" onclick="md_xem_vb.hidden=true">X</button></div>
<table id="tb_file_vb"><tbody>
<tr><td>1</td><td><a>a.pdf</a></td><td><a href="javascript:void(0)" onclick="location.href='/file/51/ok/a.pdf'"><i class="fa-download">PDF</i></a></td></tr>
<tr><td>2</td><td><a>b.docx</a></td><td><a href="/file/51/ok/b.docx" target="_blank"><i class="fa-download">Word</i></a></td></tr>
</tbody></table></div>
"""

IN_LIST = """
<header class="main-header"><select class="form-control"><option>1 tháng gần đây</option><option>Năm 2025</option></select></header>
<div class="content-wrapper">
<div id="box_form_tim_kiem">
<select multiple hidden id="loai_so"><option>Tất cả</option><option selected>Sổ khác</option></select>
<input type="number"><input id="tu_ngay" value="01/01/2025"><input id="den_ngay" value="01/02/2025">
<button class="btn-primary" onclick="render(1)"><i class="fa-search">Tìm</i></button></div>
<div class="tab-content"><table id="tb_vbde_cmu">
<thead><tr><th>#</th><th>Số đến</th><th>Số ký hiệu</th><th></th><th>Trích yếu</th>
<th>Loại văn bản</th><th>Cơ quan ban hành</th><th>Ngày ban hành</th><th>Ngày đến</th><th>VB phúc đáp</th><th>Thao tác</th></tr></thead>
<tbody></tbody></table><div class="container"></div></div></div>
<script>
function render(n){
 document.querySelector('tbody').innerHTML='<tr><td>1</td><td>'+(50+n)+'</td><td>99/CV</td>'+
 '<td title="Xem file đính kèm" onclick="md_xem_vb.hidden=false"><i class="fa-file-text-o">Xem</i></td>'+
 '<td><a href="/van-ban-den/xem-van-ban-den-chi-tiet" target="_blank">Chi tiết</a></td>'+
 '<td>CV</td><td>Sở</td><td>'+(n===1?'31/01/2025':'01/02/2025')+'</td><td>10/02/2025</td><td></td><td></td></tr>';
 // eGov đặt active trên mọi liên kết, chỉ li của trang được chọn có active.
 document.querySelector('.container').innerHTML='Tìm thấy 21 kết quả trên 2 trang<ul class="pagination">'+
 [1,2].map(k=>'<li class="'+(k===n?'active':'')+'"><a class="active" onclick="render('+k+')">'+k+'</a></li>').join('')+'</ul>';
}
</script>""" + IN_MODAL

IN_DETAIL = """
<div class="form-group"><label>Số đến:</label><span>51</span><label>Ngày đến:</label><span>10/02/2025</span></div>
<div class="form-group"><label>Số ký hiệu:</label><span>99/CV</span><label>Ngày ban hành:</label><span>31/01/2025</span></div>
<div class="box-footer"><button class="btn-primary" onclick="md_xem_vb.hidden=false"><i class="fa-eye"></i>Xem</button></div>
<div class="form-group"><label>Ý kiến xử lý:</label><a href="/file/51/ok/c.xls"><i class="fa-download">Tải</i></a></div>
""" + IN_MODAL


@pytest.fixture
def arrivals(page,env):
    tab,config = page
    srv,db,root,engine = env
    url = engine.config["vbden"]["url"]
    cfg = {**config,"vbden":{**config["vbden"],"url":url,"result_timeout_ms":4000}}
    detail = "**/van-ban-den/xem-van-ban-den-chi-tiet"
    def html(body):
        return lambda route: route.fulfill(content_type="text/html; charset=utf-8",body=body)
    tab.route(url,html(IN_LIST))
    tab.context.route(detail,html(IN_DETAIL))
    adapter = VBDenAdapter(tab,cfg)
    engine.adapters["vbden"] = adapter
    try:
        yield tab,adapter,srv,db,root,engine
    finally:
        tab.unroute(url)
        tab.context.unroute(detail)


def test_incoming_supplement(arrivals):
    tab,adapter,srv,db,root,engine = arrivals
    dest = root/"VB đến năm 2025/Tháng 02/10/99.CV"
    dest.mkdir(parents=True)
    (dest/"A.PDF").write_bytes(b"keep")
    job = db.begin(root,[replace(IN,last=1,extra=False,supplement=True)])
    report = engine.run(job).read_text("utf-8-sig")
    assert job["counts"]["vbden"] == [1,1,0,0],report
    assert srv.downloads == [("51","b.docx")]
    assert (dest/"A.PDF").read_bytes() == b"keep"
    assert (dest/"b.docx").is_file()
    assert tab.locator("#tu_ngay").input_value() == IN.start
    assert tab.locator("#loai_so").evaluate("e=>Array.from(e.selectedOptions,o=>o.label)") == ["Tất cả"]


def test_incoming_detail(arrivals):
    tab,adapter,srv,db,root,engine = arrivals
    job = db.begin(root,[replace(IN,last=1)])
    report = engine.run(job).read_text("utf-8-sig")
    assert job["counts"]["vbden"] == [1,3,0,0],report
    assert srv.downloads == [("51",n) for n in ("a.pdf","b.docx","c.xls")]
    assert [p for p in tab.context.pages if p.url.startswith("http")] == [tab]


def test_incoming_filters(arrivals):
    tab,adapter,*_ = arrivals
    adapter.search(replace(IN,field="issued"))
    assert tab.locator("#tu_ngay").input_value() == "01/01/2025"
    assert tab.locator("#den_ngay").input_value() == "31/12/2025"
    assert adapter.read(1) == ([],2)
    assert adapter.read(2)[0][0].number == "52"
    adapter.search(replace(IN,number="51"))
    assert tab.locator("#tu_ngay").input_value() == tab.locator("#den_ngay").input_value() == ""
    assert tab.locator("input[type=number]").input_value() == "51"


def test_incoming_wrong_detail(arrivals,monkeypatch):
    tab,adapter,srv,db,root,engine = arrivals
    # Không có biểu tượng cột 4, phải kiểm tra danh tính trước khi tải từ chi tiết.
    monkeypatch.setitem(adapter.s,"open",".missing-icon")
    monkeypatch.setitem(adapter.s["detail_tab"],"number",".form-group > label:text-is('Ngày đến:') + span")
    job = db.begin(root,[replace(IN,last=1)])
    report = engine.run(job).read_text("utf-8-sig")
    assert job["counts"]["vbden"] == [0,0,0,1],report
    assert "không khớp" in report
    assert not srv.downloads


def test_incoming_popup_fallback(arrivals):
    tab,adapter,srv,db,root,engine = arrivals
    url = adapter.s["url"]
    tab.route(url,lambda route:route.fulfill(content_type="text/html; charset=utf-8",
                                            body=IN_LIST.replace('target="_blank">Chi tiết','onclick="return false">Chi tiết')))
    job = db.begin(root,[replace(IN,last=1)])
    report = engine.run(job).read_text("utf-8-sig")
    assert job["counts"]["vbden"] == [1,2,0,0],report
    assert "Không mở được tab chi tiết" in report
    assert srv.downloads == [("51","a.pdf"),("51","b.docx")]


def test_incoming_seventeen_pages(arrivals):
    tab,adapter,srv,db,root,engine = arrivals
    html = IN_LIST.replace("21 kết quả trên 2 trang","321 kết quả trên 17 trang").replace(
        "[1,2].map", "Array.from({length:5},(_,i)=>Math.max(1,Math.min(n-2,13))+i).map")
    tab.route(adapter.s["url"],lambda route:route.fulfill(content_type="text/html; charset=utf-8",body=html))
    adapter.search(IN)
    for page_number in range(1,18):
        docs,total = adapter.read(page_number)
        assert total == 17
        assert [d.number for d in docs] == [str(50+page_number)]
    assert adapter.pagination(17)[1] is None




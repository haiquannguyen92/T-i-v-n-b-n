import pytest
from src.core.model import Problem
from src.core.storage import Supplement
from src.egov.pdf_save import allowed_pdf
from .test_browser import page,env,arrivals,outgoing,OUT,LIVE_HTML
from dataclasses import replace


def make_pdf():
    data = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i,body in enumerate(["/Type /Catalog /Pages 2 0 R","/Type /Pages /Kids [3 0 R] /Count 1",
                             "/Type /Page /Parent 2 0 R /MediaBox [0 0 100 100]"],1):
        offsets.append(len(data))
        data.extend(f"{i} 0 obj\n<< {body} >>\nendobj\n".encode())
    start=len(data)
    data.extend(b"xref\n0 4\n0000000000 65535 f \n")
    for off in offsets:
        data.extend(f"{off:010d} 00000 n \n".encode())
    data.extend(f"trailer\n<< /Root 1 0 R /Size 4 >>\nstartxref\n{start}\n%%EOF\n".encode())
    return bytes(data)


def test_pdf_domain():
    url="https://v4phutho-file.vnptioffice.vn/api/file/read-file/view/test.pdf?valid=example"
    assert allowed_pdf(url,"https://egov.phutho.vn")
    assert not allowed_pdf(url.replace(".vn/",".vn.example.com/"),"https://egov.phutho.vn")
    assert not allowed_pdf(url.replace("https:", "http:"),"https://egov.phutho.vn")


@pytest.mark.parametrize("mode",["popup","zero","html","partial","existing","js"])
def test_save_pdf(arrivals,mode):
    tab,adapter,srv,db,root,engine=arrivals
    srv.preview=make_pdf()
    adapter.cfg.update(retries=0,timeout_seconds=15)
    tab.goto(adapter.s["url"])
    prev="/preview/original.pdf?valid=private"
    action=prev if mode=="popup" else "/file/51/zero/a.pdf"
    anchor=f'href="{prev}"'
    if mode=="js":
        anchor=f"""href="javascript:void(0)" onclick="window.open('{prev}')" """
    tab.set_content(f"""<table><tr><td>1</td><td><a {anchor}>Hồ sơ.pdf</a></td>
        <td><a id="save" target="_blank" href="{action}">Tải</a></td></tr></table>""")
    if mode=="partial":
        srv.preview=srv.preview[:-15]
    if mode=="html":
        srv.preview=b"<html>Login</html>"
    dest=root/"folder"
    dest.mkdir()
    stage=root/"stage"
    stage.mkdir()
    if mode=="existing":
        (dest/"Hồ sơ.pdf").write_bytes(b"keep")
    adapter.supplement=Supplement(dest)
    log=[]
    adapter.log=log.append
    if mode in ("html","partial"):
        with pytest.raises(Problem,match="PDF"):
            adapter.fetch(tab.locator("#save"),stage)
        assert not list(stage.iterdir())
    else:
        adapter.fetch(tab.locator("#save"),stage)
        adapter.supplement.commit(stage,1)
        assert (dest/"Hồ sơ.pdf").read_bytes()==(b"keep" if mode=="existing" else srv.preview)
        if mode=="existing":
            assert not srv.downloads
    assert "valid=private" not in str(log)
    assert [p for p in tab.context.pages if not p.url.startswith("edge:")]==[tab]


@pytest.mark.parametrize("mode",["same","modal","broken","lost"])
def test_outgoing_second_pdf(outgoing,mode):
    tab,adapter,srv,db,root,engine=outgoing
    srv.preview=make_pdf() if mode!="broken" else b"not PDF"
    adapter.cfg.update(retries=0,timeout_seconds=8)
    click = "location.href=preview"
    if mode=="modal":
        click = """document.body.insertAdjacentHTML('beforeend',
          '<div class="modal" role="dialog"><button class="close" id="btn_close" onclick="this.parentNode.remove()">X</button><iframe id="pdf" src="'+preview+'"></iframe></div>')"""
    if mode=="lost":
        click = "location.href='/unavailable'"
    script = """
      if(n===41) {
        for(let k=4;k<=9;k++)files.insertAdjacentHTML('beforeend',file(n,'file'+k+'.docx'));
        const preview='/api/file/read-file/view/example.pdf?valid=private';
        const btn=files.rows[1].cells[2].querySelector('a');
        btn.onclick=e=>{e.preventDefault(); CLICK;};
      }
    """.replace("CLICK",click)
    html=LIVE_HTML.replace("md_xem_vb.hidden=false;",script+"md_xem_vb.hidden=false;")
    tab.route(adapter.s["url"],lambda route:route.fulfill(content_type="text/html; charset=utf-8",body=html))
    job=db.begin(root,[replace(OUT,supplement=True)])
    report=engine.run(job).read_text("utf-8-sig")
    assert adapter.current==2 and adapter.loc("table").is_visible()
    assert "valid=private" not in report
    folder=root/"VB đi năm 2025/Tháng 01/01/41.SYT-AT&TT"
    if mode in ("broken","lost"):
        assert job["counts"]["vbdi"]==[1,3,0,1],report
        assert not folder.exists()
    else:
        assert job["counts"]["vbdi"]==[2,13,0,0],report
        assert (folder/"signed-a.pdf").read_bytes()==srv.preview

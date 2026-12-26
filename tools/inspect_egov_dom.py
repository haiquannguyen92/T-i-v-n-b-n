"""Chụp cấu trúc giao diện. Không lấy HTML thô, liên kết, giá trị hay nội dung hồ sơ."""
import argparse
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

from playwright.sync_api import Error, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.egov.browser import address, launch
from src.settings import settings, HOME


SCRIPT = r"""() => {
  const labels=new Set(['số đi','số đến','số ký hiệu','số, ký hiệu','năm','năm ban hành',
    'ngày đến','ngày ban hành','trích yếu','từ ngày','đến ngày','sổ văn bản',
    'năm văn bản','năm làm việc','sổ văn bản đi','sổ vb đi','sổ vb','sổ công văn','sổ đi',
    'sổ đăng ký','năm ban hành','tệp tin đính kèm','file đính kèm','danh sách tệp',
    'cơ quan ban hành','văn bản','phúc đáp cho vb','danh sách văn bản liên quan',
    'tải về','tải xuống','ý kiến xử lý','tệp đính kèm','tìm kiếm','tra cứu','đóng','sau','trước']);
  const words=new Set(('ui p ng nz k dx ant mat form group control controls input inputtext button btn primary default '+
    'field from to date calendar picker start end year yearpicker filter search submit reset select option '+
    'data datatable dataTable wrapper container content row col table thead tbody tr td th cell '+
    'list results result grid pager paginator pagination page current active total next prev previous disabled '+
    'modal dialog popup show hide hidden header body footer title close detail related files file attachment '+
    'download link icon fa fas paperclip pdf text number symbol issued received agency main extra empty loading open summary '+
    'vbdi vbden vanban vanbandi vanbanden sodi soden sohieu sokyhieu ngayden ngaybanhanh tungay denngay '+
    'nam sovanban timkiem tracuu trichyeu chitiet dinhkem tailieu taive lienquan btnsearch txtsearch txtsodi txtsoden '+
    'txttungay txtdenngay cbnam ddlNam cboNam so di den ngay ban hanh tu ky hieu van chi tiet '+
    'bootstrap jqx jqxgrid jqxgridrow jqxgridcell ag center viewport slick datagrid treegrid datatables paginate paging pages '+
    'btnclose btnsearch btnfind filterbox listbox textbox combobox combogrid datetime datepicker textboxhidden pagination toolbar '+
    'inputgroup dropdown multiselect select2 chosen panel box tab tabs item label id txt cbo ddl').toLowerCase().split(' '));
  const safe=s=>s && s.length<60 && s.replace(/([a-z])([A-Z])/g,'$1-$2').toLowerCase()
    .split(/[-_]+/).every(w=>words.has(w));
  let limit=6000;
  function scan(el) {
    if (!el || --limit<0 || el.matches('script,style,noscript,template,svg,canvas,option,input[type=hidden],input[type=password]')) return null;
    let tag=el.localName;
    if(!/^(body|main|header|footer|section|article|div|form|fieldset|legend|label|input|select|textarea|button|a|span|i|img|strong|b|p|ul|li|nav|table|thead|tbody|tfoot|tr|td|th|dialog|h[1-6]|iframe)$/.test(tag)) tag='component';
    const data={tag};
    const visible=el.getClientRects().length>0 && getComputedStyle(el).visibility!=='hidden';
    if(!visible) data.hidden=true;
    if(safe(el.id)) data.id=el.id;
    if(safe(el.getAttribute('name'))) data.name=el.getAttribute('name');
    const classes=[...el.classList].filter(safe);
    if(classes.length) data.classes=classes;
    if(tag==='input') data.type=el.type;
    const role=el.getAttribute('role');
    if(['dialog','button','grid','row','cell','gridcell','columnheader','rowgroup','combobox','table','navigation','link'].includes(role)) data.role=role;
    if(el.hasAttribute('download')) data.download=true;
    if(visible && el.matches('a,button,[role=button],i,span,input,label,th')) {
      for(const key of ['title','aria-label','placeholder']) {
        const v=(el.getAttribute(key)||'').trim().toLowerCase();
        if(labels.has(v)) data[key]=v;
      }
    }
    if(el.childElementCount===0) {
      const label=el.textContent.trim().toLowerCase();
      if(labels.has(label)) data.label=label;
    }
    if(tag==='label' || tag==='th') {
      const caption=el.textContent.trim().toLowerCase().replace(/[:*]+$/,'').trim();
      if(labels.has(caption)) data.label=caption;
    }
    if(tag==='select') {
      const values=Array.from(el.options,o=>o.label.toLowerCase().trim());
      if(values.some(x=>/^(năm )?(19|20)\d\d$/.test(x))) data.hasYear=true;
      if(values.some(x=>x.includes('tất cả'))) data.hasAll=true;
    }
    if(visible && el.matches('.tab-content .container')) {
      data.paging={numbers:el.querySelectorAll('.pagination a').length,
                   active:!!el.querySelector('.active,[aria-current=page]'),
                   total:/tổng/i.test(el.innerText),pages:/trang/i.test(el.innerText)};
    }
    const children=[...el.children].slice(0,tag==='tbody'?3:160).map(scan).filter(Boolean);
    if(el.shadowRoot) data.shadow=[...el.shadowRoot.children].slice(0,160).map(scan).filter(Boolean);
    if(children.length) data.children=children;
    return data;
  }
  return scan(document.body);
}"""


def snapshot(page):
    """Chỉ đọc frame cùng nguồn và frame trắng kế thừa nguồn gốc."""
    origin = page.evaluate("location.origin")
    frames = []
    for f in page.frames:
        try:
            if f.evaluate("self.origin") != origin:
                continue
            doc = f.evaluate(SCRIPT)
            if doc:
                frames.append(doc)
        except Error:
            if f == page.main_frame:
                raise
    return frames


def nodes(items):
    for item in items:
        yield item
        for group in ("children", "shadow"):
            yield from nodes(item.get(group, []))


def metrics(frames):
    result = dict(rows=0, inputs=0, dialogs=0, links=0, pdf=0, pager=0, headers=0)
    for n in nodes(frames):
        if n.get("hidden"):
            continue
        tag, role = n["tag"], n.get("role")
        classes = set(n.get("classes", []))
        if tag == "tr" or role == "row" or classes.intersection({"ag-row","jqx-grid-row","slick-row"}):
            if any(x["tag"] == "td" or x.get("role") in ("gridcell","cell")
                   or "ag-cell" in x.get("classes", []) for x in n.get("children", [])):
                result["rows"] += 1
        result["inputs"] += int(tag in ("input","select","textarea") or role == "combobox")
        result["dialogs"] += int(role == "dialog" or tag == "dialog" or "modal" in classes)
        result["pdf"] += int(tag == "iframe" and n.get("id") == "pdf")
        result["links"] += int(tag in ("a","button") or role in ("button","link"))
        result["headers"] += int(tag == "th" or role == "columnheader")
        result["pager"] += int(bool(classes.intersection({"pagination","pager","paginator","paging"}))
                               or n.get("id") in ("next","current","total") or role == "navigation")
    return result


def inspect_tab(page, cfg):
    if page.is_closed() or page.evaluate("location.origin") != "https://egov.phutho.vn":
        return None
    if page.locator(cfg["login"]).first.is_visible():
        return None
    frames = snapshot(page)
    if page.evaluate("location.origin") != "https://egov.phutho.vn":
        return None
    return frames


def matches_outgoing(frames, step):
    visible = [n for n in nodes(frames) if not n.get("hidden")]
    if step == 0:
        ids = {n.get("id") for n in visible}
        for table in (n for n in visible if n["tag"] == "table"):
            headings = [n.get("label") for n in nodes([table]) if n["tag"] == "th"]
            if (len(headings)==10 and headings[1:3]==["số đi","số ký hiệu"]
                    and headings[7]=="ngày ban hành" and {"tu_ngay","den_ngay"} <= ids
                    and any(n["tag"]=="tr" and len(n.get("children",[]))==10
                            and n["children"][0]["tag"]=="td" for n in nodes([table]))
                    and not any(n.get("role")=="dialog" for n in visible)):
                return True
        return False
    if step == 1:
        return any("table-file" in n.get("classes",[]) and
                   any(e.get("download") and not e.get("hidden") for e in nodes([n]))
                   for n in visible)
    return any(n.get("label")=="danh sách văn bản liên quan" for n in visible) or (
        any(n.get("role")=="dialog" for n in visible) and not matches_outgoing(frames,1))


def record_column(tab, step, frames):
    # Chỉ ghi vị trí biểu tượng, không ghi nội dung, địa chỉ hay mã sự kiện.
    if step == 0:
        tab.evaluate("""() => {
            window.__egovButton=null;
            document.addEventListener('click', event=>{
                const x=event.target.closest('.tab-content table.table tbody tr td');
                if(!event.isTrusted || !x || x.parentElement.cells.length!==10) return;
                const col=x.cellIndex+1;
                const el=event.target.closest('a, span, i');
                const button=event.target.closest('a, span') || el;
                window.__egovButton=[4,10].includes(col) && button && x.contains(button)
                    ? [col,button.localName] : null;
            },true);
        }""")
    elif step == 1:
        marker=tab.evaluate("window.__egovButton")
        if marker in ([4,'i'],[10,'a'],[10,'span']):
            frames[0]["fileButton"]={"column":marker[0],"tagName":marker[1]}


def choose(context, cfg, kind, captures):
    candidates = []
    preview = False
    for tab in reversed(context.pages):
        try:
            if urlsplit(tab.url).hostname != "egov.phutho.vn":
                continue
            frames = inspect_tab(tab, cfg)
            if not frames:
                continue
            m = metrics(frames)
            if m["pdf"]:
                preview = True
                continue
            if kind == "vbdi" and not matches_outgoing(frames,len(captures)):
                continue
            if not captures:
                if not m["rows"]:
                    continue
            elif (any(c["frames"] == frames for c in captures)
                  or not (m["dialogs"] or m["links"])):
                continue
            score = (int(kind in urlsplit(tab.url).path.lower()), m["inputs"], m["headers"])
            if captures:
                score = (m["dialogs"], int(not m["rows"]), m["links"])
            candidates.append((score, tab, frames, m))
        except Error:
            continue
    if not candidates:
        if preview:
            print("Đang thấy khung xem PDF. Đóng xem trước bằng dấu ×, giữ cửa sổ chi tiết nếu cần.")
        elif kind == "vbdi":
            print(("Cần trang Tra cứu VB đi, đóng hộp thoại và đợi có bảng kết quả 10 cột.",
                   "Hãy mở bảng tệp Văn bản bằng biểu tượng đính kèm của một dòng.",
                   "Đóng bảng tệp rồi bấm vào cột Trích yếu. Nếu không có popup, gõ q.")[len(captures)])
        elif captures:
            print("Chưa thấy cấu trúc mới. Mở chi tiết hoặc Trích yếu và đợi hiện danh sách tệp.")
        else:
            print("Chưa thấy dòng dữ liệu. Đăng nhập, mở Tra cứu, bấm Tìm kiếm và đợi bảng có kết quả.")
        return None
    candidates.sort(key=lambda x: x[0], reverse=True)
    if len(candidates) > 1:
        print("Có nhiều tab phù hợp. Công cụ sẽ lần lượt đưa từng tab lên trước.")
        for _, tab, frames, stats in candidates:
            tab.bring_to_front()
            if input("Đây có phải tab cần chụp? Gõ y để chọn, Enter để xem tiếp > ").strip().lower() == "y":
                if kind == "vbdi":
                    record_column(tab,len(captures),frames)
                return frames, stats
        return None
    _, tab, frames, stats = candidates[0]
    if kind == "vbdi":
        record_column(tab,len(captures),frames)
    return frames, stats


def next_path(kind):
    path = Path(f"dom_snapshot_{kind}.json")
    version = 2
    while path.exists():
        path = Path(f"dom_snapshot_{kind}_v{version}.json")
        version += 1
    return path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--type", choices=["vbdi","vbden"],required=True)
    kind = parser.parse_args().type
    cfg = settings()
    path = next_path(kind)
    captures = []
    with sync_playwright() as pw:
        ctx, page = launch(pw, HOME / "inspect-profile", cfg)
        try:
            page.goto(address(cfg,kind),wait_until="domcontentloaded")
            print("Tự đăng nhập và tra cứu trong Edge. Không nhập mật khẩu vào cửa sổ này.")
            prompts = ("bảng kết quả và phân trang", "chi tiết với danh sách tệp", "popup Trích yếu")
            if kind == "vbdi":
                prompts = ("bảng Tra cứu VB đi có kết quả, chưa mở chi tiết",
                           "biểu tượng đính kèm để thấy bảng Văn bản",
                           "Trích yếu ở cột 5 sau khi đóng bảng tệp, ưu tiên dòng có Phúc đáp cho VB")
            while len(captures) < len(prompts):
                prompt = prompts[len(captures)]
                choice = input(f"{len(captures)+1}/3 • Mở {prompt}. Enter để chụp, q để kết thúc > ")
                if choice.strip().lower() == "q":
                    break
                # Khi đang chờ bàn phím, Playwright sync chưa nhận sự kiện mở tab.
                if not ctx.pages:
                    print("Đã đóng trình duyệt. Chạy lại inspect.bat để tiếp tục.")
                    break
                try:
                    ctx.pages[0].wait_for_timeout(350)
                except Error:
                    pass
                selected = choose(ctx, cfg, kind, captures)
                if not selected:
                    print("Chưa ghi bước này. Kiểm tra cửa sổ trình duyệt rồi nhấn Enter để thử lại.")
                    continue
                frames, stats = selected
                print(f"Dòng mẫu {stats['rows']} • Ô lọc {stats['inputs']} • Hộp thoại {stats['dialogs']}")
                if not captures and (not stats["inputs"] or not stats["pager"]):
                    print("Chưa nhận diện đủ bộ lọc hoặc phân trang. Vẫn giữ mẫu để đối chiếu.")
                captures.append(dict(view=prompt,frames=frames))
                temp = path.with_suffix(".json.tmp")
                temp.write_text(json.dumps(dict(doc_type=kind,views=captures),
                                           ensure_ascii=False,indent=2),encoding="utf-8")
                temp.replace(path)
                print("Đã lưu", path.absolute())
            print(f"Đã chụp {len(captures)}/3 bước.")
        finally:
            ctx.close()


if __name__ == "__main__":
    main()

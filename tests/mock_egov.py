import html
import time
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs


def form(kind):
    field = '<select id="date-field"><option>Ngày đến</option><option>Ngày ban hành</option></select>'
    return f"""<form>
    <input id="year" name="year"><select id="book"><option>Tất cả</option></select>
    {field if kind=="vbden" else ""}
    <input id="so{'Di' if kind=='vbdi' else 'Den'}" name="number">
    <input id="from" value="old" name="start"><input id="to" value="old" name="end">
    <button id="search">Tìm</button></form>"""


def row(kind, num, mode):
    symbol = f"{num}/SYT-BHYT&CNTT" if kind == "vbdi" else (
        "Không số" if num == "1" else "99/CV")
    issued = "01/01/2025" if num != "555" else "02/02/2024"
    related = "Có" if mode in ("linked", "broken") else ""
    action = "document.querySelector('#detail').showModal()"
    if mode == "login":
        action = "location.href='/login'"
    data = f"""<tr><td class="number">{num}</td><td class="symbol">{html.escape(symbol)}</td>
    <td class="issued">{issued}</td><td class="received">10/02/2025</td>
    <td class="year">2025</td><td class="agency">Cơ quan riêng</td>
    <td class="related">{related}</td>
    <td><button class="open" onclick="openDoc('{num}','{mode}');{action}">Mở</button></td></tr>"""
    return data


DIALOG = """
<dialog id="detail">
<div id="main-files"></div><div id="extra-files"></div>
<button class="summary" onclick="if(window.mode!='broken')document.querySelector('#related-popup').showModal()">Trích yếu</button>
<button class="close-detail" onclick="this.parentNode.close()">Đóng</button></dialog>
<dialog id="related-popup"><div id="refs"></div>
<button class="close-popup" onclick="this.parentNode.close()">Đóng</button></dialog>
<script>
function openDoc(num,mode) {
    window.mode=mode;
    function file(name,flag="ok"){
        return '<a class="download" href="/file/'+num+'/'+flag+'/'+name+'">'+name+'</a>';
    }
    document.getElementById("main-files").innerHTML=file("chung.docx")+file("signed-a.pdf",mode);
    document.getElementById("extra-files").innerHTML=file("extra.xls");
    document.getElementById("refs").innerHTML=file("ref.zip");
}
</script>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path.startswith(("/preview/", "/api/file/read-file/view/")):
            data = self.server.preview
            self.send_response(200)
            self.send_header("Content-Type","application/pdf")
            self.send_header("Content-Length",str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if url.path.startswith("/file/"):
            _, _, num, flag, name = url.path.split("/")
            self.server.downloads.append((num, name))
            payload = f"{num}-{name}".encode()
            if flag == "zero" or (flag == "retry" and self.server.downloads.count((num,name)) == 1):
                payload = b""
            self.send_response(200)
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
            self.send_header("Content-Type", "application/octet-stream")
            if flag == "large":
                payload = b"X" * (1024 * 1024)
            if flag == "parallel":
                payload += b"x"*131072
            repeat = 50 if flag == "large" else 1
            self.send_header("Content-Length", str(len(payload)*repeat))
            self.end_headers()
            if flag=="parallel":
                with self.server.lock:
                    self.server.active += 1
                    self.server.peak = max(self.server.peak,self.server.active)
                    if self.server.active >= self.server.goal:
                        self.server.group.set()
                try:
                    self.wfile.write(payload[:65536])
                    self.wfile.flush()
                    self.server.group.wait(5)
                    time.sleep(.35)
                finally:
                    with self.server.lock:
                        self.server.active -= 1
                self.wfile.write(payload[65536:])
                return
            if flag == "slow":
                time.sleep(3)
            try:
                for _ in range(repeat):
                    self.wfile.write(payload)
            except OSError:
                pass
            return
        if url.path == "/login":
            body = '<input type="password" value="SECRET">'
        elif url.path.endswith(("/tra-cuu-vbdi-cmu", "/tra-cuu-vbden-cmu")):
            kind = "vbdi" if "vbdi" in url.path else "vbden"
            body = form(kind)
            params = parse_qs(url.query, keep_blank_values=True)
            if "year" in params:
                self.server.searches.append(params)
                num = params["number"][0]
                page = int(params.get("page", ["1"])[0])
                values = self.server.values[kind]
                if num:
                    values = [d for d in values if num in d[0]]
                size = self.server.size
                total = (len(values)+size-1)//size
                content = "".join(row(kind,*v) for v in values[(page-1)*size:page*size])
                empty = "" if content else '<div id="empty">Không có</div>'
                nxt = url.query.split("&page=")[0] + f"&page={page+1}"
                body += f"""<table id="results"><tbody>{content}</tbody></table>{empty}
                <span id="current">{page}</span><span id="total">{total}</span>
                <a id="next" href="?{html.escape(nxt)}">Sau</a>""" + DIALOG
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(("<!doctype html>" + body).encode())


@contextmanager
def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    srv.values = {"vbdi": [], "vbden": []}
    srv.active = srv.peak = 0
    srv.lock = threading.Lock()
    srv.group = threading.Event()
    srv.downloads, srv.searches, srv.size = [], [], 20
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield srv
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join()

"""Stands in for the Box connector in tests: it stores files, and refuses to delete or share them.

    python3 tests/fake_box.py 8098 &  SL_LOCAL=1 SL_BOX_URL=http://127.0.0.1:8098 python3 brain/server.py
"""
import hashlib, json, re, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FOLDERS, FILES, READS = {}, {}, []
LINK = ["https://app.box.com/s/abc123"]
BROKEN = [None]             # set to a status code to make every request fail


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if BROKEN[0]:
            return self.send(BROKEN[0], {})
        if self.path.startswith("/2.0/folders/77/items?"):
            names = sorted(FILES, reverse=True)
            return self.send(200, {"entries": [{"id": n, "name": n} for n in names]})
        file = re.fullmatch(r"/2\.0/files/([\w.-]+)/content", self.path)
        if file:
            READS.append(file[1])
            data = FILES[file[1]]
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        if not re.match(r"/2\.0/folders/77\?", self.path):
            return self.send(404, {})
        self.send(200, {"item_collection": {"total_count": len(FILES)}, "shared_link": LINK[0] and {"url": LINK[0]}})

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if BROKEN[0]:
            return self.send(BROKEN[0], {})
        if self.path == "/2.0/folders":
            name = json.loads(body)["name"]
            if name in FOLDERS:
                return self.send(409, {"context_info": {"conflicts": [{"id": "77"}]}})
            FOLDERS[name] = "77"
            return self.send(201, {"id": "77"})
        if self.path != "/upload/files/content":
            return self.send(404, {})
        edge = self.headers["Content-Type"].split("boundary=")[1].encode()
        about, file = body.split(b"--" + edge)[1:3]
        name = json.loads(about.split(b"\r\n\r\n", 1)[1])["name"]
        data = file.split(b"\r\n\r\n", 1)[1][:-2]
        if name in FILES:
            return self.send(409, {})
        FILES[name] = data
        self.send(201, {"entries": [{"id": str(900 + len(FILES)), "sha1": hashlib.sha1(data).hexdigest()}]})

    def log_message(self, *args):
        pass


def serve(port=0):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}"


if __name__ == "__main__":
    serve(int(sys.argv[1]))
    threading.Event().wait()

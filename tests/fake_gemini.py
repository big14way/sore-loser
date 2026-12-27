"""Stands in for Gemini in tests. Run it alone to try the page without a connection:

    python3 tests/fake_gemini.py 8099 &  SL_LOCAL=1 SL_GEMINI_URL=http://127.0.0.1:8099 python3 brain/server.py
"""
import json, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SEEN = []


def usual(model, prompt, fields):
    if "note" in fields:
        return {"note": "Sam said I looked worried. I was not worried."}
    out = {"say": "I was here the whole time and nothing happened.", "mood": "innocent"}
    if "action" in fields:
        choices = fields["action"]["enum"]
        out.update(action="rewind" if "rewind" in choices else choices[-1], thought="Three in a row. Absolutely not.")
    return out


ANSWER = [usual]


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        model, prompt = self.path.split("/")[-1].split(":")[0], body["contents"][0]["parts"][0]["text"]
        SEEN.append((model, prompt))
        out = ANSWER[0](model, prompt, body["generationConfig"]["responseSchema"]["properties"])
        code = out if isinstance(out, int) else 200
        text = out if isinstance(out, str) else json.dumps(out)
        data = json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]}).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except OSError:
            pass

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

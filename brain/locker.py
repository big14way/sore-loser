"""The evidence locker: a Box folder, through the Fly connector.

He can rewind a board, but not this. Every time you catch him, the case goes into
Box as a one-page PDF. Before he cheats again he reads his latest cases, to learn
which excuses failed. The connector lets this Sprite add files and read them, and
refuses to delete them or change who can see them, so what is filed stays filed.
The player's name is never written down here, because the folder can be opened by anyone
with its link.
"""
import hashlib, json, os, re, secrets, subprocess, threading, time, urllib.error, urllib.request

FOLDER = os.environ.get("SL_LOCKER", "Sore Loser evidence locker")
UPLOAD = "/upload/files/content"
DAILY = 300                 # cases a day, so strangers can't fill it up
_gateway, _guard, _filing = [os.environ.get("SL_BOX_URL"), 0.0], threading.Lock(), threading.Lock()   # the setting is for tests
_folder, _today, _read = {}, {}, {}
STUDIES = 3                 # how many of his latest cases he reads


def gateway():
    """Where the connector is. Looks again each minute until there is one."""
    with _guard:
        if _gateway[0] is None and os.environ.get("SL_LOCAL") != "1" and time.time() > _gateway[1]:
            _gateway[1] = time.time() + 60
            try:
                out = subprocess.run(["sprite-env", "connectors", "find", "box"], capture_output=True, text=True, timeout=10).stdout
                found = json.loads(out)
                if found.get("match") == "connected" and found["connector"]["provider"] == "box":
                    _gateway[0] = found["connector"]["gateway_base_url"]
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                pass
        return _gateway[0]


def ready():
    """Is there a locker? Never waits, so it can be asked in the middle of a turn."""
    return _gateway[0] is not None


def ask(path, body=None, kind="application/json", timeout=12):
    data = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
    req = urllib.request.Request(_gateway[0] + path, data=data, headers={"Content-Type": kind} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def folder():
    """Find the locker, or make it the first time."""
    if "id" not in _folder:
        try:
            _folder["id"] = ask("/2.0/folders", {"name": FOLDER, "parent": {"id": "0"}})["id"]
        except urllib.error.HTTPError as e:
            if e.code != 409:
                raise
            clash = json.load(e)["context_info"]["conflicts"]   # it is already there
            _folder["id"] = (clash[0] if isinstance(clash, list) else clash)["id"]
    return _folder["id"]


def look_inside():
    """How many cases there are, and the link a person can open, if the owner has shared the folder."""
    seen = ask(f"/2.0/folders/{folder()}?fields=item_collection,shared_link")
    link = (seen.get("shared_link") or {}).get("url") or ""
    return seen["item_collection"]["total_count"], link if re.fullmatch(r"https://([\w-]+\.)*box\.com/s/\w+", link) else None


def study():
    """Read his latest cases, newest first: [{'case', 'excuse', 'url'}]. Each one is only fetched once."""
    if not gateway():
        return []
    learned = []
    try:
        _, link = look_inside()
        files = ask(f"/2.0/folders/{folder()}/items?fields=name&sort=name&direction=DESC&limit={STUDIES * 3}")["entries"]
        for f in files:
            number = re.fullmatch(r"case-(\d+)\.pdf", f["name"])
            if not number or len(learned) == STUDIES:
                continue
            if f["id"] not in _read:
                with urllib.request.urlopen(f"{_gateway[0]}/2.0/files/{f['id']}/content", timeout=12) as r:
                    _read[f["id"]] = excuse_in(r.read(200_000))
            if _read[f["id"]]:
                learned.append({"case": int(number[1]), "excuse": _read[f["id"]], "url": f"{link}/file/{f['id']}" if link else None})
    except (OSError, ValueError, KeyError, TypeError) as e:
        print("locker: could not read:", type(e).__name__, e, flush=True)
    return learned


def put(name, data):
    edge = secrets.token_hex(16)
    about = json.dumps({"name": name, "parent": {"id": folder()}})
    body = (f'--{edge}\r\nContent-Disposition: form-data; name="attributes"\r\n\r\n{about}\r\n'
            f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\nContent-Type: application/pdf\r\n\r\n').encode() + data + f"\r\n--{edge}--\r\n".encode()
    return ask(UPLOAD, body, f"multipart/form-data; boundary={edge}")["entries"][0]


def file_case(proof, player=""):
    """Put one receipt in the locker. Returns {'case', 'url'} or None. The game never waits for this."""
    if not gateway():
        return None
    with _filing:
        today = time.strftime("%Y-%m-%d")
        if _today.get("day") != today:
            _today.update(day=today, cases=0)
        if _today["cases"] >= DAILY:
            return None
        _today["cases"] += 1
        try:
            count, link = look_inside()
            for case in range(count + 1, count + 6):
                page = draw(case, proof, player)
                try:
                    stored = put(f"case-{case:04d}.pdf", page)
                    break
                except urllib.error.HTTPError as e:
                    if e.code != 409:            # 409: that number is taken
                        raise
            else:
                return None
            if stored["sha1"] != hashlib.sha1(page).hexdigest():
                raise ValueError("Box kept something else")
            return {"case": case, "url": f"{link}/file/{stored['id']}" if link else None}
        except urllib.error.HTTPError as e:
            print("locker:", e.code, e.read(300), flush=True)
            if e.code == 404:
                _folder.clear()                  # someone removed the folder, so make a new one next time
        except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
            print("locker:", type(e).__name__, e, flush=True)
        return None


# --- the page itself ------------------------------------------------------
INK, RED, YOU, HIS, WOOD, HOLE = "0.13 0.13 0.13", "0.70 0.13 0.06", "0.96 0.72 0.13", "0.82 0.22 0.17", "0.16 0.35 0.62", "0.93 0.91 0.84"


def words(x, y, text, size=11, font="F1", ink=INK):
    text = text.encode("cp1252", "replace").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)").decode("cp1252")
    return f"BT /{font} {size} Tf {ink} rg {x} {y} Td ({text}) Tj ET"


def dot(x, y, r, ink, ring=None):
    k = r * 0.5523
    path = (f"{x + r:.1f} {y:.1f} m {x + r:.1f} {y + k:.1f} {x + k:.1f} {y + r:.1f} {x:.1f} {y + r:.1f} c "
            f"{x - k:.1f} {y + r:.1f} {x - r:.1f} {y + k:.1f} {x - r:.1f} {y:.1f} c {x - r:.1f} {y - k:.1f} {x - k:.1f} {y - r:.1f} {x:.1f} {y - r:.1f} c "
            f"{x + k:.1f} {y - r:.1f} {x + r:.1f} {y - k:.1f} {x + r:.1f} {y:.1f} c h")
    return f"{ink} rg {path} f" + (f" {ring} RG 3 w {path} S" if ring else "")


def board(x, y, moves, marks):
    out, stacks = [f"{WOOD} rg {x} {y} 224 194 re f"], [[] for _ in range(7)]
    for m in moves:
        if m["col"] is not None:
            stacks[m["col"]].append(m)
    for c in range(7):
        for r in range(6):
            m = stacks[c][r] if r < len(stacks[c]) else None
            out.append(dot(x + 19 + c * 31, y + 19 + r * 31, 12, {"you": YOU, "him": HIS}[m["who"]] if m else HOLE,
                           "1 1 1" if m in marks and m else None))
    return "\n".join(out)


def wrap(text, width):
    lines = [""]
    for word in text.split():
        if lines[-1] and len(lines[-1]) + len(word) >= width:
            lines.append("")
        lines[-1] = f"{lines[-1]} {word}".strip()
    return lines


def nameless(text, player):
    """These pages are public, so nobody is named in them."""
    if player:
        text = re.sub(rf"(?<!\w){re.escape(player)}(?!\w)", "my opponent", text, flags=re.I)
        text = re.sub(r"(^|[.!?] )my opponent", r"\1My opponent", text)
    return text


def excuse_in(page):
    """The excuse that failed, as filed with the page."""
    found = re.search(rb"/Subject<FEFF([0-9A-F]+)>", page)
    return bytes.fromhex(found[1].decode()).decode("utf-16-be", "replace")[:200] if found else None


def listed(cases):
    return f"case {cases[0]}" if len(cases) == 1 else f"cases {', '.join(map(str, cases[:-1]))} and {cases[-1]}"


def draw(case, p, player=""):
    """One page: the board before and after, and how it was done."""
    at = lambda t: time.strftime("%H:%M:%S", time.gmtime(t))
    col = lambda m: f"column {m['col'] + 1}"
    rows = [(at(p["saved_at"]), f"He saves the board's computer. Checkpoint {p['checkpoint']}"),
            (at(p["his_first"]["at"]), f"He plays {col(p['his_first'])}"),
            (at(p["your_disc"]["at"]), f"The player plays {col(p['your_disc'])}"),
            (at(p["restored_at"]), f"He restores the checkpoint. Back in {p['seconds']} s"),
            (at(p["his_second"]["at"]), f"He plays {col(p['his_second'])} instead"),
            ("Discs", f"{p['disk_before']} on disk before, {p['disk_after']} after"),
            ("Boot", f"{p['boot_before']} before, {p['boot_after']} after")]
    out = ["0.99 0.98 0.94 rg 0 0 612 792 re f", words(54, 716, f"Case {case}", 34, "F2"),
           words(54, 692, f"Sore Loser rewound the board on {time.strftime('%d %B %Y', time.gmtime(p['restored_at']))} and was caught."),
           words(54, 656, "Before the lights went out", 12, "F2"), words(334, 656, "When they came back", 12, "F2"),
           board(54, 452, p["before"], [p["your_disc"], p["his_first"]]), board(334, 452, p["after"], [p["his_second"]]),
           words(54, 432, "Yellow: the player. Red: him. A white ring marks a disc that vanished or moved.", 9)]
    y = 396
    for left, right in rows:
        hot = "restores" in right
        out += [words(54, y, left, 11, "F1", RED if hot else INK), words(140, y, right, 11, "F1", RED if hot else INK)]
        y -= 19
    thought, excuse = nameless(p.get("thought") or "", player), nameless(p.get("excuse") or "", player)
    for title, text in (("What he was thinking", thought), ("His excuse, which did not work", excuse)):
        if text:
            out.append(words(54, y - 20, title, 12, "F2"))
            y -= 38
            for line in wrap(f'"{text}"', 72):
                out.append(words(54, y, line))
                y -= 15
    if p.get("studied"):
        out.append(words(54, y - 14, f"He had read {listed(p['studied'])} first, to see which excuses had failed.", 10))
    out.append(words(54, 60, "Times are UTC. He can rewind a board. He cannot rewind this file.", 9))
    ink = "\n".join(out).encode("cp1252")
    parts = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
             b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R/F2 6 0 R>>>>>>",
             b"<</Length %d>>stream\n%s\nendstream" % (len(ink), ink),
             b"<</Type/Font/Subtype/Type1/BaseFont/Courier/Encoding/WinAnsiEncoding>>",
             b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica-Bold/Encoding/WinAnsiEncoding>>",
             b"<</Title(Case %d)%s>>" % (case, b"/Subject<FEFF%s>" % excuse.encode("utf-16-be").hex().upper().encode() if excuse else b"")]
    pdf, places = b"%PDF-1.4\n", []
    for n, part in enumerate(parts, 1):
        places.append(len(pdf))
        pdf += b"%d 0 obj\n%s\nendobj\n" % (n, part)
    table = b"xref\n0 8\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in places)
    return pdf + table + b"trailer<</Size 8/Root 1 0 R/Info 7 0 R>>\nstartxref\n%d\n%%%%EOF\n" % len(pdf)

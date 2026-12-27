"""His voice: Deepgram text-to-speech through the Fly connector.

The Deepgram key lives in the connector. This Sprite never sees it. Every line is
kept on disk, so each one is only paid for once.
"""
import hashlib, json, os, re, subprocess, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

DATA = os.environ.get("SL_DATA") or ("/tmp/sore-loser-data" if os.environ.get("SL_LOCAL") == "1" else "/home/sprite/data")
HERE = DATA + "/voice"
MODEL = os.environ.get("SL_VOICE", "aura-2-draco-en")
_gateway, _locks, _guard = [None], {}, threading.Lock()


def gateway():
    if _gateway[0] is None and os.environ.get("SL_LOCAL") != "1":
        try:
            out = subprocess.run(["sprite-env", "connectors", "find", "deepgram"],
                                 capture_output=True, text=True, timeout=10).stdout
            found = json.loads(out)
            if found.get("match") == "connected":
                _gateway[0] = found["connector"]["gateway_base_url"]
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            pass
    return _gateway[0]


DAILY = {"spoken": 40_000, "heard": 300}   # letters said and shouts heard, so strangers can't run up a bill
_spent = {}


def afford(what, amount):
    with _guard:
        today = time.strftime("%Y-%m-%d")
        if _spent.get("day") != today:
            _spent.clear()
            _spent.update(day=today, spoken=0, heard=0)
        if _spent[what] + amount > DAILY[what]:
            return False
        _spent[what] += amount
        return True


def key(text):
    return hashlib.sha256(f"{MODEL}|{text}".encode()).hexdigest()[:20]


def path(k):
    return os.path.join(HERE, k + ".mp3")


def speak(text):
    """Return the name of the recording, making it if needed. None without a voice."""
    k = key(text)
    with _guard:
        lock = _locks.setdefault(k, threading.Lock())
    with lock:
        if os.path.exists(path(k)):
            return k
        base = gateway()
        if not base or not afford("spoken", len(text)):
            return None
        req = urllib.request.Request(f"{base}/v1/speak?model={MODEL}&encoding=mp3",
                                     data=json.dumps({"text": text}).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=12) as r:
                audio = r.read()
        except OSError as e:
            print("voice failed:", e, flush=True)
            return None
        os.makedirs(HERE, exist_ok=True)
        with open(path(k) + ".part", "wb") as f:
            f.write(audio)
        os.replace(path(k) + ".part", path(k))
        return k


def rehearse(texts):
    """Record lines ahead of time, so he never pauses to find his voice."""
    if gateway():
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(speak, texts))


def listen(audio, kind):
    """Deepgram speech-to-text, so you can shout at him."""
    base = gateway()
    if not base or not re.fullmatch(r"audio/[\w.+-]+(;\s*codecs=[\w.,-]+)?", kind or "") or not afford("heard", 1):
        return None
    req = urllib.request.Request(f"{base}/v1/listen?model=nova-3&smart_format=true",
                                 data=audio, headers={"Content-Type": kind})
    with urllib.request.urlopen(req, timeout=12) as r:
        return json.load(r)["results"]["channels"][0]["alternatives"][0]["transcript"]

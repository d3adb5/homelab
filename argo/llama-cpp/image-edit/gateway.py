import base64
import json
import os
import queue
import random
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

LLAMA = os.environ.get("LLAMA_URL", "http://127.0.0.1:8080")
SD = os.environ.get("SD_URL", "http://127.0.0.1:1234")
PORT = int(os.environ.get("PORT", "8081"))
HOLD = int(os.environ.get("HOLD_SECONDS", "300"))
MIN_PIXELS = int(os.environ.get("MIN_PIXELS", "1048576"))
MAX_PIXELS = int(os.environ.get("MAX_PIXELS", "1048576"))
JOB_TIMEOUT = int(os.environ.get("JOB_TIMEOUT_SECONDS", "900"))
STATE = Path(os.environ.get("STATE_FILE", "/state/restore.json"))
HERE = Path(__file__).parent
MODELS = ["qwen-image-2.1", "flux-3-klein"]
FORMATS = ["png", "jpeg", "webp"]
MAX_BODY = 32 * 1024 * 1024
MAX_WAITING = 16
KEEP_JOBS = 8
FINAL = {"completed", "failed", "cancelled"}


class EditError(Exception):
    pass


def log(message):
    print(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), message, file=sys.stderr, flush=True)


def call(url, payload=None, timeout=30):
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise EditError(f"{urlsplit(url).path} returned {error.code}: {error.read(500).decode(errors='replace')}")


def exif_orientation(data):
    if data[:2] != b"\xff\xd8":
        return 1
    offset = 2
    while offset + 4 <= len(data) and data[offset] == 0xFF and data[offset + 1] != 0xDA:
        size = int.from_bytes(data[offset + 2:offset + 4], "big")
        segment = data[offset + 4:offset + 2 + size]
        if data[offset + 1] == 0xE1 and segment[:6] == b"Exif\0\0":
            tiff = segment[6:]
            order = "little" if tiff[:2] == b"II" else "big"
            start = int.from_bytes(tiff[4:8], order)
            count = int.from_bytes(tiff[start:start + 2], order)
            for index in range(count):
                entry = tiff[start + 2 + index * 12:start + 14 + index * 12]
                if int.from_bytes(entry[:2], order) == 0x0112:
                    return int.from_bytes(entry[8:10], order)
            return 1
        offset += 2 + size
    return 1


class Gpu:
    def __init__(self):
        self.restore = json.loads(STATE.read_text()) if STATE.exists() else []
        self.deadline = time.monotonic() if self.restore else None

    def save(self, models):
        self.restore = models
        STATE.write_text(json.dumps(models))

    def loaded(self):
        models = call(f"{LLAMA}/models")["data"]
        return [m["id"] for m in models if m.get("status", {}).get("value") in ("loaded", "loading", "sleeping")]

    def claim(self):
        loaded = self.loaded()
        if loaded:
            self.save(loaded)
        for model in loaded:
            log(f"unloading {model}")
            call(f"{LLAMA}/models/unload?wait=1", {"model": model}, timeout=120)

    def release(self):
        try:
            if not self.loaded():
                for model in self.restore:
                    log(f"loading {model}")
                    call(f"{LLAMA}/models/load", {"model": model}, timeout=120)
            self.save([])
            self.deadline = None
        except (EditError, OSError) as error:
            log(f"could not restore llama.cpp models: {error}")
            self.deadline = time.monotonic() + 30


class Job:
    def __init__(self, image, prompt, model, seed, fmt):
        self.id = uuid.uuid4().hex
        self.image = image
        self.prompt = prompt
        self.model = model
        self.seed = seed
        self.format = fmt
        self.status = "queued"
        self.progress = {}
        self.error = None
        self.result = None
        self.started = None
        self.seconds = None
        self.cancel = False
        self.done = threading.Event()

    def view(self):
        elapsed = self.seconds
        if elapsed is None and self.started is not None:
            elapsed = time.monotonic() - self.started
        return {
            "id": self.id,
            "status": self.status,
            "model": self.model,
            "seed": self.seed,
            "progress": self.progress,
            "error": self.error,
            "seconds": None if elapsed is None else round(elapsed, 1),
        }

    def finish(self, status, error=None):
        self.error = error
        self.image = None
        if self.started is not None:
            self.seconds = time.monotonic() - self.started
        self.status = status
        self.done.set()
        log(f"job {self.id} {status} model={self.model} seconds={self.seconds and round(self.seconds, 1)} {error or ''}")


gpu = Gpu()
jobs = {}
jobs_lock = threading.Lock()
pending = queue.Queue()


def wait_for_sd():
    deadline = time.monotonic() + 90
    while True:
        try:
            return call(f"{SD}/sdcpp/v1/models/status", timeout=5)
        except OSError:
            if time.monotonic() > deadline:
                raise EditError("the image server is not responding")
            time.sleep(1)


def run(job):
    job.status = "running"
    job.started = time.monotonic()
    job.progress = {"stage": "freeing the GPU"}
    wait_for_sd()
    gpu.claim()
    source = (HERE / f"{job.model}.dgl").read_text()
    values = {"MIN_PIXELS": MIN_PIXELS, "MAX_PIXELS": MAX_PIXELS, "SEED": job.seed, "FORMAT": job.format}
    for name, value in values.items():
        source = source.replace(f"@{name}@", str(value))
    inputs = {
        "source": {"type": "bytes", "value": base64.b64encode(job.image).decode()},
        "prompt": {"type": "string", "value": job.prompt},
    }
    remote = f"{SD}/sdcpp/v1/jobs/" + call(f"{SD}/sdcpp/v1/dgl/jobs", {"source": source, "inputs": inputs})["id"]
    cancelled = False
    while True:
        state = call(remote)
        job.progress = state.get("progress") or {}
        if state["status"] in FINAL:
            break
        late = time.monotonic() - job.started > JOB_TIMEOUT
        if (job.cancel or late) and not cancelled:
            call(f"{remote}/cancel", {})
            cancelled = True
        time.sleep(0.5)
    if state["status"] == "completed":
        job.result = base64.b64decode(state["result"]["media"][0]["b64_json"])
        job.finish("completed")
    elif state["status"] == "cancelled":
        job.finish("cancelled", None if job.cancel else "timed out")
    else:
        job.finish("failed", (state.get("error") or {}).get("message", "unknown error"))


def worker():
    while True:
        timeout = None if gpu.deadline is None else max(0, gpu.deadline - time.monotonic())
        try:
            job = pending.get(timeout=timeout)
        except queue.Empty:
            gpu.release()
            continue
        if job is None:
            if gpu.deadline is not None:
                gpu.release()
            continue
        if job.cancel:
            job.finish("cancelled")
            continue
        try:
            run(job)
        except EditError as error:
            job.finish("failed", str(error))
        except OSError:
            job.finish("failed", "lost contact with the image server, it may have run out of memory")
        except Exception as error:
            job.finish("failed", f"unexpected error: {error!r}")
        gpu.deadline = time.monotonic() + HOLD


def submit(fields):
    image = fields.get("image[]") or fields.get("image")
    prompt = (fields.get("prompt") or b"").decode(errors="replace").strip()
    model = (fields.get("model") or MODELS[0].encode()).decode()
    fmt = (fields.get("output_format") or b"png").decode().replace("jpg", "jpeg")
    seed = (fields.get("seed") or b"").decode().strip()
    if not image:
        raise ValueError("image is required")
    if not prompt or "\0" in prompt:
        raise ValueError("prompt is required")
    if model not in MODELS:
        raise ValueError(f"model must be one of {', '.join(MODELS)}")
    if fmt not in FORMATS:
        raise ValueError(f"output_format must be one of {', '.join(FORMATS)}")
    if seed and not re.fullmatch(r"\d{1,9}", seed):
        raise ValueError("seed must be a whole number of at most 9 digits")
    if fields.get("n", b"1") != b"1":
        raise ValueError("only n=1 is supported")
    if exif_orientation(image) not in (0, 1):
        raise ValueError("this JPEG relies on EXIF rotation, rotate its pixels first")
    if pending.qsize() >= MAX_WAITING:
        raise ValueError("too many edits are waiting")
    job = Job(image, prompt, model, int(seed) if seed else random.randrange(10**9), fmt)
    with jobs_lock:
        finished = [key for key, value in jobs.items() if value.status in FINAL]
        for key in finished[:max(0, len(finished) - KEEP_JOBS + 1)]:
            del jobs[key]
        jobs[job.id] = job
    pending.put(job)
    return job


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60

    def log_message(self, *args):
        pass

    def reply(self, code, body, content_type="application/json", headers=None):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def fail(self, code, message):
        self.close_connection = True
        self.reply(code, {"error": {"message": message, "type": "invalid_request_error"}}, headers={"Connection": "close"})

    def fields(self):
        length = int(self.headers.get("Content-Length") or 0)
        content_type = self.headers.get("Content-Type", "")
        if not content_type.startswith("multipart/form-data"):
            raise ValueError("send the request as multipart/form-data")
        if not 0 < length <= MAX_BODY:
            raise ValueError(f"the request must be between 1 byte and {MAX_BODY // 2**20} MiB")
        header = f"Content-Type: {content_type}\r\n\r\n".encode()
        message = BytesParser(policy=HTTP).parsebytes(header + self.rfile.read(length))
        fields = {}
        for part in message.iter_parts():
            name = part.get_param("name", header="content-disposition")
            fields.setdefault(name, part.get_payload(decode=True))
        return fields

    def job(self, path):
        match = re.fullmatch(r"/images/api/edits/([0-9a-f]{32})(/result)?", path)
        job = match and jobs.get(match[1])
        return (job, bool(match[2])) if job else (None, False)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/images":
            self.reply(308, b"", headers={"Location": "/images/"})
        elif path == "/images/":
            page = (HERE / "index.html").read_bytes()
            policy = "default-src 'self'; img-src 'self' blob:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'"
            self.reply(200, page, "text/html; charset=utf-8", {"Content-Security-Policy": policy})
        elif path == "/images/health":
            self.reply(200, {"status": "ok"})
        elif path == "/images/api/status":
            left = None if gpu.deadline is None else max(0, round(gpu.deadline - time.monotonic()))
            self.reply(200, {"models": MODELS, "waiting": pending.qsize(), "paused": gpu.restore, "resumes_in": left})
        else:
            job, wants_result = self.job(path)
            if not job:
                self.fail(404, "not found")
            elif not wants_result:
                self.reply(200, job.view())
            elif job.result is None:
                self.fail(409, "this edit has no result")
            else:
                self.reply(200, job.result, f"image/{job.format}")

    def do_POST(self):
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).netloc != self.headers.get("Host"):
            return self.fail(403, "cross-origin requests are not allowed")
        path = urlsplit(self.path).path
        if path == "/images/api/release":
            pending.put(None)
            return self.reply(202, {"status": "ok"})
        if path.endswith("/cancel"):
            job, _ = self.job(path.removesuffix("/cancel"))
            if not job:
                return self.fail(404, "not found")
            job.cancel = True
            return self.reply(202, job.view())
        if path not in ("/images/api/edits", "/v1/images/edits"):
            return self.fail(404, "not found")
        try:
            job = submit(self.fields())
        except ValueError as error:
            return self.fail(400, str(error))
        if path == "/images/api/edits":
            return self.reply(202, job.view())
        job.done.wait()
        if job.status != "completed":
            return self.fail(500, job.error or job.status)
        self.reply(200, {
            "created": int(time.time()),
            "output_format": job.format,
            "data": [{"b64_json": base64.b64encode(job.result).decode()}],
        })


if __name__ == "__main__":
    threading.Thread(target=worker, daemon=True).start()
    log(f"listening on {PORT}")
    ThreadingHTTPServer(("", PORT), Handler).serve_forever()

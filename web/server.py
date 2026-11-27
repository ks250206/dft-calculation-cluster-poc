#!/usr/bin/env python3
"""Local, single-user web interface for the Podman Slurm PoC."""
import argparse
import json
import re
import subprocess
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB = Path(__file__).resolve().parent
SLURM_PREFIX = [str(WEB.parent / "cluster"), "exec"]
ASSETS = {"/": ("index.html", "text/html"), "/ui.css": ("ui.css", "text/css"),
          "/ui.js": ("ui.js", "text/javascript")}
INPUT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,90}\.in")


def run(*args):
    result = subprocess.run([*SLURM_PREFIX, *args], capture_output=True,
                            timeout=15, stdin=subprocess.DEVNULL)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace").strip()[-600:]
                           or "Slurm コマンドを実行できませんでした。")
    return result.stdout.decode(errors="replace")


def project_files(pattern):
    return run("find", "/project", "-maxdepth", "1", "-type", "f", "-name",
               pattern, "-printf", "%f\\0").split("\0")


def status():
    nodes = []
    for row in run("sinfo", "-Nh", "-o", "%N|%T|%C|%m").splitlines():
        name, state, counts, memory = row.split("|")
        used, idle, _, total = map(int, counts.split("/"))
        nodes.append(dict(name=name, state=state, used=used, idle=idle, total=total, memory=memory))
    jobs = []
    for row in run("squeue", "-h", "-u", "lab", "-o", "%i|%T|%M|%R|%j").splitlines():
        jid, state, elapsed, location, name = row.split("|", 4)
        jobs.append(dict(id=jid, state=state, elapsed=elapsed, location=location, name=name))
    logs = [m[1] for f in project_files("si-*.out") if (m := re.fullmatch(r"si-([0-9]+)\.out", f))]
    inputs = sorted(f for f in project_files("*.in") if INPUT.fullmatch(f))
    return dict(nodes=nodes, jobs=jobs, logs=sorted(logs, key=int, reverse=True)[:50], inputs=inputs)


def submit(form):
    name, memory, minutes, source = (form.get(k) for k in ("name", "memory", "minutes", "input"))
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,39}", name):
        raise ValueError("ジョブ名は半角英数字・ハイフン・ピリオド・下線の40文字以内で指定してください。")
    if type(memory) is not int or not 1 <= memory <= 768 or type(minutes) is not int or not 1 <= minutes <= 60:
        raise ValueError("メモリは1〜768 MiB、制限時間は1〜60分です。")
    args = []
    if source != "":
        if not isinstance(source, str) or not INPUT.fullmatch(source) or source not in project_files("*.in"):
            raise ValueError("共有領域の入力ファイルを選択してください。")
        args.append("/project/" + source)
    return run("sbatch", "--parsable", "--job-name=" + name, "--mem=" + str(memory) + "M",
               "--time=" + str(minutes), "/opt/dft/examples/si.sbatch", *args).strip()


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, mime):
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def json(self, code, data):
        self.send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json")

    def dispatch(self, method):
        # Only loopback hosts are served. A custom header on writes requires same-origin JS.
        host = self.headers.get("Host", "")
        if not re.fullmatch(r"(?:localhost|127\.0\.0\.1)(?::[0-9]+)?", host, re.I):
            return self.json(403, {"error": "ローカルの URL を使用してください。"})
        path = self.path
        try:
            if method == "GET":
                if path in ASSETS:
                    file, mime = ASSETS[path]
                    return self.send(200, (WEB / file).read_bytes(), mime)
                if path == "/api/status":
                    return self.json(200, status())
                match = re.fullmatch(r"/api/log/([1-9][0-9]{0,9})", path)
                if match:
                    filename = "si-" + match[1] + ".out"
                    if filename not in project_files(filename):
                        return self.json(404, {"error": "ログが見つかりません。"})
                    return self.json(200, {"text": run("tail", "-c", "65536", "/project/" + filename)})
            elif method == "POST":
                if (self.headers.get("X-DFT-UI") != "1" or
                        self.headers.get_content_type() != "application/json" or
                        self.headers.get("Origin", "http://" + host) != "http://" + host):
                    return self.json(403, {"error": "ローカル UI から操作してください。"})
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 4096:
                    raise ValueError("リクエストのサイズが不正です。")
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    raise ValueError("フォームが不正です。")
                if path == "/api/jobs":
                    return self.json(201, {"id": submit(data)})
                match = re.fullmatch(r"/api/jobs/([1-9][0-9]{0,9})/cancel", path)
                if match:
                    run("scancel", "--user=lab", match[1])
                    return self.json(200, {"id": match[1]})
            self.json(HTTPStatus.NOT_FOUND, {"error": "対象が見つかりません。"})
        except ValueError as exc:
            self.json(400, {"error": str(exc)})
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
            self.json(503, {"error": str(exc)})

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--container", action="store_true", help="Use the container's Slurm client")
    args = parser.parse_args()
    if args.container:
        SLURM_PREFIX = []
    address = "0.0.0.0" if args.container else "127.0.0.1"
    with ThreadingHTTPServer((address, args.port), Handler) as server:
        print(f"DFT Cluster  http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

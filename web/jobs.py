"""DFT commands executed by Cockpit's authenticated Unix-user bridge."""
import datetime
import json
import os
from pathlib import Path
import pwd
import re
import sqlite3
import stat
import time
import subprocess
import sys

user = pwd.getpwuid(os.getuid()).pw_name
INPUT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,90}\.in")


def run(*args):
    result = subprocess.run(args, capture_output=True,
                            timeout=15, env={**os.environ, "TZ": "UTC"}, stdin=subprocess.DEVNULL)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace").strip()[-600:]
                           or "Slurm コマンドを実行できませんでした。")
    return result.stdout.decode(errors="replace")


def project_files(pattern):
    return [p.name for p in Path.cwd().glob(pattern) if owned_file(p)]


DASHBOARD = Path("/var/lib/dft-dashboard")


def history():
    path = DASHBOARD / "history" / str(os.getuid()) / "jobs.db"
    if not path.exists():
        return []
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("SELECT * FROM jobs ORDER BY end DESC, id DESC LIMIT 100")
        return [dict(row) for row in rows]


def reservations():
    records = []
    prefix = f"dft-u{os.getuid()}-"
    for line in run("scontrol", "-o", "show", "reservation").splitlines():
        values = dict(part.split("=", 1) for part in line.split() if "=" in part)
        if "ReservationName" not in values:
            continue
        start, end = [int(datetime.datetime.fromisoformat(values[key]).replace(
            tzinfo=datetime.timezone.utc).timestamp()) for key in ("StartTime", "EndTime")]
        name = values["ReservationName"]
        own = values.get("Users") == user and bool(re.fullmatch(prefix + "[0-9a-f]{16}", name))
        records.append(dict(name=name if own else "", own=own, start=start, end=end,
                            nodes=values.get("Nodes", ""), state=values.get("State", "")))
    return sorted(records, key=lambda record: record["start"])


def samples(node):
    path = DASHBOARD / (node + ".json")
    try:
        series = json.loads(path.read_bytes())
    except FileNotFoundError:
        return []
    return [point for point in series if point[0] >= time.time() - 305]


def status():
    nodes = []
    for row in run("sinfo", "-Nh", "-o", "%N|%T|%C|%m").splitlines():
        name, state, counts, memory = row.split("|")
        used, idle, _, total = map(int, counts.split("/"))
        nodes.append(dict(name=name, state=state, used=used, idle=idle, total=total, memory=int(memory), samples=samples(name)))
    jobs = []
    for row in run("squeue", "-h", "-u", user, "-o", "%i|%T|%M|%R|%j").splitlines():
        jid, state, elapsed, location, name = row.split("|", 4)
        jobs.append(dict(id=jid, state=state, elapsed=elapsed, location=location, name=name))
    logs = [m[1] for f in project_files("si-*.out") if (m := re.fullmatch(r"si-([0-9]+)\.out", f))]
    inputs = sorted(f for f in project_files("*.in") if INPUT.fullmatch(f))
    return dict(user=user, directory=os.getcwd(), history=history(), reservations=reservations(), nodes=nodes, jobs=jobs, logs=sorted(logs, key=int, reverse=True)[:50], inputs=inputs)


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
        args.append(str(Path.cwd() / source))
    booking = form.get("reservation", "")
    options = []
    if booking:
        if not any(r["own"] and r["name"] == booking for r in reservations()):
            raise ValueError("有効な自分の予約を選んでください。")
        options.append("--reservation=" + booking)
    return run("sbatch", "--parsable", *options, "--job-name=" + name, "--mem=" + str(memory) + "M",
               "--time=" + str(minutes), "/opt/dft/examples/si.sbatch", *args).strip()


def owned_file(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return info.st_uid == os.getuid() and stat.S_ISREG(info.st_mode)


def log_tail(job):
    fd = os.open(f"si-{job}.out", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or not stat.S_ISREG(info.st_mode):
            raise PermissionError("このログを閲覧する権限がありません。")
        stream.seek(max(0, info.st_size - 65536))
        return {"text": stream.read(65536).decode(errors="replace")}


def dispatch(action, data):
    if action == "status":
        return status()
    if action == "submit":
        return {"id": submit(data)}
    if action in ("reserve", "unreserve"):
        request = {**data, "action": "create" if action == "reserve" else "remove"}
        result = subprocess.run(["/usr/bin/sudo", "-n", "-u", "slurm", "/usr/local/libexec/dft-reserve"],
                                input=json.dumps(request), text=True, capture_output=True, timeout=20)
        if result.returncode:
            raise ValueError(result.stderr.strip() or "予約を変更できません。")
        return json.loads(result.stdout)
    job = data.get("id")
    if not isinstance(job, str) or not re.fullmatch(r"[1-9][0-9]{0,9}", job):
        raise ValueError("ジョブ番号が不正です。")
    if action == "log":
        return log_tail(job)
    if action == "cancel":
        if job not in run("squeue", "-h", "-u", user, "-o", "%i").split():
            raise PermissionError("自分の実行中・待機中のジョブのみ取り消せます。")
        run("scancel", "--user=" + user, job)
        return {"id": job}
    raise ValueError("未対応の操作です。")


if __name__ == "__main__":
    try:
        os.umask(0o077)
        os.chdir("/project" if user == "lab" else pwd.getpwuid(os.getuid()).pw_dir)
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            raise ValueError("フォームが不正です。")
        print(json.dumps(dispatch(sys.argv[1], data)))
    except (ValueError, RuntimeError, OSError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc))

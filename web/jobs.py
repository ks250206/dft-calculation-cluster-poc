"""DFT commands executed by Cockpit's authenticated Unix-user bridge."""
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys

user = pwd.getpwuid(os.getuid()).pw_name
INPUT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,90}\.in")


def run(*args):
    result = subprocess.run(args, capture_output=True,
                            timeout=15, stdin=subprocess.DEVNULL)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace").strip()[-600:]
                           or "Slurm コマンドを実行できませんでした。")
    return result.stdout.decode(errors="replace")


def project_files(pattern):
    return [p.name for p in Path.cwd().glob(pattern) if owned_file(p)]


def status():
    nodes = []
    for row in run("sinfo", "-Nh", "-o", "%N|%T|%C|%m").splitlines():
        name, state, counts, memory = row.split("|")
        used, idle, _, total = map(int, counts.split("/"))
        nodes.append(dict(name=name, state=state, used=used, idle=idle, total=total, memory=memory))
    jobs = []
    for row in run("squeue", "-h", "-u", user, "-o", "%i|%T|%M|%R|%j").splitlines():
        jid, state, elapsed, location, name = row.split("|", 4)
        jobs.append(dict(id=jid, state=state, elapsed=elapsed, location=location, name=name))
    logs = [m[1] for f in project_files("si-*.out") if (m := re.fullmatch(r"si-([0-9]+)\.out", f))]
    inputs = sorted(f for f in project_files("*.in") if INPUT.fullmatch(f))
    return dict(user=user, directory=os.getcwd(), nodes=nodes, jobs=jobs, logs=sorted(logs, key=int, reverse=True)[:50], inputs=inputs)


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
    return run("sbatch", "--parsable", "--job-name=" + name, "--mem=" + str(memory) + "M",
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
    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc))

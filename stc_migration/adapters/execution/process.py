"""Run migration stages in isolated child processes."""

import os
import queue
import signal
import subprocess
import threading
import time

from stc_migration.workspace import PROJECT_ROOT


def run_process(command, log, progress, *, cwd, redact):
    log.parent.mkdir(parents=True, exist_ok=True)
    env = None
    # Workers import the code from the project folder and keep the run's folder as cwd.
    if "-m" in command[:3]:
        module = command[command.index("-m") + 1 :][:1]
        if module and module[0].startswith("stc_migration.interfaces.commands."):
            env = os.environ.copy()
            search_path = env.get("PYTHONPATH")
            env["PYTHONPATH"] = str(PROJECT_ROOT) + (
                os.pathsep + search_path if search_path else ""
            )
            env["STC_MIGRATION_WORKSPACE"] = str(cwd)
    child = subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        start_new_session=True,
    )
    messages = queue.Queue()

    def drain():
        with child.stdout as output:
            for line in output:
                messages.put(line)
        messages.put(None)

    threading.Thread(target=drain, daemon=True).start()
    started = last = time.monotonic()
    # A note after 15 s, then less often: a model load can take hours.
    wait = 15
    try:
        with log.open("a") as stream:
            while True:
                try:
                    line = messages.get(timeout=1)
                except queue.Empty:
                    if time.monotonic() - last >= wait:
                        minutes = int(time.monotonic() - started) // 60
                        took = f"{minutes} min" if minutes else "under a minute"
                        progress(f"Still running ({took} so far); its log: {log}")
                        last = time.monotonic()
                        wait = min(wait * 2, 300)
                    continue
                if line is None:
                    break
                stream.write(redact(line))
                stream.flush()
                if line.startswith(("Browser phase:", "UI step:", "UI instruction")):
                    progress(line.strip())
        return child.wait()
    except KeyboardInterrupt:
        os.killpg(child.pid, signal.SIGINT)
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGTERM)
            child.wait()
        raise

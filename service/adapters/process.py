"""Run migration stages in isolated child processes."""

import os
import queue
import signal
import subprocess
import threading
import time


def run_process(command, log, progress, *, cwd, redact):
    log.parent.mkdir(parents=True, exist_ok=True)
    child = subprocess.Popen(
        command,
        cwd=cwd,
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
    last = time.monotonic()
    try:
        with log.open("a") as stream:
            while True:
                try:
                    line = messages.get(timeout=1)
                except queue.Empty:
                    if time.monotonic() - last >= 15:
                        progress(
                            "Still running; inspect this run from another terminal for current state."
                        )
                        last = time.monotonic()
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

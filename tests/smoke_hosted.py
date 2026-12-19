"""Browser check on an extracted visitor package, including a full Python restart."""

import json
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.request import urlopen

from test_hosted import DSN, reviewers

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def service(port):
    base = f"http://127.0.0.1:{port}"
    env = {key: os.environ[key] for key in ("PATH", "HOME", "TMPDIR", "LANG") if key in os.environ}
    env.update(GTM_DATABASE_URL=DSN, GTM_ORIGIN=base)
    process = subprocess.Popen(
        [sys.executable, "-m", "gtm_lab", "hosted", "serve", "--port", str(port)],
        cwd=ROOT / ".local/hosted",
        env=env,
    )
    try:
        for _ in range(150):
            if process.poll() is not None:
                raise RuntimeError("Hosted service exited early")
            try:
                with urlopen(base + "/login", timeout=2) as r:
                    assert r.status == 200
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("Server did not start")
        yield base
    finally:
        process.terminate()
        process.wait(timeout=10)


def test_browser_restart():
    with reviewers() as (_, _, codes):
        exercise_restart(codes)


def exercise_restart(codes):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with subprocess.Popen(
        ["node", "hosted.test.mjs"],
        cwd=ROOT / "frontend",
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as browser:
        try:
            with service(port) as base:
                print(json.dumps({"base": base, "codes": codes}), file=browser.stdin, flush=True)
                assert browser.stdout.readline().strip() == "restart"
            with service(port):
                out, _ = browser.communicate("ready\n", timeout=60)
                assert browser.returncode == 0 and out.strip() == "passed"
        finally:
            if browser.poll() is None:
                browser.kill()

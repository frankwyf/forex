"""Optional offline Chrome smoke test using only a disposable synthetic database."""

import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chrome", required=True, help="Path to the Chrome executable")
    parser.add_argument("--interactions", action="store_true", help="Also require Node 22+ for DevTools checks")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    with TemporaryDirectory(prefix="forex-browser-") as temp:
        env = dict(os.environ, DJANGO_SETTINGS_MODULE="forex.test_settings",
                   DJANGO_LOAD_ENV_FILE="0", DJANGO_DEMO_MODE="1", DJANGO_DEBUG="True",
                   DJANGO_ALLOWED_HOSTS="localhost,127.0.0.1",
                   DJANGO_SECRET_KEY="synthetic-browser-test-key", FOREX_VERIFY_DIR=temp)
        for command in (["migrate", "--noinput"], ["seed_demo", "--evidence-scenario"]):
            subprocess.run([sys.executable, "manage.py", *command], cwd=root, env=env, check=True)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        server = subprocess.Popen([sys.executable, "manage.py", "runserver",
                                   f"127.0.0.1:{port}", "--noreload"],
                                  cwd=root, env=env, stdout=subprocess.DEVNULL)
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("Synthetic Django server exited")
                try:
                    with urlopen(base + "/visual/recent/", timeout=1):
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("Synthetic Django server did not start")
            for page in ("history", "recent"):
                result = subprocess.run([
                    args.chrome, "--headless", "--disable-gpu", "--disable-background-networking",
                    "--disable-component-update", "--no-first-run", "--no-default-browser-check",
                    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                    f"--user-data-dir={temp}/chrome-{page}", f"--disk-cache-dir={temp}/cache-{page}",
                    "--virtual-time-budget=5000", "--dump-dom", f"{base}/visual/{page}/",
                ], env=env, text=True, capture_output=True, timeout=45, check=True)
                if "<canvas" not in result.stdout or "Synthetic demo data" not in result.stdout:
                    raise RuntimeError(f"{page} chart did not render")
                print(f"{page}: synthetic chart rendered")
            if args.interactions:
                profile = Path(temp) / "chrome-interactions"
                browser = subprocess.Popen([
                    args.chrome, "--headless", "--disable-gpu", "--disable-background-networking",
                    "--disable-component-update", "--no-first-run", "--no-default-browser-check",
                    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                    f"--user-data-dir={profile}", f"--disk-cache-dir={temp}/cache-interactions",
                    "--remote-debugging-port=0", "about:blank",
                ], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    port_file = profile / "DevToolsActivePort"
                    for _ in range(100):
                        if port_file.exists():
                            break
                        if browser.poll() is not None:
                            raise RuntimeError("Chrome exited before starting DevTools")
                        time.sleep(0.1)
                    else:
                        raise RuntimeError("Chrome DevTools did not start")
                    debug_port = port_file.read_text().splitlines()[0]
                    subprocess.run(["node", "scripts/chart_interactions.cjs", debug_port, base],
                                   cwd=root, env=env, check=True, timeout=45)
                finally:
                    browser.terminate()
                    browser.wait(timeout=10)
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()

import ast
import os
import re
import subprocess
import sys
import time
import requests

PYTHON_EXE = sys.executable

print("=== STEP 1: AST & JS Syntax & Zero-Emoji Checks ===")
py_files = ["api/main.py", "api/auth_store.py", "ml/recommender.py", "ml/cinebuddy.py", "ml/taste_profile.py"]
for p in py_files:
    ast.parse(open(p, encoding="utf-8").read(), filename=p)
print("Python AST check: PASSED")

subprocess.run(["node", "--check", "web/app.js"], check=True)
print("JavaScript syntax check: PASSED")

emoji_pattern = re.compile(r"[\U00010000-\U0010ffff]")
all_check_files = py_files + ["README.md", "requirements.txt", "requirements-free.txt", "render.yaml", "web/index.html", "web/app.js"]
for f in all_check_files:
    found = emoji_pattern.findall(open(f, encoding="utf-8").read())
    assert not found, f"Found emojis in {f}: {found}"
print("Zero-emoji check: PASSED")

TEST_PORT = "8012"
TEST_BASE = f"http://127.0.0.1:{TEST_PORT}"

print(f"\n=== STEP 2: Starting fresh Uvicorn on port {TEST_PORT} for E2E Tests ===")
env = os.environ.copy()
env["PRELOAD_MODEL"] = "true"
env["PYTHONUNBUFFERED"] = "1"
env["API_BASE"] = TEST_BASE
log_f = open("scratch/uvicorn_test.log", "w", encoding="utf-8")
proc = subprocess.Popen(
    [PYTHON_EXE, "-m", "uvicorn", "api.main:app", "--host", "127.0.0.1", "--port", TEST_PORT],
    stdout=log_f,
    stderr=subprocess.STDOUT,
    text=True,
    env=env,
)

try:
    ready = False
    for _ in range(60):
        if proc.poll() is not None:
            log_f.flush()
            log_text = open("scratch/uvicorn_test.log", encoding="utf-8", errors="ignore").read()
            raise RuntimeError(f"Uvicorn exited early ({proc.returncode}):\n{log_text}")
        try:
            r = requests.get(f"{TEST_BASE}/health", timeout=2)
            if r.status_code == 200:
                print("Health check:", r.json())
                ready = True
                break
        except Exception:
            time.sleep(1)

    if not ready:
        log_f.flush()
        log_text = open("scratch/uvicorn_test.log", encoding="utf-8", errors="ignore").read()
        raise RuntimeError(f"Uvicorn did not become ready on port {TEST_PORT} within 60s:\n{log_text}")

    for script in [
        "scratch/test_debug_fixes.py",
        "scratch/test_release_and_cinebuddy.py",
        "scratch/test_all_user_personas.py",
    ]:
        print(f"\n>>> Running {script} ...")
        subprocess.run([PYTHON_EXE, script], check=True, env=env)

finally:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()
    log_f.close()

print("\n=== ALL E2E & DEPLOYMENT READINESS CHECKS PASSED! ===")

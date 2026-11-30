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
all_check_files = py_files + ["README.md", "requirements.txt", "Dockerfile", "web/index.html", "web/app.js"]
for f in all_check_files:
    found = emoji_pattern.findall(open(f, encoding="utf-8").read())
    assert not found, f"Found emojis in {f}: {found}"
print("Zero-emoji check: PASSED")

print("\n=== STEP 2: Starting Uvicorn in-process for E2E Tests ===")
proc = subprocess.Popen(
    [PYTHON_EXE, "-m", "uvicorn", "api.main:app", "--host", "127.0.0.1", "--port", "8000"],
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
)

try:
    ready = False
    for _ in range(45):
        if proc.poll() is not None:
            out, _ = proc.communicate()
            raise RuntimeError(f"Uvicorn exited early ({proc.returncode}):\n{out}")
        try:
            r = requests.get("http://127.0.0.1:8000/health", timeout=2)
            if r.status_code == 200:
                print("Health check:", r.json())
                ready = True
                break
        except Exception:
            time.sleep(1)

    if not ready:
        raise RuntimeError("Uvicorn did not become ready on port 8000 within 45s")

    for script in [
        "scratch/test_debug_fixes.py",
        "scratch/test_release_and_cinebuddy.py",
        "scratch/test_all_user_personas.py",
    ]:
        print(f"\n>>> Running {script} ...")
        subprocess.run([PYTHON_EXE, script], check=True)

finally:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()

print("\n=== ALL E2E & DEPLOYMENT READINESS CHECKS PASSED! ===")

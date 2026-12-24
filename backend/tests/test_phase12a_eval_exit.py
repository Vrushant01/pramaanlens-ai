"""Check the real evaluator entry point, including Windows interpreter shutdown."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = "backend/scripts/eval_phase9c.py"


def test_evaluator_success_exit():
    result = subprocess.run([sys.executable, SCRIPT], cwd=ROOT, capture_output=True, text=True, timeout=240)
    assert result.returncode == 0, result.stderr
    assert "EVAL_ALL_PASSED: 12/12 specimens + 2 cross-doc checks verified." in result.stdout


def test_evaluator_failure_exit():
    # Direct one request to a missing specimen. All original checks still run.
    code = """
import runpy
from fastapi.testclient import TestClient
original = TestClient.post
def post(client, url, *args, **kwargs):
    if url == '/api/demo/samples/demo_expired_document/run':
        url = '/api/demo/samples/missing_specimen/run'
    return original(client, url, *args, **kwargs)
TestClient.post = post
runpy.run_path('backend/scripts/eval_phase9c.py', run_name='__main__')
"""
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=240)
    assert result.returncode == 1, result.stderr
    assert "EVAL_FAILURES: Specimen 'demo_expired_document' failed with HTTP" in result.stderr
    assert "EVAL_ALL_PASSED" not in result.stdout
    assert "CrossDoc Match: CONSISTENT" in result.stdout
    assert "CrossDoc Inconsistent: INCONSISTENT" in result.stdout

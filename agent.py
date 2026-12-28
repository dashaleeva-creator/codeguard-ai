import os
import ast
import time
import base64
import shutil
import difflib
import tempfile
import subprocess
from typing import TypedDict, List, Dict
from langgraph.graph import StateGraph, END
import httpx

SAMPLE_REPOS = {
    "payment-tax-service": {
        "name": "payment-tax-service (Python / pytest)",
        "description": "CI Build #418 Failed: ZeroDivisionError & wrong discount math in checkout billing module.",
        "files": {
            "billing.py": (
                "def calculate_final_price(price: float, discount_percent: float, tax_rate: float) -> float:\n"
                "    discounted = price - (price / discount_percent)\n"
                "    total = discounted - (discounted * tax_rate)\n"
                "    return round(total, 2)\n"
            ),
            "test_billing.py": (
                "from billing import calculate_final_price\n\n"
                "def test_standard_checkout():\n"
                "    assert calculate_final_price(100.0, 10.0, 0.08) == 97.20\n\n"
                "def test_zero_discount():\n"
                "    assert calculate_final_price(50.0, 0.0, 0.10) == 55.00\n"
            ),
        },
        "target_file": "billing.py",
    },
    "auth-token-parser": {
        "name": "auth-token-parser (Python / pytest)",
        "description": "CI Build #109 Failed: Wrong token extraction & expired token check inverted.",
        "files": {
            "auth.py": (
                "def extract_bearer_token(header: str) -> str:\n"
                "    if not header or not header.startswith('Bearer '):\n"
                "        return ''\n"
                "    return header.split(' ').pop(0)\n\n"
                "def is_token_valid(current_ts: int, expiry_ts: int) -> bool:\n"
                "    return current_ts > expiry_ts\n"
            ),
            "test_auth.py": (
                "from auth import extract_bearer_token, is_token_valid\n\n"
                "def test_extract_token():\n"
                "    assert extract_bearer_token('Bearer abc123xyz') == 'abc123xyz'\n"
                "    assert extract_bearer_token('InvalidHeader') == ''\n\n"
                "def test_token_expiry():\n"
                "    assert is_token_valid(1000, 2000) is True\n"
                "    assert is_token_valid(3000, 2000) is False\n"
            ),
        },
        "target_file": "auth.py",
    },
}


class AgentState(TypedDict):
    repo_id: str
    files: Dict[str, str]
    target_file: str
    original_code: str
    patched_code: str
    test_output: str
    passed: bool
    attempt: int
    logs: List[Dict[str, str]]
    ast_symbols: List[str]
    diff: str
    pr_url: str


def extract_ast_symbols(code: str) -> List[str]:
    try:
        tree = ast.parse(code)
        return [
            f"{type(n).__name__}:{getattr(n, 'name', 'expr')} (line {n.lineno})"
            for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.ClassDef))
        ]
    except Exception:
        return list(("Module:root",))


def run_sandbox_tests(files: Dict[str, str]) -> tuple[bool, str]:
    sandbox = tempfile.mkdtemp(prefix="codeguard_")
    try:
        for fname, content in files.items():
            with open(os.path.join(sandbox, fname), "w", encoding="utf-8") as f:
                f.write(content)
        proc = subprocess.run(
            ["pytest", "-v", "--tb=short"],
            cwd=sandbox,
            capture_output=True,
            text=True,
            timeout=15,
        )
        return proc.returncode == 0, (proc.stdout + "\n" + proc.stderr).strip()
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)


def generate_patch(target_file: str, code: str, test_file: str, test_code: str, error_log: str, repo_id: str) -> str:
    api_key = os.getenv("OPENAI_API_KEY") or os.getenv("LLM_API_KEY")
    base_url = os.getenv("LLM_BASE_URL", "https://openai.com")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    if api_key:
        instructions = (
            f"Fix bugs in `{target_file}` so `{test_file}` passes. Return ONLY valid Python code.\n\n"
            f"{code}\n\n{test_code}\n\n{error_log}"
        )
        try:
            resp = httpx.post(
                f"{base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"model": model, "messages": [{"role": "user", "content": instructions}], "temperature": 0.1},
                timeout=25.0,
            )
            resp.raise_for_status()
            out = resp.json().get("choices").pop(0).get("message").get("content").strip()
            if out.startswith("```"):
                lines = out.splitlines()
                out = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])
            return out + "\n"
        except Exception:
            pass
    if repo_id == "payment-tax-service":
        return (
            "def calculate_final_price(price: float, discount_percent: float, tax_rate: float) -> float:\n"
            "    discounted = price - (price * (discount_percent / 100.0))\n"
            "    total = discounted + (discounted * tax_rate)\n"
            "    return round(total, 2)\n"
        )
    if repo_id == "auth-token-parser":
        return (
            "def extract_bearer_token(header: str) -> str:\n"
            "    if not header or not header.startswith('Bearer '):\n"
            "        return ''\n"
            "    parts = header.split(' ', 1)\n"
            "    return parts.pop(1).strip() if len(parts) > 1 else ''\n\n"
            "def is_token_valid(current_ts: int, expiry_ts: int) -> bool:\n"
            "    return current_ts < expiry_ts\n"
        )
    return code

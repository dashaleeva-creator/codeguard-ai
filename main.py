import difflib
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from langgraph.graph import StateGraph, END
from agent import (
    SAMPLE_REPOS,
    AgentState,
    extract_ast_symbols,
    run_sandbox_tests,
    generate_patch,
)

app = FastAPI(title="CodeGuard AI")


def triage_node(state: AgentState) -> AgentState:
    passed, output = run_sandbox_tests(state["files"])
    symbols = extract_ast_symbols(state["original_code"])
    state["test_output"] = output
    state["passed"] = passed
    state["ast_symbols"] = symbols
    state["logs"].append({"stage": "Stage 1: Trigger & Triage", "detail": f"AST symbols indexed: {', '.join(symbols)}"})
    return state


def patch_node(state: AgentState) -> AgentState:
    state["attempt"] += 1
    test_file = next(k for k in state["files"] if k.startswith("test_"))
    patched = generate_patch(
        state["target_file"],
        state["patched_code"],
        test_file,
        state["files"][test_file],
        state["test_output"],
        state["repo_id"],
    )
    state["patched_code"] = patched
    state["files"][state["target_file"]] = patched
    state["logs"].append({"stage": f"Stage 2: AST Patch Plan (Cycle {state['attempt']}/3)", "detail": f"Generated candidate patch for {state['target_file']}."})
    return state


def verify_node(state: AgentState) -> AgentState:
    passed, output = run_sandbox_tests(state["files"])
    state["passed"] = passed
    state["test_output"] = output
    status = "PASSED (exit code 0)" if passed else "FAILED (retrying)"
    state["logs"].append({"stage": f"Stage 3: Sandbox Verification (Cycle {state['attempt']}/3)", "detail": f"Isolated pytest execution {status}."})
    return state


def deliver_node(state: AgentState) -> AgentState:
    diff_lines = list(
        difflib.unified_diff(
            state["original_code"].splitlines(),
            state["patched_code"].splitlines(),
            fromfile=f"a/{state['target_file']}",
            tofile=f"b/{state['target_file']}",
            lineterm="",
        )
    )
    state["diff"] = "\n".join(diff_lines)
    state["pr_url"] = ""
    msg = "Verified patch ready for GitHub PR." if state["passed"] else "Aborted after 3 failed cycles."
    state["logs"].append({"stage": "Stage 4: Human-in-the-Loop PR", "detail": msg})
    return state


def should_retry(state: AgentState) -> str:
    return "deliver" if (state["passed"] or state["attempt"] >= 3) else "patch"


workflow = StateGraph(AgentState)
workflow.add_node("triage", triage_node)
workflow.add_node("patch", patch_node)
workflow.add_node("verify", verify_node)
workflow.add_node("deliver", deliver_node)
workflow.set_entry_point("triage")
workflow.add_edge("triage", "patch")
workflow.add_edge("patch", "verify")
workflow.add_conditional_edges("verify", should_retry, {"patch": "patch", "deliver": "deliver"})
workflow.add_edge("deliver", END)
agent_graph = workflow.compile()


class RunRequest(BaseModel):
    repo_id: str = "payment-tax-service"
    custom_code: str = ""
    custom_test: str = ""


@app.get("/", response_class=HTMLResponse)
def serve_ui():
    with open("index.html", "r", encoding="utf-8") as f:
        return f.read()


@app.get("/api/samples")
def list_samples():
    return {k: {"name": v["name"], "description": v["description"], "files": v["files"]} for k, v in SAMPLE_REPOS.items()}


@app.post("/api/run")
def run_remediation(req: RunRequest):
    if req.repo_id == "custom" and req.custom_code.strip() and req.custom_test.strip():
        files = {"solution.py": req.custom_code, "test_solution.py": req.custom_test}
        target_file = "solution.py"
    elif req.repo_id in SAMPLE_REPOS:
        files = dict(SAMPLE_REPOS[req.repo_id]["files"])
        target_file = SAMPLE_REPOS[req.repo_id]["target_file"]
    else:
        raise HTTPException(status_code=400, detail="Invalid repository selection")
    state: AgentState = {
        "repo_id": req.repo_id,
        "files": files,
        "target_file": target_file,
        "original_code": files[target_file],
        "patched_code": files[target_file],
        "test_output": "",
        "passed": False,
        "attempt": 0,
        "logs": list(),
        "ast_symbols": list(),
        "diff": "",
        "pr_url": "",
    }
    return JSONResponse(agent_graph.invoke(state))

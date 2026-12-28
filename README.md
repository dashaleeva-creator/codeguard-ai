CodeGuard AI

Autonomous CI/CD Pull-Request Remediation & Sandbox Verification Agent
Built for HackTheFuture Hackathon — BuildX (Round 2)
CodeGuard AI turns failing CI builds and broken code into test-verified Pull Requests. Instead of offering passive chat snippets, it executes an autonomous Plan → Patch → Verify → Deliver loop inside an isolated sandbox before opening reviewable GitHub Pull Requests.
• Live Demo: [Paste your Hugging Face Space URL here]
• Track: Agentic AI Engineering & Full Stack Development
• Author: Aleeva Dash

How It Works (4-Stage Closed-Loop Workflow)

1. Stage 1 — Trigger & Triage: Runs baseline pytest execution on the failing build, captures stack traces, and indexes Python Abstract Syntax Tree (AST) function/class symbols.
2. Stage 2 — AST-Guided Patch Plan: Feeds failing code, unit tests, and stderr diagnostics into a cyclic LangGraph state machine to generate a targeted patch.
3. Stage 3 — Isolated Sandbox Verification: Applies the candidate patch inside an isolated temporary sandbox (subprocess with strict execution timeouts) and re-runs pytest. If tests fail, the agent reflects on the error output and retries up to 3 cycles.
4. Stage 4 — Human-in-the-Loop PR Delivery: Only when tests exit with code 0 does CodeGuard AI generate a unified diff and create a reviewable GitHub Pull Request (or abort PR creation if verification fails).

Tech Stack

• Agent Orchestration: Python 3.11, LangGraph (stateful cyclic retry graph), AST module
• Backend & Sandbox Runner: FastAPI, Uvicorn, pytest, isolated tempfile + subprocess execution
• Frontend Control Plane: HTML5, Tailwind CSS, Vanilla JavaScript (live stage traces, unified diff viewer, and test log output)
• Deployment & Integration: Docker, Hugging Face Spaces, GitHub REST API

Project Structure

Show Code
Download diagram SVG

Run Locally or via Docker


Option 1: Docker

bash
docker build -t codeguard-ai .
docker run -p 7860:7860 codeguard-ai
Use code with caution.
Open http://localhost:7860 in your browser.

Option 2: Python Virtual Environment

bash
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 7860
Use code with caution.

Optional Environment Variables

CodeGuard AI includes built-in deterministic fallback patches so the live demo runs reliably out of the box, and supports live LLM & GitHub PR integrations when configured:
• OPENAI_API_KEY (or LLM_API_KEY + LLM_BASE_URL + LLM_MODEL) — Enables live LLM patch generation
• GITHUB_TOKEN & GITHUB_DEMO_REPO (owner/repo) — Enables automatic branch creation, file commits, and Pull Request opening on GitHub

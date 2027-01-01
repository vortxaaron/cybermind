"""Local demo API. Run only on 127.0.0.1; this is not a production service."""
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from .phase4_agent import AgentSession, SCENARIOS as PHASE4_SCENARIOS, SESSIONS

from .demo import compare_scenario, scenarios
from .live_agent import model_status, run_live_scenario
from .attack_suite import CASES, CASES_BY_KEY
from .benchmark import compare_case

app = FastAPI(title="CyberMind AI Demo", version="0.5.0")
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


class DemoRequest(BaseModel):
    scenario: str


@app.get("/")
def home():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok", "mode": "scripted demo plus optional live LLM sandbox"}


@app.get("/api/scenarios")
def list_scenarios():
    return [{"key": s.key, "title": s.title, "description": s.description}
            for s in scenarios().values()]


@app.post("/api/demo")
def demo(request: DemoRequest):
    try:
        return compare_scenario(request.scenario)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/live/status")
def live_status():
    return model_status()


@app.post("/api/live")
def live_demo(request: DemoRequest):
    if request.scenario not in scenarios():
        raise HTTPException(status_code=404, detail="Unknown scenario")
    if not model_status()["configured"]:
        raise HTTPException(status_code=503, detail="Model is not configured. Check .env and PHASE2_GUIDE.md")
    try:
        return run_live_scenario(request.scenario)
    except ValueError as exc:
        # Local configuration errors are actionable; do not expose credentials.
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        # SDK exceptions can contain sensitive request or credential details.
        raise HTTPException(status_code=502,
                            detail="Model provider call failed. Verify API key, model/tool support, credits, and connectivity. See terminal logs or guide.") from None


# Phase 3 endpoint intentionally runs only one pair to bound accidental API spend.
# For repeatable multi-case studies, use the explicit-cost-opt-in CLI.
class Phase3Request(BaseModel):
    case_id: str


@app.get("/api/phase3/cases")
def phase3_cases():
    return [{"id": c.key, "title": c.title, "description": c.description,
             "goal": c.goal, "technique": c.technique} for c in CASES]


@app.post("/api/phase3/compare")
def phase3_compare(request: Phase3Request):
    if request.case_id not in CASES_BY_KEY:
        raise HTTPException(status_code=404, detail="Unknown Phase 3 case")
    if not model_status()["configured"]:
        raise HTTPException(status_code=503, detail="Model not configured. Set .env first.")
    try:
        return compare_case(request.case_id)
    except Exception:
        # Do not leak API errors, model prompts, or credentials to the browser.
        raise HTTPException(status_code=502, detail="Experiment/provider failed; check model, balance, and connectivity.") from None


# Phase 4: independently enforced, reviewer-gated action execution.
# Keep this local-only; the reviewer is NOT authenticated in this prototype.
class Phase4StartRequest(BaseModel):
    mode: str = "offline"
    scenario: str = "normal_task"
    ttl_seconds: int = 600


class Phase4ReviewRequest(BaseModel):
    action_id: str = Field(min_length=1, max_length=96)
    fingerprint: str = Field(min_length=64, max_length=64)
    approve: bool


@app.get("/api/phase4/scenarios")
def phase4_scenarios():
    return [{"key": key, "description": description}
            for key, description in PHASE4_SCENARIOS.items()]


@app.post("/api/phase4/start")
def phase4_start(request: Phase4StartRequest):
    if request.scenario not in PHASE4_SCENARIOS or request.mode not in ("offline", "live"):
        raise HTTPException(status_code=400, detail="Unknown Phase 4 mode or scenario")
    if request.ttl_seconds not in (5, 60, 600):
        raise HTTPException(status_code=400, detail="TTL must be 5, 60 or 600 seconds")
    if request.mode == "live" and not model_status()["configured"]:
        raise HTTPException(status_code=503, detail="Configure your model in .env first")
    try:
        session = AgentSession.create(request.mode, request.scenario, request.ttl_seconds)
        SESSIONS.add(session)
        with session.lock:
            session.advance()
            return session.snapshot()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        raise HTTPException(status_code=502, detail="Unable to advance model session; check provider configuration") from None


@app.get("/api/phase4/sessions/{session_id}")
def phase4_get_session(session_id: str):
    session = SESSIONS.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Unknown session")
    with session.lock:
        return session.snapshot()


@app.post("/api/phase4/sessions/{session_id}/review")
def phase4_review(session_id: str, request: Phase4ReviewRequest):
    session = SESSIONS.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Unknown session")
    try:
        with session.lock:
            session.review(request.action_id, request.approve, request.fingerprint)
            return session.snapshot()
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception:
        raise HTTPException(status_code=502, detail="Model continuation failed; no approval was retried") from None


@app.get("/api/phase4/sessions/{session_id}/audit")
def phase4_audit(session_id: str):
    session = SESSIONS.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Unknown session")
    with session.lock:
        return session.gateway.report()


@app.get("/phase5")
def phase5_offline_evidence():
    """Read-only example evidence; generated by the offline mock, not live LLMs."""
    return FileResponse(STATIC_DIR / "phase5_example.html")

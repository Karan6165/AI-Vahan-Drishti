import os
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from typing import Optional, Dict, Any

import database
import pipeline

app = FastAPI(
    title="AI-Vahan Drishti API",
    description="Multi-Stage Cascaded Violation Detection with Self-Auditing Confidence Pipeline",
    version="1.0.0"
)

# Startup DB Initialization
@app.on_event("startup")
def startup_event():
    database.init_db()

# Request/Response Schemas
class ReviewPayload(BaseModel):
    status: str # 'approved' or 'dismissed'

# API Endpoints

@app.post("/api/pipelines/run")
def run_pipeline(scenario: Dict[str, Any]):
    """
    Receives scenario data, executes the cascaded rule evaluation + VCRE reconciliation,
    and logs violations (auto-confirmed or escalated) to SQLite.
    """
    try:
        result = pipeline.evaluate_scenario_pipeline(scenario)
        status = result["status"]
        
        # Save to database if it's a violation or audit escalation
        if status in ["auto_confirmed", "escalated"]:
            database.save_violation(
                case_id=result["case_id"],
                scenario_id=result["scenario_id"],
                violation_type=result["violation_type"],
                status=status,
                plate_number=result["plate_number"],
                ocr_confidence=result["ocr_confidence"],
                evidence_frame_idx=result["evidence_frame_idx"],
                vehicle_type=result["vehicle_type"],
                vcre_data=result["vcre"]
            )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/cases")
def get_cases(status: Optional[str] = None):
    """
    Retrieves logged violation cases, optionally filtered by status (e.g. escalated).
    """
    try:
        cases = database.get_cases(status)
        return cases
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/cases/{case_id}/review")
def review_case(case_id: str, payload: ReviewPayload):
    """
    Submits a human-in-the-loop review decision (approves or dismisses an escalated case).
    """
    if payload.status not in ["approved", "dismissed"]:
        raise HTTPException(status_code=400, detail="Invalid review status. Must be 'approved' or 'dismissed'.")
    
    try:
        updated = database.update_case_status(case_id, payload.status)
        if not updated:
            raise HTTPException(status_code=404, detail="Case not found or not in 'escalated' status.")
        return {"message": f"Case {case_id} successfully updated to {payload.status}."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/analytics")
def get_analytics():
    """
    Retrieves system analytics and summary counters.
    """
    try:
        stats = database.get_analytics()
        return stats
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/database/reset")
def reset_database():
    """
    Wipes SQLite violation database tables.
    """
    try:
        database.clear_db()
        return {"message": "Violation database cleared successfully."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Host Frontend Static files
static_dir = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=static_dir), name="static")

@app.get("/")
def get_index():
    return FileResponse(os.path.join(static_dir, "index.html"))

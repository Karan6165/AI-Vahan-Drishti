import sqlite3
import os
import json
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "vahan_drishti.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Create cases table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS cases (
        id TEXT PRIMARY KEY,
        scenario_id TEXT NOT NULL,
        timestamp TEXT NOT NULL,
        violation_type TEXT NOT NULL,
        status TEXT NOT NULL, -- 'auto_confirmed', 'escalated', 'approved', 'dismissed'
        plate_number TEXT,
        ocr_confidence REAL,
        evidence_frame_idx INTEGER NOT NULL,
        vehicle_type TEXT NOT NULL
    )
    """)
    
    # Create VCRE audit log table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS vcre_audits (
        case_id TEXT PRIMARY KEY,
        detector_confidence REAL NOT NULL,
        rule_score REAL NOT NULL,
        temporal_score REAL NOT NULL,
        explanation TEXT NOT NULL,
        FOREIGN KEY (case_id) REFERENCES cases (id) ON DELETE CASCADE
    )
    """)
    
    conn.commit()
    conn.close()

def save_violation(case_id, scenario_id, violation_type, status, plate_number, ocr_confidence, evidence_frame_idx, vehicle_type, vcre_data):
    """
    Saves a violation case and its corresponding VCRE audit logs.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    timestamp = datetime.now().isoformat()
    try:
        cursor.execute("""
        INSERT INTO cases (id, scenario_id, timestamp, violation_type, status, plate_number, ocr_confidence, evidence_frame_idx, vehicle_type)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (case_id, scenario_id, timestamp, violation_type, status, plate_number, ocr_confidence, evidence_frame_idx, vehicle_type))
        
        cursor.execute("""
        INSERT INTO vcre_audits (case_id, detector_confidence, rule_score, temporal_score, explanation)
        VALUES (?, ?, ?, ?, ?)
        """, (case_id, vcre_data["detector_confidence"], vcre_data["rule_score"], vcre_data["temporal_score"], vcre_data["explanation"]))
        
        conn.commit()
    except sqlite3.IntegrityError:
        # Case already exists, update status or ignore
        pass
    finally:
        conn.close()

def get_cases(status=None):
    """
    Fetches all cases, optionally filtering by status (e.g. escalated cases).
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    
    query = """
    SELECT c.*, a.detector_confidence, a.rule_score, a.temporal_score, a.explanation
    FROM cases c
    JOIN vcre_audits a ON c.id = a.case_id
    """
    params = []
    
    if status:
        query += " WHERE c.status = ?"
        params.append(status)
        
    query += " ORDER BY c.timestamp DESC"
    
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    
    return [dict(row) for row in rows]

def update_case_status(case_id, new_status):
    """
    Updates the status of an escalated case (e.g. approved or dismissed).
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE cases SET status = ? WHERE id = ? AND status = 'escalated'", (new_status, case_id))
    conn.commit()
    rows_affected = cursor.rowcount
    conn.close()
    return rows_affected > 0

def get_analytics():
    """
    Calculates metrics: Total Violations, False-Fine Rate, Latency simulation, and categories.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Violation counts by type
    cursor.execute("SELECT violation_type, COUNT(*) as count FROM cases GROUP BY violation_type")
    by_type = {row["violation_type"]: row["count"] for row in cursor.fetchall()}
    
    # 2. Total Cases by Status
    cursor.execute("SELECT status, COUNT(*) as count FROM cases GROUP BY status")
    by_status = {row["status"]: row["count"] for row in cursor.fetchall()}
    
    conn.close()
    
    # Calculate False-Fine Rate (FFR)
    # FFR is defined as the proportion of auto-confirmed or approved cases that were escalated and dismissed.
    # To demonstrate VCRE's impact, we will show a comparisons chart:
    # "Without VCRE": If we auto-confirmed everything where detector confidence was > 0.5.
    # "With VCRE": Actual confirmed and approved cases vs. dismissed ones.
    
    total_processed = sum(by_status.values())
    escalated = by_status.get("escalated", 0)
    approved = by_status.get("approved", 0)
    dismissed = by_status.get("dismissed", 0)
    auto_confirmed = by_status.get("auto_confirmed", 0)
    
    return {
        "by_type": by_type,
        "by_status": by_status,
        "summary": {
            "total_violations": auto_confirmed + approved,
            "total_escalated": escalated,
            "total_dismissed": dismissed,
            "total_processed": total_processed
        }
    }

def clear_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM cases")
    cursor.execute("DELETE FROM vcre_audits")
    conn.commit()
    conn.close()

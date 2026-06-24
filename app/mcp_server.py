import os
import json
import datetime
from zoneinfo import ZoneInfo
from mcp.server.fastmcp import FastMCP

# Create the FastMCP server
mcp = FastMCP("elder-care-tools")

# Determine path for the persistent care data file
DATA_FILE = os.path.join(os.path.dirname(__file__), "elder_care_data.json")

def _load_data() -> dict:
    """Helper to load or initialize care data."""
    if not os.path.exists(DATA_FILE):
        default_data = {
            "medications": [
                {"name": "Lisinopril", "dosage": "10mg", "frequency": "Once daily in the morning", "purpose": "Blood pressure"},
                {"name": "Metformin", "dosage": "500mg", "frequency": "Twice daily with meals", "purpose": "Diabetes"}
            ],
            "appointments": [
                {"doctor": "Dr. Sarah Jenkins", "specialty": "Cardiologist", "time": "2026-07-15 10:00 AM", "details": "Routine heart checkup"},
                {"doctor": "Dr. Alan Smith", "specialty": "Ophthalmologist", "time": "2026-08-01 02:30 PM", "details": "Annual eye exam"}
            ],
            "check_ins": []
        }
        with open(DATA_FILE, "w") as f:
            json.dump(default_data, f, indent=2)
    try:
        with open(DATA_FILE, "r") as f:
            return json.load(f)
    except Exception:
        # Fallback in case of corruption
        return {"medications": [], "appointments": [], "check_ins": []}

def _save_data(data: dict) -> None:
    """Helper to save care data."""
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=2)

@mcp.tool()
def get_medications() -> str:
    """Retrieve the list of active medications, doses, and schedules for the patient.
    
    Returns:
        A formatted JSON string of medications.
    """
    data = _load_data()
    return json.dumps(data["medications"], indent=2)

@mcp.tool()
def update_medication(name: str, dosage: str, frequency: str, purpose: str = "") -> str:
    """Add or modify a medication in the patient's record.
    
    Args:
        name: The name of the medication.
        dosage: The dosage amount (e.g. '10mg', '1 tablet').
        frequency: How often it should be taken (e.g. 'Once daily').
        purpose: What the medication is for (e.g. 'Blood pressure').
        
    Returns:
        A success message with the updated medication info.
    """
    data = _load_data()
    # Remove existing medication with same name to overwrite it
    data["medications"] = [m for m in data["medications"] if m["name"].lower() != name.lower()]
    new_med = {"name": name, "dosage": dosage, "frequency": frequency, "purpose": purpose}
    data["medications"].append(new_med)
    _save_data(data)
    return f"Successfully updated medication: {name} ({dosage}), {frequency}."

@mcp.tool()
def get_appointments() -> str:
    """Retrieve the list of upcoming doctor visits, times, and details.
    
    Returns:
        A formatted JSON string of appointments.
    """
    data = _load_data()
    return json.dumps(data["appointments"], indent=2)

@mcp.tool()
def add_appointment(doctor: str, specialty: str, time: str, details: str = "") -> str:
    """Schedule a new doctor visit or medical appointment.
    
    Args:
        doctor: Name of the doctor.
        specialty: Specialty of the doctor (e.g. 'Cardiologist').
        time: Date and time of the appointment (e.g. '2026-07-15 10:00 AM').
        details: Extra details about the visit.
        
    Returns:
        A success message with the scheduled appointment info.
    """
    data = _load_data()
    new_app = {"doctor": doctor, "specialty": specialty, "time": time, "details": details}
    data["appointments"].append(new_app)
    _save_data(data)
    return f"Successfully scheduled appointment with {doctor} ({specialty}) at {time}."

@mcp.tool()
def log_check_in_data(pain_level: int, mood: str, notes: str = "") -> str:
    """Log the patient's daily physical and mental check-in indicators.
    
    Args:
        pain_level: Current pain level (1-10, where 1 is none and 10 is severe).
        mood: Current emotional state (e.g. 'Happy', 'Anxious', 'Tired').
        notes: Caregiver or patient observations.
        
    Returns:
        Confirmation message.
    """
    data = _load_data()
    new_check = {
        "timestamp": datetime.datetime.now(ZoneInfo("UTC")).isoformat(),
        "pain_level": pain_level,
        "mood": mood,
        "notes": notes
    }
    data["check_ins"].append(new_check)
    _save_data(data)
    return f"Successfully logged daily check-in. Pain level: {pain_level}/10, Mood: {mood}."

if __name__ == "__main__":
    mcp.run()

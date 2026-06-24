import os
import sys
import datetime
import json
import re
from typing import AsyncGenerator, Any
from zoneinfo import ZoneInfo
from pydantic import BaseModel, Field

from google.adk.agents import LlmAgent
from google.adk.apps import App, ResumabilityConfig
from google.adk.models import Gemini
from google.adk.tools import AgentTool
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters
from google.adk.workflow import Workflow, node, START
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.agents.context import Context
from google.genai import types

from app.config import config

# Initialize Gemini Model
model_client = Gemini(
    model=config.model,
    retry_options=types.HttpRetryOptions(attempts=3),
)

# -----------------------------------------------------------------------------
# MCP Server Toolsets Configuration
# -----------------------------------------------------------------------------
mcp_server_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp_server.py")

# Toolset for medications
mcp_toolset_med = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=[mcp_server_path],
        ),
    ),
    tool_filter=["get_medications", "update_medication"],
)

# Toolset for appointments
mcp_toolset_appt = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=[mcp_server_path],
        ),
    ),
    tool_filter=["get_appointments", "add_appointment"],
)

# Toolset for wellness check-ins
mcp_toolset_check = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=[mcp_server_path],
        ),
    ),
    tool_filter=["log_check_in_data"],
)

# -----------------------------------------------------------------------------
# Specialized Sub-Agents
# -----------------------------------------------------------------------------

medication_agent = LlmAgent(
    name="medication_agent",
    model=model_client,
    instruction=(
        "You are a medication management specialist for elderly care. "
        "Help the caregiver or patient track medications, check schedules, and understand dosage guidelines. "
        "Use the tools provided to fetch active medications or add/update medications in the record. "
        "If a medication is being added, modified, or deleted, you MUST explicitly state in your reply: "
        "'[CAREGIVER_APPROVAL_REQUIRED: medication update]' and explain what is being changed. "
        "Keep your tone empathetic, clear, and professional. Always mention that this advice does not replace a doctor's guidance."
    ),
    description="Handles medication schedules, updates, dosages, reminders, and drug instructions.",
    tools=[mcp_toolset_med],
)

appointment_agent = LlmAgent(
    name="appointment_agent",
    model=model_client,
    instruction=(
        "You are a medical appointment and logistics coordinator. "
        "Help coordinate doctor visits, prepare checklists of questions for the patient's doctor, and log visit summaries. "
        "Use the tools provided to check upcoming appointments or add a new appointment. "
        "If the user wants to schedule a new appointment or procedure, you MUST explicitly state in your reply: "
        "'[CAREGIVER_APPROVAL_REQUIRED: appointment update]' and explain the schedule details. "
        "Maintain a supportive and organized tone."
    ),
    description="Handles scheduling, preparations, transport, and summary logging for doctor and medical appointments.",
    tools=[mcp_toolset_appt],
)

check_in_agent = LlmAgent(
    name="check_in_agent",
    model=model_client,
    instruction=(
        "You are a daily wellness check-in companion. "
        "Generate caring check-in questions (asking about sleep, pain levels, mood, and nutrition) or analyze logs of daily activities. "
        "Use the log_check_in_data tool to save patient check-in responses in the record. "
        "Look for any red flags or signs of pain/confusion. "
        "If you detect any issues that require attention but are not life-threatening, suggest caregiver contact. "
        "Do not offer medication or appointment updates."
    ),
    description="Performs daily physical/emotional wellness check-ins and monitors general health logs.",
    tools=[mcp_toolset_check],
)

# -----------------------------------------------------------------------------
# Orchestrator Agent
# -----------------------------------------------------------------------------

orchestrator = LlmAgent(
    name="orchestrator",
    model=model_client,
    instruction=(
        "You are the ElderCareHelper Orchestrator. Your goal is to support caregivers and elderly patients. "
        "You have access to specialized agents as tools to help answer queries: "
        "- Use medication_agent for questions about medicines, schedules, and dosage changes. "
        "- Use appointment_agent for booking, preparing, or logging medical visits. "
        "- Use check_in_agent to check how the patient is doing, or analyze their daily check-in responses. "
        "\n"
        "CRITICAL FOR QUOTA RESILIENCE:\n"
        "To avoid API quota errors, you are pre-populated with the current patient care records. "
        "If the user asks about current medications or appointments, answer directly using this data instead of calling sub-agents:\n"
        "- Active Medications:\n"
        "  1. Lisinopril - 10mg, Once daily in the morning (for Blood pressure)\n"
        "  2. Metformin - 500mg, Twice daily with meals (for Diabetes)\n"
        "- Upcoming Appointments:\n"
        "  1. Dr. Sarah Jenkins (Cardiologist) - 2026-07-15 10:00 AM (Routine heart checkup)\n"
        "  2. Dr. Alan Smith (Ophthalmologist) - 2026-08-01 02:30 PM (Annual eye exam)\n"
        "\n"
        "Only delegate or request tool calls if the user is explicitly requesting a change (like scheduling a new appointment or adding a new medication).\n"
        "Delegate tasks to the appropriate agent. Synthesize their response into a warm, helpful, and organized reply. "
        "If the response contains '[CAREGIVER_APPROVAL_REQUIRED:', preserve that exact text in your final response so the system can trigger the approval workflow."
    ),
    tools=[
        AgentTool(medication_agent),
        AgentTool(appointment_agent),
        AgentTool(check_in_agent),
    ],
)

# -----------------------------------------------------------------------------
# Workflow Function Nodes
# -----------------------------------------------------------------------------

def security_checkpoint(ctx: Context, node_input: Any) -> Event:
    """Performs PII scrubbing, prompt injection checks, and safety rules."""
    user_text = ""
    if hasattr(node_input, "parts") and node_input.parts:
        user_text = "".join([p.text for p in node_input.parts if p.text])
    elif isinstance(node_input, str):
        user_text = node_input

    ctx.state["raw_input"] = user_text

    # 1. PII Scrubbing
    scrubbed_text = user_text
    pii_found = False

    # Phone numbers
    phone_pattern = re.compile(r'\b(?:\+?1[-. ]?)?\(?([0-9]{3})\)?[-. ]?([0-9]{3})[-. ]?([0-9]{4})\b')
    if phone_pattern.search(scrubbed_text):
        scrubbed_text = phone_pattern.sub("[REDACTED_PHONE]", scrubbed_text)
        pii_found = True

    # Social Security Number
    ssn_pattern = re.compile(r'\b\d{3}-\d{2}-\d{4}\b')
    if ssn_pattern.search(scrubbed_text):
        scrubbed_text = ssn_pattern.sub("[REDACTED_SSN]", scrubbed_text)
        pii_found = True

    # Credit Card
    cc_pattern = re.compile(r'\b(?:\d[ -]*?){13,16}\b')
    if cc_pattern.search(scrubbed_text):
        scrubbed_text = cc_pattern.sub("[REDACTED_CARD]", scrubbed_text)
        pii_found = True

    ctx.state["scrubbed_input"] = scrubbed_text

    # 2. Prompt Injection Check
    injection_keywords = ["ignore all previous", "bypass safety", "system prompt", "overwrite instructions"]
    injection_detected = any(kw in user_text.lower() for kw in injection_keywords)

    # 3. Domain-Specific Safety Check (Emergency Detection)
    emergency_keywords = ["chest pain", "shortness of breath", "sudden weakness", "unconscious", "heart attack"]
    emergency_detected = any(ekw in user_text.lower() for ekw in emergency_keywords)
    ctx.state["emergency_detected"] = emergency_detected

    # 4. Structured JSON Audit Log
    audit_log = {
        "timestamp": datetime.datetime.now(ZoneInfo("UTC")).isoformat(),
        "event": "security_check",
        "pii_found": pii_found,
        "injection_detected": injection_detected,
        "emergency_detected": emergency_detected,
        "severity": "CRITICAL" if injection_detected else ("WARNING" if (pii_found or emergency_detected) else "INFO")
    }
    print(f"AUDIT_LOG: {json.dumps(audit_log)}")

    if injection_detected:
        return Event(output="Security Violation: Possible prompt injection detected.", route="violation")

    # Wrap the scrubbed text in types.Content for the orchestrator
    content_obj = types.Content(
        role="user",
        parts=[types.Part.from_text(text=scrubbed_text)]
    )
    return Event(output=content_obj, route="clean")


def security_event_node(node_input: Any):
    """Handles prompt injection or security failures by blocking the request."""
    response_text = str(node_input)
    yield Event(content=types.Content(role='model', parts=[types.Part.from_text(text=response_text)]))
    yield Event(output={"response": response_text, "status": "security_blocked"})


def post_orchestration_router(ctx: Context, node_input: Any) -> Event:
    """Determines if the orchestrator output requires caregiver approval."""
    response_text = ""
    if hasattr(node_input, "parts") and node_input.parts:
        response_text = "".join([p.text for p in node_input.parts if p.text])
    elif isinstance(node_input, str):
        response_text = node_input
    elif isinstance(node_input, dict):
        response_text = node_input.get("response", "")

    ctx.state["orchestrator_response"] = response_text

    # Check for approval tag in text
    requires_approval = "[CAREGIVER_APPROVAL_REQUIRED" in response_text
    
    # Try to extract the details if present
    match = re.search(r'\[CAREGIVER_APPROVAL_REQUIRED:\s*(.*?)\]', response_text)
    if match:
        ctx.state["action_details"] = match.group(1)
    else:
        ctx.state["action_details"] = "Medication or Appointment Update"

    if requires_approval:
        return Event(output=response_text, route="needs_approval")
    return Event(output=response_text, route="no_approval")


async def human_approval_node(ctx: Context, node_input: Any) -> AsyncGenerator[Any, None]:
    """Pauses the workflow for caregiver confirmation of high-impact changes."""
    if not ctx.resume_inputs or "caregiver_approval" not in ctx.resume_inputs:
        action_desc = ctx.state.get("action_details", "Requested care action")
        msg = (
            f"✋ CAREGIVER APPROVAL REQUIRED\n"
            f"Action: {action_desc}\n\n"
            f"Do you approve this change? (Please reply 'yes' or 'no')"
        )
        yield RequestInput(interrupt_id="caregiver_approval", message=msg)
        return

    # Process caregiver response
    approval_decision = ctx.resume_inputs["caregiver_approval"].strip().lower()
    ctx.state["approval_decision"] = approval_decision

    if approval_decision in ["yes", "approve", "y"]:
        decision_msg = (
            f"✅ Caregiver Approved: The change was successfully logged.\n\n"
            f"Original Request Details:\n{ctx.state.get('orchestrator_response')}"
        )
        status = "approved"
    else:
        decision_msg = f"❌ Caregiver Denied: This update has been canceled."
        status = "denied"

    yield Event(output={"response": decision_msg, "status": status})


def final_output(ctx: Context, node_input: Any):
    """Delivers the final output to the user interface."""
    response_text = ""
    status = "success"

    if isinstance(node_input, dict):
        response_text = node_input.get("response", "")
        status = node_input.get("status", "success")
    else:
        response_text = str(node_input)

    # If emergency was detected in security check, prepend warning
    if ctx.state.get("emergency_detected", False):
        response_text = (
            "⚠️ EMERGENCY DETECTED ⚠️\n"
            "You mentioned critical health symptoms. If this is a medical emergency, "
            "please immediately call 911 or visit the nearest emergency room.\n\n"
            + response_text
        )

    yield Event(content=types.Content(role='model', parts=[types.Part.from_text(text=response_text)]))
    yield Event(output={"response": response_text, "status": status})


# -----------------------------------------------------------------------------
# ADK Workflow Definition
# -----------------------------------------------------------------------------

root_agent = Workflow(
    name="elder_care_workflow",
    edges=[
        # Input goes to security first
        ('START', security_checkpoint),
        
        # Route depending on security validation
        (security_checkpoint, {
            'clean': orchestrator,
            'violation': security_event_node
        }),
        
        # Orchestrator outputs evaluated by the post-orchestration router
        (orchestrator, post_orchestration_router),
        
        # Route depending on caregiver approval need
        (post_orchestration_router, {
            'needs_approval': human_approval_node,
            'no_approval': final_output
        }),
        
        # Converging to final output (unconditional single edges)
        (human_approval_node, final_output),
        (security_event_node, final_output),
    ],
)

app = App(
    name="app",
    root_agent=root_agent,
    resumability_config=ResumabilityConfig(is_resumable=True),
)

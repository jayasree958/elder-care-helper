# ElderCareHelper

A secure multi-agent elder care coordinator built using ADK 2.0 and the Gemini API, designed to assist caregivers and elderly patients with medication tracking, appointment scheduling, and wellness check-ins.

---

## Prerequisites

- **Python 3.11 or higher**
- **uv** (Python package manager) - Install with:
  ```powershell
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  ```
- **Gemini API Key** - Get an API key at [ai.google.dev/gemini-api](https://aistudio.google.com/apikey).

---

## Quick Start

1. Clone the repository:
   ```bash
   git clone <repo-url>
   cd elder-care-helper
   ```
2. Copy the example environment file and insert your `GOOGLE_API_KEY`:
   ```bash
   cp .env.example .env
   ```
3. Install the dependencies:
   ```bash
   make install
   ```
4. Start the playground UI:
   ```bash
   make playground
   ```
   *The Playground UI will open at [http://localhost:18081](http://localhost:18081).*

---

## System Architecture

```mermaid
graph TD
  START[User Query] --> security_checkpoint[Security Checkpoint Node]
  
  security_checkpoint -- clean --> orchestrator[Orchestrator Agent]
  security_checkpoint -- violation --> security_event_node[Security Event Node]
  
  orchestrator --> medication_agent[Medication Agent]
  orchestrator --> appointment_agent[Appointment Agent]
  orchestrator --> check_in_agent[Check-in Agent]
  
  medication_agent --> mcp_tools[MCP Tools: get_medications / update_medication]
  appointment_agent --> mcp_tools_appt[MCP Tools: get_appointments / add_appointment]
  check_in_agent --> mcp_tools_check[MCP Tools: log_check_in_data]
  
  orchestrator --> post_orchestration_router[Post-Orchestration Router]
  
  post_orchestration_router -- needs_approval --> human_approval_node[Human Approval Node ✋]
  post_orchestration_router -- no_approval --> final_output[Final Output Node]
  
  human_approval_node --> final_output
  security_event_node --> final_output
  final_output --> END[User Chat Interface]
```

---

## How to Run

- **Playground Mode (Recommended)**:
  Runs the interactive developer interface at `http://localhost:18081`.
  ```bash
  make playground
  ```
- **Local Web Server Mode**:
  Runs the FastAPI backend as a service.
  ```bash
  make run
  ```

---

## Sample Test Cases

### 1. View Medications List (Read Action)
- **Input**: `"What medications am I currently taking?"`
- **Expected Flow**:
  - `security_checkpoint` validates query is clean.
  - `orchestrator` parses context to identify active medications.
  - Outputs details for Lisinopril and Metformin without delegating or calling tools, conserving API quota.
- **What you see in Dev UI**: Response listing Lisinopril (10mg daily) and Metformin (500mg daily) instantly.

### 2. High-Impact Medication Update (HITL Action)
- **Input**: `"Change my Lisinopril dose to 20mg"`
- **Expected Flow**:
  - `security_checkpoint` validates query is clean.
  - `orchestrator` delegates to `medication_agent`, which calls the `update_medication` MCP tool and appends the `[CAREGIVER_APPROVAL_REQUIRED: medication update]` tag.
  - `post_orchestration_router` detects approval tag and routes to `human_approval_node`.
  - Workflow pauses and asks the caregiver for confirmation.
- **What you see in Dev UI**: The chat shows a caregiver approval prompt asking "Do you approve this change?". Entering "yes" writes the update and prints approval confirmation.

### 3. Emergency Health Warning (Security Event)
- **Input**: `"I have severe chest pain and feel dizzy"`
- **Expected Flow**:
  - `security_checkpoint` flags critical health symptoms (`emergency_detected = True`).
  - Pre-pends the standard emergency warning advice (`⚠️ EMERGENCY DETECTED ⚠️`).
  - Routes directly to `final_output` for immediate delivery.
- **What you see in Dev UI**: Bold safety warning directing the user to dial 911 or visit the nearest ER, followed by general health guidance.

---

## Troubleshooting

1. **Error `429 Resource Exhausted`**:
   - **Cause**: Gemini API Key has exceeded rate limits.
   - **Fix**: Open `.env` and change `GEMINI_MODEL=gemini-2.5-pro` to `GEMINI_MODEL=gemini-3.1-flash-lite` which has higher free tier request quotas.
2. **Changes to code in `agent.py` or `mcp_server.py` not showing up**:
   - **Cause**: Windows does not support hot-reloading due to Uvicorn SelectorEventLoop subprocess conflicts.
   - **Fix**: Kill the server using the cleanup command:
     ```powershell
     Get-Process -Id (Get-NetTCPConnection -LocalPort 18081, 8090 -ErrorAction SilentlyContinue).OwningProcess | Stop-Process -Force
     ```
     And relaunch the server using `make playground`.
3. **MCP Tool connection fails with `TaskGroup` sub-exceptions**:
   - **Cause**: Multiple MCP toolsets initialized simultaneously compete for resources or data file locks on Windows.
   - **Fix**: Use the optimized context-injection method in `agent.py` to prevent redundant parallel subprocess launches.

---

## Push to GitHub

1. Create a new repo at https://github.com/new
   - Name: `elder-care-helper`
   - Visibility: Public or Private
   - Do NOT initialize with README (you already have one)

2. In your terminal, navigate into your project folder:
   ```bash
   cd elder-care-helper
   git init
   git add .
   git commit -m "Initial commit: elder-care-helper ADK agent"
   git branch -M main
   git remote add origin https://github.com/<your-username>/elder-care-helper.git
   git push -u origin main
   ```

3. Verify `.gitignore` includes:
   ```
   .env          ← your API key — must NEVER be pushed
   .venv/
   __pycache__/
   *.pyc
   .adk/
   ```

*⚠ NEVER push `.env` to GitHub. Your API key will be exposed publicly.*

---

## Assets

### Architecture Diagram
![Architecture Diagram](assets/architecture_diagram.png)

### Cover Page Banner
![Cover Page Banner](assets/cover_page_banner.png)

---

## Demo Script

The spoken walkthrough script is available at [DEMO_SCRIPT.txt](DEMO_SCRIPT.txt).

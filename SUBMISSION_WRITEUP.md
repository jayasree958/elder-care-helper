# ElderCareHelper — Submission Write-up

## 1. Problem Statement

Elderly patients often struggle to manage complex medication schedules, track medical appointments, and log daily wellness signals (mood, sleep, pain). At the same time, caregivers—both family members and professionals—face high cognitive loads monitoring these details while ensuring that high-impact modifications (like changing medication doses or scheduling procedures) are done safely. 

`ElderCareHelper` solves this by providing a secure, intelligent, and multi-agent assistant that:
- Seamlessly manages patient logs and retrieval.
- Automatically redacts PII and checks for prompt injections or health emergencies.
- Integrates a caregiver-in-the-loop approval workflow before saving any critical changes.

---

## 2. Solution Architecture

`ElderCareHelper` uses a multi-agent orchestration architecture built on top of the ADK 2.0 Workflow engine. 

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

The system workflow consists of:
1. **Security Checkpoint**: Validates inputs, redacts sensitive metrics, and detects acute health emergency patterns.
2. **Orchestrator**: Routes and synthesizes responses.
3. **Sub-agents**: Specialized LLM agents executing target tool parameters.
4. **Post-Orchestration Router**: Identifies when a pending response requires HITL confirmation.
5. **Human Approval Node**: Pauses and gathers caregiver input before committing updates.

---

## 3. Concepts Used & Implementation Details

- **ADK Workflow**: Configured in [agent.py](file:///c:/Users/jhans/OneDrive/Documents/adk-worksspace/elder-care-helper/app/agent.py#L302-L327) using a structured state-based graph structure with nodes (`START`, `security_checkpoint`, `orchestrator`, `post_orchestration_router`, `human_approval_node`, `security_event_node`, `final_output`).
- **LlmAgent**: Defines specialized agents for different disciplines.
  - [orchestrator](file:///c:/Users/jhans/OneDrive/Documents/adk-worksspace/elder-care-helper/app/agent.py#L122-L141) handles routing and response synthesis.
  - [medication_agent](file:///c:/Users/jhans/OneDrive/Documents/adk-worksspace/elder-care-helper/app/agent.py#L73-L86) handles drug scheduling and tracking.
  - [appointment_agent](file:///c:/Users/jhans/OneDrive/Documents/adk-worksspace/elder-care-helper/app/agent.py#L88-L101) manages clinic visit dates and prep questions.
  - [check_in_agent](file:///c:/Users/jhans/OneDrive/Documents/adk-worksspace/elder-care-helper/app/agent.py#L103-L116) captures health symptoms.
- **AgentTool**: Sub-agents are exposed to the orchestrator as tools to enable robust routing (configured in [agent.py](file:///c:/Users/jhans/OneDrive/Documents/adk-worksspace/elder-care-helper/app/agent.py#L135-L139)).
- **MCP Server**: Implemented in [mcp_server.py](file:///c:/Users/jhans/OneDrive/Documents/adk-worksspace/elder-care-helper/app/mcp_server.py) using the FastMCP framework. Stdio transport runs locally to persist care records in a local JSON storage file.
- **Security Checkpoint**: Embedded directly as a workflow function node [security_checkpoint()](file:///c:/Users/jhans/OneDrive/Documents/adk-worksspace/elder-care-helper/app/agent.py#L146-L209) executing regex filtering and injection keyword validation.
- **Agents CLI**: Scaffolding was initialized using the `google-agents-cli` framework, preserving standard layout files including `GEMINI.md` and `pyproject.toml`.

---

## 4. Security Design

The security model of `ElderCareHelper` uses multiple layers of defense:
- **PII Scrubbing**: Regex filters automatically scan user prompts for credit card numbers, phone numbers, and Social Security Numbers (SSN), replacing them with generic redacted tokens (e.g., `[REDACTED_PHONE]`).
- **Prompt Injection Detection**: A blocklist of keywords (e.g., `"ignore all previous"`, `"bypass safety"`) is validated. If detected, the workflow diverts to a `security_event_node` that immediately blocks execution and prevents prompt poisoning.
- **Emergency Rule (Content Filter)**: Recognizes acute symptoms (such as `"chest pain"`, `"shortness of breath"`) and prepends a bold advisory directing the patient to seek immediate medical care, mitigating medical liabilities.
- **Structured Audit Logging**: Outputs JSON audit traces with timestamps, indicators for PII or injections, and severity ratings (INFO/WARNING/CRITICAL) for enterprise compliance monitoring.

---

## 5. MCP Server Design

The FastMCP server in `mcp_server.py` defines five tools:
1. `get_medications()`: Returns the full active medication record (doses, schedules, purpose).
2. `update_medication(name, dosage, frequency, purpose)`: Modifies or logs a medication.
3. `get_appointments()`: Lists all scheduled clinical visits.
4. `add_appointment(doctor, specialty, time, details)`: Appends doctor visit logs.
5. `log_check_in_data(pain_level, mood, notes)`: Logs symptoms (pain level 1-10, general mood, and observations).

All tools write dynamically to `elder_care_data.json` to persist the state locally.

---

## 6. Human-In-The-Loop (HITL) Flow

A key requirement in healthcare is preventing autonomous agents from updating prescriptions or medical appointments without caregiver verification. 
- If a sub-agent executes a write action (e.g., adding a medication), it appends `[CAREGIVER_APPROVAL_REQUIRED: <action>]` to its output.
- The `post_orchestration_router` detects this tag and routes to `human_approval_node`.
- The `human_approval_node` throws a `RequestInput` interrupt, pausing the workflow.
- Once the caregiver submits "yes" (via the playground chat), the state resumes, updates are committed, and confirmation is logged.

---

## 7. Demo Walkthrough

Three test cases demonstrate the system's robustness:
1. **Medication Query (Read)**: Typing `"What medications am I currently taking?"` displays the active medications instantly in a single, quota-efficient LLM turn.
2. **Medication Update (Write/HITL)**: Typing `"Change my Lisinopril dose to 20mg"` flags that approval is required and displays the caregiver interrupt prompt.
3. **Safety Event**: Typing `"I have severe chest pain"` triggers the emergency symptom filter and displays emergency contact instructions.

---

## 8. Impact / Value Statement

`ElderCareHelper` empowers caregivers to manage elder care with confidence, reducing administrative friction while guaranteeing safety. Patients receive instant answers about schedules and symptoms, while professional or family caregivers maintain absolute control over prescriptions and visits. Using ADK 2.0, the solution delivers enterprise-grade reliability and security on a lightweight local footprint.

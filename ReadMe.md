# 🛡️ Guardrail-Crunch: Deterministic AI Document Ingestion Engine

[![Python Version](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![AI Engine](https://img.shields.io/badge/Model-Gemini%202.5%20Flash-orange.svg)](https://ai.google.dev/)

## 📖 Project Overview

Automation businesses and enterprises constantly receive unstructured documents — invoices, forms, receipts, certificates — in inconsistent formats. Manually converting these into clean, structured data is slow and error-prone. Feeding them directly into a database is risky, because Large Language Models are non-deterministic: they can hallucinate fields, break JSON formatting, or return the wrong data types.

**Guardrail-Crunch** solves this by wrapping a non-deterministic AI model inside a deterministic validation and correction pipeline. It ingests a document (image, PDF, or plain text), extracts structured data using Gemini 2.5 Flash, strictly validates that data against a JSON Schema, and automatically attempts self-correction if validation fails. If the AI still can't produce valid data after a limited number of attempts, the system stops and hands off a clear report to a human — instead of silently saving bad data.

---

## 🎖️ Key Concepts Demonstrated

This project explicitly implements three core concepts required by the hackathon evaluation criteria:

### 1. Security Features (Code)
- **Deterministic retry cap:** The number of self-correction attempts is enforced by a hard-coded Python loop (`for attempt in range(max_retries)`), not left to the AI to count. This prevents infinite loops or runaway API costs.
- **Input type allow-listing:** Only explicitly supported file types (`image/jpeg`, `image/png`, `application/pdf`, `text/plain`) are accepted. Unsupported files are rejected immediately with a clear error, instead of wasting retries on unprocessable input.
- **Schema sanitization:** AI-generated schemas are programmatically cleaned of known invalid patterns (e.g., boolean `exclusiveMinimum` values) before being used for validation, since AI-suggested schemas are treated as untrusted input, not just AI-extracted data.
- **Human-in-the-loop escalation:** If validation fails after all retries, no data is silently saved. Instead, a detailed Markdown report is generated for manual review.

### 2. Agent Skills / Interactive CLI (Code)
The project features a command-line interface allowing the operator to:
- Choose between loading a file or typing text directly
- Select a default schema, paste a custom schema, or have the AI design a schema based on a plain-language description of the data and business purpose

### 3. Deployability (Documentation)
Guardrail-Crunch is built as a decoupled, headless microservice with no UI dependencies. Core logic is separated from the CLI entry point, meaning it could be wrapped in a lightweight API (e.g., Flask/FastAPI) or run as a scheduled batch job without architectural changes. Configuration is handled entirely through environment variables (`.env`), and dependencies are explicitly pinned in `requirements.txt` for reproducibility.

---

## 🏗️ Architecture
            [ Document Image / PDF / Text / Typed Input ]
                                │
                                ▼
                 SCHEMA AGENT (optional, on request)
            Suggests a JSON Schema from a plain-language
               description of the data and business goal
                                │
                                ▼
                 EXTRACTION AGENT
    Reads the document and produces structured JSON
    matching the target schema (default, custom, or AI-suggested)
                                │
                                ▼
                 VALIDATION (deterministic, code-only)
              Checks output against the schema using
                      the `jsonschema` library
                                │
              ┌─────────────────┴─────────────────┐
              ▼ Valid                              ▼ Invalid
    💾 Save clean JSON to disk           🔄 CORRECTION AGENT
                                          Re-attempts extraction
                                          with the exact error
                                          fed back as context
                                                    │
                                      (repeats up to max_retries)
                                                    │
                                      ▼ Still invalid after retries
                              🚨 ESCALATION: Human-readable
                              Markdown report generated for
                              manual review — no bad data saved

---

## ⚙️ Local Installation & Setup

### Prerequisites
* Python 3.11 or higher installed on your local operating system.

### 1. Initialize the Isolated Workspace
```powershell
# Create your dedicated environment path
python -m venv .adk_env

# Activate the environment on Windows PowerShell
.\.adk_env\Scripts\Activate.ps1
---

## ⚙️ Local Setup Instructions

### Prerequisites
- Python 3.11 or higher
- A Google Gemini API key from [Google AI Studio](https://aistudio.google.com)

### 1. Clone the Repository
```bash
git clone https://github.com/YOUR_GITHUB_USERNAME/guardrail-crunch.git
cd guardrail-crunch

### 2. Create and Activate a Virtual Environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1
(On macOS/Linux: source .venv/bin/activate)

### 3. Install Dependencies
pip install -r requirements.txt

### 4. Configure API Key
Create a .env file in the root directory:
GEMINI_API_KEY="your_key_here"

Never commit this file. It is already excluded via .gitignore.

### Running the Pipeline

python main.py
You'll be prompted to:

Choose an input method: load a file (image, PDF, or .txt) or type/paste text directly.
Choose a schema strategy:
Use the built-in default invoice schema
Paste your own custom JSON Schema
Describe your data and business purpose, and let Gemini design a schema for you (you'll be shown the suggested schema before it's used)
Example Scenarios
✅ Successful extraction:
Run the pipeline on a clear invoice image using the default schema. The tool extracts the data, validates it, and saves it to <filename>_extracted.json.

###🔄 Self-correction in action:
If the initial extraction doesn't match the schema (e.g., a missing required field), the tool automatically feeds the exact validation error back to the model and retries — up to 2 additional attempts.

###🚨 Human escalation:
If a document is fundamentally incompatible with the selected schema (e.g., feeding a certificate through an invoice schema), the tool will exhaust its retries and generate <filename>_error_report.md, detailing exactly what failed and why, instead of saving incorrect data.

###🧪 Known Limitations & Future Work
This project intentionally focuses on a robust, well-tested core pipeline rather than a broad but shakier feature set. The following are conscious scope decisions, not oversights:

No live database integration — output is currently saved as local JSON files. A database adapter (e.g., Supabase/PostgreSQL) is a natural next step.
No live input channels — the tool currently accepts local files or direct text input. Integration with channels like email or messaging platforms would be a future extension.
No graphical frontend — this is a CLI tool by design, prioritizing a reliable, testable core pipeline within the project timeline. The core logic is structured independently of the CLI layer specifically to support a future web or API frontend.
Basic error handling on network failures — API/network errors currently consume a retry attempt rather than being handled as a distinct failure category; this is a known area for hardening.


📂 Project Structure

guardrail-crunch/
├── main.py              # Core pipeline: ingestion, extraction, validation, correction, escalation
├── requirements.txt      # Pinned dependencies
├── .env                  # API key (not committed)
├── .gitignore
├── schemas/               # (if used) saved JSON schema definitions
├── test_assets/           # Sample test files (images, PDFs, text)
└── README.md

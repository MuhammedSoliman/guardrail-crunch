import os
import sys
import json
import mimetypes
from dotenv import load_dotenv
from google import genai
from google.genai import types
import jsonschema

# Load API key and initialize GenAI client
load_dotenv()
api_key = os.environ.get("GOOGLE_API_KEY")
if not api_key:
    print("Error: GOOGLE_API_KEY environment variable is not set.", file=sys.stderr)
    sys.exit(1)

client = genai.Client(api_key=api_key)

SUPPORTED_MIME_TYPES = {"image/jpeg", "image/png", "application/pdf", "text/plain"}

# A sample JSON Schema for invoice extraction
DEFAULT_SCHEMA = {
    "type": "object",
    "properties": {
        "vendor_name": {
            "type": "string",
            "description": "Name of the merchant or vendor"
        },
        "invoice_date": {
            "type": "string",
            "pattern": "^\\d{4}-\\d{2}-\\d{2}$",
            "description": "Invoice date in YYYY-MM-DD format (must match YYYY-MM-DD precisely)"
        },
        "total_amount": {
            "type": "number",
            "minimum": 0,
            "description": "The total amount of the invoice"
        },
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "description": {"type": "string"},
                    "quantity": {"type": "integer", "minimum": 1},
                    "price": {"type": "number", "minimum": 0}
                },
                "required": ["description", "price"]
            }
        }
    },
    "required": ["vendor_name", "total_amount"]
}


def load_file_content(file_path: str) -> tuple[any, str]:
    """Reads a file from disk and determines its type. Raises if unsupported."""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")
    
    mime_type, _ = mimetypes.guess_type(file_path)
    if not mime_type:
        ext = os.path.splitext(file_path)[1].lower()
        mime_type = {".txt": "text/plain", ".pdf": "application/pdf"}.get(ext, "image/jpeg")
    
    if mime_type not in SUPPORTED_MIME_TYPES:
        raise ValueError(f"Unsupported file type: {mime_type}. Supported: {sorted(SUPPORTED_MIME_TYPES)}")
    
    if mime_type.startswith("text/"):
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
    else:
        with open(file_path, "rb") as f:
            content = f.read()
    return content, mime_type


def load_typed_text(raw_text: str) -> tuple[str, str]:
    """Wraps free-typed user text as a valid text/plain input, same shape as file loading."""
    if not raw_text or not raw_text.strip():
        raise ValueError("No text was entered.")
    return raw_text, "text/plain"


def write_error_report(file_path: str, schema: dict, history: list[types.Content], final_error: str):
    """Writes a markdown report for human review when validation fails after all retries."""
    report_path = f"{os.path.splitext(file_path)[0]}_error_report.md"
    
    report_content = [
        "# Extraction Error Report (Human Review Required)",
        "",
        f"**Source File/Input:** `{file_path}`",
        f"**Status:** Failed validation after max retries.",
        "",
        "## Final Validation Error",
        "```",
        final_error,
        "```",
        "",
        "## Target JSON Schema",
        "```json",
        json.dumps(schema, indent=2),
        "```",
        "",
        "## Attempt History",
    ]
    
    attempt_count = 1
    for content in history:
        role = content.role
        # Extract text from the parts
        part_texts = []
        for part in content.parts:
            if part.text:
                part_texts.append(part.text)
            elif part.inline_data:
                part_texts.append(f"[Binary Data: {part.inline_data.mime_type}]")
                
        text_content = "\n".join(part_texts)
        
        if role == "model":
            report_content.extend([
                f"### Model Response (Attempt {attempt_count})",
                "```json",
                text_content,
                "```",
                ""
            ])
        elif role == "user" and attempt_count > 1:
            report_content.extend([
                f"### Error Feedback (Attempt {attempt_count})",
                "```",
                text_content,
                "```",
                ""
            ])
            attempt_count += 1
            
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(report_content))
        
    print(f"\n[Warning] Validation failed after all retries. Written human review report to: {report_path}")


def extract_and_validate(file_path: str, schema: dict = DEFAULT_SCHEMA, max_retries: int = 2, content: any = None, mime_type: str = None) -> None:
    """Extracts data from the input content or file according to the schema with retry fallback on validation errors."""
    if content is None or mime_type is None:
        print(f"Loading file from {file_path}...")
        content, mime_type = load_file_content(file_path)
    
    # Branch prompt & part construction based on detected MIME type
    if mime_type.startswith("text/"):
        parts = [
            types.Part(text=f"Extract structured data from the provided text matching the target JSON Schema strictly.\n"
                            f"JSON Schema:\n{json.dumps(schema, indent=2)}"),
            types.Part(text=f"Input Text:\n{content}")
        ]
    elif mime_type == "application/pdf":
        parts = [
            types.Part(text=f"Extract structured data from the provided PDF document matching the target JSON Schema strictly.\n"
                            f"JSON Schema:\n{json.dumps(schema, indent=2)}"),
            types.Part(inline_data=types.Blob(mime_type=mime_type, data=content))
        ]
    else:  # Images / Binary fallback
        parts = [
            types.Part(text=f"Extract structured data from the provided image matching the target JSON Schema strictly.\n"
                            f"JSON Schema:\n{json.dumps(schema, indent=2)}"),
            types.Part(inline_data=types.Blob(mime_type=mime_type, data=content))
        ]
        
    contents = [
        types.Content(
            role="user",
            parts=parts
        )
    ]
    
    config = types.GenerateContentConfig(
        response_mime_type="application/json"
    )
    
    attempt = 0
    final_error_msg = ""
    
    while attempt <= max_retries:
        print(f"Attempt {attempt + 1}: Querying gemini-2.5-flash...")
        try:
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=contents,
                config=config
            )
            response_text = response.text
            if not response_text:
                raise ValueError("Received empty response from the model.")
                
            print("Response received. Parsing and validating JSON...")
            data = json.loads(response_text)
            jsonschema.validate(instance=data, schema=schema)
            
            # If we reach here, validation succeeded!
            output_path = f"{os.path.splitext(file_path)[0]}_extracted.json"
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
                
            print(f"[Success] Data successfully extracted and validated. Saved to {output_path}")
            return
            
        except (json.JSONDecodeError, jsonschema.ValidationError, Exception) as e:
            final_error_msg = str(e)
            print(f"Validation failed on Attempt {attempt + 1}: {final_error_msg}")
            
            # Use fallback response text if API response was somehow empty or errored before generating text
            err_response_text = response_text if 'response_text' in locals() else "Error: Could not retrieve response text."
            
            # Format model turn and retry instructions for history using strong types
            model_turn = types.Content(
                role="model",
                parts=[types.Part(text=err_response_text)]
            )
            retry_turn = types.Content(
                role="user",
                parts=[
                    types.Part(text=f"The previous output failed validation against the schema.\n"
                                    f"Validation Error: {final_error_msg}\n"
                                    "Please correct the output and return only the valid JSON adhering strictly to the schema.")
                ]
            )
            
            contents.append(model_turn)
            contents.append(retry_turn)
            attempt += 1
            
    # If we exited the loop without returning, write error report
    write_error_report(file_path, schema, contents, final_error_msg)


def sanitize_schema(schema: dict) -> dict:
    """Cleans AI-generated schemas of known incompatibilities."""
    if not isinstance(schema, dict):
        return schema
        
    cleaned = {}
    for key, value in schema.items():
        # Remove boolean exclusiveMinimum/exclusiveMaximum (Draft-04 vs Draft-07 conflict)
        if key in ("exclusiveMinimum", "exclusiveMaximum") and isinstance(value, bool):
            continue  # skip this field entirely
        elif isinstance(value, dict):
            cleaned[key] = sanitize_schema(value)
        elif isinstance(value, list):
            cleaned[key] = [sanitize_schema(item) if isinstance(item, dict) else item for item in value]
        else:
            cleaned[key] = value
    return cleaned


def suggest_schema(data_description: str, business_purpose: str) -> dict:
    """Uses Gemini to suggest a JSON schema based on data description and business goal."""
    prompt = (
        "Generate a valid JSON Schema based on this description of data and business purpose.\n"
        f"Data Description: {data_description}\n"
        f"Business Purpose: {business_purpose}\n"
        "Return ONLY the JSON schema. Do not write markdown code blocks or any other explanation."
    )
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json"
        )
    )
    raw_schema = json.loads(response.text)
    return sanitize_schema(raw_schema)


if __name__ == "__main__":
    print("=== Document Data Extractor ===")
    
    # 1. Input configuration selection
    print("How do you want to provide input?")
    print("1. Load a file (image, PDF, or .txt)")
    print("2. Type/paste text directly")
    input_choice = input("Enter choice (1 or 2): ").strip()
    
    content = None
    mime_type = None
    file_path = ""
    
    if input_choice == "2":
        print("\nType or paste your text below (press Enter twice on empty line to finish):")
        lines = []
        while True:
            line = input()
            if line == "" and (len(lines) == 0 or lines[-1] == ""):
                break
            lines.append(line)
        raw_text = "\n".join(lines).strip()
        content, mime_type = load_typed_text(raw_text)
        file_path = "typed_input.txt"  # used only for naming output files
    else:
        # Ask for file path
        default_file = "test_assets/sample_invoice.jpg"
        file_path = input(f"Enter the path to your file (default: {default_file}): ").strip()
        if not file_path:
            file_path = default_file
            
        while not os.path.exists(file_path):
            print(f"Error: File '{file_path}' does not exist.")
            file_path = input("Please enter a valid file path: ").strip()
            if not file_path:
                file_path = default_file
                
    # 2. Select Schema Source
    print("\nSelect the schema configuration option:")
    print("1. Use default Invoice Schema")
    print("2. Enter / paste a custom JSON Schema")
    print("3. Describe data and let Gemini suggest a schema")
    choice = input("Enter choice (1, 2, or 3): ").strip()
    
    schema = DEFAULT_SCHEMA
    if choice == "2":
        print("\nPlease paste your JSON Schema below (press Enter twice on empty line to finish):")
        schema_lines = []
        while True:
            line = input()
            if line == "" and (len(schema_lines) == 0 or schema_lines[-1] == ""):
                break
            schema_lines.append(line)
        schema_str = "\n".join(schema_lines).strip()
        try:
            schema = json.loads(schema_str)
        except json.JSONDecodeError as e:
            print(f"Invalid JSON schema input: {e}. Falling back to default schema.")
            schema = DEFAULT_SCHEMA
            
    elif choice == "3":
        desc = input("\nDescribe the data you want to extract (e.g. receipt, resume, medical report): ").strip()
        purpose = input("What is the business purpose or goal of this extraction?: ").strip()
        
        print("\nQuerying Gemini to generate a schema suggestion...")
        try:
            suggested = suggest_schema(desc, purpose)
            print("\nSuggested JSON Schema:")
            print(json.dumps(suggested, indent=2))
            
            confirm = input("\nDo you want to use this schema? (Y/n): ").strip().lower()
            if confirm == "n":
                print("Falling back to default schema.")
                schema = DEFAULT_SCHEMA
            else:
                schema = suggested
        except Exception as e:
            print(f"Error generating schema: {e}. Falling back to default schema.")
            schema = DEFAULT_SCHEMA
            
    # 3. Perform extraction
    try:
        extract_and_validate(file_path, schema, content=content, mime_type=mime_type)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

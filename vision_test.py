import os
from dotenv import load_dotenv
from google import genai

load_dotenv()
client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])

with open("test_assets/sample_invoice.jpg", "rb") as f:
    image_bytes = f.read()

response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents=[
        "Extract the vendor name and total amount from this invoice. Reply in plain text.",
        {"inline_data": {"mime_type": "image/png", "data": image_bytes}}
    ]
)
print(response.text)
import asyncio
import os
from dotenv import load_dotenv
from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

# Load your API key from the .env file
load_dotenv()

# 1. Define your AI worker node
test_agent = Agent(
    name="test_agent", 
    model="gemini-2.5-flash", 
    instruction="Say hello!"
)

# 2. Setup the memory manager and runner orchestration engine
session_service = InMemorySessionService()
runner = Runner(agent=test_agent, session_service=session_service, app_name="smoke_test")

# Pre-create the session
async def setup_session():
    await session_service.create_session(
        app_name="smoke_test",
        user_id="user1234",
        session_id="smoke_session_01"
    )

asyncio.run(setup_session())

print("Striking the match against Google AI Studio...")

# 3. Execute the turn using the official ADK 2.0 syntax
new_message = types.Content(role="user", parts=[types.Part(text="Hi!")])
events = runner.run(
    user_id="user1234",
    session_id="smoke_session_01",
    new_message=new_message
)

print("\nResponse from Agent:")
for event in events:
    if event.content and event.content.parts:
        for part in event.content.parts:
            if part.text:
                print(part.text)
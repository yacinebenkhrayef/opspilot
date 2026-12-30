"""Check your API key with real calls. No database writes."""
from app.agents import agent
from app.agents.llm import LLMClient

MESSAGES = [
    "I want to cancel order #12345, I ordered it by mistake.",
    "Where is my package 12346?",
    "The screen of order 12347 arrived cracked.",
    "What's the weather like?",
]

for text in MESSAGES:
    result, calls = agent.understand(LLMClient(), text)
    print(f"{text}\n  -> {result.intent} {result.confidence} "
          f"{result.entities.model_dump(exclude_none=True)} ({calls[-1]['latency_ms']} ms)")
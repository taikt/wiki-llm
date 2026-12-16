#!/usr/bin/env python
"""
Quick test — check the Copilot provider connection.
Run: source venv/bin/activate && python test_copilot.py
"""
import asyncio
import os
import sys
from pathlib import Path

# Load .env in the wiki/ directory
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / ".env")


async def test_copilot() -> None:
    from wiki.llm.types import LLMConfig, Message
    from wiki.llm.streaming import TextDeltaEvent, StopEvent
    from wiki.llm.providers.copilot_provider import CopilotProvider

    provider = CopilotProvider(account="taikt")

    print(f"GitHub token present: {bool(os.environ.get('COPILOT_GITHUB_TOKEN_TAIKT'))}")
    print("Fetching Copilot API token …")

    messages = [Message(role="user", content="Reply with exactly one word: hello")]
    cfg = LLMConfig(model="gpt-4.1")

    full_text = ""
    async for event in provider.chat(messages, config=cfg):
        if isinstance(event, TextDeltaEvent):
            full_text += event.delta
        elif isinstance(event, StopEvent):
            break

    print(f"\n✓ Copilot response: {full_text!r}")


async def test_streaming() -> None:
    from wiki.llm.types import LLMConfig, Message
    from wiki.llm.streaming import TextDeltaEvent, StopEvent
    from wiki.llm.providers.copilot_provider import CopilotProvider

    provider = CopilotProvider(account="taikt")
    cfg = LLMConfig(model="gpt-4.1")

    messages = [Message(role="user", content="Count to 3, one number per line")]
    print("\nStreaming test:")
    async for event in provider.chat(messages, config=cfg):
        if isinstance(event, TextDeltaEvent):
            print(event.delta, end="", flush=True)
        elif isinstance(event, StopEvent):
            break
    print("\n✓ Streaming done")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "complete"
    if mode == "stream":
        asyncio.run(test_streaming())
    else:
        asyncio.run(test_copilot())

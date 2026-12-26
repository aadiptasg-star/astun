"""
test_chat.py
Text-only test harness for ASTUN — bypasses voice and the GUI entirely.
Lets you type messages and see responses directly in the terminal,
using the exact same LLM/tool logic as the real assistant.
"""

from dotenv import load_dotenv
from personality import SYSTEM_INSTRUCTION
from memory import init_db, facts_as_text
from llm_interface import get_llm_response, init_gemini_chat
from command_utils import is_confirmation

def text_confirm(tool_name: str, arguments: dict) -> bool:
    """Text-mode confirmation — types instead of speaking/listening."""
    print(f"\n[CONFIRMATION NEEDED] Tool: {tool_name}, Args: {arguments}")
    reply = input("Confirm? (yes/no): ").strip().lower()
    return is_confirmation(reply)


def main():
    load_dotenv()
    init_db()
    
    known_facts = facts_as_text()
    full_instruction = SYSTEM_INSTRUCTION + f"""
    
    Known facts about the user (use these naturally in conversation, don't recite them robotically):
    {known_facts}
    
    You have access to tools. Use them when the user's request requires real
    action (like running code) rather than just conversation.
    
    CRITICAL RULE: Never state or imply that code has run, or present any
    output/result as real, unless a tool result explicitly confirms successful
    execution. If a tool call was cancelled or denied, say so plainly and do
    not answer the question yourself as a substitute for running it.
    
    CONFIRMATION RULE: Do not ask the user for permission yourself before
    calling a tool — the system already handles confirmation automatically
    for any action that requires it.
    """
    
    init_gemini_chat(full_instruction)
    conversation_history = []

    print("=" * 10)
    print("  ASTUN — TEXT TEST MODE  ")
    print("=" * 10)
    print("Type your message and press Enter. Type 'exit' to quit.\n")

    while True:
        user_input = input("You: ").strip()

        if not user_input:
            continue

        if user_input.lower() in ("exit", "quit", "stop"):
            print("Shutting down.")
            break

        pending = conversation_history + [{"role": "user", "content": user_input}]
        try:
            reply = get_llm_response(pending, full_instruction + "\nCurrent stored facts:\n" + facts_as_text(),
                                     mode="auto", confirm_callback=text_confirm)
        except Exception as exc:
            print(f"ASTUN unavailable: {type(exc).__name__}: {exc}")
            continue
        conversation_history = (pending + [{"role":"assistant","content":reply}])[-40:]

        print(f"\nASTUN: {reply}\n")


if __name__ == "__main__":
    main()
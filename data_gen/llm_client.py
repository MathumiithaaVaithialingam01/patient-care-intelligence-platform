"""One small function that talks to the language model.
To switch to another model or provider (Ollama, Bedrock), change only this file.
The key is read from the GROQ_API_KEY environment variable. It is never in code.
"""
import time

from groq import Groq

MODEL = "openai/gpt-oss-20b"

_client = Groq(max_retries=0)  # no hidden waiting; our own retries below print messages


def ask_model(system, user, retries=4):
    """Send one request. Retry a few times if the call fails or comes back empty."""
    for attempt in range(retries):
        try:
            resp = _client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": user}],
                temperature=0.2,
                max_tokens=800,
                reasoning_effort="low",
            )
            text = (resp.choices[0].message.content or "").strip()
            if not text:
                raise ValueError("empty answer")
            return text
        except Exception as e:
            wait = 5 * (attempt + 1)
            print(f"model call failed ({type(e).__name__}: {str(e)[:300]}), retrying in {wait}s")
            time.sleep(wait)
    raise RuntimeError("model call failed after retries")


if __name__ == "__main__":
    print(ask_model("You are a helpful assistant.", "Say hello in five words."))
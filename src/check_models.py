"""List available Gemini text-generation models without exposing the API key."""
from src.agent import settings

def main():
    key, configured = settings()
    if not key:
        raise SystemExit("GEMINI_API_KEY is missing from .env")
    from google import genai
    client = genai.Client(api_key=key)
    print("Configured:", configured)
    try:
        for model in client.models.list():
            actions = getattr(model, "supported_actions", None) or []
            if "generateContent" in actions and "flash" in (model.name or "").lower():
                print(model.name.removeprefix("models/"))
    except Exception as exc:
        raise SystemExit("Model listing failed: " + type(exc).__name__)

if __name__ == "__main__":
    main()

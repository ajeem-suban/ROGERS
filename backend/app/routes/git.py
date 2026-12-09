from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from ..config import settings

router = APIRouter(prefix="/api/git", tags=["Git Assist"])

class AssistRequest(BaseModel):
    prompt: str
    # optional additional context, e.g., error output
    context: str | None = None

@router.post("/assistassist")
async def assist_push(request: AssistRequest):
    """Simple AI helper that forwards the user prompt to the configured LLM.
    The actual LLM client is abstracted; we use a placeholder response for now.
    """
    if not settings.ai_api_key:
        raise HTTPException(status_code=500, detail="AI API key not configured.")
    # In a real implementation we'd call the provider (e.g., Gemini/OpenAI).
    # For now we return a deterministic helpful message.
    # The prompt is expected to be something like "I got error X when pushing".
    response = {
        "suggestion": f"Based on the prompt, you might try: git push origin main",
        "details": "If authentication fails, ensure your SSH key is added to GitHub or use a personal access token."
    }
    return response

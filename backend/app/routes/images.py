"""Free image generation via Cloudflare Workers AI (FLUX.1-schnell)."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.app.services.ai.image_gen import CloudflareImageGenerator, ImageGenError

router = APIRouter(prefix="/api/images", tags=["images"])


class ImageRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=2048)
    steps: int = Field(default=4, ge=1, le=8)


@router.get("/status")
def image_status() -> dict:
    generator = CloudflareImageGenerator()
    return {
        "configured": generator.configured,
        "provider": generator.provider_id,
        "model": generator.model,
    }


@router.post("/generate")
def generate_image(payload: ImageRequest) -> dict:
    try:
        image = CloudflareImageGenerator().generate(payload.prompt, steps=payload.steps)
    except ImageGenError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from None
    return {
        "provider": image.provider,
        "model": image.model,
        "prompt": image.prompt,
        "steps": image.steps,
        "image": image.data_uri,
    }

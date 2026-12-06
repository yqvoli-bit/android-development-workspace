// Images panel: free Cloudflare Workers AI generation with a clear status line.
import { generateImage, getImageStatus } from "./api.js?v=20";

const $ = (id) => document.getElementById(id);

let initialised = false;

function setStatus(text) {
  const status = $("image-status");
  if (status) status.textContent = text;
}

export async function loadImages() {
  setStatus("Checking Cloudflare image generation…");
  try {
    const data = await getImageStatus();
    setStatus(
      data.configured
        ? "Cloudflare image generation is ready."
        : "Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN on the server to enable images."
    );
  } catch (err) {
    setStatus(err.message);
  }
}

export function initImages() {
  if (initialised) return;
  initialised = true;

  const button = $("image-generate-btn");
  const input = $("image-prompt");
  const result = $("image-result");
  if (!button || !input || !result) return;

  button.addEventListener("click", async () => {
    const prompt = input.value.trim();
    if (!prompt) {
      setStatus("Describe the image first.");
      return;
    }

    button.disabled = true;
    setStatus("Generating…");
    try {
      const data = await generateImage(prompt);
      const image = document.createElement("img");
      image.className = "image-result-img";
      image.src = data.image;
      image.alt = prompt;
      result.replaceChildren(image);
      setStatus(`Generated with ${data.provider} · ${data.model}`);
    } catch (err) {
      setStatus(err.message);
    } finally {
      button.disabled = false;
    }
  });
}

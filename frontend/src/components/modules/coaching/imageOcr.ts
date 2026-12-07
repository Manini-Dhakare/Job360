/** Browser-side free OCR helper using tesseract.js (zero backend OCR bloat). */

const MAX_IMAGE_BYTES = 10 * 1024 * 1024; // 10 MB
const MAX_OCR_CHARS = 6000;
const IMAGE_EXT_RE = /\.(png|jpe?g|webp)$/i;

export function isSupportedImageFile(file: File): boolean {
  if (file.type && /^image\/(png|jpeg|jpg|webp)$/i.test(file.type)) {
    return true;
  }
  return IMAGE_EXT_RE.test(file.name || "");
}

export async function extractTextFromImage(file: File): Promise<string> {
  if (!isSupportedImageFile(file)) {
    throw new Error("Unsupported image format. Use PNG, JPG, or WEBP.");
  }
  if (file.size === 0) {
    throw new Error("Image file is empty.");
  }
  if (file.size > MAX_IMAGE_BYTES) {
    throw new Error("Image exceeds 10 MB limit.");
  }

  const { createWorker } = await import("tesseract.js");
  const worker = await createWorker("eng");
  try {
    const result = await worker.recognize(file);
    const text = (result?.data?.text || "").trim();
    if (!text) {
      throw new Error(
        "No readable text found in this screenshot. Try a clearer crop."
      );
    }
    if (text.length > MAX_OCR_CHARS) {
      return `${text.slice(0, MAX_OCR_CHARS)}\n...[truncated]`;
    }
    return text;
  } finally {
    await worker.terminate();
  }
}

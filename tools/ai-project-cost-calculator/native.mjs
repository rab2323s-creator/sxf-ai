// Reviewed workload overlap for compatible units. These labels carry no rates.
// Source coverage and exclusions are recorded in docs/decision-lab-hardening.md.
export const nativeProfiles = Object.freeze({
  "recorded-en": "Prerecorded English transcription · single language, base charge",
  "live-en": "Streaming English transcription · base charge",
  "ocr-pages": "Document OCR · base page without add-ons",
  "ideogram-turbo": "Image generation · Ideogram Turbo"
});
const modelProfiles = new Map([
  ["nova-3", "recorded-en"], ["gpt-transcribe", "recorded-en"], ["scribe_v2", "recorded-en"],
  ["flux-general-en", "live-en"], ["gpt-live-transcribe", "live-en"],
  ["gpt-realtime-whisper", "live-en"], ["scribe_v2_realtime", "live-en"],
  ["voxtral-mini-transcribe-3-1", "recorded-en"], ["voxtral-small-transcribe-3-1", "recorded-en"],
  ["voxtral-mini-transcribe-realtime-3-1", "live-en"],
  ["mistral-ocr-4-1", "ocr-pages"], ["parse-v5.0", "ocr-pages"], ["parse-v5.1", "ocr-pages"],
  ["ideogram-v3", "ideogram-turbo"], ["ideogram-v4", "ideogram-turbo"]
]);

export function nativeProfile(model) {
  // A new or changed billing contract needs an explicit compatibility review.
  const profile = modelProfiles.get(model.model_id);
  if (!profile) return null;
  const [meter, dimension] = profile === "ocr-pages" ? ["pages", "page"] :
    profile === "ideogram-turbo" ? ["images", "image"] : ["minutes", "minute"];
  const basis = model.pricing_basis;
  return basis?.meter === meter && basis.dimensions?.length === 1 && basis.dimensions[0] === dimension &&
    !model.pricing?.regional?.native_unit ? profile : null;
}

export function comparisonKey(model, rate, workload) {
  if (!rate?.ok || rate.media) return null;
  if (rate.meter === "tokens") return "tokens";
  const profile = nativeProfile(model);
  if (!profile) return null;
  return JSON.stringify([rate.meter, rate.dimension, profile, workload.tier, workload.scope, workload.region]);
}

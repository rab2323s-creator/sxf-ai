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
  ["mistral-ocr-4-1", "ocr-pages"], ["parse-v5.0", "ocr-pages"],
  ["ideogram-v3", "ideogram-turbo"], ["ideogram-v4", "ideogram-turbo"]
]);

export function nativeProfile(model) {
  // A new or changed billing contract needs an explicit compatibility review.
  return modelProfiles.get(model.model_id) || null;
}

export function comparisonKey(model, rate, workload) {
  if (!rate?.ok || rate.media) return null;
  if (rate.meter === "tokens") return "tokens";
  const profile = nativeProfile(model);
  if (!profile) return null;
  return JSON.stringify([rate.meter, rate.dimension, profile, workload.tier, workload.scope, workload.region]);
}

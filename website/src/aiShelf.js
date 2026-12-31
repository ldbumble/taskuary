// The AI shelf on Connections, in its order. One list, so Setup's "What AI do you have?" cannot lose a card Connections shows:
// it kept its own copy, and Google Vertex AI and Meta reached the shelf only (2026-10-15).
// The nine after the two decision models (typesafe, subq) speak the OpenAI surface (llm.OPENAI_COMPATIBLE); groq, cerebras, gemini and mistral need no payment method.
export const AI_SHELF = ["hipaa_ai", "anthropic", "openai", "chatgpt", "azure_openai", "vertex_ai", "openrouter", "meta", "ollama", "typesafe", "subq",
  "groq", "cerebras", "gemini", "deepseek", "mistral", "together", "xai", "cohere", "perplexity",
  "fireworks_ai", "nvidia_nim", "sambanova", "deepinfra", "novita", "hyperbolic", "bedrock"];
// Setup's: the shelf less those that cannot sort mail - the decision models, and a ChatGPT sign-in that needs its own window
export const SETUP_AI = AI_SHELF.filter((t) => !["chatgpt", "typesafe", "subq"].includes(t));
// The organisation's AI card (HIPAA AI) cannot connect without its gateway's address unless this build ships one (the server's
// GatewayBuiltIn): the address came with the access code, and a card that asked only for the code could never connect (2026-10-20)
export const needsGateway = (conn, cfg) => conn?.Type === "hipaa_ai" && !conn.GatewayBuiltIn && !String(cfg?.base_url || "").trim();
// SETUP'S FIRST SHELF IS WHAT ONE SIGNS IN TO, by the names people know; what takes a key has a shelf of its own after it (2026-12-31: a newcomer met "Anthropic
// API" and "Azure OpenAI" before Claude). What is on this computer already leads, one this computer cannot have comes last - an order, never a pick: none is lit
const SIGN_IN = ["cli-claude", "chatgpt", "cli-codex", "cli-gemini"], KNOWN = [...SIGN_IN, "cli-*", "hipaa_ai"];
export const signInOrder = (cards) => {
  const at = (c) => { const k = c.type || c.key, i = KNOWN.indexOf(k); return i < 0 ? KNOWN.indexOf("cli-*") : i; }, tier = (c) => (c.here ? 0 : c.cannot ? 2 : 1);
  return [...cards].sort((a, b) => tier(a) - tier(b) || at(a) - at(b));
};
export const KEY_SHELF = SETUP_AI.filter((t) => t !== "hipaa_ai");
// where each provider hands out its key, and the ones that ask no payment for one; Azure, Vertex and Bedrock keys come from the company's own cloud account
export const KEY_AT = { anthropic: "console.anthropic.com", openai: "platform.openai.com", openrouter: "openrouter.ai", meta: "dev.meta.ai", groq: "console.groq.com",
  cerebras: "cloud.cerebras.ai", gemini: "aistudio.google.com", deepseek: "platform.deepseek.com", mistral: "console.mistral.ai", together: "api.together.xyz",
  xai: "console.x.ai", cohere: "dashboard.cohere.com", perplexity: "perplexity.ai", fireworks_ai: "app.fireworks.ai", nvidia_nim: "build.nvidia.com",
  sambanova: "cloud.sambanova.ai", deepinfra: "deepinfra.com", novita: "novita.ai", hyperbolic: "app.hyperbolic.ai" };
export const FREE_KEY = ["groq", "cerebras", "gemini"];
// WHAT EACH KEY CARD IS, in one line under its state on Setup's shelf: HIPAA AI, Anthropic API, OpenAI API, Azure OpenAI… all said
// only "Not set up", while the coding-tool cards beside them explained themselves (the setup sweep, 2026-10-28)
export const AI_WHY = {
  hipaa_ai: "For health care staff whose organisation gave them an access code", anthropic: "pay-as-you-go key from console.anthropic.com",
  openai: "pay-as-you-go key from platform.openai.com", azure_openai: "your company's Azure account - address and key",
  vertex_ai: "Gemini through Google Cloud - project and key", openrouter: "one key for many models, from openrouter.ai",
  meta: "Meta's models, key from dev.meta.ai", ollama: "free models on this computer - no key needed",
  groq: "fast open models, free key from console.groq.com", cerebras: "fast open models, free key from cloud.cerebras.ai",
  gemini: "Google's Gemini, free key from aistudio.google.com", deepseek: "low-cost key from platform.deepseek.com",
  mistral: "European models, key from console.mistral.ai", together: "open models, key from api.together.xyz",
  xai: "Grok, key from console.x.ai", cohere: "Cohere's models, key from dashboard.cohere.com",
  perplexity: "answers with web search, key from perplexity.ai",
  fireworks_ai: "open models, key from app.fireworks.ai",
  nvidia_nim: "NVIDIA-hosted models, key from build.nvidia.com",
  sambanova: "fast open models, key from cloud.sambanova.ai",
  deepinfra: "low-cost open models, key from deepinfra.com",
  novita: "open models, key from novita.ai",
  hyperbolic: "open models, key from app.hyperbolic.ai",
  bedrock: "models in your AWS account, a Bedrock API key",
};

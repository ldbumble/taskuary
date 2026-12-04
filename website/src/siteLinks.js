// A site a guide step names (console.subq.ai, https://...) is a link to it, opened in his browser: structure, not meaning.
const SITE = /(https?:\/\/[^\s,)]+[^\s,.)]|\b(?:[a-z0-9-]+\.)+(?:ai|com|io|dev|net|org|app|co|cloud|so)(?:\/[^\s,)]*[^\s,.)])?)/gi;
export const siteParts = (s) => s.split(SITE).map((t, i) => i % 2 ? { href: /^https?:/i.test(t) ? t : `https://${t}`, text: t } : t).filter((t) => t !== "");

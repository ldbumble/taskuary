// HIS SAVED SIGNATURE, READ BEFORE A CARD NEEDS IT: once as the page loads (TaskHubPage) and once he leaves its settings. A card drawn first and signed a
// beat later grew under his eyes, and a card keeps its size (cards.keeps_its_size). Several cards that open together share one read.
import api from "./api";
let going, last;
export const lastSignature = () => last;
export const readSignature = () => (going ??= api.get("/api/signature", { timeout: 5000 }).then((r) => { last = r.data || last; }).catch(() => {}).then(() => { going = null; return last; }));

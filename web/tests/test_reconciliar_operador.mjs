// Quick 261209-psh (auditoria 2026-12-09, M1/M2/M3): o iPhone logado adota o
// estado do Operador do servidor (appMode + agent) e só grava a troca de modo
// local depois que o servidor confirma (ou reverte no erro).
// Roda sem device: `node web/tests/test_reconciliar_operador.mjs`.
import { reconciliarOperador } from "../src/reconciliarOperador.js";

let fails = 0;
const ok = (name, cond) => { console.log((cond ? "ok " : "FALHOU ") + name); if (!cond) fails++; };
const KEYS = ["serverEnabled", "mode", "entradaAuto", "allocPct"];
const TERMO = { aceitoEm: "2026-12-01T00:00:00Z", versao: "1" };

// ---- pura -------------------------------------------------------------------
{
  const doc = { agent: { serverEnabled: true, mode: "executar", entradaAuto: true, local: 1 }, config: { appMode: "operador", operadorTermo: TERMO, notif: { radar: false } } };
  const r = reconciliarOperador(doc, { agent: { serverEnabled: false, mode: "sinalizar", entradaAuto: false }, config: { appMode: "estudo", notif: { radar: true } } }, KEYS);
  ok("agent do servidor vence (serverEnabled/mode/entradaAuto)", doc.agent.serverEnabled === false && doc.agent.mode === "sinalizar" && doc.agent.entradaAuto === false && r.agent);
  ok("chave fora de SERVER_KEYS fica", doc.agent.local === 1);
  ok("appMode do servidor vence (estudo)", doc.config.appMode === "estudo" && r.appMode);
  ok("notif do aparelho não é tocado", doc.config.notif.radar === false);
}
{
  const doc = { agent: {}, config: { appMode: "estudo", operadorTermo: null } };
  const r = reconciliarOperador(doc, { config: { appMode: "operador" } }, KEYS);
  ok("operador sem termo no servidor não liga", doc.config.appMode === "estudo" && !r.appMode);
  reconciliarOperador(doc, { config: { appMode: "operador", operadorTermo: TERMO } }, KEYS);
  ok("operador com termo do servidor liga e traz o termo", doc.config.appMode === "operador" && doc.config.operadorTermo.versao === "1");
}
{
  const doc = { agent: { mode: "executar" }, config: { appMode: "operador" } };
  const r = reconciliarOperador(doc, { config: { appMode: "lixo" }, agent: null }, KEYS);
  ok("lixo do servidor não muda nada", doc.config.appMode === "operador" && doc.agent.mode === "executar" && !r.appMode && !r.agent);
  ok("estado nulo é noop", !reconciliarOperador(doc, null, KEYS).appMode);
}

// ---- deviceStore real, fetch mockado -----------------------------------------
globalThis.CapacitorCustomPlatform = { name: "ios" };
const mem = new Map();
globalThis.localStorage = {
  getItem: (k) => (mem.has(k) ? mem.get(k) : null),
  setItem: (k, v) => { mem.set(k, String(v)); },
  removeItem: (k) => { mem.delete(k); },
};
let estadoSrv = {};
let falharConfig = false;
let segurarConfig = null;
const chamadas = [];
globalThis.fetch = async (url, opts) => {
  const method = (opts && opts.method) || "GET";
  chamadas.push({ url: String(url), method });
  if (/\/api\/config$/.test(url) && method === "PUT") {
    if (segurarConfig) await segurarConfig;
    if (falharConfig) return { ok: false, status: 503, text: async () => JSON.stringify({ detail: "indisponível" }) };
    return { ok: true, status: 200, text: async () => JSON.stringify({ ok: true }) };
  }
  if (/\/api\/state$/.test(url)) return { ok: true, status: 200, text: async () => JSON.stringify(estadoSrv) };
  return { ok: true, status: 200, text: async () => JSON.stringify({}) };
};
const { store } = await import("../src/persistence.js");
const sync = await import("../src/sync.js");
sync.saveToken("token-261209-psh");
store._setDeviceScope("u-psh");

{
  // M2: rede falha na troca de modo → local NÃO fica "operador".
  await store.putConfig({ operadorTermo: TERMO, appMode: "operador" });
  estadoSrv = { config: { appMode: "operador", operadorTermo: TERMO } };
  falharConfig = true;
  let erro = null;
  try { await store.putConfig({ appMode: "estudo" }); } catch (e) { erro = e; }
  falharConfig = false;
  ok("M2: erro do servidor sobe", erro instanceof Error);
  const s = await store.getState();
  ok("M2: modo local revertido ao valor anterior", s.config.appMode === "operador");
}
{
  // M1/M3: boot/getState logado adota o servidor.
  estadoSrv = { config: { appMode: "estudo" }, agent: { serverEnabled: true, mode: "sinalizar", entradaAuto: false, allocPct: 12 } };
  const s = await store.getState();
  ok("M1: appMode adotado do servidor", s.config.appMode === "estudo");
  ok("M3: agent adotado do servidor", s.agent.serverEnabled === true && s.agent.mode === "sinalizar" && s.agent.allocPct === 12);
}
{
  // corrida: getState que volta durante um putConfig em voo não desfaz a troca.
  estadoSrv = { config: { appMode: "estudo", operadorTermo: TERMO } };
  let soltar;
  segurarConfig = new Promise((r) => { soltar = r; });
  const pc = store.putConfig({ appMode: "operador" });
  const gs = store.getState();
  await new Promise((r) => setTimeout(r, 5));
  soltar(); segurarConfig = null;
  await pc;
  const r = await gs;
  ok("corrida: getState que volta com o PUT em voo não desfaz a troca", r.config.appMode === "operador");
}

console.log(fails === 0 ? "TODOS OK" : fails + " FALHA(S)");
process.exit(fails === 0 ? 0 : 1);

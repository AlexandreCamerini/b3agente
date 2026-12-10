// Quick 261209-psh (auditoria 2026-12-09, A7): `allocPct` não estava em
// SERVER_KEYS — o slider de alocação do iPhone nunca chegava ao servidor, que
// dimensionava a entrada automática com o default de 5%.
// Guardião estrutural: TODA chave que `agent.agent_params` lê do doc do agente
// precisa estar em SERVER_KEYS (senão é config que o iPhone mostra e o
// servidor ignora). Roda sem device: `node web/tests/test_agent_server_keys_alloc.mjs`.
import assert from "node:assert";
import { readFileSync } from "node:fs";

const here = new URL(".", import.meta.url);
const persist = readFileSync(new URL("../src/persistence.js", here), "utf8");
const agentPy = readFileSync(new URL("../../server/app/agent.py", here), "utf8");

const m = persist.match(/const SERVER_KEYS = \[([\s\S]*?)\];/);
assert.ok(m, "SERVER_KEYS não encontrado em persistence.js");
const serverKeys = new Set([...m[1].matchAll(/"([A-Za-z]+)"/g)].map((x) => x[1]));

const corpo = agentPy.split("def agent_params(")[1].split("\ndef ")[0];
const ret = corpo.slice(corpo.lastIndexOf("return {"));
const lidas = [...ret.matchAll(/^\s{8}"([A-Za-z]+)":/gm)].map((x) => x[1]);
assert.ok(lidas.length >= 10, `agent_params mudou de forma (${lidas.length} chaves lidas)`);

for (const k of lidas) assert.ok(serverKeys.has(k), `agent_params lê "${k}" mas SERVER_KEYS não envia`);
assert.ok(serverKeys.has("allocPct"), "allocPct em SERVER_KEYS");
console.log(`ok: ${lidas.length} chaves de agent_params cobertas por SERVER_KEYS (allocPct incluso)`);

// Quick 261210-sil (relato do Alex, 2026-12-10): no Operador, o alerta LOCAL
// de stop/alvo dizia "Execute a saída na corretora" enquanto o agente do
// servidor era quem devia executar — a ordem simulada não saía e o texto
// contradizia o princípio 2. Decisão do Alex: com o Operador no servidor
// ligado em "executar" e a regra do marco ligada, o alerta local daquele
// marco cala; o push do servidor (pós-execução) é a fonte da verdade.
// Trava a regra pura (espelho de agent.agent_params) e a fiação no watcher.
import { readFileSync } from "node:fs";
import { servidorExecutaMarco } from "../src/operadorIA.js";

const app = readFileSync(new URL("../src/App.jsx", import.meta.url), "utf8");
let fails = 0;
const ok = (n, c) => { console.log((c ? "ok " : "FALHOU ") + n); if (!c) fails++; };

const base = { logado: true, operador: true };
const AG = { serverEnabled: true, mode: "executar" };

ok("Operador + servidor ligado + executar → cala stop", servidorExecutaMarco({ ...base, agent: AG, tipo: "stop" }) === true);
ok("idem alvo", servidorExecutaMarco({ ...base, agent: AG, tipo: "alvo" }) === true);
ok("modo sinalizar → alerta local segue", servidorExecutaMarco({ ...base, agent: { ...AG, mode: "sinalizar" }, tipo: "stop" }) === false);
ok("servidor desligado → alerta local segue", servidorExecutaMarco({ ...base, agent: { ...AG, serverEnabled: false }, tipo: "stop" }) === false);
ok("sem conta → alerta local segue", servidorExecutaMarco({ ...base, logado: false, agent: AG, tipo: "stop" }) === false);
ok("Modo Estudo → alerta local segue (servidor força sinalizar)", servidorExecutaMarco({ ...base, operador: false, agent: AG, tipo: "stop" }) === false);
ok("mode ausente + autonomous → executar (espelho de agent_params)", servidorExecutaMarco({ ...base, agent: { serverEnabled: true, autonomous: true }, tipo: "stop" }) === true);
ok("mode ausente sem autonomous → sinalizar", servidorExecutaMarco({ ...base, agent: { serverEnabled: true }, tipo: "stop" }) === false);
ok("regra stop desligada → alerta de stop segue", servidorExecutaMarco({ ...base, agent: { ...AG, rules: { stop: false } }, tipo: "stop" }) === false);
ok("regra stop desligada não afeta alvo", servidorExecutaMarco({ ...base, agent: { ...AG, rules: { stop: false } }, tipo: "alvo" }) === true);
ok("tipo desconhecido → false", servidorExecutaMarco({ ...base, agent: AG, tipo: "variacao" }) === false);
ok("entrada inválida não quebra", servidorExecutaMarco() === false && servidorExecutaMarco({ ...base, agent: null, tipo: "stop" }) === false);

// fiação: o watcher consulta a regra antes de notificar stop/alvo
ok("App importa servidorExecutaMarco", app.includes('import { servidorExecutaMarco } from "./operadorIA.js"'));
ok("stop local condicionado a !calaStop", app.includes('if (!calaStop) notify.notifyIfEnabled(n, "stop"'));
ok("alvo local condicionado a !calaAlvo", app.includes('if (!calaAlvo) notify.notifyIfEnabled(n, "alvo"'));
ok("variação continua sem guarda", app.includes('if (st.varKey !== key) { notify.notifyIfEnabled(n, "variacao"'));

console.log(fails === 0 ? "TODOS OK" : fails + " FALHA(S)");
process.exit(fails === 0 ? 0 : 1);

// Quick 261209-psh (auditoria 2026-12-09, A8): `minhaProtecaoSemOperador`
// existia no /api/agent/status e nenhum arquivo de web/src lia. Trava a regra
// pura (espelho de agent.list_protecao_sem_operador) e a fiação do banner na
// Home (OperadorIACard) e na tela do Operador (AgenteScreen, booleano do
// servidor quando disponível). Roda sem device.
import { readFileSync } from "node:fs";
import { protecaoSemOperador, protecaoSemOperadorDoEstado } from "../src/operadorIA.js";
import { COPY } from "../src/copy.js";

const app = readFileSync(new URL("../src/App.jsx", import.meta.url), "utf8");
const agentPy = readFileSync(new URL("../../server/app/agent.py", import.meta.url), "utf8");
let fails = 0;
const ok = (n, c) => { console.log((c ? "ok " : "FALHOU ") + n); if (!c) fails++; };

const POS_STOP = [{ t: "PETR4", qty: 100, avg: 30, stop: 28, alvo: null }];
const POS_ALVO = [{ t: "VALE3", qty: 10, avg: 60, stop: null, alvo: 70 }];
const POS_NADA = [{ t: "ITUB4", qty: 10, avg: 30 }];

ok("stop armado + Operador desligado + logado → aviso", protecaoSemOperador({ agent: { serverEnabled: false }, positions: POS_STOP, logado: true }) === true);
ok("alvo armado também conta", protecaoSemOperador({ agent: { serverEnabled: false }, positions: POS_ALVO, logado: true }) === true);
ok("Operador ligado → sem aviso", protecaoSemOperador({ agent: { serverEnabled: true }, positions: POS_STOP, logado: true }) === false);
ok("sem conta → sem aviso (não há Operador no servidor)", protecaoSemOperador({ agent: { serverEnabled: false }, positions: POS_STOP, logado: false }) === false);
ok("posição sem stop/alvo → sem aviso", protecaoSemOperador({ agent: { serverEnabled: false }, positions: POS_NADA, logado: true }) === false);
ok("regra de stop desligada e só stop armado → sem aviso", protecaoSemOperador({ agent: { serverEnabled: false, rules: { stop: false, alvo: true } }, positions: POS_STOP, logado: true }) === false);
ok("regras stop e alvo desligadas → sem aviso", protecaoSemOperador({ agent: { serverEnabled: false, rules: { stop: false, alvo: false } }, positions: POS_ALVO, logado: true }) === false);
ok("entrada inválida não quebra", protecaoSemOperador() === false && protecaoSemOperador({ agent: null, positions: null, logado: true }) === false);

ok("atalho sobre data", protecaoSemOperadorDoEstado({ agent: { serverEnabled: false }, positions: POS_STOP }, true) === true && protecaoSemOperadorDoEstado(null, true) === false);

// espelho da regra do servidor: mesmas três condições
const corpo = agentPy.split("def list_protecao_sem_operador(")[1].split("\ndef ")[0];
ok("servidor: pula quem tem serverEnabled", /if ag\.get\("serverEnabled"\):\s*\n\s*continue/.test(corpo));
ok("servidor: exige regra stop ou alvo ligada", corpo.includes('if not (par["rules"]["stop"] or par["rules"]["alvo"])'));

// vocabulário por modo existe nos dois modos
for (const m of ["estudo", "operador"]) {
  const P = COPY[m].protecaoSemOperador;
  ok(`COPY.${m}.protecaoSemOperador tem título/texto/botão`, !!(P && P.aviso_titulo && P.aviso_texto && P.botao_ligar));
}

// fiação
const card = app.split("function OperadorIACard(")[1].split("\nfunction ")[0];
ok("Home: OperadorIACard calcula e mostra o banner", card.includes("protecaoSemOperadorDoEstado(data") && card.includes("<BannerProtecaoSemOperador"));
ok("Home: banner sem requisição nova (não chama agentStatus)", !card.includes("agentStatus"));
const tela = app.split("function AgenteScreen(")[1].split("\nfunction ")[0];
ok("Operador: usa minhaProtecaoSemOperador do servidor", tela.includes("srv.minhaProtecaoSemOperador"));
ok("Operador: botão do banner liga o Operador no servidor", /<BannerProtecaoSemOperador[^>]*onLigar=\{\(\) => setServer\(true\)\}/.test(tela));
const banner = app.split("function BannerProtecaoSemOperador(")[1].split("\nfunction ")[0];
ok("banner tem role=status e texto do copy", banner.includes('role="status"') && banner.includes("cp.protecaoSemOperador"));

console.log(fails === 0 ? "TODOS OK" : fails + " FALHA(S)");
process.exit(fails === 0 ? 0 : 1);

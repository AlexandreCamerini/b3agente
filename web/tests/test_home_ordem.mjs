// Guardião da ordem dos blocos da Home (EvolucaoScreen) — UI-SPEC "Tela de entrada".
// Lê App.jsx como texto. Roda sem build: `node web/tests/test_home_ordem.mjs`.
import { readFileSync } from "fs";
import { fileURLToPath } from "url";
import { dirname, join } from "path";

const here = dirname(fileURLToPath(import.meta.url));
const app = readFileSync(join(here, "..", "src", "App.jsx"), "utf8");
let fails = 0;
const ok = (name, cond) => { console.log((cond ? "ok " : "FALHOU ") + name); if (!cond) fails++; };

const ini = app.indexOf("function EvolucaoScreen");
const fim = app.indexOf("\nfunction ", ini + 10);
const evo = app.slice(ini, fim > 0 ? fim : undefined);

// Ordem: Cabeçalho, Onboarding, CapitalCurve, DiaNaBolsa, OperadorIA, Resumo,
// Carrossel, Oportunidade, FaixaDecisao, Coach, Desafio, Atalhos.
const ordem = [
  "cp.saudacao", "cp.welcomeTitulo", "<CapitalCurve", "<DiaNaBolsaCard", "<OperadorIACard",
  "RESUMO DO DIA", "cp.kickerSetups", "OPORTUNIDADE ADICIONAL", "<FaixaDecisao",
  "COACH · INSIGHT", "DESAFIO DA SEMANA", 'A.go("carteira")',
];
const pos = ordem.map((t) => evo.indexOf(t));
ordem.forEach((t, i) => ok(`presente: ${t}`, pos[i] >= 0));
for (let i = 1; i < ordem.length; i++) {
  ok(`ordem: ${ordem[i - 1]} antes de ${ordem[i]}`, pos[i - 1] >= 0 && pos[i] > pos[i - 1]);
}

const iBadge = evo.indexOf("<MarketStatusBadge");
ok("MarketStatusBadge no cabeçalho, antes de CapitalCurve", iBadge >= 0 && iBadge < pos[2]);
const iDeep = evo.indexOf("<DeepModal");
ok("DeepModal depois de OPORTUNIDADE ADICIONAL", iDeep > pos[7]);
ok("DeepModal antes de FaixaDecisao (move junto)", iDeep < pos[8]);

const conta = (s, t) => s.split(t).length - 1;
const unico = ["<CapitalCurve", "<DiaNaBolsaCard", "<OperadorIACard", "<MarketStatusBadge",
  "<DeepModal", "<FaixaDecisao", "RESUMO DO DIA", "OPORTUNIDADE ADICIONAL", "COACH · INSIGHT",
  "DESAFIO DA SEMANA", "cp.welcomeTitulo", "cp.kickerSetups"];
unico.forEach((t) => ok(`1x em EvolucaoScreen: ${t}`, conta(evo, t) === 1));

if (fails) { console.log(`\n${fails} falha(s)`); process.exit(1); }
console.log("\ntodos ok");

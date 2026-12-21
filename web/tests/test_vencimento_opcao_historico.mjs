// 2026-12-21 (opções vencidas) — o vencimento de opção não aparece como "Comprou ... a R$ 0,00".
// Guardião de `resumoOperacao`/`rotuloTipoHistorico` para h.kind==="opcao" && motivo==="vencimento"
// (função pura, sem campo novo: deriva de qty/price/pnl) + estático do pill no App.jsx.
// Roda sem build: `node web/tests/test_vencimento_opcao_historico.mjs`.
import { readFileSync } from "fs";
import { fileURLToPath } from "url";
import { dirname, join } from "path";
import { resumoOperacao, rotuloTipoHistorico, ehVencimentoOpcao } from "../src/finance.js";

const here = dirname(fileURLToPath(import.meta.url));
let fails = 0;
const ok = (name, cond) => { console.log((cond ? "ok " : "FALHOU ") + name); if (!cond) fails++; };

const base = { kind: "opcao", acao: "fechar", motivo: "vencimento", origem: "sistema", status: "executada" };

const otm = resumoOperacao({ ...base, type: "COMPRA", t: "PETRL518", qty: 1000, price: 0, pnl: 330 });
ok("call vendida vencida sem valor", otm === "A opção PETRL518 (1000) venceu sem valor. O prêmio recebido, R$ 330,00, ficou integralmente com você (resultado realizado, simulado).");
ok("não diz 'Comprou' nem 'a R$ 0,00'", !/Comprou|a R\$ 0,00/.test(otm));

const itm = resumoOperacao({ ...base, type: "COMPRA", t: "BBDCL159", qty: 100, price: 1.5, pnl: -30 });
ok("call vendida vencida ITM: recompra pelo intrínseco, sem exercício", itm === "A opção BBDCL159 (100) venceu dentro do dinheiro e foi recomprada pelo valor intrínseco de R$ 1,50 por ação (sem exercício simulado), com prejuízo de R$ 30,00.");

ok("put de proteção vencida sem valor: perda do prêmio",
  resumoOperacao({ ...base, type: "VENDA", t: "PETRR380", qty: 200, price: 0, pnl: -240 })
  === "A opção PETRR380 (200) venceu sem valor. O prêmio pago, R$ 240,00, foi a perda total desta posição (resultado realizado, simulado).");
ok("opção comprada vencida ITM: liquidada pelo intrínseco",
  resumoOperacao({ ...base, type: "VENDA", t: "PETRG380", qty: 100, price: 3, pnl: 120 })
  === "A opção PETRG380 (100) venceu e foi liquidada pelo valor intrínseco de R$ 3,00 por ação, com lucro de R$ 120,00.");
ok("sem pnl não inventa resultado", resumoOperacao({ ...base, type: "COMPRA", t: "X", qty: 100, price: 0, pnl: null }) === "A opção X (100) venceu sem valor.");

ok("rótulo da coluna: VENCIMENTO", rotuloTipoHistorico({ ...base, type: "COMPRA" }) === "VENCIMENTO");
ok("rótulo de compra/venda comuns intocado", rotuloTipoHistorico({ type: "COMPRA", t: "PETR4" }) === "COMPRA" && rotuloTipoHistorico({ type: "VENDA", kind: "opcao", motivo: "stop" }) === "VENDA");
ok("ehVencimentoOpcao exige kind opcao", !ehVencimentoOpcao({ type: "VENDA", motivo: "vencimento" }) && ehVencimentoOpcao(base));
ok("ação com motivo 'vencimento' (sem kind) segue a frase antiga (guardião C-06)",
  resumoOperacao({ type: "VENDA", t: "BBAS3", qty: 10, price: 1234.5, pnl: -5, motivo: "vencimento", status: "executada" })
  === "Vendeu 10 BBAS3 a R$ 1.234,50 no vencimento, com prejuízo de R$ 5,00.");

const app = readFileSync(join(here, "../src/App.jsx"), "utf8");
ok("App.jsx usa rotuloTipoHistorico no pill do histórico", /\{rotuloTipoHistorico\(h\)\}/.test(app));
ok("pill de vencimento é neutro (não verde/vermelho)", /ehVencimentoOpcao\(h\)\) \? T\.textFaint/.test(app));

console.log("\n" + (fails === 0 ? "TODOS OS TESTES DE VENCIMENTO DE OPÇÃO NO HISTÓRICO PASSARAM" : fails + " TESTE(S) FALHARAM"));
process.exit(fails === 0 ? 0 : 1);

// Guardião estático (Fase 53, plano 04, Gate 53-13 item 10 = (a), 2026-12-12).
//
// EXCEÇÃO ao guardrail de paridade deviceStore <-> serverStore do CLAUDE.md:
// posicaoId, stopCriadaEm, alvoCriadaEm, marcoNaoValidado e regra_id/execucao_id
// no histórico são campos de motor gravados SÓ pelo servidor (store.py). O
// deviceStore não os produz (não executa A1 em conta logada, H-07/D-06); só os
// ADOTA. Se _adotarCarteiraDoServidor passar a reconstruir a lista de posições
// (map/filter), os campos desconhecidos seriam apagados em silêncio e o motor
// perderia vigência e marca "não validado".
//
// Trava: o corpo de _adotarCarteiraDoServidor adota r.positions inteira.
// Roda sem device nem build: `node web/tests/test_motor_campos_servidor.mjs`.
import assert from "node:assert";
import { readFileSync } from "fs";
import { fileURLToPath } from "url";
import { dirname, join } from "path";

const here = dirname(fileURLToPath(import.meta.url));
const src = readFileSync(join(here, "..", "src", "persistence.js"), "utf8");

const ini = src.indexOf("function _adotarCarteiraDoServidor");
assert.ok(ini >= 0, "function _adotarCarteiraDoServidor sumiu de persistence.js");
const fim = src.indexOf("\n  }\n", ini);
assert.ok(fim > ini, "não achei o fim do corpo de _adotarCarteiraDoServidor");
const corpo = src.slice(ini, fim);

assert.ok(corpo.includes("doc.positions = r.positions;"),
  "_adotarCarteiraDoServidor deve adotar a lista inteira: `doc.positions = r.positions;`");
console.log("ok adota r.positions inteira");

assert.ok(!/r\.positions\s*\.\s*(map|filter)\s*\(/.test(corpo),
  "_adotarCarteiraDoServidor não pode aplicar .map/.filter a r.positions (apagaria campos do servidor)");
console.log("ok sem .map/.filter sobre r.positions");

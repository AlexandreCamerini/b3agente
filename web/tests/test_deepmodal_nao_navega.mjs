// Guardião: a análise profunda (DeepModal) é o RESULTADO na tela corrente.
// Pedir/fechar a leitura não navega; só o clique explícito em "Abrir na aba Mercado →".
// Roda sem build: `node web/tests/test_deepmodal_nao_navega.mjs`.
import { readFileSync } from "fs";
import { fileURLToPath } from "url";
import { dirname, join } from "path";

const here = dirname(fileURLToPath(import.meta.url));
const app = readFileSync(join(here, "..", "src", "App.jsx"), "utf8");

let fails = 0;
const ok = (name, cond) => { console.log((cond ? "ok " : "FALHOU ") + name); if (!cond) fails++; };

function bodyOf(src, anchor) {
  const at = src.indexOf(anchor);
  if (at < 0) return null;
  const open = src.indexOf("{", at + anchor.length);
  if (open < 0) return null;
  let depth = 0;
  for (let i = open; i < src.length; i++) {
    if (src[i] === "{") depth++;
    else if (src[i] === "}") { depth--; if (depth === 0) return src.slice(open, i + 1); }
  }
  return null;
}
const NAV = /setTab\(|openAvaliar|navigate\(|setCarteiraView\(|setPerfilView\(/;

// (a) runDeep não navega
const run = bodyOf(app, "const runDeep = useCallback(async (t) =>");
ok("(a) runDeep encontrado", !!run);
ok("(a) runDeep não navega (setTab/openAvaliar/navigate)", !!run && !NAV.test(run));
ok("(a) runDeep abre só o modal (setDeepFor)", !!run && run.includes("setDeepFor(t)"));

// (b) rótulo
const modal = bodyOf(app, "function DeepModal({ t, d, onClose, onAvaliar, cp })");
ok("(b) DeepModal encontrado", !!modal);
ok('(b) rótulo antigo "Análise completa →" removido do DeepModal', !!modal && !modal.includes("Análise completa →"));
ok('(b) rótulo explícito "Abrir na aba Mercado →" presente', !!modal && modal.includes("Abrir na aba Mercado →"));
ok("(b) estado sem dados: Não há dados suficientes para concluir.", !!modal && modal.includes("Não há dados suficientes para concluir."));

// (c) openAvaliar mantém addWatchlistTicker
const av = bodyOf(app, "openAvaliar: async (t) =>");
ok("(c) openAvaliar usa store.addWatchlistTicker", !!av && av.includes("addWatchlistTicker"));

// (d) fechar não navega
ok("(d) DeepModal só chama onAvaliar no botão rotulado; onClose não navega",
  !!modal && !NAV.test(modal) && (modal.match(/onClick=\{onClose\}/g) || []).length >= 2);
const uso = [...app.matchAll(/<DeepModal [^\n]*onClose=\{\(\) => ([^}]*)\}/g)].map((m) => m[1]);
ok("(d) onClose dos chamadores não navega", uso.length >= 2 && uso.every((b) => !NAV.test(b) && /^set\w+\((null|false)\)/.test(b)));

if (fails) { console.log("\n" + fails + " falha(s)"); process.exit(1); }
console.log("\ntodos ok");

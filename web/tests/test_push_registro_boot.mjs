// Quick 261209-psh (auditoria 2026-12-09, A4): registro automático do token de
// push no boot logado. Trava: o modo silencioso NUNCA pede permissão (só lê),
// noop sem permissão, registra e remove listeners quando concedida; e o App
// dispara o registro silencioso quando há conta, sem tocar o botão manual.
import assert from "node:assert";
import { readFileSync } from "node:fs";
import { registrarComPlugin } from "../src/notify.js";

const app = readFileSync(new URL("../src/App.jsx", import.meta.url), "utf8");
let n = 0;
const ok = (m) => { console.log("ok", m); n++; };

function plugin(receive) {
  const p = { pedidos: 0, checks: 0, registros: 0, removidos: 0, ls: {} };
  p.checkPermissions = async () => { p.checks++; return { receive }; };
  p.requestPermissions = async () => { p.pedidos++; return { receive }; };
  p.addListener = async (ev, fn) => { p.ls[ev] = fn; return { remove: () => { p.removidos++; } }; };
  p.register = () => { p.registros++; setTimeout(() => p.ls.registration && p.ls.registration({ value: "tok-abc" }), 5); };
  return p;
}

{
  const p = plugin("prompt");
  const enviados = [];
  const r = await registrarComPlugin(p, async (t) => { enviados.push(t); }, { silent: true });
  assert.strictEqual(r.skipped, true);
  assert.strictEqual(p.pedidos, 0, "silencioso nunca chama requestPermissions");
  assert.strictEqual(p.registros, 0);
  assert.deepStrictEqual(enviados, []);
  ok("silencioso sem permissão: noop, sem pedir permissão");
}
{
  const p = plugin("granted");
  const enviados = [];
  const r = await registrarComPlugin(p, async (t) => { enviados.push(t); return { apnsConfigured: true }; }, { silent: true });
  assert.deepStrictEqual(r, { ok: true, apnsConfigured: true });
  assert.strictEqual(p.pedidos, 0);
  assert.strictEqual(p.checks, 1);
  assert.deepStrictEqual(enviados, ["tok-abc"]);
  await new Promise((res) => setTimeout(res, 10));
  assert.strictEqual(p.removidos, 2, "listeners removidos ao resolver");
  ok("silencioso com permissão: registra o token e limpa listeners");
}
{
  const p = plugin("granted");
  await registrarComPlugin(p, async () => ({}));
  assert.strictEqual(p.pedidos, 1, "o botão manual segue pedindo permissão");
  ok("manual segue com requestPermissions");
}
{
  // O App liga o registro silencioso no boot logado (por conta), nativo só.
  const m = app.match(/useEffect\(\(\) => \{[\s\S]{0,900}?notify\.registerPush\(\(tk\) => store\.registerPushToken\(tk\), \{ silent: true \}\)[\s\S]{0,400}?\}, \[authUser && authUser\.id\]\);/);
  assert.ok(m, "efeito de registro silencioso dependente de authUser.id");
  assert.ok(!/silent: true[\s\S]{0,40}requestPermissions/.test(app));
  ok("App registra o token no boot logado");
}
console.log(`${n} ok`);

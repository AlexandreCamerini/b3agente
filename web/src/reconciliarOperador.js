// Quick 261209-psh (auditoria 2026-12-09, M1/M3): no iPhone logado o servidor
// é a autoridade do Operador — é ele que roda o ciclo com o app fechado. Antes
// o `deviceStore.getState()` adotava só a carteira: `appMode` e o `agent` do
// servidor nunca voltavam ao aparelho, e a Home podia mostrar "Operador ligado
// · Executar" com o servidor em `serverEnabled=false` ou `appMode=estudo`
// (o ciclo então só sinaliza). PURA: sem I/O; quem chama decide quando é
// seguro aplicar (nada de putConfig/putAgent em voo — ver persistence.js).
//
// Regras:
// - agent: cada chave de `serverKeys` presente no agent do servidor vence.
// - appMode: o do servidor vence quando é válido; "operador" só com o termo
//   do servidor junto (espelho de store.set_config: nunca Operador sem aceite).
// - notif e o resto do config NÃO são tocados (o aparelho é dono deles —
//   ver o comentário de putConfig sobre `c.notif`).
export function reconciliarOperador(doc, estadoServidor, serverKeys) {
  const out = { agent: false, appMode: false };
  if (!doc || !estadoServidor || typeof estadoServidor !== "object") return out;
  const ag = estadoServidor.agent;
  if (ag && typeof ag === "object" && doc.agent && typeof doc.agent === "object") {
    for (const k of serverKeys || []) {
      if (!(k in ag)) continue;
      if (JSON.stringify(doc.agent[k]) !== JSON.stringify(ag[k])) { doc.agent[k] = ag[k]; out.agent = true; }
    }
  }
  const cfgSrv = estadoServidor.config;
  if (cfgSrv && typeof cfgSrv === "object" && doc.config && typeof doc.config === "object") {
    const m = cfgSrv.appMode;
    if ((m === "estudo" || m === "operador") && m !== doc.config.appMode) {
      const termo = cfgSrv.operadorTermo;
      if (m === "estudo") { doc.config.appMode = "estudo"; out.appMode = true; }
      else if (termo && typeof termo === "object" && termo.aceitoEm && termo.versao) {
        doc.config.operadorTermo = { aceitoEm: String(termo.aceitoEm).slice(0, 40), versao: String(termo.versao).slice(0, 10) };
        doc.config.appMode = "operador";
        out.appMode = true;
      }
    }
  }
  return out;
}

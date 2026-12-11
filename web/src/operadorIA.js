// Onda K (2026-10-10, quick 261010-f51): estado do cartão "Operador IA" (Portfólio + Acompanhar).
// Espelha a regra do card-herói do AgenteScreen (App.jsx): o front só lê data.agent / login / modo;
// nada é calculado aqui além do rótulo. Sem I/O, sem número. "ligado" descreve a CONFIGURAÇÃO
// (serverEnabled && logado), nunca "rodando" — kill-switch global e último ciclo só existem em
// /api/agent/status e ficam fora do cartão (decisão pendente).
export function estadoOperadorIA({ agent, logado, operador } = {}) {
  if (!agent || typeof agent !== "object") return { codigo: "indisponivel", modo: null };
  if (!logado) return { codigo: "semConta", modo: null };
  const bruto = operador ? (agent.mode || (agent.autonomous ? "executar" : "sinalizar")) : "sinalizar";
  const modo = bruto === "executar" ? "executar" : "sinalizar";
  return { codigo: agent.serverEnabled ? "ligado" : "desligado", modo };
}

// Quick 261209-psh (auditoria 2026-12-09, A8): espelho PURO de
// `agent.list_protecao_sem_operador` (server/app/agent.py) para a Home avisar
// sem requisição nova: conta logada, Operador no servidor DESLIGADO e alguma
// posição com stop (regra stop ligada) ou alvo (regra alvo ligada) armado.
// Com o servidor à mão (`/api/agent/status.minhaProtecaoSemOperador`), a tela
// do Operador usa o booleano dele — este cálculo é o fallback.
export function protecaoSemOperador({ agent, positions, logado } = {}) {
  if (!logado || !agent || typeof agent !== "object" || agent.serverEnabled) return false;
  const rules = (agent.rules && typeof agent.rules === "object") ? agent.rules : {};
  const stopOn = rules.stop !== false;
  const alvoOn = rules.alvo !== false;
  if (!stopOn && !alvoOn) return false;
  return (Array.isArray(positions) ? positions : []).some((p) => p && (
    (stopOn && p.stop !== null && p.stop !== undefined) || (alvoOn && p.alvo !== null && p.alvo !== undefined)));
}

// Atalho sobre o `data` inteiro do app (Home): a leitura de agent/positions
// fica aqui, no módulo puro, e não no componente.
export function protecaoSemOperadorDoEstado(data, logado) {
  return protecaoSemOperador({ agent: data && data.agent, positions: data && data.positions, logado });
}

// Quick 261210-sil (relato do Alex, 2026-12-10): o alerta LOCAL de stop/alvo
// (watcher do App.jsx) dizia "Execute a saída na corretora" no Operador mesmo
// com o agente do servidor encarregado de executar — contradiz o princípio 2
// e compete com o push do servidor (que só sai DEPOIS de executar,
// agent.py `push_eventos_executados`). Decisão do Alex: com o Operador no servidor
// ligado em "executar" e a regra daquele marco ligada, o alerta local daquele
// marco fica em silêncio; o push do servidor é a fonte da verdade.
// Espelha `agent.agent_params` (trava de modo: fora do Operador é sempre
// "sinalizar"; mode ausente cai em `autonomous`) e as regras com default true.
// `tipo` = "stop" | "alvo". Sem conta não há servidor executando → false.
export function servidorExecutaMarco({ agent, logado, operador, tipo } = {}) {
  if (!logado || !operador || !agent || typeof agent !== "object" || !agent.serverEnabled) return false;
  const bruto = agent.mode === "executar" || agent.mode === "sinalizar"
    ? agent.mode : (agent.autonomous ? "executar" : "sinalizar");
  if (bruto !== "executar") return false;
  const rules = (agent.rules && typeof agent.rules === "object") ? agent.rules : {};
  if (tipo === "stop") return rules.stop !== false;
  if (tipo === "alvo") return rules.alvo !== false;
  return false;
}

import { useState, useEffect, useLayoutEffect, useRef, useCallback, useMemo, useId, createContext, useContext } from "react";
import { store, isNative, auth } from "./persistence.js";
import { hasSession } from "./sync.js"; // BLOCO 2: welcome exibe estado da sessão salva
import { defaultLlmPrompts } from "./catalog.js";
import { testServer, describeRuntimeConfig, getApiBase, PROD_BASE } from "./api.js";
import { createChart, ColorType, CrosshairMode, LineStyle } from "lightweight-charts";
import { sampleTechnicals } from "./demo.js";
import { DISCLAIMERS, TERMO_OPERADOR_VERSAO, TERMO_DESCOBERTO_VERSAO } from "./disclaimers.js";
import { diaNaBolsaTxt, copyFor, marcosPlanoTxt, retornoAcumuladoTxt, curvaEvolucaoTxt, historicoTxt, entradaAutoTxt, reconciliacaoTxt, reconciliacaoPorQueImporta, reconciliacaoPorQueImportaRotulo, estruturaCardTxt, cartaoPosicaoTxt, cartaoDidaticaTxt, execucaoForaPregaoTxt } from "./copy.js";
import { tickersComPernas, tickersSoComPernas, assinaturaEstrutura, estadoLeitura, mostraAvisoSemStop, mostraRR, valorRR, criarFilaLeituras, tipoPillTravada, chipVencimento, ddmmDeIso, tomDoEstado, dominioRegua, posRegua, sinalResultado, kickerResultadoSoAcoes, ancoraRotulo, estadoPrincipalV6, linhasResultadoV6, chipsMetaV6, rsSinalNbsp, fonteValorCabecalho, pctCapitalTexto, flipDuracaoMs, prefereMovimentoReduzido, faceInicial, pontoDoIndice, indiceNomeado, zonaVisual, rotulosSemColisao, colunasDaGrade, rsNbsp, nomeEmpresaCard, sigPosicaoLeitura, situacaoLeituraPlano } from "./estruturaCard.js";
import { varsCartaoV6, ALFA_ZONA_V6, ALFA_ZONA_MEIO_V6 } from "./cartaoV6Cores.js"; // 2026-10-01: cores do design v6 ESCOPADAS ao card (CSS vars no wrapper); não toca T/PALETTE
// Fase 41 (TELAS-01): registro único das 8 telas que o assistente conhece —
// BottomNav/petTela leem daqui nesta plano (41-02). Nota 2026-10-12 (quick
// 261012-09v): tourPassos/ajudaSecoes saíram (guia único); o mapa tela do app
// -> tela do guia mora em guiaNav.js (GUIA_DA_TELA_APP).
import { useEstadoMemorizado } from "./uiMemo.js";
import VoltarPadrao from "./VoltarPadrao.jsx"; // Onda B (2026-10-08): Voltar único // Onda B (2026-10-08): estado de UI que sobrevive à troca de aba (só sessão)
import { prioridadeAtencao, ordenarLinhas } from "./listaPosicoes.js"; // quick 261013-cqk (2026-10-13): prioridade/ordenação puras da lista de posições
// quick 261013-svo (2026-10-13): painel de atenção/hoje e evolução do resultado por posição (helpers puros)
import { CHAVE_NIVEL, resumoAtencao, filtroVigente, filtrarPorNivel, painelHoje } from "./painelPosicoes.js";
import { hojeBRT, reconstruirPosicao, periodoCandles, serieResultadoPosicao, geometriaSerie } from "./evolucaoPosicao.js";
import { useDialogA11y } from "./useDialogA11y.js"; // Onda A (2026-10-08): Esc + foco + devolução nos modais
import { defsDaBarra, telaDoAssistente } from "./telas.js";
import { profundidade, profundidadeDeTela, modalDoTopo, campoDeTextoFocado, subirNivel, reconciliarPilha, entradasOrfas, ehGestoVoltarBorda, chaveDeScroll, chaveDeTela, transicaoDe, classeDaTransicao } from "./navStack.js"; // Onda B (2026-10-08): voltar do sistema
import { Capacitor } from "@capacitor/core"; // Onda B: só getPlatform() p/ o gesto de borda no iOS
import { Markdown, MdInline } from "./markdown.jsx";
import { extentOf, linePath, lastVal } from "./chartutil.js";
import OpcoesScreen from "./opcoes/OpcoesScreen.jsx";
// Fase 32 (32-04): PropostaLastreada/FonteDoDadoProposta/ChipDaProposta/
// useAceiteLastreado deixaram de ser importados aqui — o único consumidor em
// App.jsx era `PropostaDaPosicao`, que morreu nesta fase (o ramo de proposta
// por posição migrou para `SubAbaOperar`, web/src/opcoes/OpcoesScreen.jsx,
// que já importa os quatro do módulo diretamente). `AtivoCard` (Watchlist/
// Radar) nunca consumiu este módulo — renderiza `OpcoesCamada`, que é outra
// coisa (ver comentário acima da chamada de OpcoesCamada em AtivoCard).
// Fase 31 (Plano 04, D-08): payoff do item nº 1 do bloco de curadoria —
// mesmo componente já em produção no caminho MCP (Fase 24/31-03), via o
// adaptador puro que traduz o envelope PT do motor interno pro envelope
// INGLÊS que este componente consome. Os imports de PayoffChart/
// estruturaParaPayoff que viviam aqui ficaram ÓRFÃOS depois que a Fase 32
// (32-02) moveu o bloco de curadoria (único consumidor em App.jsx) para
// web/src/opcoes/CuradoriaEstruturas.jsx, que já os importa diretamente —
// removidos (IN-01, 32-REVIEW.md, quick 260916-cod, 2026-09-16).
import { executarCandidato } from "./opcoes/executarCandidato.js";
// Onda H (2026-10-08, quick 261008-oos): geometria de eixo + legenda numerada comuns aos gráficos de payoff.
import { montarGeometria, PLOT_H, MARC_R, MARC_LINHA_H, MB_EIXO } from "./opcoes/payoffEixos.js";
import { useLarguraMedida, LegendaMarcadores } from "./opcoes/PayoffPrimitivas.jsx";
// Fase 32 (32-02): os três componentes cross-posição saíram de App.jsx para
// módulos de web/src/opcoes/ (ADR-027 Emenda 3) — OpcoesScreen.jsx não pode
// importar App.jsx, e App.jsx não pode importar OpcoesScreen.jsx (ciclo); um
// módulo terceiro que os dois importam é a fiação correta.
// Fase 32 (32-03): `OportunidadesOpcoes`/`CuradoriaEstruturas` saíram de
// CarteiraScreen — os dois blocos cross-carteira migraram para o topo da
// sub-aba Setups (web/src/opcoes/OpcoesScreen.jsx), que já os importa
// diretamente. Import removido daqui: App.jsx não os renderiza mais.
// Fase 32 (32-04): o import de `CandidatoOpcao` e o do hook de fan-out
// gate→proposta por ticker (módulo terceiro em web/src/opcoes/, ADR-027
// Emenda 3) saíram — os dois últimos consumidores (o card de detalhe de
// posição e a chamada em `CarteiraScreen`) foram removidos nesta fase.
// `SubAbaOperar` (web/src/opcoes/OpcoesScreen.jsx) importa os dois módulos
// diretamente.
import { BUILD_ID } from "./version.js";
import { atualizarServiceWorker } from "./swUpdate.js";
import GuiaTelas from "./GuiaTelas.jsx"; // quick 261011-l5x: guia das telas in-app (folha de tela cheia)
import { guiaIdDaTelaApp, novaAberturaBoris, ABERTURA_PRIMEIRO_USO } from "./guiaNav.js"; // quick 261012-09v: guia único (Bóris + 1º uso)
// carimbo no console: prova de qual build está rodando (device/web)
try { console.log("[b3] build", BUILD_ID); } catch { /* noop */ }
import { canAddTicker, canAnalyze, erroDeLimiteWatchlist, limiteDeWatchlist } from "./plan.js";
import { portfolioMetrics, dayReturnPct, equityCurve, pctDesdeBase, markPrice, sizingPlano, RR_MIN_TXT, historicoEstado, historicoDesatualizado, benchmarkSerie, concentracaoMaxima, qtyLivre, resumoOperacao, rotuloTipoHistorico, ehVencimentoOpcao, setupOperavel, metaDeEntrada, faixaDeLiquidez } from "./finance.js";
import * as notify from "./notify.js";
import { track, setAnalyticsUser, flush as flushAnalytics } from "./analytics.js"; // qa/47 (Fase 2)
import Boris from "./pet/Boris.jsx";
import BorisChat from "./pet/BorisChat.jsx";
import BorisIntro from "./pet/BorisIntro.jsx";
import { falarTexto, calarVoz, setVozConfig, listarVozes } from "./pet/vozBoris.js";
// Fase 38 (38-02): camada de entendimento extraída para módulo terceiro —
// importável também por opcoes/OpcoesScreen.jsx sem ciclo.
import { AiNote, SUBLINHADO, SetorAlvo, ConceitoSheet } from "./entendimento.jsx";
import { DiaNaBolsaCard, FaixaDecisao } from "./diaNaBolsa.jsx";
import { estadoOperadorIA } from "./operadorIA.js";
import { protecaoSemOperador, protecaoSemOperadorDoEstado } from "./operadorIA.js";   // 261209-psh (A8)
import { servidorExecutaMarco } from "./operadorIA.js";   // 261210-sil: alerta local cala quando o servidor executa
// Fase 38 (38-03): ponte kb×conceito — helper puro que valida o catálogo da
// KB buscado abaixo (ConceitoSheet importa o outro helper, verbeteDoCatalogo).
// Fase 38 (38-04, KB-01): filtrarVerbetes/agruparPorFamilia — filtros puros
// da tela de Glossário (TelaGlossario, logo acima de PerfilHub).
import { catalogoKbValido, filtrarVerbetes, agruparPorFamilia, ANCORAS_KB, verbeteDoCatalogo } from "./glossario.js";
// Fase 42 (CHIP-01/CHIP-02, HIER-01/HIER-02): camada pura de apresentação do
// sinal (web/src/sinal.js, 42-01) — consumida por SinalChip/LinhaContexto
// (42-03+); nenhuma inferência de lado/alinhamento acontece aqui.
import { regimeRotulo, ariaRegime, ariaFundamento, ariaManchete, rotuloAnel, ladoDoMotor, alinhamentoDoMotor } from "./sinal.js";

/* =============================================================================
   Boris+ — simulador EDUCACIONAL de paper trading da B3.
   Identidade "mesa de operações": fundo quase-preto, acento índigo (IA), números mono.
   Todo o estado é persistido no backend (sobrevive a reinício). A análise
   técnica é feita PELA LLM configurada, sob demanda, por ativo.
   Dinheiro simulado. Nada aqui é recomendação de investimento.
============================================================================= */

// Identidade "mesa de operações" em dois esquemas. DARK = mesa noturna;
// LIGHT = mesma identidade adaptada para leitura confortável (cores semânticas,
// contraste adequado — boas práticas iOS). DOM usa var(--x); gráficos (canvas/
// SVG) usam a paleta REAL via ThemeCtx, pois var() não resolve em canvas.
// Brand Book v2 (2026-08-08) — cores de MARCA. Não são tokens de tema nem de
// modo: o âmbar é do Bóris (logo, ícone, mascote) e o verde/rosa são o SINAL
// universal de compra/venda. "Não muda com tema ou modo", diz o Brand Book —
// por isso ficam fora de PALETTE/MODE_OPERADOR, que são justamente os dois
// eixos que mudam.
const BRAND = {
  amber: "#f2a93b", amberDark: "#c9791b",
  green: "#34d399", // compra
  red: "#f26d6d",   // venda
};
// Brand Book v2 formaliza DOIS EIXOS INDEPENDENTES:
//   1. TEMA (claro/escuro, segue o sistema operacional) — muda a base neutra.
//   2. MODO DE USO (Estudo/Operador) — muda a cor de ACENTO (MODE_* abaixo).
// A Fase 3 tinha colapsado parte disso: o Estudo usava o âmbar da marca como
// acento, então "cor de marca" e "cor de estado da UI" eram a mesma coisa. v2
// separa: o acento de modo substitui o âmbar em CTAs e destaques; o âmbar fica
// reservado à marca em qualquer tela.
//
// QUAIS acentos, porém, é decisão do Alex, e ela mudou em 08/08/2026 (paleta
// entregue hex a hex): Estudo = AZUL-ESVERDEADO (#2fa8a0 escuro / #1e7972
// claro), Operador = DOURADO (#d4af37 / #84671b). Antes eram o azul frio e o
// verde que o v2 sugeria. Ganho colateral: o verde deixou de acumular dois
// papéis — era acento do Operador E sinal de compra ao mesmo tempo, então um
// botão primário verde e um "+R$" verde diziam coisas diferentes com a mesma
// cor. Agora BRAND.green/BRAND.red só significam compra/venda, em modo nenhum
// eles são acento.
const PALETTE = {
  // Base = modo ESTUDO. O Operador entra como override em MODE_OPERADOR.
  // Neutros do dark e do light vêm literais do bloco "Design tokens" de v2:
  // --bg/--bg-2/--panel/--line/--ink/--muted/--muted-2. O light era a
  // pendência aberta da Fase 3 ("Brand Book só especifica dark") — v2 fecha.
  dark: {
    bgBase: "#10121a", bgPanel: "#161927", bgCard: "#1b1f2e", bgToast: "#1b1f2e",
    borderSubtle: "#2c3245", borderFaint: "#20242f", borderDashed: "#3a4258", borderToast: "#3a4258",
    textPrimary: "#eef1f8", textSecondary: "#c9d1e6", textMuted: "#9aa3bd", textDim: "#8890a8",
    // FIX-C16 (REPORT-01): o hex antigo media 4,24:1 contra bgBase — pior
    // contra bgCard (3,71:1), abaixo do mínimo AA 4.5:1. Este é o mesmo tom
    // com luminosidade ajustada (mesma metodologia do acento, ver comentário
    // acima em BRAND/PALETTE): 5,19:1/4,85:1/4,55:1 (pior caso bgCard).
    textFaint: "#7f86a2", textBright: "#f6f8fc",
    accent: "#2fa8a0", accentSoft: "#5cc4bd", positive: BRAND.green, negative: BRAND.red,
    knob: "#20242f", navDotIdle: "#2c3245", confirmOkText: "#04251a",
    accentTint: "rgba(47,168,160,0.14)", accentTintHi: "rgba(47,168,160,0.26)", accentTint10: "rgba(47,168,160,0.10)",
    positiveTint: "rgba(52,211,153,0.12)", positiveTint10: "rgba(52,211,153,0.10)",
    negativeTint: "rgba(242,109,109,0.12)", negativeTint10: "rgba(242,109,109,0.10)",
    scrim: "rgba(5,6,10,0.68)",
    shadowFab: "rgba(0,0,0,0.45)", // Fase 22 (SYS-03): o valor que estava hardcoded no PetFab desde 2026-08-08 — o tema escuro não muda de aparência, só de origem.
    chartGrid: "rgba(255,255,255,0.04)", chartBorder: "rgba(255,255,255,0.08)", chartAxis: "#6f7797", lineSubtle: "rgba(255,255,255,0.18)", onAccent: "#04231f",
    warn: "#fbbf24", // qa/34: âmbar de aviso (diário/logs) — antes hex solto fora do token system
    warnTint10: "rgba(251,191,36,0.10)", // Fase 42 (COR-01/D-03): tint do estado inelegível — 7,98:1 (estudo) / 8,64:1 (Operador), ver 42-UI-SPEC.md
  },
  light: {
    // Neutros literais de v2. Antes o painel e o card eram os dois #ffffff —
    // v2 separa --bg-2 (#eef0f7) de --panel (#ffffff), então o painel volta a
    // ter um degrau de profundidade sobre o card, como no dark.
    bgBase: "#f7f8fc", bgPanel: "#eef0f7", bgCard: "#ffffff", bgToast: "#222936",
    borderSubtle: "#e2e5f0", borderFaint: "#edeff5", borderDashed: "#d3d8e6", borderToast: "#39414f",
    // 2026-09-06: achado COLATERAL da Fase 4 (FIX-C16), fora do escopo do
    // C-16 original — aquele fix corrigiu textFaint nesta mesma paleta mas
    // não tocou textDim, que seguiu reprovando AA por todo o v1.1 e o v1.5.
    // O hex antigo media 4,51:1/4,20:1 (reprova, pior caso bgPanel)/4,79:1.
    // Este é o mesmo tom com luminosidade ajustada: 5,01:1/4,67:1/5,32:1
    // (pior caso bgPanel). Com textFaint já em 4,56:1, o textDim a 4,20:1
    // invertia a hierarquia visual pretendida no tema claro — o token que
    // deveria ler mais apagado contrastava mais que o outro.
    textPrimary: "#10121a", textSecondary: "#2d3444", textMuted: "#5b6178", textDim: "#646b7f",
    // FIX-C16 (REPORT-01): o hex antigo media 3,68:1 contra bgBase — pior
    // contra bgPanel (3,43:1), abaixo do mínimo AA 4.5:1. Este é o mesmo tom
    // com luminosidade ajustada: 4,89:1/4,56:1 (pior caso bgPanel)/5,19:1.
    textFaint: "#666c85", textBright: "#080a12",
    // Acento do Estudo no claro: #2f6fe0 é o hex literal de v2 (AA 4,70 sobre
    // #ffffff). positive/negative NÃO são o verde/rosa crus da marca aqui: em
    // fundo claro eles medem 1,92:1 e 2,92:1, e neste app essas duas cores são
    // TEXTO em 72 lugares (valores de P&L), não só badge. Estes são os tons
    // mais próximos da marca que passam AA — mesma matiz, luminosidade menor.
    // Ver o bloco "sinal universal" no relatório da entrega.
    // 2026-10-08 (Onda A/A3): a medição acima valia para o par original; contra o PIOR
    // fundo (bgBase/bgPanel/bgCard) positive/negative/accent/warn mediam 4,19/4,21/4,34/4,32:1
    // (Operador 4,10-4,25) — reprovavam AA. Escurecidos (mesmo matiz/saturação, só
    // luminosidade): accent #1f7d76 -> #1e7972, positive #1c825d -> #1a7956, negative
    // #c6464c -> #c03b42, warn #a16207 -> #995d07; agora >= 4,57:1 em todos os fundos do
    // claro. Tema escuro intocado. Guardião: test_ui_onda_a.mjs (parte 3).
    accent: "#1e7972", accentSoft: "#166861", positive: "#1a7956", negative: "#c03b42",
    knob: "#dfe3ee", navDotIdle: "#c4cad8", confirmOkText: "#ffffff",
    accentTint: "rgba(30,121,114,0.12)", accentTintHi: "rgba(30,121,114,0.20)", accentTint10: "rgba(30,121,114,0.10)",
    positiveTint: "rgba(26,121,86,0.12)", positiveTint10: "rgba(26,121,86,0.10)",
    negativeTint: "rgba(192,59,66,0.12)", negativeTint10: "rgba(192,59,66,0.10)",
    scrim: "rgba(15,20,28,0.45)",
    shadowFab: "rgba(15,20,28,0.22)", // Fase 22 (SYS-03): mais leve que o scrim claro (0.45). Um halo preto forte sobre o bgBase quase branco lê como borrão, não como separação; o scrim é calibrado para overlay de tela cheia, não para drop-shadow de 54px. Valor de PARTIDA — a calibragem final é a checagem visual do plano 22-04.
    chartGrid: "rgba(0,0,0,0.05)", chartBorder: "rgba(0,0,0,0.10)", chartAxis: "#8a90a0", lineSubtle: "rgba(0,0,0,0.16)", onAccent: "#ffffff",
    warn: "#995d07", // qa/34: âmbar de aviso legível sobre fundo claro. 2026-10-08 (Onda A/A3): #a16207 media 4,32:1 (Operador 4,23) — #995d07 mede 4,59-4,70:1 (pior caso bgPanel/bgBase)
    warnTint10: "rgba(153,93,7,0.04)", // Fase 42 (COR-01/D-03): alpha 4% — 4,68:1 nas 2 combinações (mesmo bgCard #ffffff); alternativa 3,6% = 4,70:1 registrada como DP-1 do checkpoint 42-06
  },
};
const VARKEY = (k) => "--" + k.replace(/[A-Z]/g, (c) => "-" + c.toLowerCase());
// T mantém as MESMAS chaves, mas aponta para var(--x) — nenhum uso T.x muda.
const T = Object.fromEntries(Object.keys(PALETTE.dark).map((k) => [k, `var(${VARKEY(k)})`]));
const themeVarBlock = (name) => Object.entries(PALETTE[name]).map(([k, v]) => `${VARKEY(k)}:${v}`).join(";");
// FASE 8B (B2) — identidade do MODO OPERADOR: verde-mercado sobre grafite mais
// frio. Como TODA a UI lê var(--x), o modo é um OVERRIDE de variáveis por cima
// do tema (dark/light) — nenhum uso de T.x muda; a troca anima via transition.
// Valores IGUAIS ao mock aprovado (qa/mocks/dois-apps-em-um.html): fundo
// grafite frio, cards #10161a, textos frios, verde #22c55e como acento E
// como positivo, vermelho #ef4444 — identidade impossível de confundir.
const MODE_OPERADOR = {
  // O Operador é o eixo "modo de uso": acento DOURADO (#d4af37 escuro /
  // #8a6c1c claro), independente do tema — paleta entregue pelo Alex em
  // 08/08/2026, no lugar do verde que o Brand Book v2 sugeria. A leitura é
  // direta: dourado = mesa/dinheiro no Operador, azul-esverdeado = estudo.
  // Além de separar melhor os dois modos (matizes opostas, não dois tons da
  // mesma família), tira do verde o papel duplo de acento E sinal de compra.
  // A diferenciação de leiaute continua: fundo/cartão/borda seguem mais frios
  // que os do Estudo.
  dark: {
    bgBase: "#0a0c12", bgPanel: "#10131c", bgCard: "#141926", bgToast: "#141926",
    borderSubtle: "#242c40", borderFaint: "#1a2030", borderDashed: "#323c54", borderToast: "#323c54",
    // FIX-C16 (REPORT-01): mesma chave/mesmo call site do Estudo, override
    // do Modo Operador — o hex antigo media 3,20-3,56:1 (pior que o par do
    // Estudo), abaixo de AA. Este passa: 4,564:1 pior caso (bgCard).
    textMuted: "#93a3c0", textDim: "#8492ac", textFaint: "#7581a8",
    accent: "#d4af37", accentSoft: "#e6c766",
    positive: BRAND.green, negative: BRAND.red,
    accentTint: "rgba(212,175,55,0.14)", accentTintHi: "rgba(212,175,55,0.26)", accentTint10: "rgba(212,175,55,0.10)",
    positiveTint: "rgba(52,211,153,0.13)", positiveTint10: "rgba(52,211,153,0.10)",
    negativeTint: "rgba(242,109,109,0.13)", negativeTint10: "rgba(242,109,109,0.10)",
    onAccent: "#241b06", knob: "#1a2030", navDotIdle: "#242c40", chartAxis: "#5b6890",
  },
  light: {
    // qa/32: faltavam bgBase/bgPanel/borders/text — o override em LIGHT só
    // trocava acento/positivo/negativo, então Estudo × Operador ficavam com
    // o MESMO chrome (fundo/cartão/bordas/texto) em tema claro. Mesma lógica
    // relativa do dark (base levemente mais fria/grafite que o Estudo).
    // Base neutra do Operador no claro: mesma lógica relativa do dark (um
    // degrau mais frio/grafite que o Estudo), agora derivada dos neutros de v2.
    bgBase: "#f2f6f4", bgPanel: "#e9efec", bgCard: "#ffffff", bgToast: "#16211c",
    borderSubtle: "#dce5e1", borderFaint: "#e8efec", borderDashed: "#c8d6d0", borderToast: "#24483a",
    // FIX-C16 (REPORT-01): mesma chave/mesmo call site do Estudo, override
    // do Modo Operador — o hex antigo media 3,11-3,62:1, abaixo de AA. Este
    // passa: 4,566:1 pior caso (bgPanel).
    textMuted: "#4f5f5a", textDim: "#5c6d67", textFaint: "#616e6a",
    // O Alex passou #9c7a1f para o dourado no claro; ele mede 4,03:1 sobre
    // #ffffff — reprova AA (4,5) tanto como texto quanto como fundo de CTA com
    // rótulo branco, e o rótulo do botão primário tem 15px em negrito, longe do
    // limiar de "texto grande" que aceitaria 3:1. #8a6c1c é o MESMO dourado
    // (matiz 44° preservada), só um degrau mais escuro, e passa (4,93:1 sobre o
    // card branco — contra o pior fundo, bgPanel, eram 4,25:1; 2026-10-08, Onda A/A3:
    // hoje #84671b, 4,58:1 no pior caso, mesmo matiz). Foi o
    // único dos quatro acentos que precisou de ajuste — os outros três entraram
    // exatamente como vieram. Mesmo critério aplicado ao positive/negative do
    // tema claro, e medido por test_brand_book_v2_tokens.mjs.
    accent: "#84671b", accentSoft: "#7d621a",
    positive: "#1a7956", negative: "#c03b42",
    accentTint: "rgba(132,103,27,0.12)", accentTintHi: "rgba(132,103,27,0.20)", accentTint10: "rgba(132,103,27,0.10)",
    positiveTint: "rgba(26,121,86,0.12)", positiveTint10: "rgba(26,121,86,0.10)",
    negativeTint: "rgba(192,59,66,0.12)", negativeTint10: "rgba(192,59,66,0.10)",
    onAccent: "#ffffff", knob: "#dce5e1", navDotIdle: "#c8d6d0", chartAxis: "#7a8b85",
  },
};
const modeVarBlock = (name) => Object.entries(MODE_OPERADOR[name]).map(([k, v]) => `${VARKEY(k)}:${v}`).join(";");
const THEME_CSS = `.b3-theme-dark{${themeVarBlock("dark")}} .b3-theme-light{${themeVarBlock("light")}}`
  + ` .b3-mode-operador.b3-theme-dark{${modeVarBlock("dark")}} .b3-mode-operador.b3-theme-light{${modeVarBlock("light")}}`;
// FASE 8B (N1 — fix da identidade parcial): o contexto carrega TEMA + MODO.
// Gráficos/canvas não resolvem var(--x) — liam PALETTE crua e ficavam AZUIS
// no Modo Operador enquanto o resto da UI ficava verde. usePalette agora
// mescla o override do modo: identidade completa em TODAS as superfícies.
const ThemeCtx = createContext({ key: "dark", mode: "estudo" });
const useThemeKey = () => {
  const v = useContext(ThemeCtx);
  return typeof v === "string" ? v : (v && v.key) || "dark";
};
// Mescla PURA de tema + modo. Extraída do hook na aba-opcoes F2 (2026-09-10)
// porque `App()` precisa da MESMA paleta para colocar em `ctx.palette` — e
// App() não pode chamar `usePalette()`: o `ThemeCtx.Provider` é montado
// DENTRO do return dele, então o hook leria o contexto default (dark/estudo)
// e a aba Opções desenharia com a paleta errada em tema claro ou Operador.
const paletteFor = (key, mode) => {
  const base = PALETTE[key] || PALETTE.dark;
  return mode === "operador" ? { ...base, ...(MODE_OPERADOR[key] || {}) } : base;
};
const usePalette = () => {
  const v = useContext(ThemeCtx);
  const key = typeof v === "string" ? v : (v && v.key) || "dark";
  const mode = typeof v === "string" ? "estudo" : (v && v.mode) || "estudo";
  return paletteFor(key, mode);
};

// Logo do app: símbolo estático do Brand Book (Fase 3, 2026-08-08) — o rosto
// do Bóris (óculos redondos + tufos de orelha) com o "+" como selo colado à
// armação. Substitui o ícone antigo (candle+ticker-tape da era "Boris+").
// Usado nos contextos "estáticos" que o Brand Book reserva pro símbolo (não
// a animação): cabeçalho, telas de auth/onboarding — tudo abaixo de ~64px
// onde a coruja animada (Boris.jsx) perderia legibilidade.
function LogoMark({ size = 32, radius }) {
  // Brand Book v2, regra explícita: "nunca recolorir os óculos fora do âmbar
  // da marca". Até a Fase 3 os óculos/bico/selo seguiam o acento do MODO
  // (viravam verde no Operador) — v2 fecha essa porta: o âmbar é identidade de
  // marca, não estado de UI, então o símbolo é idêntico em Estudo e Operador,
  // claro e escuro. Rosto/orelhas seguem no azul-marinho fixo ("pele" do Bóris).
  const r = radius != null ? radius : Math.round(size * 0.26);
  const rx = (r / size) * 64;
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" fill="none" aria-hidden role="img" style={{ display: "block", flex: "none" }}>
      <rect x="0" y="0" width="64" height="64" rx={rx} fill="#161927" />
      {/* tufos de orelha */}
      <path d="M14 16 L22 27 L10 27 Z" fill="#2a3a6b" />
      <path d="M50 16 L42 27 L54 27 Z" fill="#2a3a6b" />
      {/* rosto */}
      <circle cx="32" cy="34" r="26" fill="#2a3a6b" />
      {/* óculos redondos */}
      <circle cx="22" cy="32" r="10" fill="none" stroke={BRAND.amber} strokeWidth="3.2" />
      <circle cx="42" cy="32" r="10" fill="none" stroke={BRAND.amber} strokeWidth="3.2" />
      <path d="M30 32 Q32 29 34 32" fill="none" stroke={BRAND.amber} strokeWidth="3.2" />
      <circle cx="22" cy="32" r="4" fill="#eef1f8" />
      <circle cx="42" cy="32" r="4" fill="#eef1f8" />
      {/* bico */}
      <path d="M32 42 L27.5 49 L36.5 49 Z" fill={BRAND.amber} />
      {/* selo "+" */}
      <circle cx="51" cy="50" r="10" fill="#161927" />
      <circle cx="51" cy="50" r="9" fill={BRAND.amber} />
      <path d="M51 45.5V54.5M46.5 50H55.5" stroke="#161927" strokeWidth="2.4" strokeLinecap="round" />
    </svg>
  );
}
// BLOCO D — login persistido: lembra APENAS o último e-mail (nunca a senha;
// a senha fica no Chaveiro do iOS via AutoFill + na sessão persistida).
const LAST_EMAIL_KEY = "b3-last-email";
function loadLastEmail() { try { return localStorage.getItem(LAST_EMAIL_KEY) || ""; } catch { return ""; } }
function saveLastEmail(e) { try { const v = String(e || "").trim(); if (v) localStorage.setItem(LAST_EMAIL_KEY, v); } catch { /* ignore */ } }

const MONO = "ui-monospace,'SF Mono',Menlo,Consolas,monospace";
// Fase 3 (rebranding Boris+, 2026-08-08): corpo do app em Nunito (marca) —
// stack de sistema como fallback se a fonte não carregar (offline no
// WKWebView, por exemplo); mesmo princípio de qualquer outro dado remoto
// deste app, nunca trava por falta de rede.
const SANS = "'Nunito', -apple-system, system-ui, 'Segoe UI', Helvetica, Arial, sans-serif";
// Display: Fredoka 600 — títulos, wordmark, números de destaque (Brand Book).
const DISPLAY = "'Fredoka', " + SANS;
// Fase 20 (SYS-04): teto de largura do conteúdo em telas grandes. O BottomNav
// já praticava 720px; a área de conteúdo pós-login usava 1060px, um segundo
// número sem relação com o primeiro. Uma constante única evita a deriva entre
// os dois — mudar o teto passa a ser uma edição, não uma caça a literais.
const CONTENT_MAX_WIDTH = "720px";
// Fase 20 (TYPO-02): escala numérica nomeada, aprovada na sessão de design
// desta fase (20-CONTEXT.md). Só tamanho e peso — sem lineHeight, color ou
// fontFamily — para poder ser combinada por spread com o que cada call site
// já declara. numBody já tem consumidor real (patrimônio do Topbar);
// numHero/numMicro ficam declarados aqui para as Fases 21/22 consumirem
// quando migrarem Histórico, Watchlist e Portfólio tela a tela — deferimento
// explícito registrado em 20-CONTEXT.md, não esquecimento.
const numHero = { fontSize: "34px", fontWeight: 700 };
const numBody = { fontSize: "18px", fontWeight: 700 };
const numMicro = { fontSize: "13px", fontWeight: 600 };
// Boris+: o "+" do wordmark é o acento fixo da marca — âmbar chapado
// (--brand-amber), NUNCA gradiente e NUNCA a cor do modo. Antes (marca
// "Boris+") o "IA" seguia o acento do modo (`IA_GRAD`, azul→ciano/degradê); o "+" é
// identidade de marca, não estado de UI — fica igual em Estudo e Operador.
const PLUS_STYLE = { color: BRAND.amber };

const nf2 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const price = (n) => (n == null || isNaN(n) ? "—" : nf2.format(n));
const money = (n) => (n == null || isNaN(n) ? "—" : "R$ " + nf2.format(n));
const moneySigned = (n) => (n == null || isNaN(n) ? "—" : (n >= 0 ? "+R$ " : "−R$ ") + nf2.format(Math.abs(n)));
const pct = (n) => (n == null || isNaN(n) ? "—" : (n >= 0 ? "+" : "−") + Math.abs(n).toFixed(2).replace(".", ",") + "%");

// Quick 261006-dvf (2026-10-06): frase de origem da base do retorno acumulado
// (texto vem de copy.js ↔ skill_ref.RETORNO_ACUMULADO; aqui só escolhe o estado
// e formata a data). `carimbada` simples não ganha linha (devolve null); janela
// reiniciada por aporte/retirada vira `carimbada_reinicio` (a frase não pode
// dizer "desde o capital inicial").
function fraseRetornoAcumulado(ec, operador) {
  let estado = ec.baseOrigem;
  if (estado === "carimbada") {
    if (!(ec.baseInicio > 0)) return null;
    estado = "carimbada_reinicio";
  }
  const m = typeof ec.baseDesde === "string" && ec.baseDesde.match(/^(\d{4})-(\d{2})-(\d{2})/);
  const desde = m ? `${m[3]}/${m[2]}/${m[1]}` : "";
  return retornoAcumuladoTxt(operador ? "operador" : "estudo", estado, { pct: pct(ec.retAcum), desde });
}

// Plano 04-07 (FIX-C05): acima deste percentual de concentração num único
// ativo, a Carteira avisa (aviso educacional, não bloqueio — CONTEXT.md).
// Constante nomeada e única, não número mágico inline.
const LIMIAR_CONCENTRACAO = 50;

// Quick 260906-vf9 (C-09, REPORT-01): acima deste percentual de drawdown
// (desde o pico), o card de Patrimônio Simulado avisa — aviso educacional,
// não bloqueio, mesma disciplina de LIMIAR_CONCENTRACAO acima. Limiar
// decidido pelo orquestrador (15%), não reaberto aqui.
const LIMIAR_DRAWDOWN_ALERTA = 15;

// Fase 50 D-04: localProposal removida — o único número de stop/alvo é o do motor
// (setups.marcos_*, via store.marcos). A IA explica; não escolhe nem estima.
const card = { background: T.bgCard, border: `1px solid ${T.borderSubtle}`, borderRadius: "12px" };
const kicker = { fontSize: "10px", color: T.textFaint, letterSpacing: "0.06em" };
// Fase 22 (SYS-01): padrão ÚNICO de rolagem horizontal do app. Todo trilho
// passa por aqui — overflowX solto (fora deste helper) não deve existir em
// nenhum outro lugar de App.jsx (o guardião da Fase 22 trava isso).
// `extra` é mesclado por último: gap/margin/padding/scrollbarWidth e, no
// caso do HERO-CARROSSEL, o override de scrollSnapType.
const carouselTrackStyle = (extra) => ({
  display: "flex",
  overflowX: "auto",
  scrollSnapType: "x proximity",
  WebkitOverflowScrolling: "touch",
  ...extra,
});
// `align`: "start" para trilhos de navegar/comparar (o padrão); "center"
// só para o HERO-CARROSSEL, único trilho de foco em um card dominante.
const carouselItemStyle = (align = "start") => ({ scrollSnapAlign: align });
const field = { width: "100%", padding: "10px 11px", background: T.bgBase, border: `1px solid ${T.borderSubtle}`, borderRadius: "8px", color: T.textPrimary };

function GlobalStyle() {
  return (
    <style>{`
      ${THEME_CSS}
      .b3-theme-dark{ color-scheme:dark; }
      .b3-theme-light{ color-scheme:light; }
      html,body,#root{ height:100%; }
      body{ margin:0; background:${T.bgBase}; color:${T.textPrimary}; }
      .b3 *{ box-sizing:border-box; }
      .b3-shell{ height:100vh; height:100dvh; overflow-x:hidden; }
      .b3{ transition:background .25s ease, color .25s ease; }
      .b3 button{ font:inherit; color:inherit; cursor:pointer; transition:filter .12s ease, transform .05s ease; user-select:none; -webkit-user-select:none; }
      .b3 button:active:not(:disabled){ transform:translateY(1px); filter:brightness(1.12); }
      .b3 button:disabled{ cursor:default; opacity:.6; }
      /* Botão de submit do login: desabilitado já se distingue por fundo/cor
         (T.bgCard + T.textMuted); o .6 global derrubava o contraste a ~3:1. */
      .b3 button.b3-semdim:disabled{ opacity:1; }
      /* FASE 8B (UX): sem o flash cinza de toque do iOS; inputs com 16px para
         o Safari NÃO dar zoom automático ao focar (pulo de tela clássico). */
      .b3, .b3 *{ -webkit-tap-highlight-color: transparent; }
      /* Fase 20 (TYPO-01): dígitos de largura fixa em todo valor financeiro
         que já usa o stack MONO. font-variant-numeric não é um valor de
         font-family, então não cabe dentro da constante MONO — precisa de
         regra própria. O seletor de atributo casa com a substring literal
         "ui-monospace" que o React serializa no style inline sempre que um
         call site declara MONO como fontFamily — cobre os 151 pontos do
         arquivo sem editar nenhum deles. A propriedade é herdada, o que cobre
         o caso em que MONO está no container da linha e os dígitos estão em
         filhos (Histórico). */
      .b3 [style*="ui-monospace"]{ font-variant-numeric: tabular-nums; }
      .b3 input,.b3 textarea,.b3 select{ font:inherit; font-size:16px; }
      /* …mas a regra acima vinha sendo DERROTADA: um fontSize inline no style
         do elemento tem precedência sobre a folha de estilo, e quase todo campo
         do app tem um. O sintoma era o app ficar ampliado depois de usar o chat
         — o iOS dá zoom ao focar campo com fonte < 16px e não desfaz ao sair.
         Em tela de toque a regra passa a vencer o inline; no ponteiro fino
         (desktop) os tamanhos densos dos painéis de config seguem valendo.
         Preferido a travar maximum-scale no viewport, que tiraria o
         pinch-zoom de quem precisa ampliar. */
      @media (pointer: coarse){
        .b3 input,.b3 textarea,.b3 select{ font-size:16px !important; }
      }
      /* FASE 8B (B2): troca de modo com transição suave — a classe entra por
         ~450ms só durante a troca (não pesa nas interações normais). */
      .b3-mode-switch, .b3-mode-switch *{ transition: background-color .35s ease, color .35s ease, border-color .35s ease, fill .35s ease !important; }
      .b3 textarea{ resize:vertical; }
      .b3 :focus-visible{ outline:2px solid ${T.accent}; outline-offset:2px; border-radius:4px; }
      .b3 ::-webkit-scrollbar{ width:10px; height:10px; }
      .b3 ::-webkit-scrollbar-thumb{ background:${T.borderSubtle}; border-radius:6px; }
      @keyframes b3spin{ to{ transform:rotate(360deg); } }
      .b3 .spin{ animation:b3spin .8s linear infinite; }
      @keyframes b3shimmer{ 0%{ background-position:-200px 0; } 100%{ background-position:200px 0; } }
      .b3 .sk{ border-radius:6px; background:linear-gradient(90deg, ${T.bgPanel} 25%, ${T.borderSubtle} 37%, ${T.bgPanel} 63%); background-size:400px 100%; animation:b3shimmer 1.2s linear infinite; }
      @keyframes b3tt{ from{ transform:translateX(0); } to{ transform:translateX(-50%); } }
      .b3 .tt-track{ animation:b3tt 52s linear infinite; }
      @keyframes b3cardEnter{ from{ opacity:0; transform:translateY(8px); } to{ opacity:1; transform:translateY(0); } }
      .b3 .card-enter{ animation:b3cardEnter 200ms ease-out; }
      /* Onda B (2026-10-08, decisão 3): transições de tela/sheet; só opacity/transform, herdam o gate de reduced-motion de .b3 * */
      @keyframes b3telaTab{ from{ opacity:0; transform:translateY(8px); } to{ opacity:1; transform:translateY(0); } }
      .b3 .tela-tab{ animation:b3telaTab 180ms ease-out; }
      @keyframes b3telaEntrar{ from{ opacity:0; transform:translateX(16px); } to{ opacity:1; transform:translateX(0); } }
      .b3 .tela-entrar{ animation:b3telaEntrar 220ms ease-out; }
      @keyframes b3telaFade{ from{ opacity:0; } to{ opacity:1; } }
      .b3 .tela-voltar{ animation:b3telaFade 180ms ease-out; }
      @keyframes b3sheetEnter{ from{ opacity:0; transform:translateY(24px); } to{ opacity:1; transform:translateY(0); } }
      .b3 .sheet-enter{ animation:b3sheetEnter 220ms ease-out; }
      @keyframes b3valuePulse{ 0%{ transform:scale(1); } 50%{ transform:scale(1.08); } 100%{ transform:scale(1); } }
      .b3 .value-pulse{ display:inline-block; animation:b3valuePulse 120ms ease-out; }
      /* Fase 20 (MOTION-03): gate abrangente de movimento reduzido do
         sistema — cobre a transição de tema/modo já existente e qualquer
         transição/animação que as Fases 22/23 adicionarem depois.
         1) ".b3" entra na lista além de ".b3 *": a transição de tema mora
            no PRÓPRIO elemento raiz (".b3{transition:...}", acima), e
            ".b3 *" só casa com DESCENDENTES — sem ".b3" aqui, o requisito
            falharia justamente no caso que ele nomeia.
         2) ".b3-mode-switch"/".b3-mode-switch *" entram porque essa classe
            vive no <html> por ~450ms durante a troca de modo e a regra
            dela (acima) carrega "!important" — só empate de especificidade
            resolvido por ORDEM DE FONTE (este bloco vem depois) a vence.
         3) O bloco seguinte, que zera para "none" as duas animações
            infinitas (marquee do ticker e spinner), NÃO foi mesclado nem
            substituído por este: animation-duration de 0.01ms NÃO para
            uma animação "infinite" — faz um ciclo completo a cada
            0,01ms para sempre, ou seja, strobe, o oposto do que a
            preferência existe para evitar. A regra estreita tem
            especificidade maior e vence por si só; a explicação fica
            aqui para ninguém "limpar a duplicata" depois. */
      @media (prefers-reduced-motion: reduce){ .b3, .b3 *, .b3 *::before, .b3 *::after, .b3-mode-switch, .b3-mode-switch *{ transition-duration: 0.01ms !important; animation-duration: 0.01ms !important; animation-iteration-count: 1 !important; } }
      @media (prefers-reduced-motion: reduce){ .b3 .tt-track,.b3 .spin{ animation:none !important; } }
    `}</style>
  );
}

function Toggle({ on, onClick, label, disabled }) {
  // Onda A (2026-10-08): alvo de toque 44px sem mudar o desenho — o botão é a área clicável
  // (transparente) e o trilho visual 50x28 vive num span interno; o knob anima por transform.
  const s = { bg: on ? T.accentTintHi : T.knob, border: on ? T.accent : T.borderSubtle, knob: on ? "translateX(22px)" : "translateX(0)", color: on ? T.accent : T.textFaint };
  return (
    <button onClick={onClick} disabled={disabled} role="switch" aria-checked={on} aria-label={label}
      style={{ position: "relative", width: "50px", height: "44px", padding: 0, border: "none", background: "transparent", display: "flex", alignItems: "center", flex: "none", opacity: disabled ? 0.6 : 1, cursor: disabled ? "not-allowed" : "pointer" }}>
      <span aria-hidden style={{ position: "relative", display: "block", width: "50px", height: "28px", borderRadius: "16px", border: `1px solid ${s.border}`, background: s.bg, boxSizing: "border-box" }}>
        <span style={{ position: "absolute", top: "2px", left: "2px", width: "22px", height: "22px", borderRadius: "50%", background: s.color, transform: s.knob, transition: "transform .15s" }} />
      </span>
    </button>
  );
}

function Spinner({ size = 16, color = T.accent }) {
  return <span className="spin" style={{ display: "inline-block", width: size, height: size, border: `2px solid ${color}`, borderTopColor: "transparent", borderRadius: "50%" }} />;
}

// Botão-ícone discreto para o cabeçalho (ações secundárias).
function IconBtn({ label, onClick, busy, disabled, children, primary }) {
  return (
    <button onClick={onClick} disabled={disabled || busy} aria-label={label} title={label}
      style={{ width: "44px", height: "44px", borderRadius: "12px", display: "flex", alignItems: "center", justifyContent: "center", fontSize: "18px", lineHeight: 1, border: `1px solid ${primary ? T.accent : T.borderSubtle}`, background: primary ? T.accentTint : T.bgPanel, color: primary ? T.accent : T.textSecondary }}>
      <span className={busy ? "spin" : undefined} style={{ display: "inline-block" }}>{children}</span>
    </button>
  );
}

// qa/34 (mock v2 §10): affordance ÚNICA de disclaimer POR TELA — o ⓘ ao lado
// do título abre o "Sobre · Aviso legal" (AboutModal, ponto único do texto).
// Substitui a ideia de parágrafo fixo por seção; não remove os avisos de
// contexto que são exigência de conteúdo (ex.: termo do Operador).
const InfoDot = ({ onClick }) => (
  <button onClick={onClick} aria-label="Sobre e aviso legal"
    style={{ background: "transparent", border: "none", color: T.textFaint, fontSize: "15px", lineHeight: 1, padding: "4px 5px", flex: "none" }}>ⓘ</button>
);

// FASE 13 (13-03, CAP-06): único renderizador do par uso/limite "X/Y" nos 3
// pontos de exibição (subtítulo Watchlist, CatalogModal, Atividade da IA).
// `MONO` fica SÓ nos dígitos (dígitos tabulares evitam reflow quando 7/10
// vira 8/10; a frase inteira em MONO importaria o registro visual do painel
// de admin para uma tela de leigo). `T.warn` (não `T.negative`/`T.positive`)
// porque verde/vermelho são reservados a P&L neste app — usá-los aqui faria
// uma contagem de uso parecer resultado financeiro (13-UI-SPEC.md).
//
// `quota` tem 3 valores semânticos: `undefined` (ainda carregando — omite,
// sem flash de "—"), `null` (falha ao confirmar — "—", nunca número
// estimado) ou objeto `{ limit }` (`limit == null` = plano sem teto/Pro,
// omite o segmento inteiro; D-03 — nunca escreve a palavra que significa
// "sem teto", nem "X/∞").
function QuotaSeg({ quota, count, prefix, suffix }) {
  if (quota === undefined) return null;
  if (quota && quota.limit == null) return null;
  if (quota === null || count == null) {
    return <>{prefix}—{suffix}</>;
  }
  const cor = count / quota.limit >= 0.9 ? T.warn : "inherit";
  return <>{prefix}<span style={{ fontFamily: MONO, fontWeight: 700, color: cor }}>{count}/{quota.limit}</span>{suffix}</>;
}

// 25-06 (Fase 5 do 25-CONTEXT): aviso ÚNICO de "bateu o limite do plano".
// Extrai a caixa T.warn que já estava repetida inline em quatro pontos do
// arquivo (drawdown alto, nudge do Operador, etc.) — mesma gramática visual.
//
// Três decisões que este componente existe para carregar, todas do relatório
// do UX Researcher desta fase:
//  1) COR: `T.warn`, nunca `T.negative`. Vermelho é reservado a P&L neste app
//     (mesma razão do QuotaSeg logo acima); usá-lo aqui faria "bati o teto"
//     parecer prejuízo. Bater o limite é estado ESPERADO, não catástrofe.
//  2) LUGAR: renderizado INLINE, no ponto onde a tentativa aconteceu — nunca
//     `flash()` (toast de 2,6s, curto demais para algo que a pessoa precisa
//     entender) e nunca modal bloqueante.
//  3) GATILHO: só com `code` reconhecido. Erro técnico (provedor fora do ar,
//     rede) e recusa de plano são categorias diferentes (princípio 4 do
//     CLAUDE.md) e não podem cair no mesmo aviso — por isso a leitura passa
//     por `limiteDeWatchlist`, que devolve null para qualquer outro erro.
// O texto vem de `cp.*`, nunca de `erro.message`: a `reason` do backend é
// ASCII sem acento, convenção de log Python, não copy de produto.
function LimiteAtingido({ erro, cp }) {
  const lim = limiteDeWatchlist(erro);
  if (!lim) return null;
  return (
    <div role="status" style={{ marginTop: "9px", padding: "10px 12px", borderRadius: "10px", background: "color-mix(in srgb, " + T.warn + " 12%, transparent)", border: `1px solid ${T.warn}` }}>
      <div style={{ fontSize: "12px", color: T.textPrimary, lineHeight: 1.5 }}>
        {cp.planoAvisoLimiteWatchlist(lim.limite, lim.usado)}
      </div>
    </div>
  );
}

// Ponto ÚNICO do aviso completo (acessível pela Config e pelo onboarding).
function AboutModal({ onClose }) {
  return (
    <div onClick={onClose} style={{ position: "fixed", inset: 0, zIndex: 70, background: T.scrim, display: "flex", alignItems: "center", justifyContent: "center", padding: "18px" }}>
      <div onClick={(e) => e.stopPropagation()} style={{ width: "100%", maxWidth: "460px", ...card, padding: "22px", maxHeight: "86vh", overflowY: "auto" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "10px", marginBottom: "12px" }}>
          <LogoMark size={32} />
          <div style={{ fontSize: "17px", fontWeight: 700 }}>Sobre · Aviso legal</div>
        </div>
        <p style={{ color: T.textSecondary, fontSize: "14px", lineHeight: 1.6, margin: "0 0 12px" }}>{DISCLAIMERS.appBanner}</p>
        <p style={{ color: T.textMuted, fontSize: "13px", lineHeight: 1.6, margin: "0 0 12px" }}>{DISCLAIMERS.aiContent}</p>
        <p style={{ color: T.textMuted, fontSize: "13px", lineHeight: 1.6, margin: "0 0 18px" }}>
          {/* C-11 (REPORT-01): mesma classe de violação do princípio 3 do CLAUDE.md
              (proveniência) — ADR-008/ADR-020: o diário vem do MyData, com brapi e
              Yahoo como reserva nessa ordem; o spot ao vivo é da brapi; a string
              fixa antiga citava só uma fonte como se fosse a única. */}
          As cotações vêm do MyData (diário, com brapi e Yahoo como reserva) e da
          brapi (spot ao vivo) e podem atrasar ou conter imprecisões. Stop, alvo e
          recomendações são exercícios didáticos calculados a partir do seu perfil
          e de dados passados — desempenho passado não garante resultado futuro.
        </p>
        <button onClick={onClose} style={{ width: "100%", padding: "12px", borderRadius: "10px", border: `1px solid ${T.accent}`, background: T.accentTint, color: T.accent, fontWeight: 800, fontSize: "14px" }}>Entendi</button>
      </div>
    </div>
  );
}

function OnboardingModal({ name, budget, risco, onComplete }) {
  const [v, setV] = useState(name || "");
  const [bud, setBud] = useState(Number.isFinite(budget) ? budget : 10000);
  const [risk, setRisk] = useState(risco || "moderado");
  return (
    <div style={{ position: "fixed", inset: 0, zIndex: 80, background: T.scrim, display: "flex", alignItems: "center", justifyContent: "center", padding: "18px" }}>
      <div style={{ width: "100%", maxWidth: "460px", ...card, padding: "26px 24px", maxHeight: "92vh", overflowY: "auto" }}>
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", marginBottom: "16px" }}>
          <LogoMark size={60} />
          <div style={{ fontFamily: DISPLAY, fontSize: "21px", fontWeight: 600, marginTop: "12px", letterSpacing: "-0.01em" }}>Boris<span style={PLUS_STYLE}>+</span></div>
          <div style={{ fontSize: "13px", color: T.accent, fontWeight: 600, marginTop: "2px" }}>sua mesa de operações para aprender</div>
        </div>
        <p style={{ color: T.textSecondary, fontSize: "13px", lineHeight: 1.6, margin: "0 0 16px", textAlign: "center" }}>
          Treine a operar a bolsa com <b>cotações reais</b> e <b>dinheiro simulado</b>, com uma
          <b> IA</b> que explica o raciocínio. É uma ferramenta <b>educacional</b> — nada aqui é
          recomendação de investimento.
        </p>
        <label style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Como prefere ser chamado? (opcional)</label>
        <input value={v} onChange={(e) => setV(e.target.value)} placeholder="Seu nome" maxLength={40} style={{ ...field, marginBottom: "14px" }} />
        <label style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Orçamento simulado para começar (R$)</label>
        <input type="number" min="100" step="100" inputMode="decimal" value={bud} onChange={(e) => setBud(parseFloat(e.target.value) || 0)} style={{ ...field, fontFamily: MONO, fontWeight: 700, marginBottom: "14px" }} />
        <label style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Seu perfil de risco</label>
        <div style={{ display: "flex", gap: "8px", marginBottom: "20px" }}>
          {["conservador", "moderado", "agressivo"].map((r) => (
            <button key={r} onClick={() => setRisk(r)} style={{ flex: 1, padding: "10px 6px", borderRadius: "10px", border: `1px solid ${risk === r ? T.accent : T.borderSubtle}`, background: risk === r ? T.accentTint : T.bgPanel, color: risk === r ? T.accent : T.textMuted, fontWeight: 700, fontSize: "12px", textTransform: "capitalize" }}>{r}</button>
          ))}
        </div>
        <button onClick={() => onComplete({ name: v.trim(), budget: bud, risco: risk })} style={{ width: "100%", padding: "13px", borderRadius: "10px", border: "none", background: T.accent, color: T.onAccent, fontWeight: 800, fontSize: "15px" }}>Entrar na mesa</button>
        <p style={{ color: T.textFaint, fontSize: "11px", lineHeight: 1.5, margin: "12px 0 0", textAlign: "center" }}>Você pode rever isto e o aviso legal em Perfil → Sobre.</p>
      </div>
    </div>
  );
}

// FASE 2 — conta OPCIONAL (decisão A). Logado: mostra e-mail, sair e excluir
// conta. Anônimo: login/registro por e-mail+senha. Tudo guardado: se algo
// falhar, o modal mostra o erro e o app segue funcionando sem login.
function AppleGlyph() {
  return (
    <svg width="15" height="17" viewBox="0 0 14 16" fill="currentColor" aria-hidden style={{ flex: "none" }}>
      <path d="M11.3 8.5c0-1.7 1.4-2.5 1.4-2.6-.8-1.1-2-1.3-2.4-1.3-1-.1-2 .6-2.5.6s-1.3-.6-2.2-.6c-1.1 0-2.2.7-2.7 1.7-1.2 2-.3 5 .8 6.6.6.8 1.2 1.7 2.1 1.7.8 0 1.1-.5 2.1-.5s1.3.5 2.2.5 1.4-.8 2-1.6c.6-.9.9-1.8.9-1.8s-1.7-.7-1.7-2.4zM9.7 3.3c.5-.6.8-1.4.7-2.3-.7 0-1.6.5-2.1 1.1-.5.5-.9 1.4-.7 2.2.8.1 1.6-.4 2.1-1z" />
    </svg>
  );
}
function GoogleGlyph() {
  return (
    <svg width="16" height="16" viewBox="0 0 18 18" aria-hidden style={{ flex: "none" }}>
      <path fill="#4285F4" d="M17.64 9.2c0-.64-.06-1.25-.16-1.84H9v3.48h4.84a4.14 4.14 0 0 1-1.8 2.72v2.26h2.92c1.71-1.57 2.68-3.89 2.68-6.62z" />
      <path fill="#34A853" d="M9 18c2.43 0 4.47-.8 5.96-2.18l-2.92-2.26c-.8.54-1.84.86-3.04.86-2.34 0-4.32-1.58-5.03-3.7H.96v2.33A9 9 0 0 0 9 18z" />
      <path fill="#FBBC05" d="M3.97 10.72a5.4 5.4 0 0 1 0-3.44V4.95H.96a9 9 0 0 0 0 8.1l3.01-2.33z" />
      <path fill="#EA4335" d="M9 3.58c1.32 0 2.5.45 3.44 1.35l2.58-2.58C13.46.9 11.43 0 9 0A9 9 0 0 0 .96 4.95l3.01 2.33C4.68 5.16 6.66 3.58 9 3.58z" />
    </svg>
  );
}
// Botões de login social (UI). Caminho nativo (Apple/Google) fica pronto: quando
// os plugins Capacitor expuserem `window.__borisSocial.{apple,google}()` para
// devolver o idToken, o clique chama ctx.oauth e autentica. Sem isso (estado
// atual), mostra um aviso amigável e mantém o e-mail como caminho principal.
function SocialAuthButtons({ ctx }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState("");
  // qa/20 (B5): no app NATIVO, sem os client ids do Google gravados no build
  // (VITE_GOOGLE_IOS_CLIENT_ID / VITE_GOOGLE_WEB_CLIENT_ID), o toque no botão
  // só pode terminar em erro — e botão visível que falha é rejeição de
  // revisão (2.1). Então ele SOME nesse build e volta sozinho quando o build
  // for feito com as vars (o URL scheme entra pelo setup-ios.sh).
  // 2026-08-17: no web valia SEMPRE `true` aqui (a ponte nunca registrava, e
  // o botão sempre caía no aviso). Agora que o web também loga de verdade via
  // Google Identity Services, ele precisa do MESMO tipo de checagem — só que
  // só de VITE_GOOGLE_WEB_CLIENT_ID (não usa client id iOS).
  const googleOk = isNative
    ? Boolean(import.meta.env?.VITE_GOOGLE_IOS_CLIENT_ID && import.meta.env?.VITE_GOOGLE_WEB_CLIENT_ID)
    : Boolean(import.meta.env?.VITE_GOOGLE_WEB_CLIENT_ID);
  const go = async (provider) => {
    setNote("");
    const bridge = (typeof window !== "undefined" && window.__borisSocial) || null;
    if (bridge && typeof bridge[provider] === "function") {
      setBusy(provider);
      try {
        // A ponte pode devolver a string do token (contrato antigo) ou o objeto
        // { idToken, name, authorizationCode } — name/code só vêm da Apple no
        // PRIMEIRO consentimento e precisam ser persistidos nessa hora.
        const r = await bridge[provider]();
        const payload = typeof r === "string" ? { idToken: r } : (r || {});
        if (!payload.idToken) throw new Error("Login não devolveu o token de identidade.");
        if (ctx && ctx.oauth) await ctx.oauth({ provider, ...payload });
      } catch (e) { setNote((e && e.message) || "Falha no login social."); }
      finally { setBusy(""); }
      return;
    }
    setNote("Login com " + (provider === "apple" ? "a Apple" : "o Google") + " chega em breve — por enquanto, use o e-mail abaixo.");
  };
  const btn = { width: "100%", display: "flex", alignItems: "center", justifyContent: "center", gap: "9px", padding: "12px", borderRadius: "11px", fontWeight: 700, fontSize: "14px", marginBottom: "10px" };
  return (
    <div>
      <button onClick={() => go("apple")} disabled={!!busy} aria-label="Continuar com a Apple" style={{ ...btn, border: "none", background: "#000", color: "#fff", opacity: busy && busy !== "apple" ? 0.6 : 1 }}>
        <AppleGlyph /> Continuar com a Apple
      </button>
      {googleOk && (
        <button onClick={() => go("google")} disabled={!!busy} aria-label="Continuar com o Google" style={{ ...btn, border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textPrimary, opacity: busy && busy !== "google" ? 0.6 : 1 }}>
          <GoogleGlyph /> Continuar com o Google
        </button>
      )}
      {note && <p style={{ color: T.textMuted, fontSize: "12px", lineHeight: 1.5, margin: "2px 0 0", textAlign: "center" }}>{note}</p>}
      <div style={{ display: "flex", alignItems: "center", gap: "10px", color: T.textFaint, fontSize: "11px", margin: "14px 0" }}>
        <span style={{ flex: 1, height: "1px", background: T.borderSubtle }} /> ou com e-mail <span style={{ flex: 1, height: "1px", background: T.borderSubtle }} />
      </div>
    </div>
  );
}
// FASE 8B (N3) — FORMULÁRIO ÚNICO de login/registro. Antes existiam DOIS
// (Welcome e AuthModal) com estados, textos e comportamentos que divergiam.
// Fonte única: social + e-mail/senha + alternância entrar/criar + erro;
// pré-preenche o último e-mail e persiste no sucesso. Quem embala (tela cheia
// ou modal) só fornece o entorno e o onDone.
function AuthForm({ ctx, onDone }) {
  const lastEmail = loadLastEmail();
  const [mode, setMode] = useState(lastEmail ? "login" : "register");
  const [email, setEmail] = useState(lastEmail);
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const submit = async () => {
    setErr(""); setBusy(true);
    try {
      if (mode === "register") await ctx.register({ email, password, name });
      else await ctx.login({ email, password });
      saveLastEmail(email); // BLOCO D
      onDone && onDone();
    } catch (e) { setErr((e && e.message) || String(e)); }
    finally { setBusy(false); }
  };
  return (
    <div>
      <SocialAuthButtons ctx={ctx} />
      {mode === "register" && (
        <>
          <label style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Nome (opcional)</label>
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={40} placeholder="Seu nome" style={{ ...field, marginBottom: "12px" }} />
        </>
      )}
      <label style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>E-mail</label>
      <input value={email} onChange={(e) => setEmail(e.target.value)} type="email" name="email" autoComplete="username" autoCapitalize="none" autoCorrect="off" placeholder="voce@exemplo.com" style={{ ...field, marginBottom: "12px" }} />
      <label style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Senha</label>
      <input value={password} onChange={(e) => setPassword(e.target.value)} type="password" name="password" autoComplete={mode === "register" ? "new-password" : "current-password"} placeholder="ao menos 8 caracteres" style={{ ...field, marginBottom: "18px" }} />
      <button className="b3-semdim" disabled={busy || !email || !password} onClick={submit} style={{ width: "100%", minHeight: "48px", padding: "13px", borderRadius: "10px", border: "none", background: (busy || !email || !password) ? T.bgCard : T.accent, color: (busy || !email || !password) ? T.textMuted : T.onAccent, fontWeight: 800, fontSize: "15px" }}>
        {busy ? "…" : (mode === "login" ? "Entrar" : "Criar conta")}
      </button>
      <button onClick={() => { setErr(""); setMode(mode === "login" ? "register" : "login"); }} style={{ width: "100%", marginTop: "12px", padding: "6px", background: "transparent", border: "none", color: T.accent, fontWeight: 600, fontSize: "13px" }}>
        {mode === "login" ? "Não tem conta? Criar uma" : "Já tem conta? Entrar"}
      </button>
      {err && <p style={{ color: T.negative, fontSize: "13px", lineHeight: 1.5, margin: "12px 0 0", whiteSpace: "pre-wrap" }}>{err}</p>}
    </div>
  );
}

function AuthModal({ ctx, onClose }) {
  const user = (ctx && ctx.authUser) || null;
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [confirmDel, setConfirmDel] = useState(false);

  const run = async (fn) => {
    setErr(""); setBusy(true);
    try { await fn(); onClose && onClose(); }
    catch (e) { setErr((e && e.message) || String(e)); }
    finally { setBusy(false); }
  };

  const wrap = (children) => (
    <div onClick={onClose} style={{ position: "fixed", inset: 0, zIndex: 82, background: T.scrim, display: "flex", alignItems: "center", justifyContent: "center", padding: "18px" }}>
      <div onClick={(e) => e.stopPropagation()} style={{ width: "100%", maxWidth: "420px", ...card, padding: "24px", maxHeight: "90vh", overflowY: "auto" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "10px", marginBottom: "14px" }}>
          <LogoMark size={30} />
          <div style={{ fontSize: "17px", fontWeight: 800 }}>{user ? "Sua conta" : "Entrar ou criar conta"}</div>
        </div>
        {children}
        {err && <p style={{ color: T.negative, fontSize: "13px", lineHeight: 1.5, margin: "12px 0 0", whiteSpace: "pre-wrap" }}>{err}</p>}
      </div>
    </div>
  );

  if (user) {
    // FASE 8B (P1): quem entra com a Apple usando "Ocultar e-mail" recebe um
    // endereço @privaterelay.appleid.com — é o e-mail REAL da conta (os nossos
    // avisos chegam nele via relay da Apple), mas confunde na tela. Preferimos
    // o NOME e explicamos o relay + como compartilhar o e-mail verdadeiro.
    const isRelay = /@privaterelay\.appleid\.com$/i.test(user.email || "");
    // qa/32: "e-mail oculto" como TÍTULO soa como erro/problema — a explicação
    // do relay já vem detalhada logo abaixo (isRelay). Título neutro aqui.
    const displayId = (user.name || "").trim() || (isRelay ? "Sua conta Apple" : (user.email || user.id));
    return wrap(
      <div>
        <div style={{ fontSize: "13px", color: T.textMuted, marginBottom: "4px" }}>Conectado como</div>
        <div style={{ fontSize: "15px", fontWeight: 700, marginBottom: (isRelay || ((user.name || "").trim() && user.email)) ? "4px" : "18px", wordBreak: "break-all" }}>{displayId}</div>
        {(user.name || "").trim() && user.email && !isRelay && (
          <div style={{ fontSize: "12px", color: T.textFaint, marginBottom: "14px", wordBreak: "break-all" }}>{user.email}</div>
        )}
        {isRelay && (
          <div style={{ fontSize: "11px", color: T.textFaint, lineHeight: 1.55, marginBottom: "14px" }}>
            Você entrou com a Apple usando <b>Ocultar e-mail</b> — o endereço {user.email} é um retransmissor privado da Apple (nossas mensagens chegam no seu e-mail real por ele). Para compartilhar o e-mail verdadeiro: Ajustes → seu nome → Início de Sessão e Segurança → Iniciar sessão com a Apple → Boris+ → parar de usar → e entre de novo escolhendo "Compartilhar meu e-mail".
          </div>
        )}
        <p style={{ color: T.textMuted, fontSize: "12px", lineHeight: 1.6, margin: "0 0 16px" }}>
          Sua carteira simulada fica salva na sua conta e sobrevive a trocar de aparelho. Conteúdo educacional — nada aqui é recomendação de investimento.
        </p>
        <button disabled={busy} onClick={() => run(() => ctx.logout())} style={{ width: "100%", padding: "12px", borderRadius: "10px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textPrimary, fontWeight: 700, fontSize: "14px", marginBottom: "10px" }}>Sair</button>
        {!confirmDel ? (
          <button disabled={busy} onClick={() => setConfirmDel(true)} style={{ width: "100%", padding: "12px", borderRadius: "10px", border: `1px solid ${T.negative}`, background: "transparent", color: T.negative, fontWeight: 700, fontSize: "14px" }}>Excluir conta</button>
        ) : (
          <div style={{ border: `1px solid ${T.negative}`, borderRadius: "10px", padding: "12px" }}>
            <div style={{ fontSize: "13px", color: T.textSecondary, lineHeight: 1.5, marginBottom: "10px" }}>Isso apaga <b>todos os dados</b> da sua conta no servidor, de forma permanente. Tem certeza?</div>
            <div style={{ display: "flex", gap: "8px" }}>
              <button disabled={busy} onClick={() => setConfirmDel(false)} style={{ flex: 1, padding: "10px", borderRadius: "9px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textMuted, fontWeight: 700, fontSize: "13px" }}>Cancelar</button>
              <button disabled={busy} onClick={() => run(() => ctx.deleteAccount())} style={{ flex: 1, padding: "10px", borderRadius: "9px", border: "none", background: T.negative, color: "#fff", fontWeight: 800, fontSize: "13px" }}>{busy ? "Excluindo…" : "Excluir"}</button>
            </div>
          </div>
        )}
      </div>
    );
  }

  // FASE 8B (N3): sem conta, o modal usa o MESMO formulário do Welcome.
  return wrap(
    <div>
      <p style={{ color: T.textMuted, fontSize: "13px", lineHeight: 1.6, margin: "0 0 16px" }}>
        Criar conta é <b>opcional</b> — o app funciona sem login. Com conta, sua carteira fica salva e acompanha você entre aparelhos.
      </p>
      <AuthForm ctx={ctx} onDone={onClose} />
    </div>
  );
}

/* -------------------------------- Chrome --------------------------------- */
// Tela de ABERTURA (welcome = login). Mantém o local-first (decisão A): o link
// "usar sem conta" no rodapé leva ao onboarding anônimo (orçamento/risco).
// Self-contained e undefined-safe — não acessa campos de `data`.
function WelcomeAuthScreen({ ctx, onAuthed }) {
  // BLOCO D: quem já usou entra pré-preenchido — e-mail lembrado + modo login.
  // BLOCO 2: boot gate. Se a sessão salva já foi restaurada (auth.me), mostra
  // "Conectado como X" + Entrar. Se há token salvo mas o /auth/me ainda não
  // respondeu, mostra o formulário com um aviso de restauração — quando a
  // resposta chegar, esta tela troca sozinha para o estado conectado.
  // FASE 8B (N3): o formulário em si agora é o AuthForm ÚNICO (mesmo do modal).
  const user = ctx.authUser;
  const restoring = !user && hasSession();
  // FASE 8B (P1): e-mail de relay da Apple não é rótulo de gente — usa o nome
  const userLabel = user ? ((user.name || "").trim() || (/@privaterelay\.appleid\.com$/i.test(user.email || "") ? "Sua conta Apple" : user.email) || "sua conta") : "";
  return (
    <div style={{ position: "fixed", inset: 0, zIndex: 85, background: T.bgBase, display: "flex", alignItems: "center", justifyContent: "center", paddingTop: "calc(18px + env(safe-area-inset-top))", paddingRight: "18px", paddingBottom: "18px", paddingLeft: "18px", overflowY: "auto" }}>
      <div style={{ width: "100%", maxWidth: "420px", ...card, padding: "26px 24px" }}>
        {/* Decisão do Alex (2026-08-08): esta é a primeira tela que alguém vê,
            então a marca ocupa o espaço que merece. O empilhamento antigo
            (símbolo 56px em cima, nome em 21px embaixo, tudo centralizado)
            gastava altura e entregava um nome menor que o texto do formulário.
            Agora é uma LINHA: o Bóris inteiro e ANIMADO à esquerda, o nome em
            40px à direita, com a tagline ancorada sob ele. A coruja em 88px de
            largura (117 de altura, proporção do Brand Book) equilibra o peso do
            nome sem empurrar o formulário para fora da dobra. */}
        <div style={{ marginBottom: "18px" }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: "14px" }}>
            <div aria-hidden style={{ flex: "none", lineHeight: 0 }}><Boris size={88} /></div>
            <div style={{ minWidth: 0 }}>
              <div style={{ fontFamily: DISPLAY, fontSize: "40px", fontWeight: 600, lineHeight: 1.0, letterSpacing: "-0.02em" }}>Boris<span style={PLUS_STYLE}>+</span></div>
              {/* Quebra na fronteira das duas frases: em qualquer largura o
                  corte cai onde a tagline já é escrita, nunca no meio de
                  "Sem pôr dinheiro". */}
              <div style={{ fontSize: "13px", color: T.accent, fontWeight: 600, marginTop: "7px", lineHeight: 1.35 }}>Aprenda a operar.<br />Sem pôr dinheiro em risco.</div>
            </div>
          </div>
          <p style={{ color: T.textMuted, fontSize: "13px", lineHeight: 1.6, margin: "16px 0 0", textAlign: "center" }}>
            Treine operações com <b>cotações reais</b> e <b>dinheiro simulado</b>, com uma <b>IA</b> que explica cada decisão. Conteúdo <b>educacional</b> — não é recomendação de investimento.
          </p>
          {/* Fase 2 (MERC-01, D-08): status real do pregão, ANTES do login — a
              rota é pública (nenhum user_id), então o badge só depende de
              ctx.mercado/ctx.cp, nunca do estado da carteira (contrato desta
              tela, comentário original acima). Secundário ao CTA "Entrar"
              abaixo: mesmo tamanho de kicker do resto do app, sem fundo sólido. */}
          <div style={{ display: "flex", justifyContent: "center", marginTop: "10px" }}>
            <MarketStatusBadge mercado={ctx.mercado} cp={ctx.cp} quebra />
          </div>
        </div>
        {user ? (
          <>
            <div style={{ display: "flex", alignItems: "center", gap: "12px", padding: "13px 14px", borderRadius: "12px", border: `1px solid ${T.borderSubtle}`, background: T.bgBase, marginBottom: "16px" }}>
              <div aria-hidden style={{ width: "38px", height: "38px", borderRadius: "50%", background: T.accentTint, color: T.accent, display: "flex", alignItems: "center", justifyContent: "center", fontWeight: 800, fontSize: "16px", flex: "none" }}>{userLabel.slice(0, 1).toUpperCase()}</div>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: "11px", color: T.textFaint, letterSpacing: "0.05em" }}>CONECTADO COMO</div>
                <div style={{ fontSize: "14px", fontWeight: 700, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{userLabel}</div>
              </div>
            </div>
            <button onClick={() => onAuthed && onAuthed()} style={{ width: "100%", padding: "13px", borderRadius: "10px", border: "none", background: T.accent, color: T.onAccent, fontWeight: 800, fontSize: "15px" }}>
              Entrar
            </button>
          </>
        ) : (
          <>
            {restoring && (
              <div style={{ display: "flex", alignItems: "center", gap: "8px", padding: "9px 12px", borderRadius: "10px", border: `1px solid ${T.borderSubtle}`, background: T.bgBase, color: T.textMuted, fontSize: "12px", marginBottom: "14px" }}>
                <span className="spin" style={{ display: "inline-block" }}>↻</span> Restaurando sessão salva… Se preferir, entre abaixo.
              </div>
            )}
            <AuthForm ctx={ctx} onDone={onAuthed} />
            {/* "Usar sem conta" REMOVIDO (decisão do Alex, 09/08/2026). O modo
                anônimo escrevia num balde de kv COMPARTILHADO por todos os
                anônimos (`db._scoped` devolve a chave crua quando não há
                escopo): carteira, análises e cota de IA de pessoas diferentes
                caíam no mesmo lugar. Além disso a carteira não sobrevivia à
                troca de aparelho, que é a promessa do produto. */}
            <div style={{ marginTop: "16px", paddingTop: "14px", borderTop: `1px solid ${T.borderSubtle}`, textAlign: "center" }}>
              <span style={{ color: T.textFaint, fontSize: "12px", lineHeight: 1.5 }}>
                A conta é o que mantém sua carteira simulada salva e disponível em qualquer aparelho.
              </span>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

function Ticker({ items, live }) {
  const loop = items.concat(items.map((x) => ({ ...x, _: 1 })));
  return (
    <div style={{ position: "relative", overflow: "hidden", borderBottom: `1px solid ${T.borderSubtle}`, background: `linear-gradient(180deg,${T.bgPanel},${T.bgBase})`, height: "38px", display: "flex", alignItems: "center", flex: "none" }}>
      <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, zIndex: 2, display: "flex", alignItems: "center", padding: "0 13px", background: T.accent, color: T.onAccent, fontWeight: 800, fontSize: "11px", letterSpacing: "0.08em", fontFamily: MONO }}>
        {live ? "B3 ▸ YAHOO" : "B3 ▸ —"}
      </div>
      <div className="tt-track" style={{ display: "inline-flex", flexWrap: "nowrap", whiteSpace: "nowrap", paddingLeft: "104px" }}>
        {loop.map((ti, i) => (
          <span key={i} style={{ display: "inline-flex", alignItems: "baseline", gap: "6px", padding: "0 16px", borderRight: `1px solid ${T.borderFaint}`, fontFamily: MONO, fontSize: "12px" }}>
            <span style={{ color: T.textDim }}>{ti.t}</span>
            <span style={{ color: T.textPrimary }}>{ti.priceStr}</span>
            <span style={{ color: ti.color }}>{ti.arrow} {ti.chStr}</span>
          </span>
        ))}
      </div>
    </div>
  );
}

// Fase 2 (MERC-01, D-08): badge único de status do pregão, alimentado pelo
// estado `mercado` do root (ver useEffect de boot em App()) — renderizado
// pré-login em WelcomeAuthScreen e pós-login em Topbar. Cores SÓ semânticas
// (T.positive/T.negative/T.warn) — NUNCA T.accent: o acento muda de matiz
// entre os modos Estudo/Operador e nem existe contexto de modo pré-login, e
// o badge precisa renderizar IDÊNTICO nos dois pontos de render.

// Quick 261013-vai (2026-10-14), D4: texto do bloqueio das ordens manuais de opção com o pregão
// confirmado fechado. Sem `abertura` usa a variante *_sem_hora (nunca "?" no lugar da hora).
function opcaoBloqueadaTxt(modo, abertura) {
  return abertura
    ? execucaoForaPregaoTxt(modo, "opcao_bloqueada", { abertura })
    : execucaoForaPregaoTxt(modo, "opcao_bloqueada_sem_hora");
}

// `quebra`: na tela de login há largura de sobra e o texto completo traz informação
// útil ("só negocia em dias úteis"); lá o rótulo quebra linha em vez de truncar.
// Topbar/home seguem truncando (guardião FIX-02, Fase 20).
function MarketStatusBadge({ mercado, cp, quebra = false }) {
  // 1ª consulta ainda em voo: nada é afirmado (nunca "fechado" por default).
  if (!mercado) return null;
  const erro = !!mercado.erro;
  const cor = erro ? T.warn : mercado.aberto ? T.positive : T.negative;
  const label = erro ? cp.mercadoIndisponivel : mercado.aberto ? cp.mercadoAberto : cp.mercadoFechado(mercado.abertura);
  return (
    // Fase 20 (FIX-02, medição ao vivo 2026-09-05): os ancestrais já tinham
    // minWidth:0, mas este span raiz é inline-flex — box inline-level, que
    // encolhe SÓ quando um pai flex/grid impõe um flex-basis. Aqui o pai é um
    // <div> de bloco comum, então o badge sempre renderizava na largura
    // intrínseca do conteúdo (medido: 488px), ignorando os 149px/329px
    // disponíveis, e o overflow:hidden/textOverflow:ellipsis do span de texto
    // nunca disparava (só ativa quando a própria caixa tem largura restrita).
    // maxWidth:"100%" tranca o badge ao espaço do pai e libera a truncagem.
    <span style={{ display: "inline-flex", alignItems: "center", gap: "6px", minWidth: 0, maxWidth: "100%" }}>
      <span aria-hidden style={{ width: "7px", height: "7px", borderRadius: "50%", background: cor, flex: "none", boxShadow: `0 0 0 3px color-mix(in srgb, ${cor} 14%, transparent)` }} />
      <span style={{ fontSize: "11px", fontWeight: 800, letterSpacing: "0.06em", color: cor, whiteSpace: quebra ? "normal" : "nowrap", minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", ...(quebra ? { lineHeight: 1.4, textAlign: "left" } : null) }}>{label}</span>
    </span>
  );
}

function Topbar({ patr, dia, caixa, name, onProfile, modeChip, mercado, cp }) {
  const up = dia >= 0;
  const base = patr - dia;
  const pct = base > 0 ? (dia / base) * 100 : 0;
  const pctStr = (pct >= 0 ? "+" : "") + pct.toFixed(1).replace(".", ",") + "%";
  const arrow = up ? "▲" : "▼";
  return (
    <div style={{ display: "flex", alignItems: "center", gap: "12px", padding: "10px 16px", borderBottom: `1px solid ${T.borderSubtle}`, background: T.bgPanel, flex: "none" }}>
      {/* Decisão do Alex (2026-08-08): o cabeçalho fica SEM ícone — nem o Bóris
          nem o símbolo estático. Quem carrega a marca aqui é o nome, e é ele
          que cresce: 18px → 27px. A troca é direta, os ~42px que o ícone e o
          gap ocupavam viram espaço do wordmark, e a barra não fica mais alta.
          O Bóris segue presente onde tem função: animado no FAB (o assistente)
          e grande na tela de login. */}
      <div style={{ display: "flex", alignItems: "center", gap: "11px", marginRight: "auto", minWidth: 0 }}>
        <div style={{ minWidth: 0 }}>
          <div style={{ display: "flex", alignItems: "center", gap: "7px", minWidth: 0 }}>
            <div style={{ fontFamily: DISPLAY, fontWeight: 600, fontSize: "27px", lineHeight: 1.0, letterSpacing: "-0.015em" }}>Boris<span style={PLUS_STYLE}>+</span></div>
          </div>
          {/* qa/mock v2 (racionalização): o badge de modo SAIU de ao lado do
              wordmark (apertado contra o patrimônio) e virou uma LINHA de modo
              própria sob a marca — ponto (na cor do modo) + rótulo + nome.
              Simétrico nos dois modos (Estudo e Operador têm chipModo). */}
          <div style={{ display: "flex", alignItems: "center", gap: "6px", marginTop: "4px", minWidth: 0 }}>
            {modeChip && (<>
              <span style={{ width: "7px", height: "7px", borderRadius: "50%", background: T.accent, flex: "none", boxShadow: `0 0 0 3px ${T.accentTint}` }} />
              <span style={{ fontSize: "10px", fontWeight: 800, letterSpacing: "0.07em", color: T.accent, whiteSpace: "nowrap", flex: "none" }}>{modeChip}</span>
            </>)}
            {name ? (<>
              {modeChip && <span style={{ color: T.textFaint, fontSize: "11px", flex: "none" }}>·</span>}
              <span style={{ fontSize: "11px", color: T.textMuted, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{name}</span>
            </>) : null}
          </div>
          {/* qa/mock v2 (ajuste 260823-vu4): o badge de mercado SAIU da linha
              de modo/nome — dividindo espaço com "MODO ESTUDO/OPERADOR" ele
              truncava a poucos caracteres ("Merca…"), ilegível. Linha própria
              dá a ele a largura inteira do bloco esquerdo (~176px vs ~15px),
              suficiente pra mostrar a frase longa do Modo Estudo quase
              inteira antes de truncar. */}
          <div style={{ marginTop: "4px", minWidth: 0 }}>
            <MarketStatusBadge mercado={mercado} cp={cp} />
          </div>
        </div>
      </div>
      <div style={{ textAlign: "right", flex: "none", fontFamily: MONO }}>
        <div style={{ ...numBody, lineHeight: 1.05, color: T.textPrimary }}>{money(patr)}</div>
        <div style={{ fontSize: "11px", marginTop: "3px", fontWeight: 700, color: up ? T.positive : T.negative, whiteSpace: "nowrap" }}>{arrow} {moneySigned(dia)} ({pctStr})</div>
        <div style={{ fontSize: "11px", marginTop: "2px", color: T.textFaint, whiteSpace: "nowrap" }}>caixa {money(caixa)}</div>
      </div>
      {/* M1: Perfil mora no avatar (Conta, Config, IA & chaves, avisos) */}
      <button onClick={onProfile} aria-label="Abrir perfil e configurações" style={{ flex: "none", width: "44px", height: "44px", borderRadius: "50%", border: `1px solid ${T.borderSubtle}`, background: T.accentTint, color: T.accent, fontWeight: 800, fontSize: "15px", display: "flex", alignItems: "center", justifyContent: "center" }}>
        {(name || "").trim() ? (name.trim()[0] || "").toUpperCase() : <NavIcon id="perfil" active />}
      </button>
    </div>
  );
}

// Fase 22 (SYS-01/02, 2026-09-06): desde esta fase, o NavIcon serve TAMBÉM os
// ícones inline fora da barra de navegação (Perfil, Watchlist, Posições,
// config) — quem chama de fora passa `size` e `color="currentColor"` para
// herdar a cor do texto ao lado; o BottomNav continua chamando sem esses
// dois props (23px, cor pelo branch `active`).
function NavIcon({ id, active, size = 23, color }) {
  const c = color || (active ? T.accent : T.textMuted);
  const p = { fill: "none", stroke: c, strokeWidth: 1.9, strokeLinecap: "round", strokeLinejoin: "round" };
  const paths = {
    evolucao: <><polyline points="3 17 9 11 13 15 21 7" {...p} /><polyline points="16 7 21 7 21 12" {...p} /></>,
    mercado: <><line x1="6" y1="20" x2="6" y2="13" {...p} /><line x1="12" y1="20" x2="12" y2="5" {...p} /><line x1="18" y1="20" x2="18" y2="10" {...p} /></>,
    radar: <><circle cx="12" cy="12" r="8.5" {...p} /><circle cx="12" cy="12" r="4.2" {...p} /><line x1="12" y1="12" x2="18" y2="6" {...p} /><circle cx="12" cy="12" r="1.2" fill={c} stroke="none" /></>,
    carteira: <><rect x="3" y="6" width="18" height="13" rx="2.5" {...p} /><path d="M3 9h13a2 2 0 0 1 2 2v0" {...p} /><circle cx="17" cy="13" r="1.3" fill={c} stroke="none" /></>,
    opcoes: <><path d="M4 17c4-9 12-9 16 0" {...p} /><path d="M6 12h12" {...p} /><circle cx="8" cy="12" r="1.3" fill={c} stroke="none" /><circle cx="16" cy="12" r="1.3" fill={c} stroke="none" /></>,
    perfil: <><circle cx="12" cy="8.5" r="3.4" {...p} /><path d="M5.5 19a6.5 6.5 0 0 1 13 0" {...p} /></>,
    // M1 (UX aprovada): Automatizar — chip/robô do agente autônomo
    agente: <><rect x="5" y="7" width="14" height="11" rx="2.5" {...p} /><line x1="12" y1="4" x2="12" y2="7" {...p} /><circle cx="12" cy="3.4" r="1" fill={c} stroke="none" /><circle cx="9.2" cy="11.5" r="1.1" fill={c} stroke="none" /><circle cx="14.8" cy="11.5" r="1.1" fill={c} stroke="none" /><path d="M9.5 15h5" {...p} /></>,
    // Fase 22 (SYS-02, 2026-09-06): três geometrias novas para os emojis
    // formalizados nesta onda — graduacao (Estudo), brilho (Analisar/
    // Reanalisar), checado (chave configurada).
    graduacao: <><path d="M12 5 2 9.5l10 4.5 10-4.5L12 5Z" {...p} /><path d="M6 11.5v4.2c0 1.6 2.7 2.8 6 2.8s6-1.2 6-2.8v-4.2" {...p} /></>,
    brilho: <><path d="M12 4.5 13.6 9.4 18.5 11 13.6 12.6 12 17.5 10.4 12.6 5.5 11 10.4 9.4Z" {...p} /><circle cx="18.6" cy="5.4" r="1.1" fill={c} stroke="none" /><circle cx="6" cy="18" r="1" fill={c} stroke="none" /></>,
    checado: <><circle cx="12" cy="12" r="8.5" {...p} /><path d="M8.2 12.3 11 15l5-5.6" {...p} /></>,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden style={{ verticalAlign: "-0.15em", flexShrink: 0 }}>{paths[id]}</svg>;
}

function BottomNav({ tab, setTab, cp }) {
  // FASE 2 (2.1 — Revisão Total): funil canônico Acompanhar → Radar →
  // Watchlist → Portfólio → Operador IA. Ids internos preservados.
  // FASE 8B (B1): rótulos das abas de mercado/carteira vêm da fraseologia do
  // modo (Watchlist/Portfólio × Monitoramento/Posições) — a navegação também
  // fala a língua do modo.
  // qa/34: a aba do Radar também fala a língua do modo ("Radar" × "Mesa") —
  // antes ficava fixa em "Radar" enquanto a tela se chamava "Mesa de oportunidades".
  // aba-opcoes F2 (D-0.1, 2026-09-10): o 5º item passou a ser "Opções". O
  // Operador IA não sumiu — virou sub-tela do Portfólio (mesmo mecanismo que
  // "Histórico" já usava), acessível pela linha no topo dele e por
  // `goAgente()`. O ícone `agente` continua em `NavIcon.paths`.
  // Fase 41 (TELAS-01, 2026-09-25): a lista de abas, a ordem e o fallback
  // literal de cada rótulo moram em web/src/telas.js (registro único,
  // consolidação do achado C3/Fase 26). O TEXTO por modo continua em
  // copy.js via rotuloCp (D-02) — nada mudou visível aqui, só a fonte.
  const defs = defsDaBarra(cp);
  return (
    <nav aria-label="Navegação principal" style={{ flex: "none", background: T.bgPanel, borderTop: `1px solid ${T.borderSubtle}`, paddingBottom: "env(safe-area-inset-bottom)" }}>
      <div style={{ display: "flex", maxWidth: CONTENT_MAX_WIDTH, margin: "0 auto", padding: "5px 6px" }}>
        {defs.map(([id, label]) => {
          const active = tab === id;
          return (
            <button key={id} onClick={() => setTab(id)} aria-current={active ? "page" : undefined} aria-label={label}
              style={{ flex: 1, minHeight: "54px", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: "3px", background: "transparent", border: "none", color: active ? T.accent : T.textMuted, fontSize: "11px", fontWeight: active ? 700 : 600 }}>
              <NavIcon id={id} active={active} />
              {label}
            </button>
          );
        })}
      </div>
    </nav>
  );
}

/* ------------------------------- Screens --------------------------------- */
// Fase 43 (CHIP-03, D-01/D-05, 2026-09-27): o bloco de KPIs da IA (grade de
// caixas e seus mapas de cor de direção/escala) era código morto desde qa/49
// e foi apagado junto com o mapa estudo→mesa que só ele usava. Direção/
// convicção/qualidade da IA agora aparecem em AnalysisView como SinalChip
// contexto neutro.
const TEAL = "#2dd4bf";
const ORANGE = "#fb923c";
// ============================================================================
// FASE 2 — helpers do funil (puros; fonte: history dos stores + scan do STU)
// ============================================================================

// 2.3: tier de oportunidade pela confluência do STU. Verde/vermelho seguem
// reservados a sinal de mercado (T.positive/T.negative = compra/venda e
// P&L) — o tier é OUTRO eixo semântico e por isso tem paleta própria.
// Fase 22 (SYS-02, 2026-09-06): o índice [0] deixou de ser emoji e passou a
// ser o id do tier, consumido por <TierDot>. O índice [1] (rótulo) NÃO
// mudou — test_radar_leitura_rapida.mjs assenta nele.
function tierOf(conf) {
  const c = Number(conf) || 0;
  if (c >= 75) return ["forte", "Forte"];
  if (c >= 50) return ["moderada", "Moderada"];
  if (c > 0) return ["neutra", "Neutra"];
  return ["fraca", "Fraca"];
}

// Fase 22 (SYS-02): o tier virou SVG. Cores literais DE PROPÓSITO — reusar
// T.positive/T.negative/T.warn aqui recolocaria o tier em cima do
// vocabulário de sinal de mercado, que é exatamente o que o comentário de
// tierOf evita desde a 2.3. Decoração pura: o rótulo textual ("Forte"...)
// renderiza sempre ao lado, por isso aria-hidden.
const TIER_FILL = { forte: "#22c55e", moderada: "#f59e0b", neutra: "#9ca3af", fraca: "#ef4444" };
// Fase 42 (D-08): TierDot apagado — único call site era o rodapé do Radar,
// removido; o tier agora é carregado pela cor do arco do ConfluenceRing,
// mesma fonte TIER_FILL, sem receita paralela.

// 2.3 (a): resumo das operações simuladas de UM ativo — "N ops · ±X% acum."
// (% = PnL realizado sobre o custo total comprado; fonte única: history).
function opsSummary(history, t) {
  const ops = (history || []).filter((h) => h && h.t === t);
  const custo = ops.filter((h) => h.type === "COMPRA").reduce((sum, h) => sum + (h.qty || 0) * (h.price || 0), 0);
  const pnl = ops.filter((h) => h.type === "VENDA").reduce((sum, h) => sum + (h.pnl || 0), 0);
  const pct = custo > 0 ? (pnl / custo) * 100 : 0;
  return { ops, n: ops.length, pnl, pct };
}

// 2.4: dias desde a abertura — aceita "dd/mm/aaaa hh:mm" (formato dos stores).
function daysSince(str) {
  if (!str) return null;
  let d = null;
  const m = /^(\d{2})\/(\d{2})\/(\d{4})/.exec(str);
  if (m) d = new Date(+m[3], +m[2] - 1, +m[1]);
  else { const p = new Date(str); if (!isNaN(p)) d = p; }
  if (!d || isNaN(d)) return null;
  return Math.max(0, Math.floor((Date.now() - d.getTime()) / 86400000));
}

// 46-06: % do capital que a posição ocupa (qty × preço ÷ patrimônio). Aritmética
// de exibição idêntica à do card anterior; sem preço ou sem patrimônio -> null.
function pctDoCapital(qty, preco, total) {
  if (preco == null || !(total > 0)) return null;
  return (qty * preco / total) * 100;
}

// 2.4: fallback de data de abertura para posições antigas (sem abertaEm):
// a COMPRA mais antiga registrada no histórico do ativo.
function openedAt(history, t, pos) {
  if (pos && pos.abertaEm) return pos.abertaEm;
  const compras = (history || []).filter((h) => h && h.t === t && h.type === "COMPRA");
  return compras.length ? compras[compras.length - 1].date : null;
}

// 2.3 (b): mini-sparkline do preço com marcadores ▲compra/▼venda nas datas das
// operações (candles vêm de /api/technicals — o mesmo STU de tudo).
function OpsSparkline({ candles, ops }) {
  // qa/29 (B2): atributos de apresentação SVG (fill=/stroke=) não resolvem
  // var(--x) de forma confiável neste WebKit — mesma causa-raiz já
  // documentada para PriceChart (linha ~92). Usa usePalette() (hex
  // resolvido, já mesclado com o override do Modo Operador) em vez de T.x.
  const P = usePalette();
  const cs = candles || [];
  const closes = cs.map((c) => c.close);
  if (closes.length < 2) return null;
  const [mn, mx] = extentOf([closes]);
  const W = 280, H = 44;
  const idx = {};
  cs.forEach((c, i) => { if (c && c.date) idx[String(c.date).slice(0, 10)] = i; });
  const marks = [];
  for (const h of ops || []) {
    const m = /^(\d{2})\/(\d{2})\/(\d{4})/.exec(h.date || "");
    if (!m) continue;
    const i = idx[`${m[3]}-${m[2]}-${m[1]}`];
    if (i == null) continue;
    const x = 3 + (i / (closes.length - 1)) * (W - 6);
    const y = (H - 3) - ((closes[i] - mn) / ((mx - mn) || 1)) * (H - 6);
    marks.push({ x, y, buy: h.type === "COMPRA" });
  }
  return (
    <svg width="100%" height={H} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" aria-label="Preço com marcações de operações">
      <path d={linePath(closes, mn, mx, W, H)} fill="none" stroke={P.textFaint} strokeWidth="1.4" />
      {marks.map((mk, i) => mk.buy
        ? <path key={i} d={`M ${mk.x} ${mk.y - 5} L ${mk.x - 4} ${mk.y + 3} L ${mk.x + 4} ${mk.y + 3} Z`} fill={P.positive} />
        : <path key={i} d={`M ${mk.x} ${mk.y + 5} L ${mk.x - 4} ${mk.y - 3} L ${mk.x + 4} ${mk.y - 3} Z`} fill={P.negative} />)}
    </svg>
  );
}

// FASE 3 (mock v2 aprovado): RÉGUA universal do plano/risco — um só modelo
// mental no funil: marcas (invalidação/gatilho/alvo ou stop/alvo) + ponto
// "agora". Reaproveitada pelo card do Radar e do Portfólio.
function PlanRuler({ caption, marks, cur, curLabel, legend, captionExtra }) {
  const nums = [...(marks || []).map((m) => m && m.v), cur].filter((v) => typeof v === "number" && isFinite(v));
  if (nums.length < 2) return null;
  const mn = Math.min(...nums), mx = Math.max(...nums);
  const posOf = (v) => 8 + ((v - mn) / ((mx - mn) || 1)) * 84;
  return (
    <div style={{ marginTop: "13px" }}>
      {caption && <div style={{ fontSize: "11px", color: T.textFaint, letterSpacing: "0.05em", fontWeight: 700, marginBottom: "15px", display: "flex", alignItems: "center", gap: "6px" }}>{caption}{captionExtra}</div>}
      <div style={{ position: "relative", height: "8px", borderRadius: "999px", background: `linear-gradient(90deg, ${T.negativeTint} 0%, ${T.knob} 40%, ${T.knob} 60%, ${T.positiveTint} 100%)` }}>
        {(marks || []).filter((m) => m && typeof m.v === "number").map((m, i) => (
          <div key={i} style={{ position: "absolute", top: "-3px", bottom: "-3px", width: "2.5px", borderRadius: "2px", transform: "translateX(-50%)", left: posOf(m.v) + "%", background: m.color }} />
        ))}
        {typeof cur === "number" && isFinite(cur) && (
          <>
            {curLabel && <div style={{ position: "absolute", top: "-16px", transform: "translateX(-50%)", left: posOf(cur) + "%", fontSize: "10px", color: T.textFaint, fontWeight: 800, whiteSpace: "nowrap" }}>{curLabel}</div>}
            <div style={{ position: "absolute", top: "50%", width: "14px", height: "14px", borderRadius: "50%", transform: "translate(-50%,-50%)", left: posOf(cur) + "%", background: T.textPrimary, border: `3px solid ${T.bgCard}`, boxShadow: `0 0 0 1.5px ${T.borderSubtle}` }} />
          </>
        )}
      </div>
      {legend && legend.length > 0 && (
        <div style={{ display: "flex", justifyContent: "space-between", marginTop: "7px", fontFamily: MONO, fontSize: "11px" }}>
          {legend.map((l, i) => (
            <div key={i} style={{ textAlign: i === 0 ? "left" : i === legend.length - 1 ? "right" : "center", lineHeight: 1.35 }}>
              <div style={{ color: l.kColor || T.textFaint, fontWeight: 800, letterSpacing: ".05em", fontSize: "10px" }}>{l.k}</div>
              <div style={{ fontWeight: 700, color: l.color || T.textPrimary }}>
                {l.v != null ? price(l.v) : (l.cta || "—")}
                {l.sub != null && <span style={{ color: T.textFaint, fontWeight: 600 }}> {l.sub}</span>}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// FASE 3: pill global "no portfólio · qtd" — regra aprovada: qualquer card
// mostra a quantidade quando o ativo tem posição.
function PosPill({ qty }) {
  if (!qty) return null;
  return <span style={{ padding: "3px 9px", borderRadius: "999px", background: T.accentTint10, color: T.accent, fontSize: "11px", fontWeight: 800, whiteSpace: "nowrap" }}>no portfólio · {qty}</span>;
}

// Fase 14 (Plano 07): trava de lastro visível — mesma forma de PosPill acima,
// cor T.negative (comunica restrição, não posição neutra). Texto vem de
// cp.badgeTravada(qty) — nunca hardcodado (guardião didatica-boris/copy.js).
// Fase 45 (premissa P4, UI-SPEC §Color): contorno opt-in só no card estruturado —
// negative sobre negativeTint10 mede 4.18 no claro (reprova AA), contorno mede >= 4.79.
// Dívida AA conhecida do legado (AtivoCard/card atual); estender é pergunta do
// checkpoint 45-05 para follow-up.
function TravaPill({ qty, cp, texto, contorno = false }) {
  if (!qty) return null;
  const estilo = contorno
    ? { padding: "3px 9px", borderRadius: "999px", background: "transparent", border: `1px solid ${T.negative}`, color: T.negative, fontSize: "11px", fontWeight: 700, whiteSpace: "nowrap" }
    : { padding: "3px 9px", borderRadius: "999px", background: T.negativeTint10, color: T.negative, fontSize: "11px", fontWeight: 800, whiteSpace: "nowrap" };
  return <span style={estilo}>{texto || cp.badgeTravada(qty)}</span>;
}

// Fase 14 (Plano 07, T-14-27): liquidação forçada por vencimento — estado do
// SISTEMA, não ação do usuário (motivo="vencimento", origem="sistema",
// gravado em server/app/store.py:fechar_call_coberta_vencida). Janela por
// DATA (7 dias, via `daysSince` — mesmo parser já usado por `openedAt`/
// `daysSince` para o campo `history[].date`, formato "dd/mm/aaaa hh:mm"),
// não por posição no array: um recorte por índice (ex.: "últimas 30
// entradas") esconderia o aviso cedo demais se o usuário operar bastante
// entre a liquidação e o próximo login (30+ operações em outros ativos é
// plausível num fim de semana de vencimento) — achado durante verificação,
// corrigido antes de declarar a task pronta.
function eventoLiquidacaoRecente(history, ticker) {
  return (history || []).find((h) => h && h.kind === "opcao" && h.motivo === "vencimento" && h.origem === "sistema" && h.acao === "fechar" && h.underlying === ticker && daysSince(h.date) != null && daysSince(h.date) <= 7) || null;
}

// Estado, não ação: sem botão, sem link (UI-SPEC). Cor T.negative só no
// ícone/borda — o texto fica em T.textSecondary (CLAUDE.md: resultado sem
// manipulação visual, nunca dramatizado com vermelho no texto inteiro).
function AvisoLiquidacao({ evento, cp }) {
  if (!evento) return null;
  const valor = evento.price === 0 ? 0 : price(evento.price);
  const texto = cp.avisoLiquidacaoForcada(evento.underlying, valor);
  return (
    <div style={{ marginTop: "10px", padding: "10px 11px", borderRadius: "9px", background: T.bgBase, border: `1px solid ${T.negative}`, display: "flex", gap: "7px", alignItems: "flex-start" }}>
      <span aria-hidden style={{ color: T.negative, fontSize: "13px", lineHeight: 1 }}>⚠</span>
      <span style={{ fontSize: "12px", color: T.textSecondary, lineHeight: 1.5 }}>{texto}</span>
    </div>
  );
}

// 46-06: valor de exibição de uma compra (qty × preço) — mesma conta que o
// card anterior fazia inline.
function totalDaCompra(h) {
  return (h.qty || 0) * (h.price || 0);
}

// FASE 3 (Portfólio): compras que formaram a POSIÇÃO ATUAL — reinicia a lista
// quando a quantidade zera (posição encerrada) e ignora vendas parciais.
function comprasDaPosicao(history, t) {
  const ops = (history || []).filter((h) => h && h.t === t).slice().reverse(); // antiga → recente
  let qty = 0, compras = [];
  for (const h of ops) {
    if (h.type === "COMPRA") {
      if (qty <= 0) compras = [];
      compras.push(h);
      qty += (h.qty || 0);
    } else {
      qty -= (h.qty || 0);
      if (qty < 0) qty = 0;
    }
  }
  return qty > 0 ? compras : [];
}

// qa/40: rótulo de decisão por MODO — o `veredito` do scanner é vocabulário
// de ESTUDO por construção ("Estudar alta/baixa"); na MESA a decisão exibida
// vem do PLANO determinístico (COMPRAR/VENDER/AGUARDAR CONFIRMAÇÃO/NÃO
// OPERAR), que o scan sempre anexa. Fallback: o próprio veredito.
const decisaoDoModo = (item, operador) =>
  (operador && item && item.plano && item.plano.decisao) ? item.plano.decisao : (item || {}).veredito;

const REC_STYLE = {
  "Estudar alta": [T.positive, T.positiveTint10],
  "Estudar baixa": [T.negative, T.negativeTint10],
  // FASE 8B (R4): decisões da MESA — sem isto o chip do N2 caía no cinza
  "COMPRAR": [T.positive, T.positiveTint10],
  "VENDER": [T.negative, T.negativeTint10],
  "AGUARDAR CONFIRMAÇÃO": [T.accent, T.accentTint10],
  "NÃO OPERAR": [T.textMuted, T.bgBase],
  Monitorar: [TEAL, "rgba(45,212,191,0.12)"],
  Aguardar: [T.accent, T.accentTint10],
  "Não operar": [T.textMuted, T.bgBase],
  "Reduzir risco": [ORANGE, "rgba(251,146,60,0.12)"],
  // compatibilidade com análises antigas
  Comprar: [T.positive, T.positiveTint10],
  "Comprar parcialmente": [T.positive, T.positiveTint10],
  "Realizar lucro": [ORANGE, "rgba(251,146,60,0.12)"],
  "Reduzir exposição": [ORANGE, "rgba(251,146,60,0.12)"],
  Vender: [T.negative, T.negativeTint10],
};

// Onda F (2026-10-08, quick 261008-e9w): decisões do MOTOR que significam "não entrar" — Operador: plano.decisao (setups.py); Estudo: veredito normalizado (kpi.py). Casamento literal com as mesmas chaves de REC_STYLE; não é heurística nova. Sob essas decisões o card não mostra anel de % nem CTA primária (veredito e chamada não podem se contradizer; nada que pareça "100% de acerto").
const DECISOES_NAO_OPERAR = ["NÃO OPERAR", "Não operar"];
const ehNaoOperar = (dec) => DECISOES_NAO_OPERAR.includes(dec);

// RITMO-01 (Fase 43): escala 4/8pt do qa/AUDITORIA-Design-System-v1.md §3.2.
// Card inteiro (D-14): usa SP em vez de string solta. Regra de arredondamento
// (D-15/D-16): cada valor herdado vira o degrau MAIS PRÓXIMO; empate (diff
// igual para os dois lados) arredonda para CIMA (não aperta o layout
// existente). Exceção só como constante nomeada, comentada, na lista fechada
// abaixo — o guardião (test_ritmo_sp.mjs) aceita só essas.
const SP = { 1: 4, 2: 8, 3: 12, 4: 16, 5: 20, 6: 24, 8: 32 };
// Fase 45 M1 — total do resultado em 24px herdado do mock; exceção de tipografia —
// premissa P6 do orquestrador, reversível, confirmada ou revertida no checkpoint 45-05.
// Se reprovada, trocar para 16 aqui — ponto único.
const TAM_TOTAL_ESTRUTURA = 24;
// Exceções ópticas — herdado do 42-UI-SPEC.md, developer-approved 2026-09-26;
// lista fechada D-16 — nova exceção exige discuss-phase.
const SP_OPTICO_CHIP_PRIMARIO = { v: 9, h: 11 };
// Exceções ópticas — herdado do 42-UI-SPEC.md, developer-approved 2026-09-26;
// lista fechada D-16 — nova exceção exige discuss-phase.
const SP_OPTICO_ANEL = 36;
// Onda G (2026-10-08, quick 261008-iuz): gutter da coluna = SP[3] (12px) no iPhone; rampa até 18px (histórico) a partir de 732px de viewport, então tablet/desktop não mudam. CARD_PAD_X = padding lateral dos cartões das telas principais (16 = margem do cartão v6 e de Opções; trocar para SP[3] aqui se o Alex quiser mais largura).
const GUTTER_X = `clamp(${SP[3]}px, calc(100vw - 714px), 18px)`;
const CARD_PAD_X = SP[4];
const TECH_MODELS = [
  ["completo", "Completo", "Visão geral para estudo"],
  ["tendencia", "Tendência", "Médias e estrutura"],
  ["price_action", "Price Action", "Candles e níveis"],
  ["momentum", "Momentum", "RSI, MACD e força"],
  ["volume", "Volume", "Confirmação do movimento"],
  ["volatilidade", "Volatilidade", "ATR e amplitude"],
  ["suporte_resistencia", "Suporte/Resist.", "Regiões de preço"],
  ["swing_trade", "Swing", "Risco/retorno didático"],
  // v2: o modelo "opcoes" sai do seletor ENQUANTO a fonte não devolver cadeia.
  // Ele continua inteiro no backend (technical_models.py + _options_status_for_llm);
  // com a cadeia vazia, escolhê-lo só gastava uma chamada de LLM para dizer
  // "não há opções para este ativo". Devolver = reinserir esta linha:
  //   ["opcoes", "Opções", "Ativo objeto + yfinance"],
];

// qa/36 (F10.2): FUNDAMENTO — chip de score A/B/C (filtro de qualidade, nunca
// gatilho) e tabela de métricas. Cor por score; "sem dado" explícito, nunca
// inferência. score ausente → nada renderiza (ticker sem cobertura).
// ADR-008/ADR-020: rótulo de exibição da fonte do dado (CLAUDE.md #3 — todo
// dado de mercado declara a fonte). `source` no payload pode valer
// "mydata" | "brapi" | "yahoo"; qualquer outro valor (fonte nova, futuro)
// aparece como veio, sem mascarar.
const FONTE_LABEL = (source) => (source === "mydata" ? "MyData" : source === "brapi" ? "brapi" : source === "yahoo" ? "Yahoo" : source);

// Fase 42 (CHIP-01/CHIP-02; D-08, D-14, D-15): componente ÚNICO de sinal do
// card. Dois pesos, visual fixo por peso, SEM prop de cor. primario = só a
// manchete (cor via REC_STYLE, decisão do motor); contexto = todo o resto
// (neutro; a única exceção é o ESTADO de elegibilidade). Nenhum parâmetro
// chamado color/cor/col/background/bg — a cor nunca entra por chamada.
function SinalChip({ peso, label, value, sufixo, ariaLabel, estado, explicavel, decision, kicker, ring, envolverAnel, operador }) {
  if (peso === "primario") {
    // Guardrail "manchete só do motor": o componente RESOLVE a cor
    // internamente a partir da decisão já calculada (decM/decisaoDoModo) —
    // nunca recebe [cor,fundo] prontos por prop livre (D-14).
    const [cor, fundo] = REC_STYLE[decision] || [T.textMuted, T.bgBase];
    const modo = operador ? "operador" : "estudo";
    const envolver = envolverAnel || ((no) => no);
    return (
      <div role="group" aria-label={ariaManchete(kicker + (sufixo || ""), decision, modo)}
        style={{ marginTop: SP[3], background: fundo, borderRadius: "9px", padding: `${SP_OPTICO_CHIP_PRIMARIO.v}px ${SP_OPTICO_CHIP_PRIMARIO.h}px` }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: SP[2] }}>
          {/* aria-hidden: o grupo acima já lê kicker+decisão por completo —
              duplicar aqui seria uma segunda fonte da mesma informação. */}
          <div aria-hidden="true" style={{ minWidth: 0 }}>
            <div style={{ fontSize: "10px", letterSpacing: "0.04em", color: cor }}>{kicker}{sufixo || ""}</div>
            <div style={{ fontSize: "17px", fontWeight: 800, color: cor }}>{decision}</div>
          </div>
          {ring && envolver(
            <ConfluenceRing conf={ring.pct} size={SP_OPTICO_ANEL} ariaLabel={copyFor(modo).sinal.ariaAnel(ring.texto)} />,
            "anel"
          )}
        </div>
        {ring && envolver(
          // Texto visível do rótulo do anel: NUNCA recomposto aqui — vem
          // pronto de `rotuloAnel` (sinal.js, 42-01). O `role="img"` do
          // ConfluenceRing acima já leva a MESMA string por aria-label; este
          // bloco é aria-hidden para não duplicar a leitura.
          <div aria-hidden="true" style={{ marginTop: SP[1], fontSize: "12px", fontWeight: 700, lineHeight: 1.3, color: T.textSecondary, display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>
            <span style={SUBLINHADO}>{ring.cabeca}</span> — {ring.ladoTxt ? ring.ladoTxt + ": " : ""}{ring.setup}
          </div>,
          "rotulo"
        )}
      </div>
    );
  }
  // peso === "contexto": null nunca vira 0/vazio (D-16) — sem value, sem chip.
  if (value == null || value === "") return null;
  const est = estado ? (HISTORICO_PILL_STYLE[estado] || HISTORICO_PILL_STYLE.nunca_medido) : null;
  const border = !est ? "1px solid " + T.borderSubtle
    : estado === "elegivel" ? "1px solid " + T.borderSubtle
    : estado === "aposentado" ? "1px dashed " + T.borderDashed
    : "none";
  const style = {
    display: "inline-flex", alignItems: "center", gap: SP[1], padding: `${SP[1]}px ${SP[2]}px`, borderRadius: "7px",
    fontSize: "11px", fontWeight: 700, lineHeight: 1.3, border,
    background: est ? est[1] : "transparent",
    color: est ? est[0] : T.textFaint,
  };
  return (
    <span role="img" aria-label={ariaLabel} style={style}>
      {estado === "elegivel" && <span aria-hidden="true">✓ </span>}
      {label && <span style={explicavel ? SUBLINHADO : undefined}>{label}</span>}
      {label ? " " : ""}
      <b style={{ fontWeight: 700, color: est ? est[0] : T.textPrimary }}>{value}</b>
      {sufixo && <span style={{ fontWeight: 400, opacity: 0.75 }}>{sufixo}</span>}
    </span>
  );
}

// Fase 42 (HIER-02, D-01/D-06/D-07/D-16): linha de contexto do card — regime +
// marca de alinhamento (neutra, glifo ↗/↘, nunca cor de direção) + fundamento
// + aviso "não indica direção". Regime indefinido e fundamento sem score
// nunca viram chip (D-16); o componente NÃO calcula alinhamento — recebe
// pronto (`alinhamentoDoMotor`, chamado pelo AtivoCard/Radar no 42-04).
// Fase 42 (D-06, herdeira de FundamentoChip qa/36 e RegimeChip ADR-009):
// mesmas guardas — indefinido/sem score não vira chip, ·SMA50 declarado —
// sem cor de direção.
function LinhaContexto({ regime, fundamento, alinhamento, operador, A, didatica, dados }) {
  const modo = operador ? "operador" : "estudo";
  const cp = copyFor(modo).sinal;
  const rr = regimeRotulo(regime);
  const score = fundamento && fundamento.score;
  if (!rr && !score) return null;
  return (
    <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: SP[2], marginTop: SP[3] }}>
      {rr && (
        <SinalChip peso="contexto" label="REGIME" value={rr}
          sufixo={regime.confiavel === false ? cp.degradadoSufixo : null}
          ariaLabel={ariaRegime(regime, alinhamento, modo)} />
      )}
      {rr && alinhamento && (
        // aria-hidden: a mesma informação já está no aria-label do chip de
        // regime acima (D-15) — repetir aqui seria segunda fonte da mesma
        // leitura.
        <span aria-hidden="true" style={{ fontSize: "12px", fontWeight: 400, lineHeight: 1.4, color: T.textSecondary }}>
          {alinhamento === "a_favor" ? "↗" : "↘"} {cp.alinhamento[alinhamento]}
        </span>
      )}
      {score && (
        // D-18 (Fase 43): área de toque ≥44px por padding compensado com
        // margem negativa simétrica — o chip visual e os vizinhos não se
        // movem (padding aumenta a caixa de TOQUE; margin negativa igual e
        // de sinal oposto cancela o efeito na caixa de LAYOUT).
        <SetorAlvo setorId="fundamento" rotulo="o fundamento" A={A} didatica={didatica} dados={dados}
          style={{ display: "inline-flex", padding: `${SP[3]}px ${SP[2]}px`, margin: `-${SP[3]}px -${SP[2]}px` }}>
          <SinalChip peso="contexto" label="FUNDAMENTO" value={score} explicavel ariaLabel={ariaFundamento(score, modo)} />
        </SetorAlvo>
      )}
      {score && (
        // idem: o disclaimer já entra no aria-label do chip de fundamento
        // (ariaFundamento: "... não indica direção") — visível para quem lê
        // com os olhos, aria-hidden para não duplicar no leitor de tela.
        <span aria-hidden="true" style={{ fontSize: "12px", fontWeight: 400, lineHeight: 1.4, color: T.textSecondary }}>{cp.fundamentoNaoDirecao}</span>
      )}
    </div>
  );
}

// Fase 42 (HIER-02, D-12): plano operacional por modo, UM bloco só. Operador
// = caixa entrada/stop/alvo/R:R/sizing SEM régua (a régua sai do Operador —
// hoje o Radar mostrava caixa + régua duplicadas); Estudo = `motivo`
// determinístico + PlanRuler didática. TRANSPORTADO (mesmo texto, mesmas
// cores de nível de preço, mesmo `sizingPlano`) do bloco do Radar
// (App.jsx ~6910-6969, pré-Fase 42) — nenhuma tela muda ainda; a fiação no
// AtivoCard/Radar é do 42-04. Cores T.negative/T.positive aqui são NÍVEL DE
// PREÇO (permitido por D-05), não chip de contexto.
function PlanoOperacionalBloco({ operador, plano, planoMotor, motivo, setup, close, config }) {
  const cRisco = (config && config.risco) || {};
  const capitalOp = typeof cRisco.capital === "number" ? cRisco.capital : (config && config.initialBudget) || null;
  const siz = plano ? sizingPlano(plano, capitalOp, cRisco.pctPorTrade || 1) : null;
  const temCaixa = !!(operador && plano && (plano.decisao === "COMPRAR" || plano.decisao === "VENDER"));
  const temMotivoOperador = !!(operador && !temCaixa && plano && plano.motivo);
  // Fase 50 (D-18): a régua e o bloco leem SÓ o plano do motor (setups.marcos_do_plano):
  // stop/entrada/alvo numéricos. `alvo2` cobre o VENDER legado. Sem números (NÃO OPERAR)
  // a régua não aparece e o motivo do motor segue exibido.
  const pm = planoMotor || plano; // Estudo recebe só planoMotor (a caixa do Operador segue exclusiva)
  const alvoPlano = pm ? (pm.alvo != null ? pm.alvo : pm.alvo2) : null;
  const modoTxt = operador ? "operador" : "estudo";
  const temRegua = !!(pm && [pm.entrada, pm.stop, alvoPlano].every((v) => typeof v === "number" && isFinite(v)));
  const temMotivoEstudo = !operador && !!motivo;
  const temReguaEstudo = !operador && temRegua;
  if (!temCaixa && !temMotivoOperador && !temMotivoEstudo && !temReguaEstudo) return null;
  return (
    <div>
      {temCaixa && (
        <div style={{ marginTop: SP[3], padding: `${SP[3]}px ${SP[3]}px`, borderRadius: "10px", background: T.bgBase, border: `1px solid ${T.borderFaint}` }}>
          {[
            ["Entrada (" + (plano.tipo || "") + ")", "R$ " + price(plano.entrada), T.textSecondary],
            // IN-05: só o plano de COMPRA vem do motor (folga de ATR, nível de 1R);
            // o VENDER legado não tem 1R nem folga de ATR — rótulo sem essa promessa.
            [marcosPlanoTxt(modoTxt, plano.decisao === "COMPRAR" ? "bloco_stop" : "bloco_stop_legado"), "R$ " + price(plano.stop), T.negative],
            [marcosPlanoTxt(modoTxt, "bloco_alvo"), "R$ " + price(alvoPlano), T.positive],
            ...(plano.decisao === "COMPRAR" ? [[marcosPlanoTxt(modoTxt, "bloco_breakeven"), "R$ " + price(plano.alvo1), T.textSecondary]] : []),
            [marcosPlanoTxt(modoTxt, "bloco_rr"), (plano.rr2 != null ? plano.rr2.toFixed(1).replace(".", ",") : "—") + " : 1", T.textSecondary],
          ].map(([k, v, cor], i2) => (
            <div key={i2} style={{ display: "flex", justifyContent: "space-between", gap: SP[2], fontSize: "12px", padding: `${SP[1]}px 0`, color: T.textMuted }}>
              <span>{k}</span><b style={{ fontFamily: MONO, color: cor }}>{v}</b>
            </div>
          ))}
          {siz && (
            <div style={{ display: "flex", justifyContent: "space-between", gap: SP[2], fontSize: "12px", padding: `${SP[1]}px 0`, color: T.textMuted, borderTop: `1px dashed ${T.borderFaint}`, marginTop: SP[1], paddingTop: SP[2] }}>
              <span>Posição p/ risco de {siz.pct}%{typeof cRisco.capital === "number" ? "" : " (capital simulado — defina o real na Config)"}</span>
              <b style={{ fontFamily: MONO, color: T.textSecondary }}>{siz.qtd > 0 ? siz.qtd + " ações ≈ R$ " + price(siz.valorAprox) : "—"}</b>
            </div>
          )}
          {siz && siz.aviso && <div style={{ fontSize: "11px", color: T.negative, marginTop: SP[1], lineHeight: 1.4 }}>{siz.aviso}</div>}
        </div>
      )}
      {temMotivoOperador && (
        <div style={{ marginTop: SP[2], fontSize: "12px", color: T.textMuted, lineHeight: 1.5 }}>{plano.motivo}</div>
      )}
      {!operador && motivo && (
        <div style={{ marginTop: SP[2], fontSize: "12px", color: T.textMuted, lineHeight: 1.5 }}>{motivo}</div>
      )}
      {!operador && temRegua && (
        <PlanRuler
          caption="PLANO DO SETUP (didático)"
          marks={[{ v: pm.stop, color: T.negative }, { v: pm.entrada, color: T.accent }, { v: alvoPlano, color: T.positive }]}
          cur={close}
          curLabel={close != null ? "agora " + price(close) : null}
          legend={[
            { k: "STOP", v: pm.stop, color: T.negative },
            { k: "ENTRADA", kColor: T.accent, v: pm.entrada },
            { k: marcosPlanoTxt(modoTxt, "regua_alvo"), v: alvoPlano, color: T.positive },
          ]}
        />
      )}
    </div>
  );
}

// Fase 42 (D-06/D-14, CHIP-01): FundamentoChip/SCORE_COLOR e RegimeChip/
// REGIME_STYLE apagados — SinalChip peso="contexto" (via LinhaContexto e
// FundamentoTabela abaixo) é a única receita de chip de sinal que resta;
// zero cor semântica (T.positive/negative) dirigindo REGIME/FUNDAMENTO.
// fração → percentual pt-BR (0.244 → "24,4%"); null/NaN → null (vira "sem dado")
const fracPct = (v) => (v == null || isNaN(v) ? null : (v * 100).toFixed(1).replace(".", ",") + "%");
const num1 = (v) => (v == null || isNaN(v) ? null : Number(v).toFixed(1).replace(".", ","));
function FundamentoTabela({ f }) {
  if (!f) return null;
  const linhas = [
    ["P/L", num1(f.pl)],
    ["ROE", fracPct(f.roe)],
    ["Dividend yield", fracPct(f.dy)],
    ["Margem líquida", fracPct(f.margemLiquida)],
    ["Dívida/EBITDA", f.dividaEbitda == null ? null : num1(f.dividaEbitda) + "×"],
    ["Crescimento receita (5a)", fracPct(f.crescReceita)],
  ];
  return (
    <div style={{ marginTop: "12px", ...card, padding: "13px 15px" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", marginBottom: "6px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
          <span style={{ fontSize: "11px", fontWeight: 800, letterSpacing: "0.05em", color: T.textSecondary }}>FUNDAMENTO</span>
          {/* Fase 42 (CHIP-01): FundamentoChip apagado — SinalChip peso="contexto"
              é a receita única de chip de sinal; copy.sinal é idêntico nos
              dois modos (42-01), então o modo aqui não muda o texto. */}
          {/* D-17 (Fase 43): rótulo do chip saiu — o cabeçalho já diz
              FUNDAMENTO; aria-label segue descritivo. */}
          {f.score && <SinalChip peso="contexto" value={f.score} ariaLabel={ariaFundamento(f.score, "estudo")} />}
        </div>
        <span style={{ fontSize: "10px", color: T.textFaint }}>{f.referencia ? "ref. " + f.referencia : ""}{f.fonte ? " · " + f.fonte : ""}</span>
      </div>
      <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "12px" }}>
        <tbody>
          {linhas.map(([k, v], i) => (
            <tr key={i}>
              <td style={{ padding: "5px 0", borderTop: i ? `1px solid ${T.borderFaint}` : "none", color: T.textMuted }}>{k}</td>
              <td style={{ padding: "5px 0", borderTop: i ? `1px solid ${T.borderFaint}` : "none", textAlign: "right", fontFamily: MONO, fontWeight: 700, color: v == null ? T.textFaint : T.textSecondary, fontStyle: v == null ? "italic" : "normal" }}>{v == null ? "sem dado" : v}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div style={{ fontSize: "10px", color: T.textFaint, lineHeight: 1.5, marginTop: "8px" }}>Filtro de qualidade (valuation · rentabilidade · solidez), não é gatilho de compra. Célula "sem dado" não pontua nem penaliza. Fonte indisponível = sem inferência.</div>
    </div>
  );
}

// Lista rotulada (confirmações/invalidações/cuidados) — render seguro em React,
// sem HTML injetado (XSS-safe por construção).
function LabeledList({ title, items, icon, color }) {
  if (!items || !items.length) return null;
  return (
    <div style={{ marginTop: "10px" }}>
      <div style={{ fontSize: "11px", fontWeight: 700, letterSpacing: "0.05em", color: T.textFaint, marginBottom: "5px" }}>{title.toUpperCase()}</div>
      <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "grid", gap: "5px" }}>
        {items.map((it, i) => (
          <li key={i} style={{ display: "flex", gap: "8px", alignItems: "flex-start", fontSize: "13px", lineHeight: 1.5, color: T.textSecondary }}>
            <span style={{ color, fontWeight: 800, flex: "none", marginTop: "1px" }}>{icon}</span>
            <span>{it}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}


// Análise formatada da IA, renderizada NO card (progressive disclosure).
// Quick 261015: aviso VISÍVEL de IA fora do ar (a IA ficou ~2 semanas fora sem
// ninguém perceber — a linha antiga era 11px textFaint). Neutro, sem culpar o
// usuário; `quota` NÃO é queda, é limite do plano: aí vale a mensagem do servidor.
function iaIndisponivelTxt(info, operador) {
  if (info && info.code === "quota" && info.mensagem) return info.mensagem;
  return copyFor(operador ? "operador" : "estudo").iaIndisponivel;
}
function IaIndisponivelAviso({ info, operador }) {
  return <div role="status" style={{ fontSize: "12px", color: T.textMuted, lineHeight: 1.4, marginBottom: "8px", padding: "8px 10px", border: `1px solid ${T.borderSubtle}`, borderRadius: "8px" }}>{iaIndisponivelTxt(info, operador)}</div>;
}

function AnalysisView({ an, operador }) {
  if (!an) return null;
  const leituraIa = copyFor(operador ? "operador" : "estudo").sinal.leituraIa;
  // Erro real de rede/cliente ainda precisa aparecer — mas deixou de ser o
  // caminho normal do usuário sem chave BYOK/cota: esse agora chega como 200
  // com an.fonte === "deterministico" (FIX-C01, Plano 04-05).
  if (an.error) return <div style={{ color: T.negative, fontSize: "13px", lineHeight: 1.5 }}>{an.error}</div>;
  const d = an.detail || {};
  const body = an.markdown || d.resumo || an.text || an.analysis || "";
  const source = an.fonte === "deterministico" ? "deterministico" : "ia";
  // an.semDados (contrato do backend) ou corpo vazio no caminho determinístico
  // (nem setup foi detectado) — a frase abaixo é a do CLAUDE.md, agora de
  // fato verbatim.
  //
  // 2026-09-12 (Fase 26, achado A5): este comentário dizia "frase MANDATÓRIA
  // do CLAUDE.md, verbatim" e o texto renderizado era OUTRO — "…para uma
  // explicação agora." contra "…para concluir." da norma. O comentário mentia
  // e o guardião (`test_fonte_explicacao.mjs`) travava a divergência,
  // repetindo a mesma alegação falsa: o app tinha duas frases para a mesma
  // coisa e uma delas se dizia cópia da outra. `docs/MANUAL-BORIS-PLUS.md`
  // (linha do glossário) já documentava a versão do CLAUDE.md — ou seja, o
  // texto da tela era o único fora de compasso. A canônica é a do CLAUDE.md,
  // que é a norma declarada do produto.
  //
  // NÃO confundir com `skill_ref.vocab[*]["sem_setup"]`: aquela é ausência de
  // SETUP (não há operação com vantagem estatística clara), esta é ausência
  // de DADO/evidência. Frases diferentes para coisas diferentes — a de lá
  // está certa e não se toca.
  const semDados = an.semDados === true || (source === "deterministico" && !body);
  // FASE 1: a análise do ativo individual exibe SÓ texto. O stop/alvo
  // (an.proposal) foi desacoplado deste fluxo — a lógica permanece em
  // o motor (store.marcos) e o StopAlvoModal da Carteira (Fase 50: localProposal removida).
  return (
    <div style={{ display: "grid", gap: "2px" }}>
      {an.iaIndisponivel && <IaIndisponivelAviso info={an.iaIndisponivel} operador={operador} />}
      {semDados
        ? <div style={{ color: T.textMuted, fontSize: "13px" }}>Não há dados suficientes para concluir.</div>
        : (body ? <Markdown text={body} /> : <div style={{ color: T.textMuted, fontSize: "13px" }}>A análise foi gerada, mas não veio texto legível. Tente reanalisar.</div>)}
      {/* CHIP-03 (Fase 43, D-01..D-05): direção/convicção/qualidade da IA
          voltam a aparecer aqui — 3 SinalChip contexto neutros (sem cor de
          mercado, sem prop estado). kpis.recomendacao NUNCA vira chip (D-03,
          guardrail CVM: manchete só do motor). Sem kpis, a linha inteira é
          omitida — nunca placeholder, nunca "—" inventado (D-04). */}
      {an.kpis && (an.kpis.direcao || an.kpis.conviccao || an.kpis.qualidade) && (
        <div style={{ marginTop: SP[4] }}>
          <div style={{ fontSize: "11px", fontWeight: 700, letterSpacing: "0.05em", color: T.textFaint, marginBottom: SP[1] }}>
            {leituraIa.rotulo}
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: SP[2] }}>
            {an.kpis.direcao && (
              <>
                {an.kpis.direcao === "Alta" && <span aria-hidden="true" style={{ fontSize: "12px", color: T.textSecondary }}>↗</span>}
                {an.kpis.direcao === "Baixa" && <span aria-hidden="true" style={{ fontSize: "12px", color: T.textSecondary }}>↘</span>}
                <SinalChip peso="contexto" label={leituraIa.campos.direcao} value={an.kpis.direcao}
                  ariaLabel={leituraIa.aria("direcao", an.kpis.direcao)} />
              </>
            )}
            {an.kpis.conviccao && (
              <SinalChip peso="contexto" label={leituraIa.campos.conviccao} value={an.kpis.conviccao}
                ariaLabel={leituraIa.aria("conviccao", an.kpis.conviccao)} />
            )}
            {an.kpis.qualidade && (
              <SinalChip peso="contexto" label={leituraIa.campos.qualidade} value={an.kpis.qualidade}
                ariaLabel={leituraIa.aria("qualidade", an.kpis.qualidade)} />
            )}
          </div>
        </div>
      )}
      {Array.isArray(d.fatos) && d.fatos.length > 0 && (
        <div style={{ marginTop: "14px", padding: "13px 14px", borderRadius: "11px", background: T.bgBase, border: `1px solid ${T.borderSubtle}` }}>
          <div style={{ display: "flex", alignItems: "center", gap: "7px", marginBottom: "8px" }}>
            <svg width="15" height="15" viewBox="0 0 24 24" aria-hidden><circle cx="12" cy="12" r="9.5" fill="none" stroke={T.textSecondary} strokeWidth="1.8" /><path d="M12 11v5M12 7.5h.01" stroke={T.textSecondary} strokeWidth="2" strokeLinecap="round" /></svg>
            <span style={{ fontSize: "11px", fontWeight: 700, color: T.textSecondary, letterSpacing: "0.05em" }}>FATOS RELEVANTES / CONTEXTO</span>
          </div>
          <ul style={{ margin: 0, paddingLeft: "18px", display: "grid", gap: "5px" }}>
            {d.fatos.map((f, i) => <li key={i} style={{ fontSize: "13px", color: T.textPrimary, lineHeight: 1.5 }}><MdInline text={f} /></li>)}
          </ul>
          <div style={{ fontSize: "10px", color: T.textFaint, marginTop: "9px", lineHeight: 1.5 }}>Contexto informativo com base nos dados disponíveis — sem garantia de completude ou atualidade. Não é recomendação de compra ou venda.</div>
        </div>
      )}
      {/* qa/36 (F10.2): seção Fundamento + nota do rebaixamento de confiança. */}
      {an.fundamento && <FundamentoTabela f={an.fundamento} />}
      {an.rebaixadoPorFundamento && (
        <div style={{ marginTop: "9px", padding: "9px 11px", borderRadius: "9px", background: T.accentTint10, borderLeft: `3px solid ${T.accent}`, fontSize: "11px", color: T.textSecondary, lineHeight: 1.5 }}>
          Confiança rebaixada para <b>{an.confiancaFinal}</b>: a decisão técnica é operável, mas o fundamento é fraco (score C). O plano técnico não muda — só a confiança desce um degrau.
        </div>
      )}
      <AiNote at={an.at} source={source} />
    </div>
  );
}

function hasAnalysis(an) {
  if (!an) return false;
  const d = an.detail || {};
  return !!(an.kpis || an.markdown || an.text || an.error || d.resumo || (d.confirmacoes && d.confirmacoes.length) || (d.invalidacoes && d.invalidacoes.length) || (d.cuidados && d.cuidados.length) || (d.fatos && d.fatos.length));
}

/* ---------- Análise técnica: gráfico interativo + indicadores ----------
   `extentOf`/`linePath`/`lastVal` moraram aqui até a aba-opcoes F2
   (2026-09-10): saíram para `./chartutil.js` porque `opcoes/SetupChart.jsx`
   precisa dos mesmos helpers e importar App.jsx de lá seria ciclo. Os usos
   abaixo continuam idênticos. */
const stateColor = (s) => (s === "alta" || s === "sobrevendido" || s === "acima" ? T.positive : s === "baixa" || s === "sobrecomprado" || s === "abaixo" ? T.negative : T.textSecondary);
// 2026-09-07 — volume anormal. O estado vem SÓ do motor (summary.volState,
// indicators.volume_state no backend); a UI não recalcula nem reclassifica.
// A COR segue o que o PREÇO fez no candle (volDirecao), nunca o tamanho do
// volume: volume alto não é alta nem baixa por si — é "houve dinheiro grande",
// não "quem" nem "para onde". Sem estado (referência curta / sem negócio) a
// célula mostra "—" e diz "sem dado", em vez de herdar o de ontem.
const VOL_STATE_LABEL = { anormal: "anormal", acima: "acima da média", normal: "na média", abaixo: "abaixo da média" };
const volSub = (sm) => {
  if (sm.volState == null) return sm.volJanela != null ? "sem dado (referência curta)" : null;
  const dir = sm.volDirecao && sm.volDirecao !== "neutro" ? " · candle de " + sm.volDirecao : "";
  return (VOL_STATE_LABEL[sm.volState] || sm.volState) + dir;
};
const volColor = (sm) => (sm.volState === "anormal" || sm.volState === "acima" ? stateColor(sm.volDirecao) : T.textSecondary);
const REDUCE_MOTION = typeof window !== "undefined" && window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function RSIChart({ rsi }) {
  const P = usePalette();
  const W = 320, H = 64; const y = (v) => H - (v / 100) * H;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" style={{ width: "100%", height: "64px", display: "block" }}>
      <line x1="0" x2={W} y1={y(70)} y2={y(70)} stroke={P.borderSubtle} strokeDasharray="3 3" />
      <line x1="0" x2={W} y1={y(30)} y2={y(30)} stroke={P.borderSubtle} strokeDasharray="3 3" />
      <path d={linePath(rsi, 0, 100, W, H)} fill="none" stroke={P.accent} strokeWidth="1.5" />
    </svg>
  );
}
function MACDChart({ macd, signal, hist }) {
  const P = usePalette();
  const W = 320, H = 64;
  const mag = [...(macd || []), ...(signal || []), ...(hist || [])].filter((x) => x != null).map(Math.abs);
  const mx = Math.max(0.0001, ...mag); const mid = H / 2; const y = (v) => mid - (v / mx) * (mid - 4);
  const n = (hist || []).length || 1, bw = W / n;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" style={{ width: "100%", height: "64px", display: "block" }}>
      {(hist || []).map((v, i) => (v == null ? null : <rect key={i} x={(i * bw).toFixed(1)} y={(v >= 0 ? y(v) : mid).toFixed(1)} width={Math.max(0.5, bw - 0.5).toFixed(1)} height={Math.abs(mid - y(v)).toFixed(1)} fill={v >= 0 ? P.positive : P.negative} opacity="0.5" />))}
      <line x1="0" x2={W} y1={mid} y2={mid} stroke={P.borderSubtle} />
      <path d={linePath(macd, -mx, mx, W, H)} fill="none" stroke={P.accent} strokeWidth="1.3" />
      <path d={linePath(signal, -mx, mx, W, H)} fill="none" stroke={ORANGE} strokeWidth="1.1" />
    </svg>
  );
}
function IndCell({ label, value, sub, color }) {
  return (
    <div style={{ padding: "9px 10px", background: T.bgBase, borderRadius: "9px" }}>
      <div style={{ fontSize: "10px", color: T.textFaint, letterSpacing: "0.04em" }}>{label}</div>
      <div style={{ fontSize: "14px", fontWeight: 700, color: color || T.textSecondary, marginTop: "2px", fontFamily: MONO }}>{value == null ? "—" : value}</div>
      {sub && <div style={{ fontSize: "10px", color: color || T.textFaint, marginTop: "1px" }}>{sub}</div>}
    </div>
  );
}
function Toggle2({ on, label, color, onClick }) {
  return (
    <button onClick={onClick} style={{ padding: "6px 11px", borderRadius: "999px", fontSize: "12px", fontWeight: 700, minHeight: "44px", border: `1px solid ${on ? color : T.borderSubtle}`, background: on ? "color-mix(in srgb," + color + " 16%, transparent)" : "transparent", color: on ? color : T.textFaint }}>
      {label}
    </button>
  );
}

// Gráfico de preço interativo (lightweight-charts): pinça/zoom, pan, crosshair,
// linhas de preço (atual/stop/alvo). Volta para SVG simples se a lib falhar.
function PriceChart({ candles, ind, show, priceLines, viewBars, onRange }) {
  const P = usePalette();
  const themeKey = useThemeKey();
  const elRef = useRef(null);
  const chartRef = useRef(null);
  const sref = useRef({});
  const linesRef = useRef([]);
  const [tip, setTip] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let chart;
    try {
      chart = createChart(elRef.current, {
        width: elRef.current.clientWidth || 320, height: 240,
        layout: { background: { type: ColorType.Solid, color: "rgba(0,0,0,0)" }, textColor: P.chartAxis, fontFamily: MONO, fontSize: 10 },
        grid: { vertLines: { color: P.chartGrid }, horzLines: { color: P.chartGrid } },
        rightPriceScale: { borderColor: P.chartBorder },
        timeScale: { borderColor: P.chartBorder, timeVisible: false, secondsVisible: false },
        crosshair: { mode: CrosshairMode.Magnet, vertLine: { color: P.accent, width: 1, labelBackgroundColor: P.accent }, horzLine: { color: P.accent, labelBackgroundColor: P.accent } },
        handleScroll: { mouseWheel: true, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
        handleScale: { axisPressedMouseMove: true, mouseWheel: true, pinch: true },
      });
    } catch (e) {
      setFailed(true); return;
    }
    chartRef.current = chart;
    const mk = (opts) => chart.addLineSeries(opts);
    // qa/34: candles pela paleta do MODO (usePalette) — eram verde/rosa FIXOS,
    // a única parte do PriceChart que ignorava tema/modo (qa/29 B2 corrigiu
    // grid/linhas mas os candles ficaram de fora).
    const price = chart.addCandlestickSeries({
      upColor: P.positive, downColor: P.negative,
      borderUpColor: P.positive, borderDownColor: P.negative,
      wickUpColor: P.positive, wickDownColor: P.negative,
      priceLineVisible: false, lastValueVisible: true,
    });
    const sma20 = mk({ color: TEAL, lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    const sma50 = mk({ color: ORANGE, lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    const bbU = mk({ color: P.lineSubtle, lineWidth: 1, lineStyle: LineStyle.Dotted, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    const bbL = mk({ color: P.lineSubtle, lineWidth: 1, lineStyle: LineStyle.Dotted, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    const vol = chart.addHistogramSeries({ priceScaleId: "vol", priceLineVisible: false, lastValueVisible: false });
    chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.86, bottom: 0 } });
    sref.current = { price, sma20, sma50, bbU, bbL, vol };

    const pair = (arr) => candles.map((c, i) => (arr[i] == null ? null : { time: c.date, value: arr[i] })).filter(Boolean);
    // Saneia OHLC por vela: trata 0/null como ausente, sintetiza doji do
    // fechamento (pregão do dia em aberto) e descarta outliers que esticariam
    // o eixo de preço. A escala da lib enquadra min/max dos dados válidos.
    const pos = (v) => (typeof v === "number" && isFinite(v) && v > 0 ? v : null);
    const validCloses = candles.map((c) => pos(c.close)).filter((x) => x != null).sort((a, b) => a - b);
    const med = validCloses.length ? validCloses[Math.floor(validCloses.length / 2)] : null;
    const bars = [];
    let prevC = null;
    for (const c of candles) {
      const close = pos(c.close);
      if (close == null) continue;
      if (med && (close > med * 6 || close < med / 6)) continue;        // outlier vs mediana
      if (prevC && (close > prevC * 5 || close < prevC / 5)) continue;  // outlier vs vizinho
      let o = pos(c.open) || close;
      let hi = pos(c.high) || Math.max(o, close);
      let lo = pos(c.low) || Math.min(o, close);
      hi = Math.max(hi, o, close, lo);
      lo = Math.min(lo, o, close, hi);
      bars.push({ time: c.date, open: o, high: hi, low: lo, close });
      prevC = close;
    }
    price.setData(bars);
    sma20.setData(pair(ind.sma20)); sma50.setData(pair(ind.sma50)); bbU.setData(pair(ind.bbUpper)); bbL.setData(pair(ind.bbLower));
    vol.setData(candles.map((c, i) => ({ time: c.date, value: c.volume || 0, color: i > 0 && c.close >= candles[i - 1].close ? "rgba(34,197,94,0.28)" : "rgba(244,63,94,0.28)" })));

    chart.subscribeCrosshairMove((p) => {
      if (!p || !p.time || !p.point || p.point.x < 0) { setTip(null); return; }
      const d = p.seriesData.get(price);
      if (!d) { setTip(null); return; }
      setTip({ x: p.point.x, date: p.time, value: d.close != null ? d.close : d.value });
    });
    if (onRange) chart.timeScale().subscribeVisibleLogicalRangeChange((r) => r && onRange(r));

    const ro = new ResizeObserver(() => { if (elRef.current) chart.applyOptions({ width: elRef.current.clientWidth }); });
    ro.observe(elRef.current);
    return () => { ro.disconnect(); chart.remove(); chartRef.current = null; sref.current = {}; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [candles, themeKey]);

  useEffect(() => {
    const s = sref.current; if (!s.price) return;
    s.sma20.applyOptions({ visible: !!show.sma20 });
    s.sma50.applyOptions({ visible: !!show.sma50 });
    s.bbU.applyOptions({ visible: !!show.bb });
    s.bbL.applyOptions({ visible: !!show.bb });
    s.vol.applyOptions({ visible: !!show.vol });
  }, [show]);

  useEffect(() => {
    const s = sref.current; if (!s.price) return;
    linesRef.current.forEach((pl) => { try { s.price.removePriceLine(pl); } catch { /* */ } });
    linesRef.current = (priceLines || []).filter((L) => L.price != null).map((L) =>
      s.price.createPriceLine({ price: L.price, color: L.color, lineWidth: 1, lineStyle: L.dashed ? LineStyle.Dashed : LineStyle.Solid, axisLabelVisible: true, title: L.title })
    );
  }, [priceLines]);

  useEffect(() => {
    const ch = chartRef.current; if (!ch || !viewBars) return;
    const n = candles.length; const to = n - 0.5; const from = Math.max(0, n - viewBars) - 0.5;
    try { ch.timeScale().setVisibleLogicalRange({ from, to }); } catch { /* */ }
  }, [viewBars, candles]);

  if (failed) {
    const close = candles.map((c) => c.close);
    const [mn, mx] = extentOf([close, ind.sma20, ind.sma50]);
    return (
      <svg viewBox="0 0 320 240" preserveAspectRatio="none" style={{ width: "100%", height: "240px", display: "block" }}>
        <path d={linePath(ind.sma50, mn, mx, 320, 240)} fill="none" stroke={ORANGE} strokeWidth="1.2" />
        <path d={linePath(ind.sma20, mn, mx, 320, 240)} fill="none" stroke={TEAL} strokeWidth="1.2" />
        <path d={linePath(close, mn, mx, 320, 240)} fill="none" stroke={P.accent} strokeWidth="2" />
      </svg>
    );
  }
  return (
    <div style={{ position: "relative" }}>
      <div ref={elRef} style={{ width: "100%", height: "240px" }} />
      {tip && (
        <div style={{ position: "absolute", top: "6px", left: Math.max(6, Math.min(tip.x - 50, 220)), pointerEvents: "none", background: T.bgPanel, border: `1px solid ${T.borderSubtle}`, borderRadius: "7px", padding: "4px 8px", fontFamily: MONO, fontSize: "11px", color: T.textPrimary, whiteSpace: "nowrap" }}>
          <span style={{ color: T.textFaint }}>{tip.date}</span> · R$ {Number(tip.value).toFixed(2)}
        </div>
      )}
    </div>
  );
}

function ChartSkeleton() {
  return <div className="sk" style={{ width: "100%", height: "240px", borderRadius: "10px" }} />;
}

// Bottom sheet arrastável (fecha ao puxar para baixo).
// quick 261013-cqk (2026-10-13): zIndex opcional (default 1000) — a folha da posição usa 45, a camada mais baixa, para que compra/venda/stop-alvo abertos de dentro dela fiquem por cima.
function BottomSheet({ onClose, label, children, zIndex = 1000 }) {
  const painelRef = useDialogA11y(true, onClose);
  const [dy, setDy] = useState(0);
  const [dragging, setDragging] = useState(false);
  const startY = useRef(0);
  const onDown = (e) => { startY.current = e.clientY; setDragging(true); try { e.target.setPointerCapture(e.pointerId); } catch { /* */ } };
  const onMove = (e) => { if (!dragging) return; setDy(Math.max(0, e.clientY - startY.current)); };
  const onUp = () => { if (!dragging) return; setDragging(false); if (dy > 110) onClose(); else setDy(0); };
  return (
    <div onClick={onClose} role="dialog" aria-modal="true" aria-label={label} style={{ position: "fixed", inset: 0, zIndex, background: "rgba(0,0,0,0.62)", display: "flex", flexDirection: "column" }}>
      <div
        onClick={(e) => e.stopPropagation()} ref={painelRef} tabIndex={-1} className={REDUCE_MOTION ? undefined : "sheet-enter"}
        style={{ outline: "none", marginTop: "auto", background: T.bgBase, borderTopLeftRadius: "20px", borderTopRightRadius: "20px", borderTop: `1px solid ${T.borderSubtle}`, maxHeight: "94vh", display: "flex", flexDirection: "column", paddingBottom: "env(safe-area-inset-bottom)", transform: `translateY(${dy}px)`, transition: dragging || REDUCE_MOTION ? "none" : "transform .22s ease" }}
      >
        <div onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={onUp} style={{ padding: "10px 0 4px", cursor: "grab", touchAction: "none", flex: "none" }}>
          <div style={{ width: "40px", height: "4px", borderRadius: "999px", background: T.borderSubtle, margin: "0 auto" }} />
        </div>
        {children}
      </div>
    </div>
  );
}

function TechnicalModal({ ticker, name, quote, position, onClose, period }) {
  const P = usePalette();
  const [data, setData] = useState(() => store.cachedTechnicals(ticker));
  const [loading, setLoading] = useState(false);
  const [demo, setDemo] = useState(false);
  const [show, setShow] = useState({ sma20: true, sma50: true, bb: false, vol: true });
  const [viewBars, setViewBars] = useState(66); // 3M inicial
  const [range, setRange] = useState(null);

  useEffect(() => {
    let alive = true;
    const per = period || "1y";
    const cached = store.cachedTechnicals(ticker, per);
    if (cached) { setData(cached); setDemo(!!cached.sample); }
    setLoading(true);
    store.technicals(ticker, per)
      .then((r) => { if (alive) { setData(r); setDemo(false); } })
      .catch(() => { if (alive && !cached) { setData(sampleTechnicals(ticker)); setDemo(true); } })
      .finally(() => alive && setLoading(false));
    return () => { alive = false; };
  }, [ticker, period]);

  const ind = data && data.indicators;
  const sm = (data && data.summary) || {};
  const n = data ? data.candles.length : 0;
  const i0 = range ? Math.max(0, Math.floor(range.from)) : 0;
  const i1 = range ? Math.min(n - 1, Math.ceil(range.to)) : n - 1;
  const slice = (arr) => (arr ? arr.slice(i0, i1 + 1) : []);
  const lastClose = quote && quote.price != null ? quote.price : sm.close;

  const priceLines = [];
  if (lastClose != null) priceLines.push({ price: lastClose, color: P.accent, title: "atual", dashed: false });
  if (position && position.avg != null) priceLines.push({ price: position.avg, color: P.textMuted, title: "PM", dashed: true });
  if (position && position.stop != null) priceLines.push({ price: position.stop, color: P.negative, title: "stop", dashed: true });
  if (position && position.alvo != null) priceLines.push({ price: position.alvo, color: P.positive, title: "alvo", dashed: true });

  const periods = [["1S", 5], ["1M", 22], ["3M", 66], ["1A", 252]];

  return (
    <BottomSheet onClose={onClose} label={"Indicadores técnicos de " + ticker}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "2px 18px 10px" }}>
        <div>
          <div style={{ display: "flex", alignItems: "baseline", gap: "9px" }}>
            <span style={{ fontSize: "21px", fontWeight: 800, fontFamily: MONO }}>{ticker}</span>
            {lastClose != null && <span style={{ fontSize: "15px", fontWeight: 700, fontFamily: MONO }}>R$ {Number(lastClose).toFixed(2)}</span>}
            {quote && !quote.error && quote.change != null && <span style={{ fontSize: "13px", fontWeight: 700, color: quote.change >= 0 ? T.positive : T.negative }}>{quote.change >= 0 ? "+" : ""}{Number(quote.change).toFixed(2)}%</span>}
          </div>
          {name && <div style={{ fontSize: "12px", color: T.textMuted, marginTop: "1px" }}>{name}</div>}
        </div>
        <button onClick={onClose} aria-label="Fechar" style={{ width: "44px", height: "44px", borderRadius: "11px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontSize: "17px" }}>✕</button>
      </div>

      <div style={{ overflowY: "auto", padding: "0 14px 22px" }}>
        {demo && <div style={{ fontSize: "11px", color: T.accent, background: T.accentTint10, border: `1px solid ${T.accentTint}`, borderRadius: "8px", padding: "7px 10px", marginBottom: "10px" }}>Dados de exemplo (servidor indisponível) — protótipo navegável.</div>}

        {/* atalhos de período */}
        <div style={{ display: "flex", gap: "7px", marginBottom: "10px" }}>
          {periods.map(([lab, bars]) => (
            <button key={lab} onClick={() => setViewBars(bars)} style={{ flex: 1, minHeight: "44px", padding: "7px", borderRadius: "8px", fontSize: "13px", fontWeight: 700, border: `1px solid ${viewBars === bars ? T.accent : T.borderSubtle}`, background: viewBars === bars ? T.accentTint : T.bgPanel, color: viewBars === bars ? T.accent : T.textMuted }}>{lab}</button>
          ))}
        </div>

        {!data && loading && <ChartSkeleton />}
        {data && ind && (
          <>
            <PriceChart candles={data.candles} ind={ind} show={show} priceLines={priceLines} viewBars={viewBars} onRange={setRange} />
            <div style={{ display: "flex", gap: "7px", flexWrap: "wrap", margin: "8px 0 4px" }}>
              <Toggle2 on={show.sma20} label="SMA 20" color={TEAL} onClick={() => setShow((s) => ({ ...s, sma20: !s.sma20 }))} />
              <Toggle2 on={show.sma50} label="SMA 50" color={ORANGE} onClick={() => setShow((s) => ({ ...s, sma50: !s.sma50 }))} />
              <Toggle2 on={show.bb} label="Bollinger" color={T.textSecondary} onClick={() => setShow((s) => ({ ...s, bb: !s.bb }))} />
              <Toggle2 on={show.vol} label="Volume" color={T.textSecondary} onClick={() => setShow((s) => ({ ...s, vol: !s.vol }))} />
            </div>
            <div style={{ fontSize: "11px", color: T.textFaint, marginBottom: "12px" }}>Pinça para zoom · arraste para navegar no tempo · toque e segure para ver preço/data.</div>

            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", margin: "4px 2px 4px" }}><span style={{ fontSize: "12px", fontWeight: 700, color: T.textSecondary }}>IFR / RSI (14)</span><span style={{ fontSize: "10px", color: T.textFaint }}>30 / 70</span></div>
            <RSIChart rsi={slice(ind.rsi14)} />
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", margin: "12px 2px 4px" }}><span style={{ fontSize: "12px", fontWeight: 700, color: T.textSecondary }}>MACD (12, 26, 9)</span></div>
            <MACDChart macd={slice(ind.macd)} signal={slice(ind.macdSignal)} hist={slice(ind.macdHist)} />

            {/* valores dos indicadores */}
            <div style={{ fontSize: "12px", fontWeight: 700, color: T.accent, letterSpacing: "0.04em", margin: "18px 2px 10px" }}>INDICADORES (valores atuais)</div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(2,1fr)", gap: "8px" }}>
              <IndCell label="TENDÊNCIA (SMA20 x SMA50)" value={sm.trend} color={stateColor(sm.trend)} />
              <IndCell label="PREÇO x SMA20" value={sm.priceVsSma20} color={stateColor(sm.priceVsSma20)} />
              <IndCell label="IFR / RSI (14)" value={sm.rsi14} sub={sm.rsiState} color={stateColor(sm.rsiState)} />
              <IndCell label="ESTOCÁSTICO %K / %D" value={sm.stochK == null ? null : `${sm.stochK} / ${sm.stochD}`} sub={sm.stochState} color={stateColor(sm.stochState)} />
              <IndCell label="MACD (histograma)" value={sm.macdHist} sub={sm.macdState} color={stateColor(sm.macdState)} />
              <IndCell label="ATR (14) — volatilidade" value={sm.atr14} />
              <IndCell label="VOLUME x MÉDIA (20)" value={sm.volRatio20 == null ? null : `${sm.volRatio20}×`} sub={volSub(sm)} color={volColor(sm)} />
              <IndCell label="SMA 20" value={sm.sma20} />
              <IndCell label="SMA 50" value={sm.sma50} />
              <IndCell label="EMA 9" value={lastVal(ind.ema9)} />
              <IndCell label="EMA 21" value={lastVal(ind.ema21)} />
              <IndCell label="BOLLINGER SUP." value={sm.bbUpper} />
              <IndCell label="BOLLINGER INF." value={sm.bbLower} />
            </div>

            {/* C-11/C-30 (REPORT-01): a fonte era uma string fixa incorreta (sempre
                dizia ser o provedor backup, nunca a brapi), proveniência ativamente
                falsa quando o dado vinha da brapi. Agora lê data.source de verdade
                (ausência declarada com "—", nunca um palpite) e avisa quando o
                orçamento brapi está degradado (dado mais velho). */}
            <div style={{ fontSize: "11px", color: T.textFaint, marginTop: "14px", lineHeight: 1.5 }}>
              Fonte: {data.source ? FONTE_LABEL(data.source) : "—"}{data.at && data.at !== "exemplo" ? " · " + data.at : ""}
              {data.degradado && <span style={{ color: T.warn }}> · dado pode estar mais desatualizado que o habitual</span>}
              . Conteúdo educacional — não é recomendação de investimento.
            </div>
          </>
        )}
      </div>
    </BottomSheet>
  );
}

// ---- FASE A: Evolução (home centrada em progresso) ----

// Curva de capital (Fase B1): série real de patrimônio a partir de equitySnapshots,
// com retorno acumulado e drawdown (queda desde o pico). Determinístico, sem IA.
function CapitalCurve({ ctx }) {
  // qa/29 (B2): mesma causa-raiz do OpsSparkline — fill=/stroke= em SVG não
  // resolve var(--x) de forma confiável neste WebKit. usePalette() dá o hex
  // já mesclado com o override do Modo Operador.
  const P = usePalette();
  const gid = useMemo(() => "capArea" + Math.random().toString(36).slice(2, 8), []);
  const { data, quotes, cp } = ctx;
  const m = portfolioMetrics(data.positions, quotes, data.cash, data.caixaReservado || 0, data.optionPositions);
  const patr = m.patr;
  const budget = (data.config && data.config.initialBudget) || 0;
  const todayYmd = hojeBRT();
  const ec = equityCurve(data.equitySnapshots, budget, patr, todayYmd);
  // 2026-10-06 (quick 261006-dvf): `budget` não é mais divisor (era a 2ª fonte do
  // +10.193 %). O "vs. início" é o MESMO retorno acumulado, medido pela base da série.
  const retVsInicio = ec.retAcum;
  const fraseRet = fraseRetornoAcumulado(ec, ctx.operador);
  // Fase 21 (FIX-03): com menos de 3 snapshots a escala do eixo Y é
  // degenerada (min/max saem de 1-2 valores) e o desenho vira um segmento
  // reto, não uma curva — subir o limiar de 1 para 3 evita apresentar essa
  // reta como leitura de desempenho. `poucosDias` cobre o intermediário
  // (1-2 dias): já há dado, mas ainda não forma de verdade pra plotar.
  const hasSeries = ec.days >= 3;           // mostra a curva a partir do 3º dia
  const poucosDias = ec.days >= 1 && ec.days < 3;
  const retAcum = ec.retAcum;               // base = a da série (resolverBaseSerie) → bate com "vs início"; null se indeterminada
  const dd = ec.drawdown;                   // drawdown sobre a MESMA curva exibida
  // 2026-10-06 (quick 261006-qre): curva exibida = série INTEIRA (ec.curvaCompleta);
  // a janela do retorno/Ibovespa começa em k = ec.inicioNaCurvaCompleta. Antes disso
  // é patrimônio registrado, desenhado pontilhado (sem base de retorno).
  const k = ec.inicioNaCurvaCompleta || 0;
  const series = ec.curvaCompleta;
  const up = retAcum == null ? (series.length > 1 ? series[series.length - 1] >= series[0] : true) : retAcum >= 0;

  // Escala compartilhada: a carteira também vira % desde ec.base — só assim
  // as duas séries são comparáveis no mesmo viewBox. Transformação afim e
  // monotônica: sem benchmark, a curva desenhada fica IDÊNTICA à de hoje
  // (nenhuma regressão visual no caminho sem 2ª série).
  // 2026-10-07 (quick 261007-w5t): sem base (origem inconsistente/sem_serie) não há série — antes `: 0` desenhava linha plana em 0 % como se a carteira não tivesse variado. Agora: sem linha, '—' e a frase de dados insuficientes (fraseRet).
  const pctCarteira = pctDesdeBase(ec.curvaCompleta, ec.base); // null sem base — nunca série de 0 %
  const temBase = pctCarteira != null;
  const desenhaCurva = hasSeries && temBase;   // sem base: sem linha, sem Ibovespa

  // Plano 04-06 (FIX-C03): comparação com o Ibovespa. Busca 1x por montagem
  // (o servidor já cacheia 15min — server/app/benchmark.py); a falha NUNCA
  // contamina a leitura da carteira (T-04-19/T-04-20) — só omite a 2ª série.
  // Sem série ainda (!hasSeries): nem dispara a busca (o placeholder do
  // estado vazio não muda).
  const period = (data.config || {}).candlePeriod;
  const [ibov, setIbov] = useState(null);
  const [ibovErro, setIbovErro] = useState(false);
  useEffect(() => {
    let alive = true;
    setIbov(null); setIbovErro(false);
    if (!hasSeries) return () => { alive = false; };
    if (!temBase) return () => { alive = false; };
    store.benchmarkIbov(period)
      .then((r) => { if (alive) setIbov(r); })
      .catch(() => { if (alive) setIbovErro(true); });
    return () => { alive = false; };
  }, [period, hasSeries, temBase]);

  const bm = desenhaCurva && ibov ? benchmarkSerie(ibov.candles, ec.datas) : null;
  // polyline normalizada ao viewBox 300x92
  const nPontos = pctCarteira ? pctCarteira.length : 0;
  const xAt = (i) => (nPontos <= 1 ? 0 : (i / (nPontos - 1)) * 300);
  let path = "", pathAntes = "", ibovPath = "";
  if (desenhaCurva) {
    const valores = bm ? pctCarteira.concat(bm.pct.filter((v) => v != null)) : pctCarteira;
    const min = Math.min(...valores), max = Math.max(...valores), span = max - min || 1;
    const yAt = (v) => 84 - ((v - min) / span) * 72;
    // traço cheio: da janela (k) em diante; pontilhado: 0..k (inclui k p/ ligar os trechos)
    const seg = (de, ate) => pctCarteira.slice(de, ate + 1).map((v, j) => (j === 0 ? "M" : "L") + xAt(de + j).toFixed(1) + "," + yAt(v).toFixed(1)).join(" ");
    path = seg(k, pctCarteira.length - 1);
    pathAntes = k > 0 ? seg(0, k) : "";
    if (bm) {
      // ponto null INTERROMPE o path (reinicia com M no próximo ponto
      // válido) — nunca liga por cima de um buraco de cobertura.
      let aberto = false;
      const segs = [];
      bm.pct.forEach((v, i) => {
        if (v == null) { aberto = false; return; }
        segs.push((aberto ? "L" : "M") + xAt(i + k).toFixed(1) + "," + yAt(v).toFixed(1));
        aberto = true;
      });
      ibovPath = segs.join(" ");
    }
  }
  const temIbov = !!(bm && ibovPath); // série do índice de fato desenhável
  const mDesdeCurva = typeof ec.baseDesde === "string" && ec.baseDesde.match(/^(\d{4})-(\d{2})-(\d{2})/);
  const desdeCurva = mDesdeCurva ? `${mDesdeCurva[3]}/${mDesdeCurva[2]}/${mDesdeCurva[1]}` : "";
  const diffIbov = temIbov && retAcum != null && bm.retAcum != null ? retAcum - bm.retAcum : null;

  const stat = (label, value, color) => (
    <div style={{ flex: 1 }}>
      <div style={{ fontSize: "10px", color: T.textFaint, letterSpacing: "0.04em" }}>{label}</div>
      <div style={{ fontFamily: MONO, fontWeight: 700, fontSize: "14px", color: color || T.textPrimary }}>{value}</div>
    </div>
  );
  return (
    <div style={{ ...card, padding: `18px ${CARD_PAD_X}px 14px` }}>
      <div style={{ fontSize: "12px", color: T.textMuted, letterSpacing: "0.04em" }}>PATRIMÔNIO SIMULADO</div>
      {/* quick 261006-bwv (2026-10-06): mesma ressalva da Carteira — perna de
          opção marcada pelo prêmio de abertura nunca entra calada. */}
      {m.opcoesSemMarcacao > 0 && (
        <div style={{ marginTop: "4px", fontSize: "11px", color: T.textMuted, display: "flex", alignItems: "center", gap: "6px" }}>
          <span>{cp.linhaPatrimonioOpcoes}</span>
          <b style={{ fontFamily: MONO, color: T.textSecondary }}>{moneySigned(m.opcoesVal)}</b>
        </div>
      )}
      {temIbov && (
        <div style={{ display: "flex", alignItems: "center", gap: "12px", marginTop: "5px", fontSize: "10px", color: T.textMuted, letterSpacing: "0.04em" }}>
          <span style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}>
            <span aria-hidden style={{ display: "inline-block", width: "14px", height: "2px", background: up ? T.positive : T.negative }} />
            sua carteira
          </span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}>
            <span aria-hidden style={{ display: "inline-block", width: "14px", borderTop: `1.5px dashed ${T.textDim}` }} />
            Ibovespa
          </span>
        </div>
      )}
      <div style={{ display: "flex", alignItems: "baseline", gap: "12px", marginTop: "4px", flexWrap: "wrap" }}>
        <div style={{ fontFamily: MONO, fontSize: "27px", fontWeight: 700 }}>{money(patr)}</div>
        <div style={{ fontFamily: MONO, fontSize: "14px", fontWeight: 700, color: retVsInicio == null ? T.textMuted : retVsInicio >= 0 ? T.positive : T.negative }}>{pct(retVsInicio)} {ec.baseOrigem === "primeiro_registro" && ec.baseDesde ? "desde " + ec.baseDesde.slice(8, 10) + "/" + ec.baseDesde.slice(5, 7) + "/" + ec.baseDesde.slice(0, 4) : "vs. início"}</div>
      </div>
      <div style={{ marginTop: "12px", position: "relative", height: "92px", borderRadius: "10px", overflow: "hidden", background: T.bgBase, border: `1px solid ${T.borderFaint}` }}>
        <svg viewBox="0 0 300 92" preserveAspectRatio="none" style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }}>
          <defs>
            <linearGradient id={gid} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor={up ? P.positive : P.negative} stopOpacity="0.28" />
              <stop offset="1" stopColor={up ? P.positive : P.negative} stopOpacity="0" />
            </linearGradient>
          </defs>
          <line x1="0" y1="84" x2="300" y2="84" stroke={P.chartGrid} strokeWidth="1" />
          {desenhaCurva
            ? (<>
                {/* z-order: Ibovespa por baixo, carteira sempre por cima em qualquer cruzamento */}
                {temIbov && <path d={ibovPath} fill="none" stroke={P.textDim} strokeWidth="1.5" strokeDasharray="3 3" />}
                {/* qa/mock v2: ÁREA preenchida (gradiente na cor do modo) sob a linha */}
                {pathAntes && <path d={pathAntes} fill="none" stroke={up ? P.positive : P.negative} strokeWidth="1.5" strokeOpacity="0.45" strokeDasharray="1 3" strokeLinecap="round" />}
                <path d={`${path} L300,92 L${xAt(k).toFixed(1)},92 Z`} fill={`url(#${gid})`} stroke="none" />
                <path d={path} fill="none" stroke={up ? P.positive : P.negative} strokeWidth="2" />
                {k > 0 && <line x1={xAt(k)} x2={xAt(k)} y1="8" y2="84" stroke={P.chartGrid} strokeWidth="1" />}
              </>)
            : hasSeries ? null : <path d="M0,72 C60,66 110,58 150,52 C200,45 250,40 300,30" fill="none" stroke={P.textFaint} strokeWidth="2" strokeOpacity="0.35" strokeDasharray="4 4" />}
        </svg>
        {/* quick 261007-w5t: sem base não há curva; o texto acessível é a frase de dados insuficientes (fraseRet) abaixo. */}
        {hasSeries && !temBase && (
          <div aria-hidden style={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center", fontFamily: MONO, fontSize: "14px", fontWeight: 700, color: T.textFaint }}>—</div>
        )}
      </div>
      {/* quick 261006-qre: alternativa textual do trecho pontilhado (só com janela reiniciada e data válida) */}
      {hasSeries && k > 0 && desdeCurva && (
        <div style={{ fontSize: "11px", color: T.textFaint, marginTop: "6px", lineHeight: 1.4 }}>
          <span aria-hidden style={{ display: "inline-block", width: "14px", borderTop: `2px dotted ${up ? T.positive : T.negative}`, opacity: 0.6, marginRight: "6px", verticalAlign: "middle" }} />
          {curvaEvolucaoTxt(ctx.operador ? "operador" : "estudo", "antes_da_base", { desde: desdeCurva })}
        </div>
      )}
      {hasSeries ? (
        <>
          <div style={{ display: "flex", gap: "10px", marginTop: "12px" }}>
            {stat("RETORNO ACUMULADO", pct(retAcum), retAcum == null ? T.textMuted : retAcum >= 0 ? T.positive : T.negative)}
            {stat("DRAWDOWN (DESDE O PICO)", "-" + dd.toFixed(1) + "%", T.negative)}
            {stat("DIAS REGISTRADOS", String(ec.days))}
            {diffIbov != null && stat("VS. IBOVESPA", pct(diffIbov), diffIbov >= 0 ? T.positive : T.negative)}
          </div>
          {(ibovErro || (ibov && !temIbov)) && (
            <div style={{ fontSize: "11px", color: T.textFaint, marginTop: "8px", lineHeight: 1.4 }}>
              Comparação com o Ibovespa indisponível agora.
            </div>
          )}
          {/* Quick 260906-vf9 (C-09, REPORT-01): drawdown acima do limiar
              avisa no próprio card de patrimônio, com sugestão de ação —
              aviso educacional, não bloqueio. Mesma gramática visual do card
              de concentração alta (CarteiraScreen), com kicker DRAWDOWN ALTO
              (rótulo próprio, distinto do de concentração — não pode repetir
              a mesma string, guardião conta 1 ocorrência cada). Ícone em
              P.warn (usePalette, hex resolvido) por causa de
              test_chart_colors_theme_aware.mjs; estilos CSS em T.warn. */}
          {dd > LIMIAR_DRAWDOWN_ALERTA && (
            <div style={{ padding: "13px 14px", borderRadius: "11px", background: "color-mix(in srgb, " + T.warn + " 12%, transparent)", border: `1px solid ${T.warn}`, marginTop: "12px" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "7px", marginBottom: "8px" }}>
                <svg width="15" height="15" viewBox="0 0 24 24" aria-hidden><circle cx="12" cy="12" r="9.5" fill="none" stroke={P.warn} strokeWidth="1.8" /><path d="M12 11v5M12 7.5h.01" stroke={P.warn} strokeWidth="2" strokeLinecap="round" /></svg>
                <span style={{ fontSize: "11px", fontWeight: 800, color: T.warn, letterSpacing: "0.05em" }}>DRAWDOWN ALTO</span>
              </div>
              <div style={{ fontSize: "13px", color: T.textPrimary, lineHeight: 1.5 }}>{cp.drawdownAlertaCorpo(Math.round(dd))}</div>
            </div>
          )}
        </>
      ) : poucosDias ? (
        <div style={{ fontSize: "12px", color: T.textFaint, marginTop: "10px", lineHeight: 1.5 }}>
          {cp.curvaPoucosDias(ec.days)}
        </div>
      ) : (
        <div style={{ fontSize: "12px", color: T.textFaint, marginTop: "10px", lineHeight: 1.5 }}>
          Sua curva começa amanhã. Volte para vê-la crescer — cada dia que você abrir o app vira um ponto aqui.
        </div>
      )}
      {fraseRet && (
        <div style={{ fontSize: "11px", color: T.textFaint, marginTop: "8px", lineHeight: 1.4 }}>{fraseRet}</div>
      )}
    </div>
  );
}

const COACH_TIPS = [
  "Defina stop e alvo ANTES de comprar. Decidir no susto costuma sair caro.",
  "Operar demais aumenta custo e erro. No aprendizado, menos é mais.",
  "Perder faz parte. O que importa é o tamanho da perda, não a frequência.",
  "Anote o motivo de cada operação. Rever depois ensina mais que acertar.",
  "Posição grande demais tira seu sono e sua clareza. Dimensione pelo perfil.",
  "Ter um plano e segui-lo vale mais que adivinhar o próximo movimento.",
  "Caixa parado também é decisão. Não é obrigatório operar todo dia.",
];
const WEEK_CHALLENGES = [
  "Esta semana: defina um stop antes de cada compra.",
  "Esta semana: registre o porquê de cada operação.",
  "Esta semana: revise a carteira 1x/dia, sem operar por impulso.",
  "Esta semana: mantenha nenhuma posição acima de 30% do patrimônio.",
  "Esta semana: antes de vender, releia o motivo da compra.",
];
const dayIndex = () => Math.floor(Date.now() / 86400000);
const coachTip = () => COACH_TIPS[dayIndex() % COACH_TIPS.length];
const weeklyChallenge = () => WEEK_CHALLENGES[Math.floor(dayIndex() / 7) % WEEK_CHALLENGES.length];

function EvolucaoScreen({ ctx }) {
  // FASE 2 (2.2): Acompanhar vira a HOME — resumo do dia (determinístico, do
  // STU + finance.js), operações de hoje, alertas de setups na watchlist e o
  // destaque de oportunidade (1 leitura N1/dia autorizada, cache por snapshot).
  const { data, quotes, A, wlScan, destaque, cp, mercado } = ctx;   // FASE 8B (B1)
  const operador = ctx.operador; // qa/40: pill de decisão por modo — FIX-C21: lê a fonte única
  const name = ((data.config && data.config.userName) || "").trim().split(/\s+/)[0] || "";
  const dnb = ctx.diaNaBolsa || { estado: "carregando", payload: null };
  const uiDnb = { T, MONO, DISPLAY, SUBLINHADO };
  const [deepOpen, setDeepOpen] = useState(false);
  useEffect(() => {
    A.refreshWlScan();
    if (destaque.stage === "idle") A.loadDestaque(); // 1× por sessão — evita re-varrer o universo a cada visita
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const m = portfolioMetrics(data.positions, quotes, data.cash, data.caixaReservado || 0, data.optionPositions);
  const diaPct = dayReturnPct(m.patr, m.dayVal);
  const ec = equityCurve(data.equitySnapshots, (data.config || {}).initialBudget, m.patr, hojeBRT());
  const hoje = (() => { const d = new Date(); const p2 = (n) => String(n).padStart(2, "0"); return `${p2(d.getDate())}/${p2(d.getMonth() + 1)}/${d.getFullYear()}`; })();
  const opsHoje = (data.history || []).filter((h) => String(h.date || "").startsWith(hoje));
  // qa/mock v2: o hero-carrossel mostra as MELHORES oportunidades da watchlist
  // (qualquer setup com confluência > 0, ordenado do maior p/ o menor) — antes
  // só entravam vereditos "Estudar", então em pregão sem gatilho o carrossel
  // sumia. O veredito específico continua no pill de cada card.
  const alertas = ((wlScan && wlScan.results) || [])
    .filter((r) => (r.confluencia || 0) > 0)
    .sort((a, b) => (b.confluencia || 0) - (a.confluencia || 0));
  const novato = (data.positions || []).length === 0 && (data.watchlist || []).length === 0;
  // qa/47 (Fase 2): "alerta" = o carrossel da Home, que puxa a atenção pra fora
  // da tela padrão — NÃO o chip inline em cada card da Watchlist/Radar (isso
  // dispararia 1 evento por card renderizado numa lista rolável, ruído puro).
  useEffect(() => {
    if (!novato && alertas.length > 0) track("setup_alert_shown", { n: alertas.length });
  }, [novato, alertas.length]);
  const it = destaque.item;
  const dColor = (m.dayVal || 0) >= 0 ? T.positive : T.negative;
  // 2026-10-06 (quick 261006-dvf): null (base indeterminada) é neutro — antes
  // o fallback para zero pintava o "—" como positivo.
  const aColor = ec.retAcum == null ? T.textMuted : ec.retAcum >= 0 ? T.positive : T.negative;
  const fraseAcum = fraseRetornoAcumulado(ec, operador);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
      <div>
        {/* FASE 8B (B1/B4): saudação e resumo do dia na VOZ do modo (professor × mesa) */}
        <h1 style={{ margin: 0, fontSize: "23px", fontWeight: 700, letterSpacing: "-0.01em", fontFamily: DISPLAY }}>{cp.saudacao(name || null)}</h1>
        {/* qa (prompt-master #1): a saudação era só estilo, sem relação com o
            pregão real — mesma fonte única de sempre (ctx.mercado /
            MarketStatusBadge, Fase 2 MERC-01/D-08), nunca uma segunda
            consulta. Home é o primeiro lugar que o usuário vê ao abrir o
            app; o status do mercado precisa estar ali, não só no Topbar. */}
        <div style={{ marginTop: "4px", minWidth: 0 }}>
          <MarketStatusBadge mercado={mercado} cp={cp} />
        </div>
        <p style={{ margin: "5px 0 0", color: T.textMuted, fontSize: "13px", lineHeight: 1.5 }}>
          {cp.resumoDia(((wlScan && wlScan.results) || []).filter((r) => (r.confluencia || 0) > 0).length,
            ((wlScan && wlScan.results) || []).filter((r) => r.plano && (r.plano.decisao === "COMPRAR" || r.plano.decisao === "VENDER")).length)}
        </p>
        {/* Fase 38 (38-05, KB-02): link "saiba mais" fixo (D-07/D-08) — mesmo
            portão do precedente de Portfólio (diversificacao, ~L4275): só
            aparece com didática ligada E o verbete presente no catálogo já
            carregado (sem link morto enquanto o catálogo carrega/falha). */}
        {ctx.didatica && ctx.didatica.ligada && verbeteDoCatalogo(ctx.kbCatalogo, ANCORAS_KB.evolucao) && (
          <button type="button" onClick={() => A.abrirVerbeteKb(ANCORAS_KB.evolucao)} style={{ background: "transparent", border: "none", padding: 0, marginTop: "6px", color: T.accent, fontWeight: 700, fontSize: "12px", textDecoration: "none" }}>{cp.saibaMais}</button>
        )}
      </div>

      {/* FASE 2 (2.2): estado vazio elegante — onboarding do funil */}
      {novato && (
        <div style={{ ...card, padding: `20px ${CARD_PAD_X}px`, textAlign: "center", border: `1px dashed ${T.borderDashed}` }}>
          {/* qa/34: onboarding na voz do modo — antes hardcodado ("seu simulador…
              dinheiro simulado") e exibido igual na mesa do Operador. */}
          <div style={{ fontSize: "16px", fontWeight: 700 }}>{cp.welcomeTitulo}</div>
          <p style={{ margin: "8px auto 14px", color: T.textMuted, fontSize: "13px", maxWidth: "420px", lineHeight: 1.6 }}>
            {cp.welcomeCorpo}
          </p>
          <button onClick={() => A.go("radar")} style={{ padding: "11px 20px", borderRadius: "10px", border: "none", background: T.accent, color: T.onAccent, fontWeight: 800, fontSize: "13px" }}>{cp.welcomeCta}</button>
        </div>
      )}

      <CapitalCurve ctx={ctx} />

      {/* Onda K (2026-10-10, quick 261010-f51): atalho — mesmo componente do Portfólio; nada novo calculado. */}
      {/* Fase 51 (P-2): card do fechamento — após o CapitalCurve e antes do OperadorIACard, nos dois modos; some quando não há card. */}
      <DiaNaBolsaCard
        estado={dnb.estado} payload={dnb.payload} mode={operador ? "operador" : "estudo"} ui={uiDnb}
        podeConvidar={isNative && !!(data.config && data.config.notif && data.config.notif.enabled)}
        onRetry={ctx.recarregarDiaNaBolsa}
        onConvite={async (aceite) => { await store.decidirFechamento(aceite); await ctx.recarregarDiaNaBolsa(); }}
        onAbrirPlano={(tk) => ctx.openAvaliar(tk)}
        onAbrirAtivo={(tk) => ctx.openAvaliar(tk)}
        onAbrirConceito={(c) => (c.fonte === "kb" ? A.abrirVerbeteKb(c.id) : A.abrirVerbete(c.id, c.dados))}
        onDecisao={A.registrarDecisao}
      />

      <OperadorIACard ctx={ctx} />

      {/* FASE 2 (2.2): resumo do dia — determinístico (finance.js é a fonte única) */}
      {!novato && (
        <div style={{ ...card, padding: `16px ${CARD_PAD_X}px` }}>
          <div style={{ fontSize: "11px", fontWeight: 700, color: T.textSecondary, letterSpacing: "0.05em" }}>RESUMO DO DIA</div>
          <div style={{ display: "flex", gap: "18px", flexWrap: "wrap", marginTop: "10px" }}>
            <div><div style={kicker}>CARTEIRA NO DIA</div><div style={{ fontFamily: MONO, fontWeight: 700, fontSize: "17px", color: dColor }}>{moneySigned(m.dayVal)} <span style={{ fontSize: "12px" }}>({pct(diaPct)})</span></div></div>
            <div><div style={kicker}>ACUMULADO</div><div title={fraseAcum || undefined} aria-label={fraseAcum || undefined} style={{ fontFamily: MONO, fontWeight: 700, fontSize: "17px", color: aColor }}>{pct(ec.retAcum)}</div></div>
            <div><div style={kicker}>OPERAÇÕES HOJE</div><div style={{ fontFamily: MONO, fontWeight: 700, fontSize: "17px", color: T.textPrimary }}>{opsHoje.length}</div></div>
          </div>
          {opsHoje.length > 0 && (
            <div style={{ marginTop: "10px" }}>
              {opsHoje.slice(0, 4).map((h, i) => (
                <div key={i} style={{ display: "flex", gap: "8px", fontFamily: MONO, fontSize: "12px", padding: "5px 0", borderTop: i ? `1px solid ${T.borderFaint}` : "none" }}>
                  <span style={{ fontWeight: 800, color: ehVencimentoOpcao(h) ? T.textFaint : (h.type === "COMPRA" ? T.positive : T.negative) }}>{ehVencimentoOpcao(h) ? "◆" : (h.type === "COMPRA" ? "▲" : "▼")}</span>
                  <span style={{ fontWeight: 700 }}>{h.t}</span>
                  <span style={{ color: T.textMuted }}>{h.qty} × R$ {price(h.price)}</span>
                  {h.pnl != null && <span style={{ marginLeft: "auto", fontWeight: 700, color: h.pnl >= 0 ? T.positive : T.negative }}>{moneySigned(h.pnl)}</span>}
                </div>
              ))}
            </div>
          )}
          {/* qa/mock v2: os setups da watchlist saíram desta lista de texto e
              agora são o hero-carrossel acima (mesma navegação p/ a Watchlist). */}
          <div style={{ fontSize: "10px", color: T.textFaint, marginTop: "10px" }}>{cp.rodape}</div>
        </div>
      )}

      {/* qa/mock v2: HERO-CARROSSEL das oportunidades — os setups da watchlist
          viram cards swipeable com anel de confluência (antes eram uma lista de
          texto dentro do Resumo). Mesma navegação (abre a Watchlist). */}
      {!novato && alertas.length > 0 && (
        <div>
          <div style={{ fontSize: "11px", fontWeight: 700, color: T.textFaint, letterSpacing: "0.05em", textTransform: "uppercase", marginBottom: "9px" }}>{cp.kickerSetups}</div>
          <div data-sem-gesto-voltar style={carouselTrackStyle({ gap: "12px", scrollSnapType: "x mandatory", margin: `0 calc(-1 * ${GUTTER_X})`, padding: `2px ${GUTTER_X} 6px` })}>
            {alertas.slice(0, 8).map((r) => (
              <button key={r.ticker} onClick={() => A.go("mercado")} style={{ ...card, ...carouselItemStyle("center"), flex: "0 0 84%", maxWidth: "330px", borderLeft: `3px solid ${T.accent}`, padding: "15px 16px", textAlign: "left", cursor: "pointer" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
                  <div style={{ minWidth: 0, flex: 1 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                      <span style={{ fontFamily: MONO, fontWeight: 800, fontSize: "16px", color: T.textPrimary }}>{r.ticker}</span>
                      <span style={{ padding: "3px 9px", borderRadius: "999px", background: T.accentTint10, color: (REC_STYLE[decisaoDoModo(r, operador)] || [T.textMuted])[0], fontSize: "11px", fontWeight: 800 }}>{decisaoDoModo(r, operador)}</span>
                    </div>
                    <div style={{ fontSize: "12px", color: T.textMuted, marginTop: "6px", lineHeight: 1.4, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{r.melhorSetup || "Setup técnico"}</div>
                  </div>
                  {!ehNaoOperar(decisaoDoModo(r, operador)) && <ConfluenceRing conf={r.confluencia} size={52} />}
                </div>
                <div style={{ marginTop: "12px", fontSize: "12px", fontWeight: 700, color: T.accent }}>{cp.btnVerWatchlist} →</div>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* FASE 2 (2.2): destaque de oportunidade — melhor score FORA da watchlist */}
      {!novato && destaque.stage !== "idle" && destaque.stage !== "empty" && (
        <div style={{ ...card, padding: `16px ${CARD_PAD_X}px`, borderLeft: `3px solid ${T.accent}` }}>
          <div style={{ fontSize: "11px", fontWeight: 700, color: T.accent, letterSpacing: "0.05em" }}>OPORTUNIDADE ADICIONAL PARA ESTUDO</div>
          {destaque.stage === "loading" && <div style={{ marginTop: "10px" }}><SweepGauge compact label="Varrendo o mercado" steps={["scan diário do Radar", "melhor score fora da watchlist"]} /></div>}
          {destaque.stage === "error" && <div style={{ marginTop: "8px", fontSize: "12px", color: T.textMuted }}>Não deu para varrer agora ({destaque.error}). Tento de novo quando você voltar.</div>}
          {destaque.stage === "ready" && it && (
            <>
              <div style={{ display: "flex", alignItems: "center", gap: "9px", flexWrap: "wrap", marginTop: "9px" }}>
                <span style={{ fontFamily: MONO, fontWeight: 800, fontSize: "17px" }}>{it.ticker}</span>
                <span style={{ padding: "4px 10px", borderRadius: "999px", background: (REC_STYLE[decisaoDoModo(it, operador)] || [T.textMuted, T.bgBase])[1], color: (REC_STYLE[decisaoDoModo(it, operador)] || [T.textMuted])[0], fontSize: "11px", fontWeight: 800 }}>{decisaoDoModo(it, operador)}</span>
                <span style={{ fontSize: "12px", color: T.textMuted }}>{it.melhorSetup || ""} · <b style={{ fontFamily: MONO }}>{it.confluencia}%</b></span>
                {/* qa/35 (P1): snapshotId REMOVIDO das telas de consumo — o hash
                    técnico vazava cru pro usuário; rastreabilidade agora só em
                    Perfil → Logs & debug. */}
              </div>
              {destaque.deep && destaque.deep.deep && destaque.deep.deep.resumo && (
                <div style={{ marginTop: "9px", fontSize: "13px", color: T.textSecondary, lineHeight: 1.6 }}>{destaque.deep.deep.resumo}</div>
              )}
              <div style={{ display: "flex", gap: "8px", marginTop: "11px" }}>
                {destaque.deep && <button onClick={() => setDeepOpen(true)} style={{ flex: 1, minHeight: "44px", padding: "9px", borderRadius: "10px", border: `1px solid ${T.accent}`, background: T.accentTint10, color: T.accent, fontWeight: 800, fontSize: "13px" }}>Ver leitura completa</button>}
                <button onClick={() => ctx.openAvaliar(it.ticker)} style={{ flex: 1, minHeight: "44px", padding: "9px", borderRadius: "10px", border: `1px solid ${T.borderSubtle}`, background: T.bgBase, color: T.textSecondary, fontWeight: 700, fontSize: "13px" }}>{cp.btnLevarWatchlist}</button>
              </div>
              <div style={{ fontSize: "10px", color: T.textFaint, marginTop: "9px", lineHeight: 1.5 }}>{cp.rodape}</div>
            </>
          )}
        </div>
      )}
      {deepOpen && destaque.deep && <DeepModal t={destaque.deep.ticker} d={{ res: destaque.deep.deep, cache: destaque.deep.cache }} cp={cp} onClose={() => setDeepOpen(false)} onAvaliar={(tk) => { setDeepOpen(false); ctx.openAvaliar(tk); }} />}

      {/* Fase 51 (D-16/D-17): dias de decisão, sem zerar — o dia entra por decisão, não por abertura. */}
      <div style={{ ...card, padding: `16px ${CARD_PAD_X}px` }}>
        <FaixaDecisao diasDecisao={(data.config && data.config.diasDecisao) || []} ultimas4Semanas={(dnb.payload || {}).ultimas4Semanas || []} mode={operador ? "operador" : "estudo"} ui={uiDnb} />
      </div>

      {/* Card do Coach (insight do dia — determinístico na Fase A) */}
      <div style={{ ...card, padding: `16px ${CARD_PAD_X}px`, borderLeft: `3px solid ${T.accent}` }}>
        <div style={{ fontSize: "11px", fontWeight: 700, color: T.accent, letterSpacing: "0.05em" }}>COACH · INSIGHT DO DIA</div>
        <div style={{ fontSize: "14px", color: T.textPrimary, marginTop: "7px", lineHeight: 1.55 }}>{coachTip()}</div>
        <div style={{ fontSize: "10px", color: T.textFaint, marginTop: "8px" }}>Orientação educacional sobre comportamento — não é recomendação de compra/venda.</div>
      </div>

      {/* Desafio da semana (meta de comportamento, não de mercado) */}
      <div style={{ ...card, padding: `16px ${CARD_PAD_X}px` }}>
        <div style={{ fontSize: "11px", fontWeight: 700, color: T.textSecondary, letterSpacing: "0.05em" }}>DESAFIO DA SEMANA</div>
        <div style={{ fontSize: "14px", color: T.textPrimary, marginTop: "7px", lineHeight: 1.55 }}>{weeklyChallenge()}</div>
      </div>

      {/* Atalhos */}
      <div style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}>
        <button onClick={() => A.go("carteira")} style={{ flex: "1 1 150px", minHeight: "46px", padding: "12px", borderRadius: "12px", border: "none", background: T.accent, color: T.onAccent, fontWeight: 800, fontSize: "13px" }}>Abrir Portfólio</button>
        <button onClick={() => A.go("mercado")} style={{ flex: "1 1 150px", minHeight: "46px", padding: "12px", borderRadius: "12px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 700, fontSize: "13px" }}>{cp.btnVerWatchlist}</button>
      </div>
    </div>
  );
}

// Cabeçalho de sub-tela (drill-down): seta voltar + título. Alvo de toque ≥44px.
function BackHeader({ title, onBack }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: "6px", marginBottom: "14px" }}>
      <VoltarPadrao onClick={onBack} />
      <div style={{ fontSize: "18px", fontWeight: 700 }}>{title}</div>
    </div>
  );
}

// Linha de menu (divulgação progressiva): abre uma sub-tela focada.
function DrillRow({ icon, title, sub, onClick }) {
  return (
    <button onClick={onClick} style={{ width: "100%", minHeight: "60px", display: "flex", alignItems: "center", gap: "13px", padding: "12px 14px", borderRadius: "13px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, textAlign: "left" }}>
      <span style={{ width: 38, height: 38, flex: "none", borderRadius: "10px", background: T.accentTint, color: T.accent, display: "flex", alignItems: "center", justifyContent: "center" }} aria-hidden>{icon}</span>
      <span style={{ flex: 1, minWidth: 0 }}>
        <span style={{ display: "block", fontSize: "14px", fontWeight: 700, color: T.textPrimary }}>{title}</span>
        {sub ? <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginTop: "2px" }}>{sub}</span> : null}
      </span>
      <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden style={{ flex: "none", color: T.textFaint }}><polyline points="9 5 16 12 9 19" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
    </button>
  );
}

// Hub do Perfil: menu raso e escaneável; cada item entra numa tela focada.
// FASE 7 (F7.1) — Modo de trabalho (Estudo × Operador). A troca para Operador
// SÓ acontece com o termo aceito (regra espelhada nos DOIS stores); a 1ª
// ativação abre o termo com rolagem obrigatória + checkbox. Voltar ao Estudo
// é livre. Mock aprovado: qa/mocks/modo-operador.html (tela 1).
function ModoTrabalhoCard({ ctx }) {
  const { data, A, goMercado } = ctx;
  const c = data.config || {};
  const mode = ctx.operador ? "operador" : "estudo"; // FIX-C21: lê a fonte única
  const [termoOpen, setTermoOpen] = useState(false);
  // FIX-C04 (REPORT-01): critério pedagógico SOFT de prontidão, em cima do
  // gate legal (operadorTermo) — nunca no lugar dele. Fail-open explícito
  // (CLAUDE.md princípio 4): só um zero MEDIDO em `analyses` dispara o
  // aviso; `analyses` ausente/indefinido (sinal desconhecido) nunca conta
  // como zero.
  const analises = data && data.analyses;
  const prontidaoConhecida = analises && typeof analises === "object";
  const nuncaAnalisou = prontidaoConhecida && Object.keys(analises).length === 0;
  const [nudgeOperador, setNudgeOperador] = useState(false);
  // `nudgeDispensadoRef` (não useState): "Ativar mesmo assim" precisa
  // chamar escolher("operador") de novo NA MESMA função do handler de
  // clique, no mesmo tick — um useState aqui leria o valor ANTIGO (closure
  // do render corrente), porque a atualização de estado só vale a partir do
  // próximo render. Um ref é lido/escrito de forma síncrona, então o
  // segundo escolher() já enxerga a dispensa. Efeito prático idêntico ao
  // que o UI-SPEC pede (nudge visto uma vez por sessão, nunca persistido em
  // config) — só a mecânica interna muda para não quebrar a passagem direta
  // pro gate legal.
  const nudgeDispensadoRef = useRef(false);
  const escolher = async (m) => {
    if (m === mode) return;
    if (m === "operador" && nuncaAnalisou && !nudgeDispensadoRef.current) { setNudgeOperador(true); return; }
    if (m === "operador" && !c.operadorTermo) { setTermoOpen(true); return; }
    try {
      await A.saveConfig({ appMode: m });
    } catch (e) {
      // qa/audit-2026-08-08: putConfig agora pode chamar o servidor (sync do
      // appMode) — antes era 100% local e nunca falhava. Sem este catch, uma
      // falha de rede aqui vira promise rejeitada sem aviso nenhum: o
      // aparelho muda de modo local mas o servidor nunca sabe, e nenhum
      // reload acontece — pior que um erro visível.
      A.flash("Não consegui confirmar a troca de modo com o servidor: " + (e.message || e));
      return;
    }
    // qa/audit-2026-08-07: a troca de modo reinicia o app INTEIRO — não só
    // navega pra home. `appMode` é lido de forma independente em mais de
    // 10 lugares do código (telas, disclaimers, gates de Executar/entrada
    // automática); um reload garante que TODOS reflitam o modo novo, em
    // vez de confiar que cada tela vai perceber a mudança de estado sozinha.
    A.flash(m === "operador" ? "Modo Operador ativado — reiniciando…" : "Modo Estudo ativado — reiniciando…");
    setTimeout(() => window.location.reload(), 700);
  };
  const segBtn = (on) => ({ flex: 1, border: "none", borderRadius: "9px", padding: "10px", fontWeight: 800, fontSize: "13px", background: on ? T.accent : "transparent", color: on ? T.onAccent : T.textMuted, display: "inline-flex", alignItems: "center", justifyContent: "center", gap: "6px" });
  return (
    <div style={{ ...card, padding: "15px 16px" }}>
      <div style={{ fontSize: "11px", fontWeight: 800, letterSpacing: "0.05em", color: T.textSecondary }}>MODO DE TRABALHO</div>
      <div style={{ display: "flex", background: T.bgBase, border: `1px solid ${T.borderSubtle}`, borderRadius: "11px", padding: "4px", gap: "4px", marginTop: "10px" }}>
        <button onClick={() => escolher("estudo")} style={segBtn(mode === "estudo")}><NavIcon id="graduacao" size={15} color="currentColor" /> Estudo</button>
        <button onClick={() => escolher("operador")} style={segBtn(mode === "operador")}><NavIcon id="evolucao" size={15} color="currentColor" /> Operador</button>
      </div>
      {nudgeOperador && (
        <div style={{ marginTop: "10px", padding: "9px 11px", borderRadius: "9px", background: "color-mix(in srgb, " + T.warn + " 12%, transparent)", border: `1px solid ${T.warn}` }}>
          <div style={{ fontSize: "12px", fontWeight: 700, color: T.warn }}>Você ainda não abriu nenhuma análise no Estudo.</div>
          <div style={{ fontSize: "12px", color: T.textSecondary, lineHeight: 1.4, marginTop: "4px" }}>O Modo Operador libera decisões diretas — mas ele parte do que você já entende. Vale a pena estudar pelo menos um ativo antes de ativar.</div>
          <div style={{ display: "flex", gap: "8px", marginTop: "8px" }}>
            <button type="button" onClick={() => { setNudgeOperador(false); goMercado(); }} style={{ flex: 1, minHeight: "44px", borderRadius: "9px", border: `1px solid ${T.accent}`, background: T.accentTint, color: T.accent, fontWeight: 700, fontSize: "12px" }}>Fazer uma análise no Estudo primeiro</button>
            <button type="button" onClick={() => { nudgeDispensadoRef.current = true; setNudgeOperador(false); escolher("operador"); }} style={{ flex: "none", minHeight: "44px", padding: "0 10px", background: "transparent", border: "none", color: T.textMuted, fontWeight: 700, fontSize: "12px" }}>Ativar mesmo assim</button>
          </div>
        </div>
      )}
      <div style={{ fontSize: "12px", color: T.textMuted, marginTop: "9px", lineHeight: 1.5 }}>
        {mode === "operador"
          ? <>Decisões diretas (comprar/vender/aguardar/não operar) com plano de entrada, stop, alvo e risco. Termo aceito em {(c.operadorTermo || {}).aceitoEm ? String(c.operadorTermo.aceitoEm).slice(0, 10) : "—"} (v{(c.operadorTermo || {}).versao || "?"}). Inclui o Operador IA (dentro do Portfólio) — o agente que pode vender sozinho conforme as regras que você configurar.</>
          : <>Carteira simulada e leitura didática — o padrão para aprender. O Modo Operador libera decisões diretas com plano e gestão de risco. Inclui o Operador IA (dentro do Portfólio) — o agente que pode vender sozinho conforme as regras que você configurar.</>}
      </div>
      {termoOpen && <TermoOperadorModal ctx={ctx} onClose={() => setTermoOpen(false)} />}
    </div>
  );
}

function TermoOperadorModal({ ctx, onClose }) {
  const { A } = ctx;
  const [liTudo, setLiTudo] = useState(false);   // exige rolar até o fim
  const [aceito, setAceito] = useState(false);
  const [busy, setBusy] = useState(false);
  // FASE 8B (P2): se o texto CABE sem rolagem (telas grandes/fonte pequena),
  // o onScroll nunca dispara e o aceite ficava travado para sempre. Ao montar
  // (e ao redimensionar), se não há overflow, o termo já conta como lido.
  const termoRef = useRef(null);
  useEffect(() => {
    const check = () => {
      const el = termoRef.current;
      if (el && el.scrollHeight - el.clientHeight < 12) setLiTudo(true);
    };
    check();
    const id = setTimeout(check, 250); // reflow tardio do WebView (fontes)
    window.addEventListener("resize", check);
    return () => { clearTimeout(id); window.removeEventListener("resize", check); };
  }, []);
  const onScroll = (e) => {
    const el = e.target;
    if (el.scrollHeight - el.scrollTop - el.clientHeight < 12) setLiTudo(true);
  };
  const ativar = async () => {
    setBusy(true);
    try {
      // termo PRIMEIRO (mesmo patch): os stores só aceitam "operador" com ele
      await A.saveConfig({ operadorTermo: { aceitoEm: new Date().toISOString(), versao: TERMO_OPERADOR_VERSAO }, appMode: "operador" });
      onClose();
      // qa/audit-2026-08-07: mesmo reinício completo de escolher() — ver o
      // comentário lá. Esta é a OUTRA porta de entrada pro Modo Operador (1ª
      // ativação, com termo), e as duas precisam da mesma garantia.
      A.flash("Modo Operador ativado — reiniciando…");
      setTimeout(() => window.location.reload(), 700);
    } catch (e) { A.flash("Erro ao ativar: " + (e.message || e)); }
    finally { setBusy(false); }
  };
  return (
    <div onClick={onClose} style={{ position: "fixed", inset: 0, zIndex: 84, background: T.scrim, display: "flex", alignItems: "center", justifyContent: "center", padding: "18px" }}>
      <div onClick={(e) => e.stopPropagation()} style={{ width: "100%", maxWidth: "440px", ...card, padding: "20px", maxHeight: "88vh", display: "flex", flexDirection: "column" }}>
        <div style={{ fontSize: "16px", fontWeight: 800, marginBottom: "4px" }}>Termo de Responsabilidade</div>
        <div style={{ fontSize: "12px", color: T.textMuted, marginBottom: "10px" }}>Modo Operador · versão {TERMO_OPERADOR_VERSAO} — leia até o fim para habilitar o aceite.</div>
        <div ref={termoRef} onScroll={onScroll} style={{ overflowY: "auto", border: `1px solid ${T.borderSubtle}`, borderRadius: "10px", padding: "12px", fontSize: "13px", color: T.textSecondary, lineHeight: 1.6, maxHeight: "34vh", WebkitOverflowScrolling: "touch" }}>
          {DISCLAIMERS.operadorTermo}
        </div>
        {!liTudo && <div style={{ fontSize: "11px", color: T.textFaint, marginTop: "6px", textAlign: "center" }}>↓ role o texto até o fim para liberar o aceite</div>}
        <label style={{ display: "flex", gap: "9px", alignItems: "flex-start", marginTop: "12px", fontSize: "13px", color: liTudo ? T.textPrimary : T.textFaint, lineHeight: 1.5 }}>
          <input type="checkbox" disabled={!liTudo} checked={aceito} onChange={(e) => setAceito(e.target.checked)} style={{ marginTop: "2px" }} />
          <span>Li até o fim e entendo que posso perder dinheiro operando por minha conta e risco.</span>
        </label>
        <div style={{ display: "flex", gap: "9px", marginTop: "14px" }}>
          <button onClick={onClose} style={{ flex: 1, padding: "11px", borderRadius: "10px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 700, fontSize: "13px" }}>Continuar no Estudo</button>
          <button onClick={ativar} disabled={!liTudo || !aceito || busy} style={{ flex: 1, padding: "11px", borderRadius: "10px", border: "none", background: (liTudo && aceito) ? T.accent : T.bgBase, color: (liTudo && aceito) ? T.onAccent : T.textFaint, fontWeight: 800, fontSize: "13px" }}>{busy ? "Ativando…" : "Ativar Modo Operador"}</button>
        </div>
      </div>
    </div>
  );
}

// FASE 29 (D1) — mesmo padrão de fricção do TermoOperadorModal acima, para a
// mesma classe de decisão de risco (operar a descoberto não é menos arriscado
// que ligar o Modo Operador). Reusa a máquina liTudo/aceito/busy e o fallback
// de montagem — NÃO reinventa um terceiro modal do zero.
function TermoDescobertoModal({ ctx, onClose }) {
  const { A } = ctx;
  const [liTudo, setLiTudo] = useState(false);   // exige rolar até o fim
  const [aceito, setAceito] = useState(false);
  const [busy, setBusy] = useState(false);
  // Mesmo fallback do irmão (FASE 8B/P2): se o texto CABE sem rolagem, o
  // onScroll nunca dispara e o aceite travaria para sempre em tela grande.
  const termoRef = useRef(null);
  useEffect(() => {
    const check = () => {
      const el = termoRef.current;
      if (el && el.scrollHeight - el.clientHeight < 12) setLiTudo(true);
    };
    check();
    const id = setTimeout(check, 250); // reflow tardio do WebView (fontes)
    window.addEventListener("resize", check);
    return () => { clearTimeout(id); window.removeEventListener("resize", check); };
  }, []);
  const onScroll = (e) => {
    const el = e.target;
    if (el.scrollHeight - el.scrollTop - el.clientHeight < 12) setLiTudo(true);
  };
  const ativar = async () => {
    setBusy(true);
    try {
      // termo PRIMEIRO (mesmo patch): os dois stores só ligam o flag com ele
      // (29-01 Task 1c / 29-02 Task 1b) — espelha ativar() do TermoOperadorModal.
      await A.saveConfig({ descobertoTermo: { aceitoEm: new Date().toISOString(), versao: TERMO_DESCOBERTO_VERSAO }, permitirOpcaoADescoberto: true });
      onClose();
      // Diferente do Modo Operador: NENHUM reload aqui. `appMode` é lido de
      // forma independente em mais de 10 lugares (comentário em escolher(),
      // acima), então o reload é necessário para todos refletirem o modo
      // novo. `permitirOpcaoADescoberto` é lido em UM lugar só (o gate do
      // store), e `saveConfig` já atualiza `data.config` — recarregar o app
      // por causa dele seria custo sem ganho. Não "conserte" isso para
      // reload; são decisões diferentes por motivo diferente.
      A.flash("Opções a descoberto ligadas.");
    } catch (e) { A.flash("Erro ao ligar: " + (e.message || e)); }
    finally { setBusy(false); }
  };
  return (
    <div onClick={onClose} style={{ position: "fixed", inset: 0, zIndex: 84, background: T.scrim, display: "flex", alignItems: "center", justifyContent: "center", padding: "18px" }}>
      <div onClick={(e) => e.stopPropagation()} style={{ width: "100%", maxWidth: "440px", ...card, padding: "20px", maxHeight: "88vh", display: "flex", flexDirection: "column" }}>
        <div style={{ fontSize: "16px", fontWeight: 800, marginBottom: "4px" }}>Termo de Responsabilidade</div>
        <div style={{ fontSize: "12px", color: T.textMuted, marginBottom: "10px" }}>Opções a descoberto · versão {TERMO_DESCOBERTO_VERSAO} — leia até o fim para habilitar o aceite.</div>
        <div ref={termoRef} onScroll={onScroll} style={{ overflowY: "auto", border: `1px solid ${T.borderSubtle}`, borderRadius: "10px", padding: "12px", fontSize: "13px", color: T.textSecondary, lineHeight: 1.6, maxHeight: "34vh", WebkitOverflowScrolling: "touch" }}>
          {DISCLAIMERS.descobertoTermo}
        </div>
        {!liTudo && <div style={{ fontSize: "11px", color: T.textFaint, marginTop: "6px", textAlign: "center" }}>↓ role o texto até o fim para liberar o aceite</div>}
        <label style={{ display: "flex", gap: "9px", alignItems: "flex-start", marginTop: "12px", fontSize: "13px", color: liTudo ? T.textPrimary : T.textFaint, lineHeight: 1.5 }}>
          <input type="checkbox" disabled={!liTudo} checked={aceito} onChange={(e) => setAceito(e.target.checked)} style={{ marginTop: "2px" }} />
          <span>Li até o fim e entendo que posso perder o prêmio inteiro, inclusive por vencimento a zero, operando por minha conta e risco.</span>
        </label>
        <div style={{ display: "flex", gap: "9px", marginTop: "14px" }}>
          <button onClick={onClose} style={{ flex: 1, padding: "11px", borderRadius: "10px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 700, fontSize: "13px" }}>Cancelar</button>
          <button onClick={ativar} disabled={!liTudo || !aceito || busy} style={{ flex: 1, padding: "11px", borderRadius: "10px", border: "none", background: (liTudo && aceito) ? T.accent : T.bgBase, color: (liTudo && aceito) ? T.onAccent : T.textFaint, fontWeight: 800, fontSize: "13px" }}>{busy ? "Ligando…" : "Ligar opções a descoberto"}</button>
        </div>
      </div>
    </div>
  );
}

// qa/mock v2: tile de acesso do Perfil — entrada visual (ícone em chip + título
// + subtítulo). `wide` = card de largura total com chevron; senão, célula de grid.
function ProfileTile({ icon, title, sub, onClick, wide }) {
  return (
    <button onClick={onClick} style={{ display: "flex", flexDirection: wide ? "row" : "column", alignItems: wide ? "center" : "flex-start", gap: wide ? "13px" : "9px", minHeight: wide ? "auto" : "98px", padding: "14px", borderRadius: "14px", border: `1px solid ${T.borderSubtle}`, background: T.bgCard, textAlign: "left", cursor: "pointer", boxShadow: "0 8px 24px -14px rgba(0,0,0,0.5)" }}>
      <span style={{ width: 34, height: 34, flex: "none", borderRadius: "10px", background: T.accentTint, color: T.accent, display: "flex", alignItems: "center", justifyContent: "center" }} aria-hidden>{icon}</span>
      <span style={{ flex: 1, minWidth: 0 }}>
        <span style={{ display: "block", fontSize: "14px", fontWeight: 700, color: T.textPrimary }}>{title}</span>
        {sub ? <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginTop: "2px", lineHeight: 1.4 }}>{sub}</span> : null}
      </span>
      {wide ? <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden style={{ flex: "none", color: T.textFaint }}><polyline points="9 5 16 12 9 19" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg> : null}
    </button>
  );
}

const hubGroup = { fontSize: "10px", fontWeight: 800, letterSpacing: "0.08em", color: T.textFaint, textTransform: "uppercase", margin: "8px 2px 0" };
const hubGrid = { display: "grid", gridTemplateColumns: "1fr 1fr", gap: "10px" };

// ADR-014: abre a central de administração (web-admin/) dentro de um browser
// in-app — o bundle nativo é local (sem server.url), então não dá pra
// navegar pra /admin de dentro do próprio WKWebView do app. O handoff evita
// levar o token de sessão de verdade pela URL (server/app/main.py, rotas
// /api/admin/mobile-handoff[/exchange]).
async function abrirAdminMobile(ctx) {
  // Web: abre a aba JÁ, ainda no gesto síncrono do clique — window.open()
  // chamado só depois do await abaixo perde a autorização do navegador e é
  // bloqueado como popup, SEM erro (achado ao testar ao vivo). Nativo não
  // usa window.open (Browser.open é chamada de plugin, não sofre disso).
  const janela = !isNative ? window.open("", "_blank", "noopener") : null;
  try {
    const { codigo } = await store.adminMobileHandoff();
    const origem = isNative ? (getApiBase() !== "(mesma origem)" ? getApiBase() : PROD_BASE) : window.location.origin;
    const url = origem.replace(/\/$/, "") + "/admin/#handoff=" + encodeURIComponent(codigo);
    if (isNative) {
      const mod = await import("@capacitor/browser");
      await mod.Browser.open({ url });
    } else if (janela) {
      janela.location.href = url;
    } else {
      window.open(url, "_blank", "noopener"); // já era bloqueado antes; tenta mesmo assim
    }
  } catch (e) {
    if (janela) janela.close();
    ctx.flash("Não foi possível abrir a administração: " + ((e && e.message) || e));
  }
}

// Quick 261009-ukl (+ tile Conceitos): abre uma página do treinamento (site/app/, publicado em /site/app/ pelo
// MESMO servidor do Boris — scripts/publicar-site.sh -> server/site_dist). Mesma regra do
// abrirAdminMobile: o bundle nativo é local (sem server.url), então vai pelo browser in-app
// com a origem do servidor; na web, aba nova aberta ainda no gesto síncrono do clique
// (sem await antes do window.open, senão o navegador bloqueia como popup).
async function abrirTreinamento(ctx, pagina) {
  const origem = isNative ? (getApiBase() !== "(mesma origem)" ? getApiBase() : PROD_BASE) : window.location.origin;
  // Quick 261011-l5x: ?v=BUILD_ID fura o cache HTTP; o denylist do SW não muda com a query.
  const url = origem.replace(/\/$/, "") + "/site/app/" + pagina + "?v=" + encodeURIComponent(BUILD_ID);
  // Web: a aba abre JÁ, no gesto síncrono do clique (about:blank); o await do
  // atualizarServiceWorker vem DEPOIS do window.open, senão o navegador bloqueia o popup.
  // Um SW antigo ainda ativo serviu a casca do app nas páginas de /site/app (ver swUpdate.js);
  // update() best-effort (<= 1,5 s) e só então navega a aba já aberta.
  const janela = !isNative ? window.open("about:blank", "_blank") : null;
  if (janela) janela.opener = null;
  try {
    if (isNative) {
      const mod = await import("@capacitor/browser");
      await mod.Browser.open({ url });
    } else if (janela) {
      await atualizarServiceWorker();
      janela.location.href = url;
    } else {
      window.open(url, "_blank", "noopener"); // popup bloqueado: tenta mesmo assim
    }
  } catch (e) {
    if (janela) janela.close();
    ctx.flash("Não foi possível abrir o treinamento: " + ((e && e.message) || e));
  }
}

// Fase 38 (38-04, KB-01): linha de verbete — MESMO componente local no
// acordeão de famílias e na lista plana de resultados (38-UI-SPEC.md §2).
// `meta` é o rótulo da família (mostrado na lista plana, onde não há seção
// agrupando); no acordeão, a seção já diz a família, então `meta` vem null.
function LinhaVerbeteGlossario({ v, meta, onClick }) {
  return (
    <button onClick={onClick} style={{ width: "100%", minHeight: "44px", padding: "12px 14px", borderRadius: "11px", border: `1px solid ${T.borderSubtle}`, background: T.bgCard, textAlign: "left", cursor: "pointer" }}>
      <span style={{ display: "block", fontSize: "14px", fontWeight: 700, color: T.textPrimary }}>{v.titulo}</span>
      {meta ? <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginTop: "2px" }}>{meta}</span> : null}
    </button>
  );
}

// Cabeçalho de família (tipografia Kicker do UI-SPEC) + linhas quando
// expandida. Recolhida por padrão (D-01/D-06) — `aberta` alterna sem navegar.
function GlossarioFamilia({ grupo, aberta, onToggle, onAbrirVerbete }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
      <button onClick={onToggle} aria-expanded={aberta} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", width: "100%", padding: "10px 2px", background: "transparent", border: "none", cursor: "pointer" }}>
        <span style={{ fontSize: "10px", fontWeight: 800, letterSpacing: "0.08em", textTransform: "uppercase", color: aberta ? T.accent : T.textSecondary }}>{grupo.rotulo} ({grupo.verbetes.length})</span>
        <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden style={{ flex: "none", color: aberta ? T.accent : T.textFaint, transform: aberta ? "rotate(180deg)" : "none" }}><polyline points="6 9 12 15 18 9" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" /></svg>
      </button>
      {aberta && (
        <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
          {grupo.verbetes.map((v) => <LinhaVerbeteGlossario key={v.id} v={v} meta={null} onClick={() => onAbrirVerbete(v.id)} />)}
        </div>
      )}
    </div>
  );
}

// Fase 38 (38-04, KB-01): TELA DE GLOSSÁRIO — busca livre + navegação por
// família na MESMA tela (D-01, 38-UI-SPEC.md §2). Filtro SÍNCRONO
// client-side sobre o catálogo já carregado (ctx.kbCatalogo, buscado 1x no
// boot/troca de modo pelo App raiz) — nunca round-trip por tecla (D-04).
// Três estados mutuamente exclusivos por campo/contagem: query vazia →
// acordeão de famílias; query com 1+ match → lista plana sem cap (D-03);
// query sem match → mensagem ACIMA do acordeão, que continua visível e
// interativo (D-05, nunca esconde a navegação por categoria).
function TelaGlossario({ ctx }) {
  const cat = ctx.kbCatalogo;
  const [busca, setBusca] = useEstadoMemorizado(ctx.uiMemo, "glossario.busca", "");
  const [abertas, setAbertas] = useState(() => new Set());
  const toggleFamilia = (fid) => setAbertas((prev) => {
    const next = new Set(prev);
    if (next.has(fid)) next.delete(fid); else next.add(fid);
    return next;
  });
  const familiaRotulo = (fid) => {
    const f = cat && Array.isArray(cat.familias) ? cat.familias.find((x) => x.id === fid) : null;
    return f ? f.rotulo : "";
  };
  // useMemo é conveniência, não correção: a derivação é barata (no máx. ~83
  // itens) e roda de qualquer forma a cada tecla — sem debounce, sem mínimo
  // de caracteres (38-UI-SPEC.md, "Search input").
  const resultados = useMemo(() => (cat ? filtrarVerbetes(cat.verbetes, busca) : []), [cat, busca]);
  const grupos = useMemo(() => (cat ? agruparPorFamilia(cat.verbetes, cat.familias) : []), [cat]);
  const buscaLimpa = busca.trim();
  const temQuery = buscaLimpa.length > 0;

  // undefined = fetch único em curso (skeleton existente, sem spinner novo) —
  // aparece só ao montar a tela, nunca durante a digitação (busca é sobre o
  // catálogo já em memória).
  if (cat === undefined) {
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
        <div className="sk" style={{ height: "44px", width: "100%", borderRadius: "11px" }} />
        <div className="sk" style={{ height: "44px", width: "100%", borderRadius: "11px" }} />
        <div className="sk" style={{ height: "44px", width: "100%", borderRadius: "11px" }} />
      </div>
    );
  }

  // null = a busca falhou — erro com retry, NUNCA lista parcial ou inventada
  // (princípio 4 do CLAUDE.md, T-38-16).
  if (cat === null) {
    return (
      <button onClick={ctx.recarregarKb} style={{ width: "100%", minHeight: "44px", padding: "13px 14px", borderRadius: "11px", border: `1px solid ${T.borderSubtle}`, background: "transparent", color: T.textMuted, fontSize: "13px", textAlign: "left", cursor: "pointer" }}>
        {ctx.cp.glossarioErro}
      </button>
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
      <div style={{ position: "relative" }}>
        <input type="search" value={busca} onChange={(e) => setBusca(e.target.value)}
          placeholder={ctx.cp.glossarioBuscaPlaceholder} aria-label={ctx.cp.glossarioBuscaRotulo}
          style={{ ...field, paddingRight: busca ? "36px" : undefined }} />
        {busca ? (
          <button type="button" onClick={() => setBusca("")} aria-label={ctx.cp.glossarioLimpar}
            style={{ position: "absolute", right: "4px", top: "50%", transform: "translateY(-50%)", width: "44px", height: "44px", border: "none", background: "transparent", color: T.textMuted, display: "flex", alignItems: "center", justifyContent: "center", cursor: "pointer" }}>
            <svg width="15" height="15" viewBox="0 0 24 24" aria-hidden><path d="M6 6l12 12M18 6L6 18" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" /></svg>
          </button>
        ) : null}
      </div>

      {temQuery ? (
        resultados.length > 0 ? (
          <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
            {resultados.map((v) => <LinhaVerbeteGlossario key={v.id} v={v} meta={familiaRotulo(v.familia)} onClick={() => ctx.A.abrirVerbeteKb(v.id)} />)}
          </div>
        ) : (
          <>
            <p role="status" style={{ margin: 0, fontSize: "13px", color: T.textMuted }}>{ctx.cp.glossarioVazio(buscaLimpa)}</p>
            <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
              {grupos.map((g) => <GlossarioFamilia key={g.id} grupo={g} aberta={abertas.has(g.id)} onToggle={() => toggleFamilia(g.id)} onAbrirVerbete={ctx.A.abrirVerbeteKb} />)}
            </div>
          </>
        )
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
          {grupos.map((g) => <GlossarioFamilia key={g.id} grupo={g} aberta={abertas.has(g.id)} onToggle={() => toggleFamilia(g.id)} onAbrirVerbete={ctx.A.abrirVerbeteKb} />)}
        </div>
      )}
    </div>
  );
}

function PerfilHub({ ctx, onOpen }) {
  const { data } = ctx;
  const name = ((data.config && data.config.userName) || "").trim();
  const prof = data.profile || {};
  const notifOn = data.config && data.config.notif && data.config.notif.enabled;
  const ag = data.agent || {};
  // 260911-k9g: carimbo do SERVIDOR — buscado ao MONTAR esta tela (diagnóstico,
  // não caminho crítico do boot). Mesma semântica de 3 estados do `QuotaSeg`
  // (linha ~449): `undefined` = ainda carregando (rodapé omite o segmento,
  // sem piscar travessão); `null` = a busca falhou (rodapé mostra travessão,
  // NUNCA repete o build do front); string = build real do servidor.
  const [serverBuildId, setServerBuildId] = useState(undefined);
  useEffect(() => {
    let ativo = true;
    store.serverBuild().then((b) => { if (ativo) setServerBuildId(b); });
    return () => { ativo = false; };
  }, []);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
      <div style={{ display: "flex", alignItems: "center", gap: "13px", marginBottom: "2px" }}>
        <div style={{ width: 48, height: 48, borderRadius: "14px", background: T.accent, color: T.onAccent, display: "flex", alignItems: "center", justifyContent: "center", fontWeight: 800, fontSize: "20px", flex: "none" }}>{(name || "·").slice(0, 1).toUpperCase()}</div>
        <div>
          <div style={{ fontSize: "18px", fontWeight: 700 }}>{name || "Seu perfil"}</div>
          <div style={{ fontSize: "13px", color: T.textMuted }}>Perfil {prof.risco || "—"} · {prof.horizonte || "horizonte —"}</div>
        </div>
      </div>

      <ModoTrabalhoCard ctx={ctx} />

      {/* qa/mock v2: hub reorganizado em BLOCOS com tiles (entradas visuais), no
          lugar da pilha de linhas de mesmo peso. NENHUM destino removido — cada
          tile abre a MESMA sub-tela de antes (config/ia/notificacoes/eficiencia/
          logs) e a Conta segue no openAuth. */}
      <div style={hubGroup}>Conta</div>
      <ProfileTile wide onClick={() => ctx.openAuth && ctx.openAuth()} title={ctx.authUser ? "Conta" : "Entrar ou criar conta"} sub={ctx.authUser ? ((((ctx.authUser.name || "").trim()) || (/@privaterelay\.appleid\.com$/i.test(ctx.authUser.email || "") ? "Sua conta Apple" : ctx.authUser.email) || "conectado") + " · toque para gerenciar") : "Opcional — salva sua carteira e sincroniza entre aparelhos"} icon={
        <svg width="19" height="19" viewBox="0 0 24 24" aria-hidden><circle cx="12" cy="8.5" r="3.6" fill="none" stroke="currentColor" strokeWidth="1.9" /><path d="M5 19.5c0-3.6 3.1-5.5 7-5.5s7 1.9 7 5.5" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" /></svg>
      } />
      {/* 25-06 (Fase 5 do 25-CONTEXT): o plano mora no grupo CONTA, logo
          abaixo do tile de login — não em "IA e desempenho" (lá o eixo é
          modelo/BYOK/custo, ortogonal ao entitlement) e NUNCA como badge
          global. Plano muda raríssimo (hoje só por atribuição manual da
          administração): um badge permanente para um dado quase nunca
          consultado cobra carga cognitiva em TODA tela pela estética de
          freemium agressivo que o ADR-010 (decisão 4) proíbe. */}
      <ProfileTile wide onClick={() => onOpen("plano")} title={ctx.cp.planoRotulo} sub={ctx.cp.planoResumoTile(ctx.authUser && ctx.authUser.plan)} icon={
        <svg width="19" height="19" viewBox="0 0 24 24" aria-hidden><rect x="3.5" y="6" width="17" height="12" rx="2.5" fill="none" stroke="currentColor" strokeWidth="1.8" /><path d="M3.5 10.5h17" stroke="currentColor" strokeWidth="1.6" /><path d="M7 14.5h4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" /></svg>
      } />

      <div style={hubGroup}>Personalização e simulação</div>
      <ProfileTile wide onClick={() => onOpen("config")} title="Preferências" sub="Perfil de risco, aparência, período de candles, orçamento" icon={
        <svg width="19" height="19" viewBox="0 0 24 24" aria-hidden><circle cx="12" cy="12" r="3.2" fill="none" stroke="currentColor" strokeWidth="1.9" /><path d="M12 3v2.5M12 18.5V21M21 12h-2.5M5.5 12H3M18.4 5.6l-1.8 1.8M7.4 16.6l-1.8 1.8M18.4 18.4l-1.8-1.8M7.4 7.4 5.6 5.6" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" /></svg>
      } />

      <div style={hubGroup}>IA e desempenho</div>
      <div style={hubGrid}>
        <ProfileTile onClick={() => onOpen("ia")} title="IA & Boris" sub="Modelo, skills por modo, prompts e o Boris — voz, presença, avisos" icon={
          <svg width="19" height="19" viewBox="0 0 24 24" aria-hidden><path d="M12 3a5 5 0 0 1 5 5c0 2-1.2 3.1-2 4-.6.7-1 1.3-1 2.3h-4c0-1-.4-1.6-1-2.3-.8-.9-2-2-2-4a5 5 0 0 1 5-5Z" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" /><path d="M10 17.5h4M10.5 20h3" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" /></svg>
        } />
        <ProfileTile onClick={() => onOpen("eficiencia")} title="Eficiência da IA" sub="Quanto bateu alvo/stop" icon={
          <svg width="19" height="19" viewBox="0 0 24 24" aria-hidden><circle cx="12" cy="12" r="7.5" fill="none" stroke="currentColor" strokeWidth="1.7" /><circle cx="12" cy="12" r="3.5" fill="none" stroke="currentColor" strokeWidth="1.7" /><circle cx="12" cy="12" r="0.9" fill="currentColor" stroke="none" /></svg>
        } />
        <ProfileTile onClick={() => onOpen("atividade")} title="Atividade da IA" sub="Custo estimado e histórico" icon={
          <svg width="19" height="19" viewBox="0 0 24 24" aria-hidden><path d="M4 19V5M4 19h16" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" /><path d="M8 15l3-4 3 2 4-6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>
        } />
      </div>

      <div style={hubGroup}>Notificações e avançado</div>
      <div style={hubGrid}>
        <ProfileTile onClick={() => onOpen("notificacoes")} title="Notificações" sub={notifOn ? "Ativas — stop, alvo, agente" : "Desativadas — toque p/ ativar"} icon={
          <svg width="19" height="19" viewBox="0 0 24 24" aria-hidden><path d="M6 10.5a6 6 0 0 1 12 0c0 4 1.3 5.3 1.8 6H4.2c.5-.7 1.8-2 1.8-6Z" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" /><path d="M10 19.5a2 2 0 0 0 4 0" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" /></svg>
        } />
        <ProfileTile onClick={() => onOpen("fonteDados")} title="Fonte de dados" sub="Provedor de cotações, orçamento e servidor do app" icon={
          <svg width="19" height="19" viewBox="0 0 24 24" aria-hidden><path d="M4 17c3-2 13-2 16 0M6 12.5c2.5-1.5 9.5-1.5 12 0M9 8c1.5-1 4.5-1 6 0" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" /><circle cx="12" cy="20" r="1.1" fill="currentColor" stroke="none" /></svg>
        } />
        <ProfileTile onClick={() => onOpen("logs")} title="Diagnóstico" sub={ag.serverEnabled ? "Status e Diário do Operador" : "Logs técnicos"} icon={
          <svg width="19" height="19" viewBox="0 0 24 24" aria-hidden><path d="M4 18v-5M9.5 18v-9M15 18V7M20 18v-3" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" /></svg>
        } />
      </div>
      {/* ADR-014: só quem tem alguma permissão administrativa (ADR-013) vê
          este grupo — gate real é sempre o backend (require_any_admin_permission
          nas rotas de handoff), isto aqui só evita mostrar um botão que ia
          dar 403 pra quem não é admin. */}
      {(ctx.authUser?.permissions || []).length > 0 && (
        <>
          <div style={hubGroup}>Administração</div>
          <ProfileTile wide onClick={() => abrirAdminMobile(ctx)} title="Central de administração" sub="Observabilidade, custos, prompts e usuários — abre em janela separada" icon={
            <svg width="19" height="19" viewBox="0 0 24 24" aria-hidden><rect x="4" y="4" width="16" height="16" rx="3" fill="none" stroke="currentColor" strokeWidth="1.7" /><path d="M4 9.5h16" stroke="currentColor" strokeWidth="1.7" /><circle cx="7.3" cy="6.7" r="0.7" fill="currentColor" stroke="none" /></svg>
          } />
        </>
      )}

      <div style={hubGroup}>Ajuda</div>
      {/* Quick 261009-ukl: Guia de treinamento — tela a tela, com missões e testes.
          Quick 261011-l5x: deixou de abrir URL (aba nova/browser in-app) e passou a ser uma folha
          DENTRO do app (GuiaTelas.jsx, perfilView "guia"): offline no iOS, mesma fonte de dados do
          site (site/js/telas-data.js). Conceitos de mercado segue abrindo /site/app/.
          Quick 261012-09v: material ÚNICO de treinamento (substituiu "Como funciona" e o tour):
          1º uso e o botão do Bóris abrem este mesmo guia. Por isso é o 1º tile do grupo. */}
      <ProfileTile wide onClick={() => onOpen("guia")} title="Guia de treinamento" sub="Tela a tela, com missões e testes" icon={
        <svg width="19" height="19" viewBox="0 0 24 24" aria-hidden><path d="M3 9.5 12 5l9 4.5-9 4.5-9-4.5Z" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" /><path d="M7 12v4c0 1.1 2.2 2 5 2s5-.9 5-2v-4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" /></svg>
      } />
      {/* Fase 38 (38-04, KB-01): tile "Glossário" no grupo Ajuda — glossário não é IA
          (não entra em "IA e desempenho"), e o grupo Ajuda já é o par temático certo
          (D-06 do 38-CONTEXT.md: mesmo padrão de tile+tela focada dos irmãos).
          Nota 2026-10-12 (quick 261012-09v): o tile "Como funciona" saiu do grupo; o Glossário
          ficou logo abaixo do Guia de treinamento.
          Subtítulo usa a CONTAGEM REAL do catálogo carregado, nunca um
          literal "83" — com a didática desligada o backend serve menos
          verbetes (38-01), e um número fixo aqui seria afirmação não medida. */}
      <ProfileTile wide onClick={() => onOpen("glossario")} title="Glossário" sub={ctx.cp.glossarioSub(ctx.kbCatalogo && ctx.kbCatalogo.verbetes ? ctx.kbCatalogo.verbetes.length : 0)} icon={
        <svg width="19" height="19" viewBox="0 0 24 24" aria-hidden><path d="M5 4.5c0-.8.7-1.5 1.5-1.5H12v18H6.5A1.5 1.5 0 0 1 5 19.5v-15Z" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" /><path d="M19 4.5c0-.8-.7-1.5-1.5-1.5H12v18h5.5a1.5 1.5 0 0 0 1.5-1.5v-15Z" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" /></svg>
      } />
      {/* Tile "Conceitos de mercado": 10 módulos interativos (tendência, risco, plano, expectativa,
          drawdown) — mesmo mecanismo de abertura do Guia. */}
      <ProfileTile wide onClick={() => abrirTreinamento(ctx, "conceitos.html")} title="Conceitos de mercado" sub="10 módulos com exercícios: tendência, risco, plano e drawdown — abre em janela própria" icon={
        <svg width="19" height="19" viewBox="0 0 24 24" aria-hidden><path d="M4 18V9m6 9V5m6 13v-6m4 6H3" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>
      } />

      <div style={{ fontSize: "12px", color: T.textFaint, marginTop: "8px", lineHeight: 1.5 }}>
        Notificações {notifOn ? "ativas" : "desativadas"} · {ctx.cp.rodape}
      </div>
      {/* FASE 8B (260911-k9g): DOIS carimbos, sempre — o do APP instalado e o
          do SERVIDOR que respondeu agora (`/api/health`, buscado ao abrir
          esta tela). Divergem POR DESENHO num deploy só-backend (aconteceu
          5x em 10-11/09/26): backend novo, front intocado — isso NÃO
          significa aparelho desatualizado. Só o carimbo do APP desatualizado
          (comparado com a entrega) indica isso; o comentário anterior
          confundia os dois e enganou o Alex três vezes nesta sessão. Falha
          na busca do servidor mostra travessão — NUNCA o build do front,
          que afirmaria uma versão de servidor que ninguém mediu. */}
      <div style={{ fontSize: "10px", color: T.textFaint, fontFamily: MONO }}>
        app {BUILD_ID}{serverBuildId !== undefined && <> · servidor {serverBuildId || "—"}</>}
      </div>
    </div>
  );
}

// F1 (timing de entrada): estilo por estado — [cor, fundo, rótulo operador,
// rótulo estudo]. Os rótulos do estudo descrevem a CONDIÇÃO, sem verbo de
// ordem (a frase do backend já respeita o vocabulário por modo).
const TIMING_STYLE = {
  gatilho: [T.positive, "rgba(52,211,153,.12)", "● GATILHO ATINGIDO", "● CONDIÇÃO ATINGIDA"],
  armado: [T.accent, T.accentTint10, "◔ PLANO ARMADO", "◔ CONDIÇÃO ARMADA"],
  esticado: [T.negative, "rgba(248,113,113,.12)", "⚠ ESTICADO", "⚠ MOVIMENTO ESTICADO"],
  sem_dado: [T.textFaint, T.bgBase, "◌ SEM DADO 15M", "◌ SEM DADO 15M"],
  // Variante de rótulo do mesmo estado `sem_dado`: com o mercado fechado (das
  // 18h às 10h, todo dia) "SEM DADO 15M" acusava avaria onde só havia pregão
  // encerrado. O servidor marca isso em `foraDoPregao`.
  fora_pregao: [T.textFaint, T.bgBase, "◌ FORA DO PREGÃO", "◌ FORA DO PREGÃO"],
  // Pregão aberto, mas a última barra FECHADA ainda é de ontem (primeiros
  // minutos do dia + atraso do feed). Sem isto, o card afirmava estado de hoje
  // — inclusive "gatilho atingido" — com evidência do pregão anterior.
  aguardando_barra: [T.textFaint, T.bgBase, "◌ AGUARDANDO 1ª BARRA", "◌ AGUARDANDO 1ª BARRA"],
};

// ---- O PET: mascote do assistente (referência: pet do Codex / Duo) --------
// A voz mora em `./pet/vozBoris.js` — web/PWA usa `speechSynthesis`; o app
// nativo Capacitor usa o plugin de TTS nativo (WKWebView não confia no
// `speechSynthesis`, ver cabeçalho de `Boris.jsx`). Regras herdadas da casa:
// o que o pet FALA é frase pronta do servidor (/api/pet/resumo — lei do
// vocabulário); a LLM continua opt-in atrás do resumo grátis; Operador não
// tem pet (mesmo isolamento da via proativa).

// A coruja: Boris (CSS puro, ver web/src/pet/Boris.jsx) — piscar, respiração,
// boca sincronizada com a fala e olhar que segue, tudo dirigido por ref.

// O FAB do pet: presença permanente e discreta na Watchlist do Estudo. Ele
// NUNCA abre folha sozinho — o único one-shot proativo do app continua sendo
// o do gatilho (decisão da spec: dois espontâneos viram ruído).
function PetFab({ onOpen }) {
  // Decisão do Alex (2026-08-08): o Bóris aparece INTEIRO e SEM BOLHA. Antes
  // era um avatar circular — botão de 54px com fundo, borda e sombra, e a cena
  // do Boris (490×655) ampliada e deslocada pra cima para mostrar só a cabeça.
  // Agora o corpo inteiro cabe no MESMO espaço reservado: a proporção manda na
  // altura (54px de altura ⇒ 40px de largura), e o botão continua 54×54 para
  // não encolher a área de toque abaixo do mínimo de 44px do iOS.
  // A sombra saiu do círculo e foi para a SILHUETA (drop-shadow segue o
  // recorte do PNG): não é bolha, é o que separa a coruja do conteúdo quando
  // ela passa por cima de um card claro.
  return (
    <button onClick={onOpen} aria-label="Abrir o assistente Boris+"
      style={{ position: "fixed", right: "14px", bottom: "92px", zIndex: 60, width: "54px", height: "54px", borderRadius: 0, border: "none", background: "transparent", padding: 0, display: "flex", alignItems: "center", justifyContent: "center" }}>
      {/* Decisão do Alex (2026-08-08): o FAB ANIMA. Sem `reduced` ele pisca,
          respira e faz as quebras de ociosidade — é o assistente sinalizando
          que está vivo e à mão. O do título continua `reduced`: lá a coruja é
          marca, e movimento permanente no cabeçalho competiria com o conteúdo.
          Um laço de animação, não dois. */}
      <div aria-hidden style={{ lineHeight: 0, filter: `drop-shadow(0 3px 6px ${T.shadowFab})` }}>
        <Boris size={40} />
      </div>
    </button>
  );
}

// quick 261013-29f (2026-10-13): espelhos de bottom 92px / 54x54 de PetFab — os
// literais lá são travados por test_fase22/test_pet_ui e o par é cruzado por
// test_cartao_posicao_enxuto; mudar um exige mudar o outro. O FAB fica a 92px do
// fundo da viewport e invade o fim do <main>; a barra inferior não é medida, então
// a folga é conservadora (158px) para o FAB não cobrir o "Fechar" do card aberto.
const FAB_PET_BOTTOM = 92;
const FAB_PET_ALTURA = 54;
const FOLGA_FAB_PET = FAB_PET_BOTTOM + FAB_PET_ALTURA + SP[3];

// A folha do pet, em DOIS estágios com custos diferentes: o resumo
// determinístico (grátis, para todo mundo — inclusive anônimo) e a pergunta
// livre (LLM, exige conta, teto do assistente). O botão "ouvir" lê o resumo
// com a voz do sistema; sem voz no aparelho, o texto continua inteiro — a
// voz é conforto, nunca dependência.
// qa/audit-2026-08-08 (Fase 1): o resumo automático (parágrafo determinístico
// lido antes de qualquer interação) saiu como superfície principal — o Alex
// achou que "não fazia muito sentido" abrir a folha e primeiro ter que ler
// (ou mandar ler em voz alta) um texto antes de poder perguntar algo. No
// lugar: a folha abre DIRETO no chat, com 2-3 perguntas sugeridas (vindas do
// MESMO `/api/pet/resumo`, que segue existindo — só o campo `perguntas` é
// novo) como chips clicáveis no estado vazio da conversa. `fala`/`itens`
// continuam chegando (mercado ainda usa `itens` como snapshot da LLM) — só
// pararam de ser TEXTO renderizado. Voz: como não há mais um parágrafo fixo
// para "ouvir", a leitura em voz alta passa a ser por RESPOSTA do chat (já
// existia em BorisChat via falarTexto) — nenhum mecanismo de voz novo.
// Quick 261012-09v (D4): "Me mostra esta tela" abre o Guia de treinamento na tela
// correspondente (cartão "Visão geral"). Sempre visível — independe de `r`, `erro`,
// `ligada` e do assistente de IA: o guia é conteúdo escrito à mão, não gasta cota.
function PetSheet({ onClose, didatica, tela, snapshot, onMostrarTela }) {
  // F4: qual aba o pet está explicando — "mercado" se ninguém disser (mesmo
  // comportamento de antes, quando só existia essa tela).
  const telaAtual = tela || "mercado";
  const [r, setR] = useState(null);
  const [erro, setErro] = useState(false);
  const borisRef = useRef(null);
  useEffect(() => {
    let alive = true;
    setR(null); setErro(false);
    store.petResumo(telaAtual)
      .then((res) => { if (alive) setR(res); })
      .catch(() => { if (alive) setErro(true); });
    // fechar/desmontar CALA a voz — coruja falando sozinha atrás de outra
    // tela é exatamente o tipo de fantasma que não pode existir.
    return () => { alive = false; calarVoz(); };
  }, [telaAtual]);
  return (
    <div onClick={() => { calarVoz(); onClose(); }} role="dialog" aria-label="Assistente Boris+"
      style={{ position: "fixed", inset: 0, zIndex: 86, background: T.scrim, display: "flex", alignItems: "flex-end" }}>
      <div onClick={(e) => e.stopPropagation()}
        style={{ width: "100%", maxHeight: "82vh", overflowY: "auto", background: T.bgPanel, borderRadius: "18px 18px 0 0", padding: "16px 16px 22px", boxSizing: "border-box" }}>
        <div aria-hidden style={{ width: "44px", height: "4px", borderRadius: "999px", background: T.borderSubtle, margin: "0 auto 12px" }} />
        <div style={{ display: "flex", alignItems: "center", gap: "14px", marginBottom: "12px" }}>
          {/* `flex: none` não é enfeite: o Boris desenha a cena em posição
              ABSOLUTA dentro da própria raiz, então quando o flex encolhe essa
              raiz (aqui ia de 72px para 42px, espremida pelo texto ao lado) a
              coruja NÃO acompanha — ela transborda e cai por cima do título.
              Mesmo cuidado do FAB e da tela de login. */}
          <div style={{ flex: "none", lineHeight: 0 }}><Boris ref={borisRef} size={72} /></div>
          <div>
            <div style={{ fontSize: "16px", fontWeight: 800, color: T.textPrimary }}>Converse com o Boris</div>
            <div style={{ fontSize: "12px", color: T.textFaint, marginTop: "2px" }}>Ele já sabe o que esta tela mostra — sem custo pra perguntar o óbvio, e sem ordem de compra.</div>
          </div>
        </div>
        <button type="button" aria-label="Me mostra esta tela no guia de treinamento"
          onClick={() => { calarVoz(); if (onMostrarTela) onMostrarTela(); }}
          style={{ width: "100%", minHeight: "44px", marginBottom: "12px", padding: "9px 14px", borderRadius: "10px", border: `1px solid ${T.accent}`, background: T.accentTint10, color: T.accent, fontWeight: 700, fontSize: "14px" }}>
          Me mostra esta tela
        </button>
        {!r && !erro && <div className="sk" style={{ height: "56px", width: "100%", borderRadius: "10px" }} />}
        {erro && (
          <div style={{ fontSize: "13px", color: T.textSecondary, lineHeight: 1.5 }}>
            Não consegui preparar o contexto desta tela agora. Os cards continuam valendo.
          </div>
        )}
        {r && r.ligada === false && (
          <div style={{ fontSize: "13px", color: T.textSecondary, lineHeight: 1.5 }}>
            A camada de explicações está desligada no momento.
          </div>
        )}
        {r && r.ligada && (
          didatica && didatica.assistente ? (
            // F4: o formato de `pet:mercado` NÃO muda (itens vêm da própria
            // resposta do resumo, como sempre); as outras 6 telas usam o
            // snapshot que o App já montou a partir do MESMO view-model que
            // a tela renderiza (ctx/data — nunca raspagem de tela).
            <BorisChat key={telaAtual}
              tela={"pet:" + telaAtual}
              snapshot={telaAtual === "mercado" ? { itens: (r.itens || []) } : (snapshot || {})}
              sugestoes={r.perguntas || []}
              borisRef={borisRef} falarTexto={falarTexto} calarVoz={calarVoz} />
          ) : (
            <div style={{ fontSize: "13px", color: T.textSecondary, lineHeight: 1.5 }}>
              O chat com o Boris está desativado no momento.
            </div>
          )
        )}
      </div>
    </div>
  );
}

// F1: badge do TIMING no card do ativo. Consulta /api/timing (determinístico,
// O(1) no servidor — plano diário × barra 15m FECHADA; zero fetch/LLM) e só
// ocupa espaço quando há plano a vigiar: sem_plano é silêncio, não ruído.
// Honestidade do dado: mostra a hora da barra fechada (asOf) e as ressalvas
// do backend (atraso ~15 min do feed; lacuna na série).
// ELEIÇÃO DE INSTÂNCIA para a via proativa. O AtivoCard renderiza por ticker e
// a watchlist padrão tem 6: os seis montam juntos, todos leem "ainda não viu",
// e sem isto ou a folha abre seis vezes ou uma corrida decide qual abre.
// O primeiro badge que chega ao efeito vira o DONO e é o único que pode abrir;
// os demais ficam só com a afordância permanente. JS é single-threaded, então
// a eleição é determinística — não é heurística de tempo.
//
// Por que não amarrar no card EXPANDIDO (que seria a instância óbvia): `expanded`
// só liga depois de uma análise de IA (`A.analyze`), que exige modelo configurado
// e custa dinheiro. A via proativa ficaria inalcançável justamente para o
// iniciante absoluto que ela existe para atender.
const _proativoDono = { t: null };

// O push do gatilho abre o app com um ativo específico em mente. Sem esta
// reserva, a eleição cairia no primeiro badge cuja rede responder (quase sempre
// o primeiro da watchlist) e a pessoa — que acabou de ler "BBAS3" na tela de
// bloqueio — receberia a explicação com os números de OUTRO ativo, gastando a
// única chance proativa que existe.
function reservarDonoProativo(t) { if (t) _proativoDono.t = t; }

// Camada de entendimento (`didatica`, `vistos`, `proativo`, `A`): a afordância
// permanente é o "?" no rótulo — o mesmo gesto de todos os conceitos.
function TimingBadge({ t, operador, didatica, vistos, proativo, A, dadosDoCard, onDadosTiming }) {
  const [r, setR] = useState(null);
  const proativoFeitoRef = useRef(false);
  useEffect(() => {
    let alive = true;
    setR(null);
    store.timing(t)
      .then((res) => {
        if (!alive) return;
        setR(res);
        // Devolve os números do PLANO ao card. Sem isto, o bundle do card não
        // teria `entrada` e seguir o "veja também" da confluência até o
        // gatilho entregaria o conceito sem o preço combinado — texto de
        // manual no lugar da explicação ancorada. Dispara uma vez por busca.
        if (onDadosTiming && res && res.entrada != null) {
          onDadosTiming({ entrada: res.entrada, stop: res.stop, estado: res.estado,
                          // Risco do PLANO (entrada − stop). É o número certo
                          // para explicar stop e R: o da posição (`avg − stop`)
                          // mede outra coisa e fica negativo com stop no lucro.
                          riscoPorAcao: res.riscoPorAcao,
                          distancia: res.distancia, distanciaEmR: res.distanciaEmR,
                          excedenteEmR: res.excedenteEmR, asOf: res.asOf });
        }
      })
      .catch(() => { /* badge é best-effort: sem timing, o card segue inteiro */ });
    return () => { alive = false; };
  }, [t, operador]);

  // DOIS gates, não um. `timing.avaliar` monta entrada/stop/lado ANTES de
  // decidir o estado, então fora do pregão o `sem_dado` volta COM os números do
  // plano do dia. Amarrar a afordância permanente ao estado vivo apagava a
  // explicação das 18h às 10h — justamente quando a pessoa navega com calma.
  // O conceito "gatilho" não deixa de ser explicável porque o mercado fechou.
  const temPlano = !!r && r.entrada != null;
  const estadoVivo = !!r && ["armado", "gatilho", "esticado"].includes(r.estado)
    && !r.foraDoPregao && !r.barraDeOutroDia;
  const didaticaOk = !!(didatica && didatica.ligada) && temPlano;
  // `estado` viaja junto porque `excedenteEmR` volta em DOIS estados
  // (gatilho e esticado) que pedem leituras OPOSTAS — sem ele, o texto diria
  // "movimento esticado, não persiga" no instante em que a condição valeu.
  // Sem estado vivo, os parágrafos por estado somem no backend e sobra a
  // definição + os números + a idade do dado: a leitura certa com o mercado
  // fechado, sem nenhuma linha de código a mais.
  // UM bundle: o do card por baixo, o do timing por cima. Sem a fusão, seguir
  // o "veja também" da confluência até o gatilho entregaria o conceito sem
  // `entrada`, e o caminho inverso entregaria o stop sem `precoAtual` — a
  // ancoragem quebrando justamente no encadeamento. `entrada`/`stop` do PLANO
  // (timing) prevalecem sobre os da posição: são o que o card está afirmando.
  // `hora`/`asOf` entram no bundle porque o setor "timing" abre o gatilho e a
  // cadeia "veja também" leva à barra15m — sem eles o elo entregaria o
  // conceito da barra sem o carimbo que o ancora.
  const horaDados = typeof r?.asOf === "string" && r.asOf.includes(" ")
    ? { hora: r.asOf.split(" ")[1].slice(0, 5), asOf: r.asOf } : {};
  const dados = temPlano ? {
    ...(dadosDoCard || {}),
    ticker: t, entrada: r.entrada, stop: r.stop, ...horaDados,
    ...(estadoVivo ? {
      estado: r.estado, distancia: r.distancia,
      distanciaEmR: r.distanciaEmR, excedenteEmR: r.excedenteEmR,
    } : {}),
  } : null;

  useEffect(() => {
    // Via proativa: UMA vez, numa instância só, e só no Estudo (o Operador não
    // recebe camada didática proativa — decisão fechada da spec).
    // `proativo` já carrega "nenhum outro overlay aberto": a folha é one-shot
    // POR CONCEITO, para sempre. Abrir sob o tour ou sob o portão de abertura
    // queimaria o tiro único sem ninguém ler nada. Aqui a regra é ADIAR — o
    // efeito reroda quando a tela ficar livre, e a estreia se preserva.
    if (!proativo || operador || proativoFeitoRef.current) return;
    if (!didaticaOk || !estadoVivo || !A || (vistos || []).includes("gatilho")) return;
    if (_proativoDono.t && _proativoDono.t !== t) return;   // outro card já é o dono
    _proativoDono.t = t;
    proativoFeitoRef.current = true;
    A.openConceito("gatilho", dados);
    A.marcarConceitoVisto("gatilho");
  }, [proativo, operador, didaticaOk, estadoVivo, vistos, A, dados, t]);

  if (!r || !TIMING_STYLE[r.estado]) return null;
  const variante = r.foraDoPregao ? "fora_pregao" : r.barraDeOutroDia ? "aguardando_barra" : r.estado;
  const [cor, bg, rotOp, rotEdu] = TIMING_STYLE[variante];
  const hora = typeof r.asOf === "string" && r.asOf.includes(" ") ? r.asOf.split(" ")[1].slice(0, 5) : "";
  const emR = (x) => x.toFixed(1).replace(".", ",") + "R";
  const nivel = operador ? "gatilho" : "nível";
  return (
    // Afordância PERMANENTE: segurar o badge abre o conceito do gatilho — o
    // alvo é o próprio bloco que afirma o estado, não um "?" ao lado dele.
    // Exige só o PLANO (`didaticaOk`): fora do pregão a explicação continua
    // alcançável, com a leitura de mercado fechado que o backend já serve.
    <SetorAlvo setorId="timing" dados={dados} rotulo={"o " + nivel} A={A} didatica={didatica}
      ativo={didaticaOk}
      style={{ marginTop: SP[2], padding: "8px 11px", borderRadius: "9px", background: bg, border: `1px solid ${T.borderFaint}` }}>
      <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
        {/* termo-âncora do setor: o sublinhado pontilhado É a indicação */}
        <span style={{ fontSize: "10px", fontWeight: 800, letterSpacing: "0.05em", color: cor, ...(didaticaOk ? SUBLINHADO : {}) }}>{operador ? rotOp : rotEdu}</span>
        {hora && (
          // "barra de 15 minutos" e o atraso do feed são o conceito que mais
          // produz erro de leitura em iniciante — o carimbo é o setor MAIS
          // INTERNO do badge: o dedo nele explica a barra, fora dele o gatilho.
          <SetorAlvo setorId="barra" rotulo="a barra de 15 minutos" A={A} didatica={didatica}
            dados={{ ...(dados || dadosDoCard || {}), ticker: t, hora, asOf: r.asOf }}
            style={{ display: "inline-flex", alignItems: "center" }}>
            <span style={{ fontSize: "10px", color: T.textFaint, fontFamily: MONO, ...SUBLINHADO }}>
              {/* barra de outro dia: a hora sozinha ("16:45") esconde que o dado é
                  do pregão anterior — aqui a data vem junto. */}
              {r.barraDeOutroDia ? `última barra ${r.asOf}` : `barra 15m de ${hora}`}
            </span>
          </SetorAlvo>
        )}
        {r.estado === "armado" && r.distanciaEmR != null && (
          <span style={{ fontSize: "10px", color: T.textMuted, fontFamily: MONO }}>a {emR(r.distanciaEmR)} do {nivel}</span>
        )}
        {(r.estado === "gatilho" || r.estado === "esticado") && r.excedenteEmR != null && (
          <span style={{ fontSize: "10px", color: T.textMuted, fontFamily: MONO }}>+{emR(r.excedenteEmR)} além do {nivel}</span>
        )}
      </div>
      <div style={{ fontSize: "12px", color: T.textSecondary, marginTop: "4px", lineHeight: 1.45 }}>{r.frase}</div>
      {Array.isArray(r.ressalvas) && r.ressalvas.length > 0 && (
        <div style={{ fontSize: "10px", color: T.textFaint, marginTop: "4px", lineHeight: 1.4 }}>{r.ressalvas.join(" ")}</div>
      )}
    </SetorAlvo>
  );
}

// v2 (ADR-003/004/005) — UM contrato de opção, dentro do accordion (só 1
// aberto por vez — decisão do painel: corta mais altura que esconder o
// ativo). Os 5 campos são os que a lente técnica marcou como carregando
// informação (não ruído) para quem está aprendendo; gregas completas e IV
// vs HV ficam de fora desta camada por decisão de escopo (proposta §2).
function OpcaoContrato({ c, cur, chain, isOpen, onToggle, sustains, pos, onBuy, onSell, busy }) {
  const premio = c.lastPrice;
  const custoTotal = typeof premio === "number" ? premio * 100 : null;
  const breakeven = c.breakeven;
  const distPct = typeof breakeven === "number" && cur ? ((breakeven - cur) / cur) * 100 : null;
  const liq = c.liquidity || {};
  // Quick 260908-ldg: escala em `faixaDeLiquidez` (finance.js, espelho de
  // `options_quant.faixa_de_liquidez`) — nenhum literal 55/30 inline aqui;
  // a cor continua sendo decisão de TEMA deste componente, não da escala.
  const _faixaContrato = faixaDeLiquidez(typeof liq.score === "number" ? liq.score : null);
  const liqLabel = _faixaContrato === "NEGOCIÁVEL" ? ["NEGOCIÁVEL", T.positive, T.positiveTint10]
    : _faixaContrato === "DIFÍCIL" ? ["DIFÍCIL", T.accent, T.accentTint10] : ["SEM MERCADO", T.negative, T.negativeTint10];
  const thetaSemanaPct = c.blackScholes && typeof c.blackScholes.theta === "number" && custoTotal
    ? Math.abs((c.blackScholes.theta * 7 * 100 / custoTotal) * 100) : null;
  const bloqueado = !chain || chain.providerStatus !== "ok"; // ADR-004
  return (
    <div style={{ borderTop: `1px solid ${T.borderFaint}` }}>
      <div onClick={onToggle} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onToggle(); } }} role="button" tabIndex={0} aria-expanded={isOpen} style={{ padding: "9px 0", display: "flex", justifyContent: "space-between", alignItems: "baseline", cursor: "pointer" }}>
        <span style={{ fontFamily: MONO, fontWeight: 800, fontSize: "13px" }}>
          <span style={{ color: c.optionType === "call" ? T.positive : T.negative }}>{c.optionType === "call" ? "CALL" : "PUT"}</span> {c.contractSymbol} · strike {price(c.strike)}
        </span>
        <span style={{ display: "flex", alignItems: "center", gap: "8px" }}>
          <span style={{ fontFamily: MONO, fontSize: "13px", fontWeight: 700 }}>{typeof premio === "number" ? "R$ " + price(premio) : "—"}</span>
          <span aria-hidden style={{ color: T.textFaint, fontSize: "10px", display: "inline-block", transform: isOpen ? "rotate(180deg)" : "none" }}>▾</span>
        </span>
      </div>
      {isOpen && (
        <div style={{ paddingBottom: "11px" }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "6px 14px", fontSize: "11px" }}>
            <div style={{ color: T.textFaint }}>Custo (100 cotas)</div>
            <div style={{ textAlign: "right", fontWeight: 700, color: T.textSecondary, fontFamily: MONO }}>{custoTotal != null ? "R$ " + price(custoTotal) + " — risco máximo" : "—"}</div>
            <div style={{ color: T.textFaint }}>Até onde (breakeven)</div>
            <div style={{ textAlign: "right", fontWeight: 700, color: T.textSecondary, fontFamily: MONO }}>{breakeven != null ? "R$ " + price(breakeven) + (distPct != null ? " (" + (distPct >= 0 ? "+" : "") + distPct.toFixed(1) + "%)" : "") : "—"}</div>
            <div style={{ color: T.textFaint }}>Até quando</div>
            <div style={{ textAlign: "right", fontWeight: 700, color: T.textSecondary, fontFamily: MONO }}>{c.daysToExpiration != null ? c.daysToExpiration + " dias" : "—"}{chain && chain.expiration ? " · vence " + chain.expiration.split("-").reverse().join("/") : ""}</div>
            <div style={{ color: T.textFaint }}>Tendência sustenta?</div>
            <div style={{ textAlign: "right", fontWeight: 700, fontFamily: MONO, color: sustains == null ? T.textFaint : sustains ? T.positive : T.negative }}>{sustains == null ? "indefinido" : sustains ? "Sim" : "Não"}</div>
          </div>
          <PlanRuler
            marks={[typeof c.strike === "number" && { v: c.strike, color: T.textFaint }, typeof breakeven === "number" && { v: breakeven, color: T.accent }].filter(Boolean)}
            cur={cur} curLabel={cur != null ? "agora " + price(cur) : null}
            legend={[{ k: "STRIKE", v: c.strike }, { k: "AGORA", v: cur }, { k: "BREAKEVEN", v: breakeven, color: T.accent }]}
          />
          <div style={{ marginTop: "9px", fontSize: "11px", color: T.textMuted, display: "flex", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
            <span style={{ padding: "2px 7px", borderRadius: "6px", fontSize: "10px", fontWeight: 800, background: liqLabel[2], color: liqLabel[1] }}>{liqLabel[0]}</span>
            {liq.spreadPct != null && <span>spread {liq.spreadPct.toFixed(0)}%</span>}
            {thetaSemanaPct != null && <span>· custo de esperar: ~{thetaSemanaPct.toFixed(1)}% do prêmio/semana</span>}
          </div>
          <div style={{ fontSize: "10px", color: T.textFaint, marginTop: "8px", lineHeight: 1.5 }}>
            Perder 100% do prêmio é o resultado comum desta simulação, não uma exceção. Conteúdo educacional, dinheiro simulado — não é recomendação de investimento.
          </div>
          {pos ? (
            <div style={{ marginTop: "9px" }}>
              <div style={{ fontSize: "11px", color: T.textSecondary, marginBottom: "6px" }}>Em carteira · {pos.qty} cotas · prêmio médio R$ {price(pos.avg)}</div>
              <button onClick={onSell} disabled={busy || bloqueado} style={{ width: "100%", minHeight: "44px", borderRadius: "9px", border: `1px solid ${T.negative}`, background: "transparent", color: T.negative, fontWeight: 800, fontSize: "12px" }}>
                {busy ? "Vendendo…" : "Vender posição"}
              </button>
            </div>
          ) : (
            <button onClick={onBuy} disabled={busy || bloqueado || custoTotal == null} style={{ marginTop: "9px", width: "100%", minHeight: "44px", borderRadius: "9px", border: `1px solid ${T.accent}`, background: T.accentTint, color: T.accent, fontWeight: 800, fontSize: "13px" }}>
              {busy ? "Comprando…" : bloqueado ? "Indisponível — cotação de opções degradada" : "Comprar — " + (custoTotal != null ? "R$ " + price(custoTotal) : "…") + " (100 cotas)"}
            </button>
          )}
        </div>
      )}
    </div>
  );
}

// Fase 28 (28-01): FonteDoDadoProposta/ChipDaProposta/PropostaLastreada
// agora vivem em web/src/opcoes/PropostaLastreada.jsx — extraídas para que
// OpcoesScreen.jsx possa usá-las sem importar App.jsx (ADR-027, Emenda 3).

// v2 (ADR-003/004/005) — linha colapsada + painel expandido ("A acoplado").
// Gate de descobribilidade: só existe se `/api/options/gate` confirmar
// liquidez (chamado 1x por card em AtivoCard, best-effort). A cadeia completa
// só é buscada quando o usuário abre — zero fetch novo por padrão (proposta §5).
function OpcoesCamada({ t, cur, open, onToggle, chain, chainLoading, opContract, setOpContract, opShowAll, setOpShowAll, myPositions, decColor, onBuy, onSell, busy, rotuloFechado }) {
  const contratos = chain && chain.providerStatus === "ok"
    ? [...(chain.calls || []), ...(chain.puts || [])].sort((a, b) => Math.abs((a.strike || 0) - (cur || 0)) - Math.abs((b.strike || 0) - (cur || 0)))
    : [];
  const visiveis = opShowAll ? contratos : contratos.slice(0, 2);
  // Princípio 5/9: opção nunca contradiz a leitura do ativo — sem leitura
  // clara (decColor neutro), "indefinido" em vez de forçar Sim/Não.
  const sustains = (optionType) => decColor === T.positive ? optionType === "call" : decColor === T.negative ? optionType === "put" : null;
  const posFor = (id) => myPositions.find((p) => p.id === id);
  return (
    <div>
      <div onClick={onToggle} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onToggle(); } }} role="button" tabIndex={0} aria-expanded={open} style={{ marginTop: "11px", paddingTop: "10px", borderTop: `1px solid ${T.borderFaint}`, display: "flex", alignItems: "center", justifyContent: "space-between", cursor: "pointer" }}>
        <span style={{ fontSize: "12px", color: T.textSecondary, display: "flex", alignItems: "center", gap: "7px" }}>
          <span style={{ color: T.accent }}>⚡</span> {open ? "opções de " + t : (rotuloFechado || "opções líquidas disponíveis")}
        </span>
        <span aria-hidden style={{ color: T.textFaint, fontSize: "11px", display: "inline-block", transform: open ? "rotate(180deg)" : "none" }}>▾</span>
      </div>
      {!open && <div style={{ marginTop: "6px", fontSize: "11px", color: T.textFaint, lineHeight: 1.5 }}>Toque para ver — só compra a seco (1 perna), risco = prêmio pago.</div>}
      {open && (
        <div style={{ marginTop: "10px", padding: "2px 12px", borderRadius: "11px", background: T.bgBase, border: `1px solid ${T.borderFaint}` }}>
          {chainLoading && <div style={{ padding: "12px 0", fontSize: "12px", color: T.textFaint }}>Carregando cadeia de opções…</div>}
          {!chainLoading && chain && chain.providerStatus !== "ok" && (
            <div style={{ padding: "12px 0", fontSize: "12px", color: T.textFaint, lineHeight: 1.5 }}>{chain.warning || "Cotação de opções indisponível no momento. Tente novamente em alguns minutos."}</div>
          )}
          {!chainLoading && chain && chain.providerStatus === "ok" && contratos.length === 0 && (
            <div style={{ padding: "12px 0", fontSize: "12px", color: T.textFaint }}>Nenhum contrato retornado para este vencimento.</div>
          )}
          {visiveis.map((c) => (
            <OpcaoContrato key={c.contractSymbol} c={c} cur={cur} chain={chain}
              isOpen={opContract === c.contractSymbol} onToggle={() => setOpContract(opContract === c.contractSymbol ? null : c.contractSymbol)}
              sustains={sustains(c.optionType)} pos={posFor(c.contractSymbol)}
              onBuy={() => onBuy(c)} onSell={() => onSell(c.contractSymbol)} busy={busy === c.contractSymbol} />
          ))}
          {!opShowAll && contratos.length > 2 && (
            <button onClick={() => setOpShowAll(true)} style={{ width: "100%", minHeight: "44px", padding: "9px 0", background: "transparent", border: "none", borderTop: `1px dashed ${T.borderFaint}`, color: T.textFaint, fontSize: "11px", fontWeight: 700 }}>
              Ver mais {contratos.length - 2} contrato{contratos.length - 2 > 1 ? "s" : ""} ▾
            </button>
          )}
        </div>
      )}
    </div>
  );
}

// qa/49 (v11): CARD ÚNICO DO ATIVO — fonte única de renderização em todas as
// abas (watchlist, radar, posições, home). Recebe um view-model normalizado
// (vm) + contexto; o núcleo (identidade, manchete única, chips de análise) é
// idêntico em todo o sistema. Extraído do card da watchlist.
function AtivoCard({ vm, contexto = "watchlist", children }) {
  const { t, q, an, name, chColor, sc, pos, cur, pnl, pnlPct, rrPos, diasPos, pctCapPos, fscore, decM, decColor, decBg, anVencida, os, buyMeta, operador, quotesLoading, expanded, opsOpen, opsSpark, onToggleOps, A, cp, data, didatica, overlayLivre, isNovo } = vm;

  // Fase 42 (D-01/D-09/D-10): tudo lido do payload do motor via sc; nada
  // recalculado no front. `s0Card` é o setup OPERÁVEL (o mesmo que o anel
  // descreve); `anel`/`alinhamento` seguem null sem dado suficiente — nunca
  // inventados. `fundamentoCard` prioriza o overlay determinístico do scan
  // (`sc.fundamento`) e cai para o `fundamento` da análise (`fscore`) só na
  // ausência dele — ambos vêm de `fundamentals`, nunca da IA.
  const modoCard = operador ? "operador" : "estudo";
  // 2026-10-01, opção C de identidade de modo: o card da WATCHLIST (Mercado)
  // leva borda superior de 3px e o CTA neutro preenchido no acento do modo. O
  // Radar compartilha este AtivoCard e fica fora por escopo.
  const ehWatchlist = contexto === "watchlist";
  const s0Card = sc ? setupOperavel(sc.setups, sc.melhorSetup) : null;
  // Onda F (2026-10-08): sob não operar do motor, anel nulo — some o anel E a linha
  // "N% · Forte — lado: setup" (ambos sob `ring &&` no SinalChip). A cabeça "100% · Forte" é a
  // própria contradição com o veredito; ring={anel}/ativo={!!anel} não mudam.
  const naoOperar = ehNaoOperar(decM);
  const anel = (sc && !naoOperar) ? rotuloAnel({ conf: sc.confluencia, tierLabel: tierOf(sc.confluencia)[1], lado: ladoDoMotor({ setup: s0Card, plano: sc.plano }), setup: sc.melhorSetup }, modoCard) : null;
  const alinhamento = sc ? alinhamentoDoMotor({ decisao: decM, regime: sc.regime, gatilhoAlinhado: sc.gatilhoAlinhado }) : null;
  const fundamentoCard = (sc && sc.fundamento && sc.fundamento.score) ? sc.fundamento : (fscore ? { score: fscore } : null);

  // v2 (ADR-003/004/005) — camada de opções: self-contained no AtivoCard (o
  // mesmo card serve Watchlist e Radar; nenhuma das duas telas precisa de
  // código novo). "A acoplado": 1 controle só — abrir opções encolhe a
  // identidade do ativo para uma espinha persistente (números, não selo) e
  // fecha a cauda (posição/histórico/CTA), que voltaria a competir por altura.
  const [opOpen, setOpOpen] = useState(false);
  const [opGate, setOpGate] = useState(null);
  const [opChain, setOpChain] = useState(null);
  const [opChainLoading, setOpChainLoading] = useState(false);
  const [opContract, setOpContract] = useState(null);
  const [opShowAll, setOpShowAll] = useState(false);
  const [opBusy, setOpBusy] = useState(null);
  // Fase 14 (Plano 06) — proposta pronta de venda coberta/put de proteção.
  const [opProposta, setOpProposta] = useState(null);

  useEffect(() => {
    let alive = true;
    setOpGate(null);
    store.optionsGate(t).then((r) => { if (alive) setOpGate(r); }).catch(() => { /* gate é best-effort: sem ele, a linha só não aparece */ });
    return () => { alive = false; };
  }, [t]);

  // Fase 14 (Plano 06, D-8): a fase inteira fica dormente sem gate de
  // liquidez — nenhuma requisição extra de proposta é feita além do que o
  // gate já dispara. `opGate && opGate.liquida` é primitivo (boolean) na
  // dependência: não recria o efeito a cada re-render do objeto do gate.
  // ATUALIZADO 2026-09-13 (Fase 28, 28-03): o card de proposta lastreada
  // saiu do AtivoCard (28-CONTEXT D1). Este efeito continua só porque
  // `rotuloFechado` do acordeão de cadeia (cp.verCadeiaCompleta, abaixo)
  // ainda lê `opProposta.proposta` para decidir o rótulo do acordeão.
  // Dívida NOMEADA para a Fase 31 (polish pós-uso real): hoje é uma chamada
  // de proposta por card de watchlist só para rotular um acordeão; cortá-la
  // agora mudaria o rótulo da cadeia, decisão de produto separada desta fase.
  useEffect(() => {
    let alive = true;
    setOpProposta(null);
    // Fase 17 (Plano 05, FLOW-02/FLOW-03): o cliente agora sabe renderizar e
    // aceitar estrutura de mais de uma perna (ADR-025 Decisão 5; ADR-026),
    // então declara a capacidade multiperna ao pedir a proposta.
    if (opGate && opGate.liquida) {
      store.optionsProposta(t, true).then((r) => { if (alive) setOpProposta(r); }).catch(() => { /* best-effort, igual optionsGate */ });
    }
    return () => { alive = false; };
  }, [t, opGate && opGate.liquida]);

  const toggleOp = () => {
    const next = !opOpen;
    setOpOpen(next);
    if (next && !opChain && !opChainLoading) {
      track("options_chain_view", { ticker: t, contexto }); // qa/47 (Fase 2)
      setOpChainLoading(true);
      store.optionsChain(t).then((r) => setOpChain(r)).catch(() => setOpChain({ providerStatus: "degraded", calls: [], puts: [] })).finally(() => setOpChainLoading(false));
    }
  };

  // UM bundle de dados para TODOS os conceitos deste card. Bundles parciais
  // por dot pareciam mais enxutos e quebravam o encadeamento: seguir "veja
  // também" da confluência para o stop entregava o conceito sem `stop` nem
  // `precoAtual`, e a pessoa recebia texto de manual — a Decisão 3 da spec
  // falhando justamente no caminho construído para ela. O superset é seguro
  // porque o `campos` de cada conceito é allowlist no backend: o que não
  // serve àquele conceito é descartado lá, não aqui.
  const riscoDaPosicao = (pos && pos.stop != null && pos.avg != null)
    ? +(pos.avg - pos.stop).toFixed(2) : null;   // negativo (stop no lucro) o backend recusa
  // Os números do PLANO chegam do TimingBadge (que já os busca) — assim o
  // bundle é um só de verdade e o encadeamento não perde a ancoragem.
  const [dadosTiming, setDadosTiming] = useState(null);
  const dadosDoCard = {
    ticker: t, precoAtual: cur,
    stop: pos ? pos.stop : null, alvo: pos ? pos.alvo : null,
    riscoPorAcao: riscoDaPosicao, rr: rrPos,
    confluencia: sc ? sc.confluencia : null, melhorSetup: sc ? sc.melhorSetup : null,
    fundamento: fundamentoCard ? fundamentoCard.score : null,
    ...(dadosTiming || {}),   // entrada/stop/estado do plano prevalecem
  };
  const myOptionPositions = ((data && data.optionPositions) || []).filter((p) => p.underlying === t);
  // Fase 14 (Plano 06, Rule 2 — correção de escopo): OpcaoContrato nunca foi
  // adaptado para `side`/`lastro` (D-1: reusado sem retrofit, per UI-SPEC) —
  // seu botão único "Vender posição" chama `A.sellOption` → `store.sell_option`,
  // que credita caixa e NUNCA destrava `qtyTravada`. Para uma posição
  // `side==="vendida"` (CALL coberta) isso é semântica errada (deveria
  // DEBITAR ao recomprar) e estrangularia o lastro para sempre. A cadeia
  // legada só pode gerenciar posições SEM `lastro`; toda posição lastreada
  // se gerencia exclusivamente pelo card da proposta (onFechar → fecharLastreada).
  const myOptionPositionsLegado = myOptionPositions.filter((p) => !p.lastro);
  const doBuyOption = async (contrato) => {
    setOpBusy(contrato.contractSymbol);
    try { await A.buyOption(t, contrato, opChain.expiration, buyMeta); }
    finally { setOpBusy(null); }
  };
  const doSellOption = async (contractId) => {
    setOpBusy(contractId);
    try { await A.sellOption(contractId); }
    finally { setOpBusy(null); }
  };

  return (
            // id: alvo do scroll quando o usuário chega por um toque no push.
            // Fase 23 (MOTION-01): entrada só para ticker inédito NESTA montagem da
            // lista — a classe some no render seguinte, e o estado final do keyframe é
            // igual ao estilo natural, então truncar no meio nunca deixa card quebrado.
            <div key={t} id={"ativo-" + t} className={isNovo ? "card-enter" : undefined} style={{ ...card, padding: "14px 15px", ...(ehWatchlist ? { borderTop: `3px solid ${T.accent}` } : null) }}>
              {opOpen ? (
                // ESPINHA: o que sustenta a checagem "opção respeita a leitura do
                // ativo" (Princípio 5/9) continua CONFERÍVEL — números, não um selo.
                <div style={{ padding: "9px 10px", borderRadius: "9px", background: T.bgBase, border: `1px solid ${T.borderFaint}` }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", fontSize: "12px", flexWrap: "wrap", gap: "6px" }}>
                    <span><b style={{ fontFamily: MONO, fontSize: "13px" }}>{t}</b> {q.error ? "—" : "R$ " + price(q.price)} {!q.error && <span style={{ color: T.textFaint }}>({pct(q.change)})</span>}</span>
                  </div>
                  <div style={{ marginTop: "6px", fontSize: "11px", color: T.textMuted, display: "flex", gap: "10px", flexWrap: "wrap", fontFamily: MONO }}>
                    {pos && pos.stop != null && <span>stop <b style={{ color: T.textSecondary }}>{price(pos.stop)}</b></span>}
                    {pos && pos.alvo != null && <span>alvo <b style={{ color: T.textSecondary }}>{price(pos.alvo)}</b></span>}
                    {decM && <span>veredito <b style={{ color: decColor, fontFamily: "inherit" }}>{decM}</b></span>}
                  </div>
                </div>
              ) : (<>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "10px" }}>
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: "7px", flexWrap: "wrap" }}>
                    <span style={{ fontFamily: MONO, fontWeight: 800, fontSize: "16px", letterSpacing: "0.02em" }}>{t}</span>
                    {pos ? <PosPill qty={pos.qty} /> : null}
                    {pos && pos.qtyTravada > 0 ? <TravaPill qty={pos.qtyTravada} cp={cp} /> : null}
                  </div>
                  <div style={{ color: T.textMuted, fontSize: "12px", marginTop: "3px" }}>{name}</div>
                </div>
                <div style={{ display: "flex", alignItems: "flex-start", gap: "9px" }}>
                  <div style={{ textAlign: "right", fontFamily: MONO, minWidth: "72px", flexShrink: 0, whiteSpace: "nowrap" }}>
                    {q.price == null && !q.error && quotesLoading ? (
                      <>
                        <div className="sk" style={{ height: "18px", width: "70px", marginLeft: "auto" }} />
                        <div className="sk" style={{ height: "11px", width: "46px", marginLeft: "auto", marginTop: "6px" }} />
                      </>
                    ) : (
                      <>
                        <div style={{ fontSize: "16px", fontWeight: 700 }}>{q.error ? "—" : "R$ " + price(q.price)}</div>
                        {/* Duas variações diferentes já dividiram este slot sem
                            rótulo: a do DIA (cotação viva) e a do PERÍODO
                            inteiro do snapshot. Mesmo formato, ordens de
                            grandeza distintas — o mesmo papel parecia cair
                            −0,74% numa tela e −11,72% na outra. Cada uma agora
                            diz de que janela está falando. */}
                        <div style={{ fontSize: "12px", fontWeight: 700, color: q.error ? T.textFaint : chColor }}>
                          {q.error ? "sem cotação" : pct(q.change != null ? q.change : q.changePeriodo)}
                        </div>
                        {!q.error && q.change == null && q.changePeriodo != null && (
                          <div style={{ fontSize: "10px", fontWeight: 700, color: T.textFaint, letterSpacing: "0.03em" }}>
                            no período · fechamento{q.source ? " · " + FONTE_LABEL(q.source) : ""}
                          </div>
                        )}
                        {/* ADR-008: princípio #3 do CLAUDE.md — dado de mercado
                            exibe a FONTE. Cotação ao vivo (`q.change`) vem de
                            candle_provider.get_quote(), que segue brapi→Yahoo
                            (o mydata só cobre o histórico diário, `get_history`,
                            ADR-020); sem isso a tela nunca dizia de onde o
                            preço veio. */}
                        {!q.error && q.change != null && q.source && (
                          <div style={{ fontSize: "10px", fontWeight: 700, color: T.textFaint, letterSpacing: "0.03em" }}>
                            {FONTE_LABEL(q.source)}
                          </div>
                        )}
                      </>
                    )}
                  </div>
                  {/* qa/49 (v11): o mini-gráfico vira o ACESSO ao candlestick, à direita do preço */}
                  <button onClick={() => A.openTech && A.openTech(t)} disabled={q.error} aria-label="Abrir gráfico de velas" style={{ background: T.bgBase, border: `1px solid ${T.borderSubtle}`, borderRadius: "9px", padding: "6px 7px 4px", display: "flex", flexDirection: "column", alignItems: "center", gap: "2px" }}>
                    {sc && Array.isArray(sc.spark) && sc.spark.length > 1 ? <Sparkline data={sc.spark} width={44} height={18} /> : <NavIcon id="evolucao" size={18} color={T.textMuted} />}
                    <span style={{ fontSize: "9px", color: T.accent, fontWeight: 800 }}>velas ⤢</span>
                  </button>
                </div>
              </div>

              {/* qa/49 (v11): POSIÇÃO — resumo (em carteira · cotas · PM · resultado) */}
              {pos && (
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", fontSize: "12px", padding: "6px 9px", background: T.bgBase, borderRadius: "8px", marginTop: "10px" }}>
                  <span style={{ color: T.textSecondary, minWidth: 0 }}>em carteira · {pos.qty} cotas · PM {price(pos.avg)}</span>
                  {pnl != null && <span style={{ fontFamily: MONO, fontWeight: 800, whiteSpace: "nowrap", flexShrink: 0, color: pnl >= 0 ? T.positive : T.negative }}>{moneySigned(pnl)} · {pct(pnlPct)}</span>}
                </div>
              )}

              {/* qa/49 (v11): MANCHETE ÚNICA — decisão da mesa (o veredito do plano,
                  já conciliado por decisaoDoModo). Antes competia com o tier/COMPRAR.
                  Fase 42 (HIER-01/D-08): o tier aparece UMA vez, no anel dentro da
                  manchete — a linha de chips antiga (confluência/fundamento/melhorSetup)
                  saiu de aqui para a linha de contexto (HIER-02, abaixo do plano). */}
              {decM ? (
                <SinalChip peso="primario" decision={decM}
                  kicker={operador ? "DECISÃO DA MESA" : "PLANO EDUCACIONAL"}
                  sufixo={pos ? " · você está comprado" : ""}
                  ring={anel} operador={operador}
                  envolverAnel={(no, papel) => (
                    <SetorAlvo setorId="analise" rotulo="a confluência" A={A} didatica={didatica}
                      dados={dadosDoCard} ativo={!!anel}
                      style={papel === "anel" ? { minWidth: 44, minHeight: 44, display: "flex", alignItems: "center", justifyContent: "center" } : undefined}>
                      {no}
                    </SetorAlvo>
                  )} />
              ) : contexto !== "radar" && (
                /* Ausência DITA. Antes este espaço era preenchido com a
                   recomendação da IA, criando uma segunda fonte para a mesma
                   manchete — e a contradição entre telas que isso gera. */
                <div style={{ marginTop: SP[3], background: T.bgBase, borderRadius: "9px", padding: `${SP_OPTICO_CHIP_PRIMARIO.v}px ${SP_OPTICO_CHIP_PRIMARIO.h}px`, border: `1px solid ${T.borderFaint}` }}>
                  <div style={{ fontSize: "10px", letterSpacing: "0.04em", color: T.textFaint }}>{operador ? "DECISÃO DA MESA" : "PLANO EDUCACIONAL"}</div>
                  {/* Claude's Discretion (43-02-PLAN.md Task 2.3): ponto fora da
                      tabela do UI-SPEC, mesma caixa visual da manchete no estado
                      sem decisão — mesmo padding óptico, marginTop no degrau mais
                      próximo (empate 8/12 → SP[3]), marginTop interno 2px→SP[1]
                      (empate 0/4 → arredonda p/ cima). */}
                  <div style={{ fontSize: "13px", color: T.textMuted, marginTop: SP[1] }}>Sem leitura do motor para este ativo agora — toque em ↻ reordenar para varrer de novo.</div>
                </div>
              )}

              {/* F1: TIMING DE ENTRADA logo abaixo da manchete — o estado
                  determinístico (plano diário × barra 15m fechada) em todas as
                  superfícies do card; o próprio badge se cala sem plano. */}
              {/* A via proativa vive numa superfície só (a Watchlist, onde a
                  pessoa acompanha de perto) e numa instância só — a eleição
                  está em `_proativoDono`. O Radar fica de fora: lá o card é
                  vitrine de descoberta, não lugar de parar para aprender. */}
              <TimingBadge t={t} operador={operador} didatica={didatica} A={A}
                dadosDoCard={dadosDoCard} onDadosTiming={setDadosTiming}
                proativo={contexto !== "radar" && overlayLivre}
                vistos={(data && data.config && data.config.conceitosVistos) || []} />

              {/* Fase 42 (HIER-02, D-12): plano por modo, um bloco só — nos DOIS
                  contextos (a mesma sequência vale para watchlist e radar
                  porque é UM render, HIER-02). */}
              <PlanoOperacionalBloco operador={operador} plano={operador && sc ? sc.plano : null} planoMotor={sc ? sc.plano : null}
                motivo={sc && sc.plano ? sc.plano.motivo : null} setup={s0Card}
                close={sc ? sc.close : null} config={data && data.config} />

              {/* Fase 42 (HIER-02, D-01/D-06/D-07): regime + marca de alinhamento
                  (neutra) + fundamento (qualidade, nunca direção) — insumos de
                  contexto, nunca vereditos concorrentes com a manchete. */}
              <LinhaContexto regime={sc ? sc.regime : null} fundamento={fundamentoCard}
                alinhamento={alinhamento} operador={operador} A={A} didatica={didatica} dados={dadosDoCard} />

              {/* ADR-017 Bloco 3: elegibilidade medida do melhor setup — sinal
                  SECUNDÁRIO: última linha antes da cauda, fora da linha de
                  contexto — Fase 42 D-03/D-04; decisão × elegibilidade seguem
                  separadas. */}
              {sc && sc.melhorSetup && (
                <div style={{ marginTop: SP[2] }}>
                  <HistoricoPill historico={sc.setupHistorico} elegivel={sc.setupElegivel} operador={operador} microtexto A={A} didatica={didatica} dados={dadosDoCard} />
                </div>
              )}

              {/* A análise da IA saiu de um snapshot anterior ao que o card
                  está exibindo. Marcar em vez de esconder: sumir com ela seria
                  o mesmo silêncio que deixava leitura velha passar por atual. */}
              {anVencida && (
                <div style={{ marginTop: "9px", padding: "7px 10px", borderRadius: "8px", background: T.bgBase, border: `1px dashed ${T.borderSubtle}` }}>
                  <span style={{ fontSize: "11px", color: T.textMuted }}>
                    ⏳ A leitura da IA abaixo é de outro momento do mercado{an.snapshotAt ? ` (${an.snapshotAt})` : ""} — reanalise para atualizar.
                  </span>
                </div>
              )}
              </>)}

              {/* v2 (ADR-003/004/005): linha de opções — só existe com liquidez
                  confirmada pelo gate (1 chamada leve por card, best-effort).
                  Enquanto a fonte não devolver cadeia da B3, ela não aparece em
                  card nenhum: o estado de indisponibilidade chegou a ser exibido
                  e virou seis avisos idênticos por tela, pior que o silêncio. O
                  porquê da ausência mora no ADR-004, não no card. */}
              {/* ATUALIZADO 2026-09-13 (Fase 28, 28-03): o card de proposta
                  lastreada (o componente do módulo de proposta, ver import no
                  topo do arquivo) e o espaçador de 24px que o separava da
                  cadeia (14-UI-SPEC "Spacing Scale" lg, D-4) saíram daqui — Watchlist/Radar deixaram de ser lugar de
                  abrir/fechar operação lastreada (28-CONTEXT D1). A proposta
                  de um ativo agora vive na aba Opções, sub-aba Operar
                  (`web/src/opcoes/OpcoesScreen.jsx`). ATUALIZADO 2026-09-16
                  (Fase 32, 32-04): o detalhe de posição em Portfólio que era
                  o outro consumidor do módulo (o antigo card de proposta
                  dentro do card de posição em CarteiraScreen, aposentado
                  nesta fase) também saiu — a sub-aba Operar acima é agora o
                  ÚNICO lugar que renderiza proposta lastreada. Sem card
                  acima, o espaçador perdeu o
                  par — a cadeia volta a ser o único filho deste bloco. */}
              {opGate && opGate.liquida && (
                <OpcoesCamada
                  t={t} cur={q.price} open={opOpen} onToggle={toggleOp}
                  chain={opChain} chainLoading={opChainLoading}
                  opContract={opContract} setOpContract={setOpContract}
                  opShowAll={opShowAll} setOpShowAll={setOpShowAll}
                  myPositions={myOptionPositionsLegado} decColor={decColor}
                  onBuy={doBuyOption} onSell={doSellOption} busy={opBusy}
                  rotuloFechado={opProposta && opProposta.proposta ? cp.verCadeiaCompleta : null}
                />
              )}

              {/* qa/49 (v11): CAUDA por contexto — sem children, a cauda da watchlist
                  (posição no risco + histórico + CTAs); com children, a aba pluga a sua.
                  v2: fechada enquanto a camada de opções está aberta — ela reclama o
                  espaço que a identidade do ativo cedeu para a espinha. */}
              {!opOpen && (children || (<>
              {/* POSIÇÃO NO RISCO — a régua reusada do card de posições. */}
              {pos && (pos.stop != null || pos.alvo != null) && (
                <>
                  {/* A régua aparece com stop OU alvo. O setor segue o número
                      EXIBIDO: régua só com alvo É o setor "alvo" — quem armou
                      só o alvo não recebe a explicação de um stop que não está
                      no card (regra herdada do guardião da afordância antiga). */}
                  <SetorAlvo setorId={pos.stop != null ? "risco" : "alvo"}
                    rotulo={pos.stop != null ? "o stop" : "o alvo"}
                    A={A} didatica={didatica} dados={dadosDoCard}>
                    <PlanRuler
                      caption={<span style={SUBLINHADO}>POSIÇÃO NO RISCO</span>}
                      marks={[pos.stop != null && { v: pos.stop, color: T.negative }, pos.alvo != null && { v: pos.alvo, color: T.positive }].filter(Boolean)}
                      cur={cur}
                      curLabel={cur != null ? "agora " + price(cur) : null}
                      legend={[
                        { k: "STOP", v: pos.stop, color: T.negative, sub: pos.stop != null && cur > 0 ? "−" + Math.abs(((cur - pos.stop) / cur) * 100).toFixed(1) + "%" : null },
                        { k: "P. MÉDIO", v: pos.avg },
                        { k: "ALVO", v: pos.alvo, color: T.positive, sub: pos.alvo != null && cur > 0 ? "+" + Math.abs(((pos.alvo - cur) / cur) * 100).toFixed(1) + "%" : null },
                      ]}
                    />
                  </SetorAlvo>
                  {(rrPos != null || diasPos != null || pctCapPos != null) && (
                    <div style={{ display: "flex", gap: "10px", fontSize: "11px", color: T.textSecondary, marginTop: "9px", flexWrap: "wrap" }}>
                      {rrPos != null && (
                        <SetorAlvo setorId="r" rotulo="o R" A={A} didatica={didatica}
                          dados={dadosDoCard} style={{ display: "inline-flex" }}>
                          <span><span style={SUBLINHADO}>{cartaoPosicaoTxt(operador ? "operador" : "estudo", "rr_atual")}</span> <b style={{ color: T.textPrimary, fontWeight: 700 }}>{rrPos.toFixed(1)}</b></span>
                        </SetorAlvo>
                      )}
                      {diasPos != null && <span>· {diasPos} dias</span>}
                      {pctCapPos != null && <span>· {pctCapPos.toFixed(0)}% do patrimônio</span>}
                    </div>
                  )}
                </>
              )}
              {/* FASE 2 (2.3a): linha-resumo do histórico de operações do ativo */}
              {os.n > 0 && (
                <button onClick={() => onToggleOps()} aria-expanded={!!opsOpen} style={{ marginTop: "8px", width: "100%", minHeight: "44px", padding: "7px 10px", borderRadius: "9px", border: `1px solid ${T.borderFaint}`, background: T.bgBase, color: T.textMuted, fontWeight: 700, fontSize: "12px", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                  <span>{os.n} op{os.n > 1 ? "s" : ""} · <span style={{ fontFamily: MONO, color: os.pnl >= 0 ? T.positive : T.negative }}>{pct(os.pct)} acum.</span></span>
                  <span aria-hidden>{opsOpen ? "▴" : "▾"}</span>
                </button>
              )}
              {/* FASE 2 (2.3b+c): detalhe — sparkline com ▲/▼ + tabela de operações */}
              {opsOpen && os.n > 0 && (
                <div style={{ marginTop: "8px", padding: "10px 11px", borderRadius: "10px", background: T.bgBase, border: `1px solid ${T.borderFaint}` }}>
                  {opsSpark ? <OpsSparkline candles={opsSpark} ops={os.ops} /> : <div className="sk" style={{ height: "44px", width: "100%" }} />}
                  <div style={{ marginTop: "8px" }}>
                    {os.ops.map((h, i) => (
                      <div key={i} style={{ display: "flex", gap: "8px", alignItems: "center", padding: "6px 0", borderTop: i ? `1px solid ${T.borderFaint}` : "none", fontFamily: MONO, fontSize: "12px" }}>
                        <span style={{ flex: 1.5, color: T.textFaint }}>{String(h.date || "").slice(0, 10)}</span>
                        <span style={{ flex: 1, fontWeight: 800, color: ehVencimentoOpcao(h) ? T.textFaint : (h.type === "COMPRA" ? T.positive : T.negative) }}>{ehVencimentoOpcao(h) ? "◆ vencimento" : (h.type === "COMPRA" ? "▲ compra" : "▼ venda")}</span>
                        <span style={{ flex: 0.7, textAlign: "right", color: T.textSecondary }}>{h.qty}</span>
                        <span style={{ flex: 1, textAlign: "right", color: T.textSecondary }}>R$ {price(h.price)}</span>
                        <span style={{ flex: 1, textAlign: "right", fontWeight: 700, color: h.pnl == null ? T.textFaint : h.pnl >= 0 ? T.positive : T.negative }}>{h.pnl == null ? "—" : moneySigned(h.pnl)}</span>
                      </div>
                    ))}
                  </div>
                  {os.n > 0 && <div style={{ fontSize: "10px", color: T.textFaint, marginTop: "7px" }}>Resultado realizado sobre o custo comprado — estudo, não recomendação.</div>}
                </div>
              )}

              {an.modelLabel && expanded && <div style={{ marginTop: "10px", display: "inline-flex", alignItems: "center", gap: "6px", padding: "6px 8px", borderRadius: "999px", background: T.bgBase, border: `1px solid ${T.borderSubtle}`, color: T.textMuted, fontSize: "11px" }}>Modelo: <b style={{ color: T.textSecondary }}>{an.modelLabel}</b>{an.candlesSentToLLM ? <span>· {an.candlesSentToLLM} candles enviados</span> : null}</div>}
              {/* BLOCO C1 — CTA ÚNICO pós-análise, condicionado à LEITURA:
                  favorável → sugestão de quantidade; neutra → sem sugestão;
                  desfavorável → discreto + aviso (nunca sugerir qtd contra a leitura). */}
              {!an.loading && hasAnalysis(an) && q.price != null && (() => {
                const rec = ((an.kpis && an.kpis.recomendacao) || "").toLowerCase();
                const boa = rec.includes("alta");
                const ruim = rec.includes("baixa") || rec.includes("não operar") || rec.includes("nao operar");
                if (boa) {
                  const qs = suggestedQty(data.cash, q.price, (data.profile || {}).risco);
                  return (
                    <button onClick={() => A.openBuy(t, qs, buyMeta)} style={{ marginTop: "10px", width: "100%", minHeight: "44px", padding: "9px", borderRadius: "10px", border: `1px solid ${T.positive}`, background: T.positiveTint10, color: T.positive, fontWeight: 800, fontSize: "13px" }}>
                      {cp.btnComprar} · sugestão {qs} ações
                    </button>
                  );
                }
                if (ruim) {
                  return (
                    <div style={{ marginTop: "10px" }}>
                      <div style={{ fontSize: "11px", color: T.textFaint, lineHeight: 1.5, marginBottom: "6px" }}>A leitura atual não favorece entrada — se quiser praticar mesmo assim, é modo estudo, sem sugestão de quantidade.</div>
                      <button onClick={() => A.openBuy(t, undefined, buyMeta)} style={{ width: "100%", minHeight: "44px", padding: "8px", borderRadius: "10px", border: `1px dashed ${T.borderSubtle}`, background: "transparent", color: T.textFaint, fontWeight: 700, fontSize: "12px" }}>
                        Simular mesmo assim
                      </button>
                    </div>
                  );
                }
                return (
                  <button onClick={() => A.openBuy(t, undefined, buyMeta)} style={{ marginTop: "10px", width: "100%", minHeight: "44px", padding: "9px", borderRadius: "10px", border: `1px solid ${T.borderSubtle}`, background: T.bgBase, color: T.textSecondary, fontWeight: 700, fontSize: "13px" }}>
                    {/* A leitura da IA vivia AQUI, a dois centímetros da
                        manchete determinística — quando discordavam, a
                        contradição estava no mesmo card. A manchete acima já
                        diz a decisão; o botão não repete nem concorre. */}
                    {cp.btnComprar}…
                  </button>
                );
              })()}

              {/* qa/49 (v11): KpiBlock removido — decisão virou manchete única e
                  direção/convicção/qualidade viraram chips no setor Análise.
                  Correção (2026-09-27, Fase 43, D-01): os chips NÃO foram
                  para o setor Análise — sumiram de todas as telas na Fase
                  42. Voltaram em AnalysisView (linha Leitura da IA), nunca
                  neste card. */}
              {an.loading && (
                <div style={{ marginTop: "12px" }}>
                  <SweepGauge compact label={"Analisando " + t} steps={["consultando histórico", "calculando indicadores", "IA lendo as 5 famílias"]} />
                </div>
              )}

              {/* FASE 3 (mock v2): sem análise ainda → CTA neutro de compra (o
                  contextual pós-análise já existe acima, no bloco C1) */}
              {!hasAnalysis(an) && !an.loading && (
                /* Onda F (2026-10-08): sob não operar do motor, a CTA cai para o estilo secundário (mesmo do Radar); texto e ação não mudam. */
                <button onClick={() => A.openBuy(t, undefined, buyMeta)} disabled={q.error || q.price == null} style={{ marginTop: "12px", width: "100%", minHeight: "44px", padding: "10px", borderRadius: "10px", ...((ehWatchlist && !naoOperar) ? { border: `1px solid ${T.accent}`, background: T.accent, color: T.onAccent, fontWeight: 800, opacity: (q.error || q.price == null) ? 0.6 : 1 } : { border: `1px solid ${T.borderSubtle}`, background: T.bgBase, color: T.textSecondary, fontWeight: 700 }), fontSize: "13px" }}>{cp.btnComprar}…</button>
              )}
              {expanded && hasAnalysis(an) && (
                <div style={{ marginTop: "11px", paddingTop: "12px", borderTop: `1px solid ${T.borderSubtle}` }}>
                  <AnalysisView an={an} operador={operador} />
                </div>
              )}
              {/* FASE 3 (mock v2): ações secundárias viram LINHA DE LINKS —
                  fim da pilha de botões; a compra é a única ação-bloco. */}
              <div style={{ display: "flex", gap: "14px", alignItems: "center", marginTop: "12px", paddingTop: "9px", borderTop: `1px solid ${T.borderFaint}` }}>
                <button onClick={() => A.analyze(t)} disabled={an.loading} style={{ background: "transparent", border: "none", padding: "6px 0", color: T.accent, fontSize: "12px", fontWeight: 800, display: "flex", alignItems: "center", gap: "5px" }}>
                  {/* qa/34: chave órfã btnAnalise finalmente ligada — "Estudar este
                      ativo" × "Plano completo" (antes: "Analisar com IA" fixo). */}
                  {an.loading ? <><Spinner size={11} color={T.accent} /> analisando…</> : <><NavIcon id="brilho" size={13} color="currentColor" />{hasAnalysis(an) ? "Reanalisar" : cp.btnAnalise}</>}
                </button>
                <button onClick={() => A.openTech(t)} disabled={q.error} style={{ background: "transparent", border: "none", minHeight: "44px", padding: "6px 0", color: T.textMuted, fontSize: "12px", fontWeight: 700, display: "inline-flex", alignItems: "center", gap: "5px" }}><NavIcon id="evolucao" size={13} color="currentColor" /> Indicadores</button>
                {hasAnalysis(an) && (
                  <button onClick={() => A.toggleExpand(t)} aria-expanded={!!expanded} style={{ background: "transparent", border: "none", padding: "6px 0", color: T.textMuted, fontSize: "12px", fontWeight: 700, marginLeft: "auto" }}>
                    {expanded ? "Ocultar análise ▴" : "Ver análise ▾"}
                  </button>
                )}
              </div>
              </>))}
            </div>
  );
}

function MercadoScreen({ ctx }) {
  // FASE 2 (2.3): a aba vira WATCHLIST — ordenada PERMANENTEMENTE por
  // oportunidade (confluência do STU, melhor → pior); filtro secundário por
  // direção; histórico de operações por ativo (formatos a+b no card, c no
  // detalhe expandido). A análise N2 segue abrindo como detalhe do card.
  const { data, quotes, analysis, expanded, analysisModel, setAnalysisModel, A, quotesAt, quotesLoading, wlScan, wlScanLoading, cp, wlQuota } = ctx;
  const operador = ctx.operador; // qa/40: pill de decisão por modo — FIX-C21: lê a fonte única
  const [dirFilter, setDirFilter] = useState("todos");   // todos | alta | baixa | neutro
  const [opsOpen, setOpsOpen] = useState({});            // ticker -> histórico aberto
  const [sparks, setSparks] = useState({});              // ticker -> candles (lazy)
  // Fase 23 (MOTION-01): tickers já renderizados NESTA montagem da lista.
  // `useRef`, não `useState`: marcar "visto" não pode disparar re-render.
  // Não é persistido — "inédito" é relativo à sessão de visualização, e
  // trocar de aba DESMONTA a tela ({tab === "..." && <...>}), zerando o
  // conjunto de propósito.
  const vistosRef = useRef(new Set());
  const isNovo = (t) => !vistosRef.current.has(t);
  useEffect(() => { A.refreshWlScan(); }, []);           // eslint-disable-line react-hooks/exhaustive-deps
  const scanBy = {};
  ((wlScan && wlScan.results) || []).forEach((r) => { scanBy[r.ticker] = r; });
  const dirOf = (t) => {
    const v = ((scanBy[t] || {}).veredito || "");
    if (v === "Estudar alta") return "alta";
    if (v === "Estudar baixa") return "baixa";
    return "neutro";
  };
  const wl = [...data.watchlist]
    .sort((a, b) => ((scanBy[b] || {}).confluencia || 0) - ((scanBy[a] || {}).confluencia || 0)
      || ((scanBy[b] || {}).score_tecnico || 0) - ((scanBy[a] || {}).score_tecnico || 0)
      || a.localeCompare(b))
    .filter((t) => dirFilter === "todos" || dirOf(t) === dirFilter);
  // O commit é EFEITO, nunca render: com React.StrictMode (main.jsx) o corpo
  // do componente roda 2x por render em dev; mutar o Set durante o render
  // faria a 2ª passada ler "já visto" e a animação nunca apareceria.
  useEffect(() => { wl.forEach((t) => vistosRef.current.add(t)); });
  const emCarteira = new Set((data.positions || []).map((p) => p.t));
  const toggleOps = async (t) => {
    const next = !opsOpen[t];
    setOpsOpen((x) => ({ ...x, [t]: next }));
    if (next && !sparks[t]) {
      try {
        const r = await store.technicals(t, (data.config && data.config.candlePeriod) || undefined);
        setSparks((x) => ({ ...x, [t]: (r && r.candles) || [] }));
      } catch { /* sparkline é bônus */ }
    }
  };
  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "12px", marginBottom: "6px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "2px", minWidth: 0 }}>
          <h1 style={{ margin: 0, fontSize: "24px", fontWeight: 700, letterSpacing: "-0.01em", fontFamily: DISPLAY }}>{cp.tituloWatchlist}</h1>
          <InfoDot onClick={A.openAbout} />
        </div>
        <div style={{ display: "flex", gap: "8px" }}>
          {/* v2 (ADR-003/004/005): botão isolado removido — a camada de opções
              agora vive dentro de cada AtivoCard (linha ⚡ opções, com gate de
              liquidez), substituindo este acesso genérico (proposta §2). */}
          <IconBtn label="Atualizar cotações" onClick={A.refreshQuotes} busy={quotesLoading}>↻</IconBtn>
          <IconBtn label="Editar watchlist" onClick={A.openCatalog}>✎</IconBtn>
        </div>
      </div>
      {/* qa/34: subtítulo na voz do modo ("em estudo" × "monitorados"). */}
      <p style={{ margin: "0 0 12px", color: T.textMuted, fontSize: "13px", maxWidth: "560px", lineHeight: 1.55 }}>
        {cp.subtituloWatchlist}{quotesAt ? "  ·  cotações " + quotesAt : ""}
        <QuotaSeg quota={wlQuota} count={(data.watchlist || []).length} prefix="  ·  ativos: " />
      </p>
      {/* Fase 38 (38-05, KB-02): link "saiba mais" fixo (D-07/D-08) — mesmo
          portão do precedente de Portfólio (diversificacao, ~L4275). */}
      {ctx.didatica && ctx.didatica.ligada && verbeteDoCatalogo(ctx.kbCatalogo, ANCORAS_KB.mercado) && (
        <div style={{ marginBottom: "12px" }}>
          <button type="button" onClick={() => A.abrirVerbeteKb(ANCORAS_KB.mercado)} style={{ background: "transparent", border: "none", padding: 0, marginTop: "6px", color: T.accent, fontWeight: 700, fontSize: "12px", textDecoration: "none" }}>{cp.saibaMais}</button>
        </div>
      )}
      {/* FASE 2 (2.3): filtro secundário por direção — a ordenação por
          oportunidade é permanente e não compete com ordenação manual. */}
      {data.watchlist.length > 1 && (
        <div style={{ display: "flex", alignItems: "center", gap: "7px", marginBottom: "12px", flexWrap: "wrap" }}>
          {[["todos", "Todos"], ["alta", cp.filtroAlta], ["baixa", cp.filtroBaixa], ["neutro", "Neutros"]].map(([id, label]) => (
            <button key={id} onClick={() => setDirFilter(id)} style={{ minHeight: "44px", padding: "7px 12px", borderRadius: "999px", border: `1px solid ${dirFilter === id ? T.accent : T.borderSubtle}`, background: dirFilter === id ? T.accentTint : T.bgBase, color: dirFilter === id ? T.accent : T.textMuted, fontWeight: 700, fontSize: "12px" }}>{label}</button>
          ))}
          {wlScanLoading && <span style={{ fontSize: "11px", color: T.textFaint }}>atualizando oportunidade…</span>}
          {!wlScanLoading && <button onClick={A.refreshWlScan} style={{ background: "transparent", border: "none", color: T.textFaint, fontSize: "11px", fontWeight: 700, padding: "6px" }}>↻ reordenar</button>}
        </div>
      )}
      <div style={{ ...card, padding: "12px", marginBottom: "14px", background: T.bgPanel }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", marginBottom: "9px" }}>
          <div>
            <div style={{ fontSize: "11px", color: T.textFaint, letterSpacing: "0.06em" }}>MODELO DE ANÁLISE</div>
            {/* Mesma doutrina de server/app/skill_ref.py (PRINCIPIOS item 1):
                mudança de redação ali deve refletir aqui. */}
            <div style={{ fontSize: "12px", color: T.textMuted, marginTop: "2px" }}>O backend calcula; a LLM interpreta os dados históricos.</div>
          </div>
        </div>
        <div data-sem-gesto-voltar style={carouselTrackStyle({ gap: "8px", paddingBottom: "2px" })}>
          {TECH_MODELS.map(([id, label, sub]) => (
            <button key={id} onClick={() => setAnalysisModel(id)} style={{ ...carouselItemStyle("start"), minWidth: "118px", minHeight: "48px", padding: "8px 10px", borderRadius: "12px", border: `1px solid ${analysisModel === id ? T.accent : T.borderSubtle}`, background: analysisModel === id ? T.accentTint : T.bgBase, color: analysisModel === id ? T.accent : T.textSecondary, textAlign: "left", fontWeight: 800 }}>
              <span style={{ display: "block", fontSize: "12px" }}>{label}</span>
              <span style={{ display: "block", fontSize: "10px", color: T.textFaint, fontWeight: 600, marginTop: "2px" }}>{sub}</span>
            </button>
          ))}
        </div>
      </div>

      {wl.length === 0 && (
        <div style={{ background: T.bgCard, border: `1px dashed ${T.borderDashed}`, borderRadius: "12px", padding: "34px 20px", textAlign: "center" }}>
          <div style={{ fontSize: "16px", fontWeight: 700 }}>{ctx.cp.vazioWatchlist}</div>
          <p style={{ margin: "8px auto 16px", color: T.textMuted, fontSize: "13px", maxWidth: "380px", lineHeight: 1.5 }}>Escolha entre as 20 blue chips do catálogo quais ativos quer acompanhar. A seleção fica salva.</p>
          <button onClick={A.openCatalog} style={{ padding: "10px 18px", borderRadius: "8px", border: `1px solid ${T.accent}`, background: T.accentTint, color: T.accent, fontWeight: 700, fontSize: "13px" }}>Escolher ativos →</button>
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(300px,1fr))", gap: "14px" }}>
        {wl.map((t) => {
          const q = quotes[t] || {};
          const an = analysis[t] || {};
          const name = (data.catalog.find((c) => c.t === t) || {}).n || t;
          const chColor = (q.change || 0) >= 0 ? T.positive : T.negative;
          // FASE 2 (2.3): dados de oportunidade do STU + histórico do ativo
          const sc = scanBy[t];
          const rotuloDec = decisaoDoModo(sc, operador); // qa/40: mesa mostra a decisão do plano
          const [vColor, vBg] = REC_STYLE[rotuloDec] || [T.textMuted, T.bgBase];
          // ADR-017 Decisão 1 (achado ABEV3, 2026-09-07): `setup`/`lado`/
          // `gatilho`/`invalidacao` do meta de entrada vêm do MESMO setup
          // operável — `metaDeEntrada` casa por nome contra `melhorSetup`
          // (fonte já filtrada pelo backend), nunca de `setups[0]` cru.
          const buyMeta = sc ? metaDeEntrada(sc) : undefined;
          const os = opsSummary(data.history, t);
          // qa/49 (v11): dados da posição p/ o hero (régua reusada do card de posições)
          const pos = (data.positions || []).find((p) => p.t === t);
          const cur = q.price != null ? q.price : (pos ? pos.avg : null);
          const pnl = pos && cur != null ? (cur - pos.avg) * pos.qty : null;
          const pnlPct = pos && cur != null && pos.avg > 0 ? (cur / pos.avg - 1) * 100 : null;
          const rrPos = pos && pos.stop != null && pos.alvo != null && cur != null && cur > pos.stop ? (pos.alvo - cur) / (cur - pos.stop) : null;
          const diasPos = pos ? daysSince(openedAt(data.history, t, pos)) : null;
          const patrimonio = (data.cash || 0) + (data.positions || []).reduce((s, pp) => s + pp.qty * (((quotes[pp.t] || {}).price) || pp.avg || 0), 0);
          const pctCapPos = pos && patrimonio > 0 && cur != null ? (pos.qty * cur / patrimonio) * 100 : null;
          const fscore = an.fundamento && an.fundamento.score;
          // manchete única: decisão do plano (scan) e, sem scan, a recomendação da IA
          // UMA FONTE PARA A MANCHETE. Antes, sem plano determinístico, a
          // manchete caía na `recomendacao` da IA — enquanto o Radar sempre usou
          // o motor. Mesmo ativo, mesmo lugar da tela, fontes diferentes: era
          // possível ler uma coisa aqui e outra lá. A IA explica, não decide
          // (também é o que o guardrail regulatório exige). Sem plano, a
          // ausência é DITA logo abaixo, não preenchida com opinião.
          const decM = rotuloDec || null;
          // A análise da IA foi escrita sobre um snapshot; se o motor já está
          // em outro, ela é leitura de outro momento e precisa dizer isso.
          const anVencida = !!(an.snapshotId && sc && sc.snapshotId && an.snapshotId !== sc.snapshotId);
          const [decColor, decBg] = REC_STYLE[decM] || [vColor, vBg];
          return <AtivoCard key={t} vm={{ t, q, an, name, chColor, sc, pos, cur, pnl, pnlPct, rrPos, diasPos, pctCapPos, fscore, decM, decColor, decBg, anVencida, os, buyMeta, operador, quotesLoading, expanded: !!expanded[t], opsOpen: !!opsOpen[t], opsSpark: sparks[t], onToggleOps: () => toggleOps(t), A, cp, data, didatica: ctx.didatica, overlayLivre: ctx.overlayLivre, isNovo: isNovo(t) }} contexto="watchlist" />;
        })}
      </div>
    </div>
  );
}

// Fase 50 (D-04/D-10/D-17): popup INDIVIDUAL de stop/alvo de UM ativo da carteira.
// Os números exibidos e aplicados são SÓ os do motor (setups.marcos_*, via
// store.marcos, rota gratuita; o N3 devolve os mesmos em r.marcos). A IA
// (prompts.carteiraStopAlvo + BYOK) só EXPLICA — nunca escolhe o número. Aplicar
// fica SEMPRE habilitado (parecer não é veto); a recusa do motor aparece aqui
// dentro, em role="alert". Falha de rede: "—" + o motivo, nunca número estimado.
function origemMarcoTxt(modo, eixo, valor) {
  if (!valor) return "";
  try { return marcosPlanoTxt(modo, "origem_" + eixo + "_" + valor); } catch { return ""; }
}
function StopAlvoModal({ ctx }) {
  const { data, quotes, stopAlvo, stopAlvoFor, A } = ctx;
  const t = stopAlvoFor;
  const modo = ctx.operador ? "operador" : "estudo";
  const [busca, setBusca] = useState({ loading: true, data: null, error: null });
  const [recusa, setRecusa] = useState(null);
  const [recalculado, setRecalculado] = useState(false);
  const pos = t ? (data.positions || []).find((p) => p.t === t) : null;
  const q = t ? (quotes[t] || {}) : {};
  const precoRef = q.price != null ? q.price : null;
  const avgRef = pos ? pos.avg : null;
  useEffect(() => {
    if (!t) return undefined;
    let vivo = true;
    setBusca({ loading: true, data: null, error: null });
    setRecusa(null);
    setRecalculado(false);
    store.marcos(t, { preco: precoRef != null ? precoRef : undefined, avg: avgRef != null ? avgRef : undefined })
      .then((m) => { if (vivo) setBusca({ loading: false, data: m, error: null }); })
      .catch((e) => { if (vivo) setBusca({ loading: false, data: null, error: (e && e.message) || String(e) }); });
    return () => { vivo = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [t]);
  if (!t) return null;
  const r = (stopAlvo && stopAlvo[t]) || {};
  const loading = !!r.loading;
  // Decisão do Alex (10/08/2026): a IA pode DESACONSELHAR, nunca vetar a
  // proteção. `operar === false` é parecer exibido como aviso; o Aplicar segue.
  const aguardar = r.operar === false;
  // marcos do N3 (mesmos números do motor) têm precedência; senão a busca gratuita.
  // quick 261026-epr: depois de recalcular no preço atual vale o que o usuário acabou de pedir.
  const m = (!recalculado && r.marcos && r.marcos.valido !== undefined) ? r.marcos : busca.data;
  const recalcular = () => {
    setRecusa(null); setBusca({ loading: true, data: null, error: null }); setRecalculado(true);
    store.marcos(t, { preco: precoRef != null ? precoRef : undefined, avg: avgRef != null ? avgRef : undefined, recalcular: true })
      .then((d) => setBusca({ loading: false, data: d, error: null }))
      .catch((e) => setBusca({ loading: false, data: null, error: (e && e.message) || String(e) }));
  };
  const stop = m && m.valido ? m.stop : null;
  const alvo = m && m.valido ? m.alvo : null;
  const rrTxt = m && m.valido && m.rr != null ? m.rr + ":1" : "—";
  const why = r.explicacao || "";
  // D-14: a gestão automática só roda no servidor; no iPhone sem sessão o toggle
  // não teria efeito, então nem aparece.
  const gestaoVisivel = !!(pos && pos.stop != null) && (!isNative || hasSession());
  const gestaoLigada = !!(pos && pos.gestaoAuto !== false);
  const apply = () => {
    setRecusa(null);
    if (busca.loading && !m) { setRecusa(marcosPlanoTxt(modo, "modal_marcos_calculando")); return; }
    if (!m) { setRecusa(busca.error || marcosPlanoTxt(modo, "modal_marcos_indisponiveis")); return; }
    if (!m.valido) { setRecusa(m.motivo || "O motor não conseguiu calcular marcos válidos agora."); return; }
    A.applyStopAlvoFor(t, m.stop, m.alvo, setRecusa);
  };
  const stopOrigem = m && m.valido ? origemMarcoTxt(modo, "stop", m.origemStop) : "";
  const alvoOrigem = m && m.valido ? origemMarcoTxt(modo, "alvo", m.origemAlvo) : "";
  return (
    <div onClick={A.closeStopAlvo} style={{ position: "fixed", inset: 0, zIndex: 55, background: T.scrim, display: "flex", alignItems: "center", justifyContent: "center", padding: "18px" }}>
      <div onClick={(e) => e.stopPropagation()} style={{ width: "100%", maxWidth: "480px", maxHeight: "86vh", display: "flex", flexDirection: "column", ...card, borderRadius: "14px" }}>
        <div style={{ padding: "16px 18px", borderBottom: `1px solid ${T.borderSubtle}` }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px" }}>
            <div style={{ fontSize: "16px", fontWeight: 700, fontFamily: MONO }}>{t} · {marcosPlanoTxt(modo, "modal_titulo")}</div>
            {loading && <SweepGauge compact label={marcosPlanoTxt(modo, "modal_ia_gauge")} steps={["ATR, suportes e resistências", "leitura dos marcos do motor", "explicação"]} />}
          </div>
          <div style={{ fontSize: "13px", color: T.textMuted, marginTop: "4px", lineHeight: 1.5 }}>{marcosPlanoTxt(modo, "modal_ia_explica")}</div>
          {/* qa/35 (P1): o hash saiu; a data dos dados é o que importa pro usuário. */}
          {r.snapshotAt && <div style={{ fontFamily: MONO, fontSize: "11px", color: T.textFaint, marginTop: "5px" }}>Análise baseada nos dados de {r.snapshotAt}</div>}
        </div>
        <div style={{ padding: "16px 18px", overflowY: "auto" }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", marginBottom: "10px" }}>
            <span style={{ fontSize: "11px", fontWeight: 700, letterSpacing: "0.04em", color: busca.loading ? T.textMuted : aguardar ? T.textSecondary : T.accent }}>
              {busca.loading ? marcosPlanoTxt(modo, "modal_calculando") : aguardar ? marcosPlanoTxt(modo, "modal_parecer_aguardar") : marcosPlanoTxt(modo, "modal_calculo_motor")}
            </span>
            {q.price != null && <span style={{ fontFamily: MONO, fontSize: "12px", color: T.textMuted }}>atual R$ {price(q.price)}</span>}
          </div>
          <button type="button" onClick={recalcular} disabled={busca.loading} style={{ minHeight: 44, marginBottom: "10px", padding: "8px 12px", borderRadius: "8px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 600, fontSize: "12px" }}>{marcosPlanoTxt(modo, "modal_recalcular")}</button>
          {aguardar && (
            /* O parecer vira AVISO — os números ficam. Proteger posição nunca
               é proibido; a decisão de aplicar segue sendo da pessoa. */
            <div style={{ marginBottom: "11px", padding: "10px 12px", borderRadius: "10px", background: T.bgBase, border: `1px dashed ${T.borderSubtle}`, fontSize: "12px", color: T.textSecondary, lineHeight: 1.55 }}>
              A leitura da IA é de <b>não abrir/não manter</b> esta operação agora. Ainda assim, os níveis de proteção continuam disponíveis — definir stop é sempre uma opção sua.
            </div>
          )}
          <div style={{ display: "flex", gap: "14px" }}>
            <div style={{ flex: 1, padding: "11px 12px", borderRadius: "10px", background: T.bgBase, border: `1px solid ${T.negative}` }}>
              <div style={{ fontSize: "10px", color: T.textFaint, letterSpacing: "0.04em" }}>STOP</div>
              <div style={{ fontFamily: MONO, fontWeight: 700, fontSize: "17px", color: T.negative }}>{stop != null ? "R$ " + price(stop) : "—"}</div>
              {stopOrigem && <div style={{ marginTop: "4px", fontSize: "11px", color: T.textMuted, lineHeight: 1.45 }}>{stopOrigem}</div>}
            </div>
            <div style={{ flex: 1, padding: "11px 12px", borderRadius: "10px", background: T.bgBase, border: `1px solid ${T.positive}` }}>
              <div style={{ fontSize: "10px", color: T.textFaint, letterSpacing: "0.04em" }}>ALVO</div>
              <div style={{ fontFamily: MONO, fontWeight: 700, fontSize: "17px", color: T.positive }}>{alvo != null ? "R$ " + price(alvo) : "—"}</div>
              {alvoOrigem && <div style={{ marginTop: "4px", fontSize: "11px", color: T.textMuted, lineHeight: 1.45 }}>{alvoOrigem}</div>}
            </div>
          </div>
          <div style={{ marginTop: "10px", fontSize: "12px", color: T.textSecondary, lineHeight: 1.55 }}>
            <span style={{ fontFamily: MONO, fontWeight: 700 }}>{cartaoPosicaoTxt(modo, "rr_plano")}: {rrTxt}</span>
          </div>
          {m && m.valido && m.parecer && (
            /* Parecer do motor (R:R de entrada abaixo do mínimo): aviso, não veto (D-12). */
            <div style={{ marginTop: "8px", padding: "10px 12px", borderRadius: "10px", background: T.bgBase, border: `1px dashed ${T.borderSubtle}`, fontSize: "12px", color: T.textSecondary, lineHeight: 1.55 }}>
              {m.parecer}
            </div>
          )}
          {m && !m.valido && m.motivo && <div style={{ marginTop: "8px", fontSize: "12px", color: T.textMuted, lineHeight: 1.5 }}>{m.motivo}</div>}
          {!m && busca.error && <div style={{ marginTop: "8px", fontSize: "12px", color: T.textMuted, lineHeight: 1.5 }}>{busca.error}</div>}
          {gestaoVisivel && (
            <label style={{ marginTop: "12px", minHeight: 44, display: "flex", alignItems: "flex-start", gap: "10px", fontSize: "12px", color: T.textSecondary, lineHeight: 1.5, cursor: "pointer" }}>
              <input type="checkbox" checked={gestaoLigada} onChange={(e) => A.setGestaoAuto(t, e.target.checked, setRecusa)} style={{ width: 22, height: 22, flex: "0 0 auto", marginTop: 1 }} />
              <span>{marcosPlanoTxt(modo, "gestao_toggle")}</span>
            </label>
          )}
          {why && <div style={{ marginTop: "13px", fontSize: "13px", color: T.textSecondary, lineHeight: 1.6 }}><Markdown text={why} /></div>}
          {Array.isArray(r.riscos) && r.riscos.length > 0 && <ul style={{ margin: "8px 0 0", paddingLeft: "18px", fontSize: "12px", color: T.textMuted, lineHeight: 1.5 }}>{r.riscos.map((x, i) => <li key={i}>{x}</li>)}</ul>}
          {r.quandoRevisar && <div style={{ marginTop: "8px", fontSize: "12px", color: T.textMuted, lineHeight: 1.5 }}>{r.quandoRevisar}</div>}
          {r.error && <div style={{ marginTop: "10px", fontSize: "12px", color: T.textFaint, lineHeight: 1.5 }}>IA indisponível ({r.error}) — os marcos acima são do motor e valem sem a explicação.</div>}
          <div style={{ marginTop: "13px", fontSize: "11px", color: T.textFaint, lineHeight: 1.5 }}>{marcosPlanoTxt(modo, "modal_decisao_sua")}</div>
          {recusa && (
            <div role="alert" style={{ marginTop: "12px", padding: "10px 12px", borderRadius: "10px", background: T.bgBase, border: `1px solid ${T.negative}`, fontSize: "12px", color: T.textPrimary, lineHeight: 1.55 }}>
              <b>{marcosPlanoTxt(modo, "modal_recusa_titulo")}</b> {recusa}
            </div>
          )}
        </div>
        <div style={{ padding: "14px 18px", borderTop: `1px solid ${T.borderSubtle}`, display: "flex", gap: "9px", justifyContent: "flex-end" }}>
          <button onClick={A.closeStopAlvo} style={{ minHeight: 44, padding: "10px 16px", borderRadius: "8px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 600, fontSize: "13px" }}>Fechar</button>
          <button onClick={apply} style={{ minHeight: 44, padding: "10px 18px", borderRadius: "8px", border: `1px solid ${T.accent}`, background: T.accent, color: T.onAccent, fontWeight: 800, fontSize: "13px" }}>Aplicar em {t}</button>
        </div>
      </div>
    </div>
  );
}

// Fase 32 (32-04, 2026-09-16): `PropostaDaPosicao` (o detalhe de proposta
// dentro do card de UMA posição, Fase 18 NAV-02) foi REMOVIDA — App.jsx não
// define nem renderiza mais nenhum bloco de opções por posição. O que ela
// fazia — mostrar a proposta lastreada da posição selecionada, com suporte a
// N candidatos lado a lado (Fase 19, MULTI-02) — foi PORTADO para
// `SubAbaOperar`, dentro da sub-aba Operar da aba Opções
// (web/src/opcoes/OpcoesScreen.jsx). A descoberta a partir de Posições agora
// é a linha de chamada única `LinhaChamadaOpcoes` (D-01, Plano 32-03) —
// quem procurar o card de proposta aqui embaixo do card de posição não vai
// achar um bug, vai achar esta nota.

// Fase 30 (Plano 04, D4): busca cross-posição do top-4 de venda coberta
// (ranking determinístico, custo zero, D6) e, só por toque explícito, a
// narração de IA sobre essas mesmas 4 (cota de /api/analyze, D6).
//
// Fase 32 (32-02), Decisão A: o hook subiu para App() (chamado UMA vez,
// exposto por ctx.curadoria às duas telas que precisam do MESMO dado —
// D-03) e o fetch passa a ser CONDICIONAL. `ativo` é a flag monotônica
// controlada por App() (liga ao visitar Posições ou Opções, nunca desliga,
// nunca dispara em boot puro — ver o efeito em App()). Sem essa guarda, o
// hook rodaria em TODO boot do app, inclusive para quem nunca abre as duas
// telas: aumento real de consumo contra `mydata_budget` (ADR-008), que o
// `_curadoria_top`/`_curadoria_scan_posicao` do backend consome mesmo sendo
// custo ZERO de IA/MCP. Com a flag, o resultado é ZERO chamadas para quem
// nunca visita as telas (igual a hoje) e UMA busca por sessão para quem
// visita — menos que hoje, que refazia a busca a cada remount de
// CarteiraScreen. `recarregar()` é o único jeito de repetir a busca depois
// da primeira — ligado a exatamente dois eventos deliberados (botão "Tentar
// de novo" do estado de erro, e o fim de uma execução bem-sucedida no
// painel inline), nunca a um efeito de montagem.
function useCuradoria(ativo) {
  const [top, setTop] = useState([]);
  const [meta, setMeta] = useState(null);
  // Nasce false (não true): com a flag desligada não há busca em voo, e a
  // tela não pode mostrar "Verificando…" para sempre. O estado "ainda não
  // buscou nada" (distinto de "buscou e top ficou vazio") passa a ser
  // expresso por `concluido`, abaixo — WR-01 (32-REVIEW.md), corrigido na
  // quick 260916-cod: `useState(!!ativo)` aqui seria NO-OP (só roda no
  // mount de App(), quando `ativo` é sempre false) — por isso a correção
  // não mexe neste estado, cria um novo.
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState(false);
  // WR-01 (32-REVIEW.md, 2026-09-16): true só depois que a PRIMEIRA busca
  // terminar (sucesso OU falha, via `.finally`) — nunca reseta a `false`
  // depois disso (recarregar() busca de novo, mas não "desconclui" a
  // primeira medição). Os consumidores (LinhaChamadaOpcoes,
  // CuradoriaEstruturas) tratam `!concluido` como "ainda carregando",
  // nunca como "vazio confirmado" — princípio 4 do CLAUDE.md.
  const [concluido, setConcluido] = useState(false);
  const [narrativa, setNarrativa] = useState(null);
  const [narrando, setNarrando] = useState(false);
  // "cota" (402 do gate de plano) | "erro" (genérico) | null — tratados
  // como ESTADO distinto pelo componente, nunca a mesma frase.
  const [erroNarrativa, setErroNarrativa] = useState(null);
  const aliveRef = useRef(true);
  // Nonce dedicado de recarregar() — trocar de valor é o único jeito de o
  // efeito abaixo rodar de novo depois da primeira busca, sem reintroduzir
  // `[]` (que perderia a guarda de `ativo`) nem um polling automático.
  const [nonce, setNonce] = useState(0);
  const recarregar = () => setNonce((n) => n + 1);

  useEffect(() => {
    // Guarda ANTES de qualquer chamada de rede — nenhuma requisição sai
    // enquanto a flag estiver desligada (T-32-03, mitigação do DoS
    // auto-infligido contra mydata_budget).
    if (!ativo) return;
    aliveRef.current = true;
    setCarregando(true);
    setErro(false);
    // best-effort, mesmo padrão do hook de fan-out gate→proposta por ticker
    // (módulo terceiro em web/src/opcoes/): falha de rede só deixa
    // o bloco sem item, nunca quebra a tela.
    store.opcoesCuradoria()
      .then((r) => {
        if (!aliveRef.current) return;
        setTop((r && r.top) || []);
        setMeta(r || null);
      })
      .catch(() => { if (aliveRef.current) setErro(true); })
      .finally(() => {
        if (!aliveRef.current) return;
        setCarregando(false);
        // WR-01: roda para sucesso E falha (finally sempre executa depois
        // do catch) — "concluí a primeira busca" não é o mesmo fato que
        // "a busca deu certo".
        setConcluido(true);
      });
    return () => { aliveRef.current = false; };
  }, [ativo, nonce]);

  // narrar() NUNCA é chamado dentro do useEffect acima: o parágrafo da IA
  // custa cota (D6) — buscar narração no mount gastaria cota de quem só
  // abriu a aba Posições. Só existe por toque explícito do usuário.
  const narrar = (config) => {
    setNarrando(true);
    setErroNarrativa(null);
    store.opcoesCuradoriaNarrativa(config)
      .then((r) => {
        if (!aliveRef.current) return;
        if (r && r.texto) setNarrativa({ texto: r.texto, estruturas: r.estruturas || [] });
      })
      .catch((e) => {
        if (!aliveRef.current) return;
        // 402 do gate de plano é tratado separado de erro genérico (falha
        // de LLM/rede) — frases diferentes, mesmo precedente do 30-CONTEXT.
        setErroNarrativa(e && e.status === 402 ? "cota" : "erro");
      })
      .finally(() => { if (aliveRef.current) setNarrando(false); });
  };

  return { top, meta, carregando, erro, concluido, narrativa, narrando, erroNarrativa, narrar, recarregar };
}

// Fase 45 (45-03): botão "↻ Atualizar" da estrutura — definido fora de
// CarteiraScreen para o guardião test_concentracao_carteira (que proíbe
// `disabled=` literal dentro dela) continuar valendo. Desabilita enquanto há
// leitura em voo; alvo de 44px. Reusado pelo card e pelas linhas
// lendo/indisponível da Carteira.
function BotaoAtualizarEstrutura({ leitura, onClick, cp, rotulo }) {
  return (
    <button type="button" onClick={onClick} disabled={!!(leitura && leitura.emVoo)} style={{ background: "transparent", border: "none", padding: 0, minHeight: 44, color: T.accent, fontSize: "14px", fontWeight: 700 }}>{rotulo || "↻ " + cp.btnAtualizarEstrutura}</button>
  );
}

// Fase 45 (D-01..D-04, CARD-01): leitura da estrutura de opções por ativo com
// pernas abertas. Reusa store.optionsProposta(t, true) (paritário nos dois
// stores) — UMA chamada por ativo com pernas, teto de 3 concorrentes, sem
// polling e sem acoplar ao refresh de cotação (custo brapi aceito: a rota
// também calcula candidatos/proposta). Recarrega por assinatura (buy/sell/
// fechar/troca de modo) ou toque em Atualizar. Token `seqRef` é MONOTÔNICO
// GLOBAL e nunca zera: um contador reiniciado poderia reemitir o token de uma
// resposta atrasada da conta anterior e aceitá-la (T-45-09).
function useEstruturasPosicao(data, operador, escopoSeq) {
  const [leituras, setLeituras] = useState({});
  const leiturasRef = useRef({});
  leiturasRef.current = leituras;
  const pedidasRef = useRef({});
  const seqRef = useRef(0);
  const ultimoRef = useRef({});
  const corteRef = useRef(0);
  const vivoRef = useRef(true);
  // WR-01 (code review): fila com teto de 3 cujo item só roda se a leitura
  // ainda for a vigente quando chega a vez (abandona sem chamar a API).
  const filaRef = useRef(null);
  if (!filaRef.current) filaRef.current = criarFilaLeituras(3);
  const tickers = tickersComPernas(data.positions, data.optionPositions);
  const sigs = tickers.map((t) => assinaturaEstrutura(t, data.positions, data.optionPositions, operador));
  const chave = sigs.join(";");

  // WR-02: ao desmontar, o que ainda está pendente é abandonado; `pedidasRef`
  // zerado faz o efeito de recarga repedir tudo se o hook remontar (StrictMode).
  useEffect(() => {
    vivoRef.current = true;
    return () => { vivoRef.current = false; filaRef.current.cancelar(); pedidasRef.current = {}; };
  }, []);

  // Só roda quando chega a vez se o hook está vivo e a assinatura pedida ainda
  // é a do ticker. Quem abandona nunca deixa "carregando" órfão: a leitura que
  // a superou (ou a limpeza do ticker/escopo) é a dona do estado.
  // WR-02: a época (corteRef) também precisa bater — na troca de escopo a mesma
  // assinatura volta a ser pedida com token novo, e o item antigo não pode rodar.
  const valeLer = (t, assinatura) => {
    const epoca = corteRef.current;
    return () => vivoRef.current && corteRef.current === epoca && pedidasRef.current[t] === assinatura;
  };

  const lerEstrutura = (t, assinatura) => {
    const meu = ++seqRef.current;
    ultimoRef.current[t] = meu;
    const aceita = () => vivoRef.current && meu === ultimoRef.current[t] && meu > corteRef.current && pedidasRef.current[t] === assinatura;
    return store.optionsProposta(t, true).then(
      (r) => { if (aceita()) setLeituras((prev) => ({ ...prev, [t]: { status: "ok", estrutura: (r && r.estrutura) || null, source: r && r.source, at: r && r.at, assinatura, emVoo: false } })); },
      () => { if (aceita()) setLeituras((prev) => ({ ...prev, [t]: { status: "falha", assinatura, emVoo: false } })); }
    );
  };

  // Troca de conta/escopo: limpa as leituras e invalida o que estiver em voo
  // por incremento do token (nunca por reinício).
  useEffect(() => {
    setLeituras({});
    pedidasRef.current = {};
    filaRef.current.cancelar();
    corteRef.current = ++seqRef.current;
  }, [escopoSeq]);

  useEffect(() => {
    const thunks = [];
    tickers.forEach((t, i) => {
      if (pedidasRef.current[t] === sigs[i]) return;
      pedidasRef.current[t] = sigs[i];
      const sig = sigs[i];
      thunks.push([() => lerEstrutura(t, sig), valeLer(t, sig)]);
    });
    setLeituras((prev) => {
      const prox = {};
      tickers.forEach((t, i) => {
        if (pedidasRef.current[t] === sigs[i] && prev[t] && prev[t].assinatura === sigs[i]) prox[t] = prev[t];
        else prox[t] = { status: "carregando", assinatura: sigs[i], emVoo: true };
      });
      return prox;
    });
    Object.keys(pedidasRef.current).forEach((t) => { if (!tickers.includes(t)) delete pedidasRef.current[t]; });
    thunks.forEach(([rodar, vale]) => filaRef.current.enfileirar(rodar, vale));
  }, [chave, escopoSeq]);

  const atualizar = (t) => {
    const atual = leiturasRef.current[t];
    const sig = pedidasRef.current[t];
    if (!sig || (atual && atual.emVoo)) return;
    setLeituras((prev) => {
      const l = prev[t] || {};
      return { ...prev, [t]: { ...l, status: !l.status || l.status === "falha" ? "carregando" : l.status, emVoo: true } };
    });
    filaRef.current.enfileirar(() => lerEstrutura(t, sig), valeLer(t, sig));
  };

  return { leituras, atualizar };
}

// Fase 46 (CART6-01, D-01/D-03): leitura do plano de TODAS as posições numa
// chamada em lote (POST /api/carteira/leitura). Preço = cotação crua
// `quotes[t].price` só se número > 0, nunca o preço de marcação (que cai no PM
// sem cotação e inventaria um "agora"; S10). Recarrega só quando a assinatura
// muda (sem polling). Token `seqRef` monotônico e nunca zerado + `corteRef` por
// escopo: resposta de outra conta/época é descartada (T-46-15, mesmo padrão
// do hook de estruturas). Falha mantém as leituras anteriores e marca "falha".
// 46.1 (2026-10-02, AL-02): cada leitura aceita carrega `_sigPos` (assinatura da
// posição no pedido, sem preço) e `_lidaEm` (HH:MM local); `sigs` expõe a
// assinatura ATUAL por ticker, para o card detectar leitura desatualizada.
// `tentarDeNovo` só por toque (zera a assinatura e incrementa `tentativa`):
// nenhum retry automático em laço (T-46.1-11).
function useLeiturasPlano(data, quotes, operador, escopoSeq) {
  const [estado, setEstado] = useState({ status: "carregando", leituras: {} });
  const seqRef = useRef(0);
  const corteRef = useRef(0);
  const vivoRef = useRef(true);
  const ultimaRef = useRef(null);
  const [tentativa, setTentativa] = useState(0);
  const modo = operador ? "operador" : "estudo";
  const posicoes = (data.positions || []).map((p) => {
    const q = (quotes && quotes[p.t]) || null;
    const preco = q && typeof q.price === "number" && q.price > 0 ? q.price : null;
    return {
      t: p.t, qty: p.qty, avg: p.avg, stop: p.stop, alvo: p.alvo,
      qtyTravada: p.qtyTravada, setupEntrada: p.setupEntrada || null, preco,
      compras: comprasDaPosicao(data.history, p.t).map((h) => ({ qty: h.qty, price: h.price })),
    };
  });
  const assinatura = JSON.stringify([modo, posicoes.map((x) => ({ ...x, preco: x.preco == null ? null : nf2.format(x.preco) }))]);
  const sigs = {};
  posicoes.forEach((x) => { sigs[x.t] = sigPosicaoLeitura(x); });
  const tentarDeNovo = useCallback(() => { ultimaRef.current = null; setTentativa((n) => n + 1); }, []);

  useEffect(() => {
    vivoRef.current = true;
    return () => { vivoRef.current = false; };
  }, []);

  // Troca de conta/escopo: limpa e invalida o que estiver em voo (incremento,
  // nunca reinício). Declarado ANTES do efeito de leitura: na mesma passada o
  // `ultimaRef` zerado faz a leitura ser repedida para o novo escopo.
  useEffect(() => {
    setEstado({ status: "carregando", leituras: {} });
    ultimaRef.current = null;
    corteRef.current = ++seqRef.current;
  }, [escopoSeq]);

  useEffect(() => {
    if (ultimaRef.current === assinatura) return;
    ultimaRef.current = assinatura;
    if (posicoes.length === 0) { setEstado({ status: "ok", leituras: {} }); return; }
    const meu = ++seqRef.current;
    const aceita = () => vivoRef.current && meu === seqRef.current && meu > corteRef.current;
    const sigsReq = { ...sigs };
    setEstado((prev) => ({ ...prev, status: "carregando" }));
    store.carteiraLeitura({ modo, posicoes }).then(
      (r) => {
        if (!aceita()) return;
        const lidaEm = new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
        const brutas = (r && r.leituras) || {};
        const leituras = {};
        Object.keys(brutas).forEach((t) => { leituras[t] = { ...brutas[t], _sigPos: sigsReq[t], _lidaEm: lidaEm }; });
        setEstado({ status: "ok", leituras });
      },
      () => { if (aceita()) setEstado((prev) => ({ ...prev, status: "falha" })); }
    );
  }, [assinatura, escopoSeq, tentativa]);

  return { ...estado, sigs, tentarDeNovo };
}

// Fase 45 (CARD-02, D-07/D-10, UI-SPEC M6): régua "faixa no vencimento".
// Piso/teto/PM/hoje vêm só do motor (`e.faixa`, `e.acoes`); stop/alvo do
// próprio plano da posição (`p.stop`/`p.alvo`). Ponta aberta = null, nunca 0.
// Forma distinta por marcador (nunca só cor); sem gradiente, sem animação.
function ReguaFaixa({ e, p, cp }) {
  const kicker = { fontSize: "11px", fontWeight: 700, color: T.textFaint, letterSpacing: "0.06em" };
  if (!e.faixa) {
    return e.motivoFaixaTexto ? <div style={{ fontSize: "12px", color: T.textMuted, lineHeight: 1.5 }}>{e.motivoFaixaTexto}</div> : null;
  }
  const piso = e.faixa.piso;
  const teto = e.faixa.teto;
  const pm = e.acoes ? e.acoes.precoMedio : null;
  const hoje = e.acoes ? e.acoes.preco : null;
  const stop = p.stop;
  const alvo = p.alvo;
  const dom = dominioRegua([piso, teto, pm, hoje, stop, alvo]);
  const L = cp.estruturaLegenda;
  const rot = { fontSize: "11px", fontWeight: 700, color: T.textMuted };
  const val = { fontFamily: MONO, fontSize: "11px", color: T.textSecondary };
  const item = (k, v, vazio) => (
    <div style={{ display: "flex", flexDirection: "column", gap: `${SP[1]}px` }}>
      <span style={rot}>{k}</span>
      <span style={val}>{v == null ? vazio : price(v)}</span>
    </div>
  );
  const tem = (v) => v != null && dom != null;
  const traco = (v, cor) => (
    <div aria-hidden style={{ position: "absolute", top: "-7px", width: "2px", height: "16px", transform: "translateX(-50%)", left: posRegua(v, dom) + "%", background: cor }} />
  );
  return (
    <div>
      <div style={kicker}>{cp.estruturaFaixaTitulo}</div>
      {dom && (
        <div
          role="img"
          aria-label={cp.estruturaFaixaAria(e.nomeTexto || cp.estruturaGrupoAria, (e.faixa.textos || []).join(" "), hoje == null ? "—" : price(hoje), pm == null ? "—" : price(pm))}
          style={{ position: "relative", marginTop: `${SP[6]}px`, height: "2px", borderRadius: "999px", background: T.knob }}
        >
          <div aria-hidden style={{ position: "absolute", top: 0, height: "2px", background: T.borderDashed, left: (piso == null ? 0 : posRegua(piso, dom)) + "%", right: (teto == null ? 0 : 100 - posRegua(teto, dom)) + "%" }} />
          {tem(piso) && traco(piso, T.textSecondary)}
          {tem(teto) && traco(teto, T.textSecondary)}
          {tem(stop) && traco(stop, T.negative)}
          {tem(alvo) && traco(alvo, T.positive)}
          {tem(pm) && (
            <div aria-hidden style={{ position: "absolute", top: "-12px", width: "10px", height: "10px", boxSizing: "border-box", border: `1.5px solid ${T.textSecondary}`, background: "transparent", transform: "translateX(-50%) rotate(45deg)", left: posRegua(pm, dom) + "%" }} />
          )}
          {tem(hoje) && (
            <>
              <div aria-hidden style={{ position: "absolute", top: `-${SP[6]}px`, ...(posRegua(hoje, dom) < 30 ? { left: 0 } : posRegua(hoje, dom) > 70 ? { right: 0 } : { transform: "translateX(-50%)", left: posRegua(hoje, dom) + "%" }), fontFamily: MONO, fontSize: "11px", color: T.textSecondary, whiteSpace: "nowrap" }}>
                {L.hoje.toLowerCase()} R$ {price(hoje)}
              </div>
              <div aria-hidden style={{ position: "absolute", top: "50%", width: "16px", height: "16px", borderRadius: "50%", boxSizing: "border-box", transform: "translate(-50%,-50%)", left: posRegua(hoje, dom) + "%", background: T.textPrimary, border: `2px solid ${T.bgCard}` }} />
            </>
          )}
        </div>
      )}
      {dom && (piso == null || teto == null) && (
        <div style={{ display: "flex", justifyContent: "space-between", gap: `${SP[2]}px`, marginTop: `${SP[3]}px`, fontSize: "11px", color: T.textMuted }}>
          <span>{piso == null ? "← " + cp.semPiso : ""}</span>
          <span>{teto == null ? cp.semTeto + " →" : ""}</span>
        </div>
      )}
      <div style={{ display: "flex", justifyContent: "space-between", gap: `${SP[2]}px`, marginTop: `${SP[3]}px` }}>
        {item(L.piso, piso, cp.semPiso)}
        {item(L.pm, pm, "—")}
        {item(L.hoje, hoje, "—")}
        {item(L.teto, teto, cp.semTeto)}
      </div>
    </div>
  );
}

// Fase 45 (CARD-01/03/04/05/06): card da posição com estrutura de opções.
// Todo número e frase de motor vem de `estrutura` (P9: nunca somar/derivar no
// cliente); texto do motor entra só como filho de texto JSX. Não executa
// ordem: Encerrar apenas navega para Opções > Oportunidades no ticker.
// Fase 46 (46-06, D-13/D-16): conteúdo da face OPÇÕES do card aberto v6. Mantém o
// NOME (guardiões da Fase 45 o referenciam). Cabeçalho, chips, estado, resultado
// total, régua, stop/alvo, fatos e botões Stop/alvo (IA)/Vender subiram para o
// card fechado (46-05) e para FaceAcao/BlocoBorisIA; aqui ficam pernas, textos da
// faixa, área de cenário, fonte e o Encerrar com os bloqueios da 45.
function CardPosicaoEstruturada({ p, leitura, cp, operador, ctx, data, onAtualizar }) {
  const e = leitura.estrutura;
  const modo = operador ? "operador" : "estudo";
  const corDe = (v) => (v == null || sinalResultado(v) === "zero" ? T.textMuted : v > 0 ? T.positive : T.negative);
  const numDe = (v) => (v == null ? "—" : sinalResultado(v) === "zero" ? "R$ " + nf2.format(0) : moneySigned(v));
  const bloqueado = !(e.encerrar && e.encerrar.permitido);
  // WR-04: bloqueado sempre tem motivo visível (texto do motor ou fallback neutro).
  const motivoEncerrar = bloqueado ? ((e.encerrar && e.encerrar.texto) || cp.encerrarSemMotivo) : null;
  const kickerEst = { fontSize: TIPO_CARD.rotulo, fontWeight: 700, color: T.textSecondary, letterSpacing: "0.06em" };
  const txt = { fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary, lineHeight: 1.5 };
  const textosFaixa = e.faixa && e.faixa.textos ? e.faixa.textos : [];
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: `${SP[3]}px` }}>
      <AvisoLiquidacao evento={eventoLiquidacaoRecente(data.history, p.t)} cp={cp} />

      {tomDoEstado(e.estado) === "encerrada" && (
        <button type="button" onClick={ctx.goHistoricoOperacoes} style={{ background: "transparent", border: "none", padding: 0, minHeight: 44, textAlign: "left", color: T.textSecondary, textDecoration: "underline", fontSize: TIPO_CARD.corpo, fontWeight: 700 }}>{cp.estruturaVerHistorico}</button>
      )}

      {(textosFaixa.length > 0 || e.descobertaTexto) && (
        <div style={{ background: T.bgBase, border: `1px solid ${T.borderFaint}`, borderRadius: "10px", padding: `${SP[2]}px ${SP[3]}px`, display: "flex", flexDirection: "column", gap: `${SP[1]}px` }}>
          {textosFaixa.map((t, i) => (
            <div key={i} style={txt}>{t}</div>
          ))}
          {e.descobertaTexto && <div style={txt}>{e.descobertaTexto}</div>}
        </div>
      )}

      <div>
        <div style={kickerEst}>{cp.estruturaPernasTitulo}</div>
        <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
          {(e.pernas || []).map((perna, i) => (
            <li key={i} style={{ paddingTop: `${SP[2]}px`, display: "flex", justifyContent: "space-between", gap: `${SP[2]}px`, alignItems: "flex-start" }}>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontFamily: MONO, fontSize: TIPO_CARD.corpo, fontWeight: 400, color: T.textPrimary, fontVariantNumeric: "tabular-nums" }}>
                  {cp.estruturaPernaLinha(perna.tipo || "", perna.lado === "venda" ? cp.ladoVendida : perna.lado === "compra" ? cp.ladoComprada : "—", price(perna.strike), ddmmDeIso(perna.vencimento) || String(perna.vencimento || "—")).trim()}{perna.quantidade != null ? " " + cp.estruturaQtdPerna(perna.quantidade) : ""}
                </div>
                <div style={{ ...txt, fontVariantNumeric: "tabular-nums" }}>
                  {perna.premioEntrada == null ? (perna.premioAtual == null ? cp.semPremioPerna : cp.estruturaPremioSoAtual(price(perna.premioAtual))) : cp.estruturaPremioLinha(price(perna.premioEntrada), perna.premioAtual == null ? "—" : price(perna.premioAtual))}{perna.premioAtual == null ? ` · ${cp.semCotacaoPerna}` : ""}
                </div>
                {perna.origemTexto && <div style={txt}>{perna.origemTexto}</div>}
              </div>
              <span style={{ fontFamily: MONO, fontSize: TIPO_CARD.corpo, fontWeight: 700, color: corDe(perna.resultado), whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" }}>{numDe(perna.resultado)}</span>
            </li>
          ))}
        </ul>
      </div>

      {/* Área de cenário: 46-07 monta aqui o simulador/payoff; sem `cenarios` do
          backend nada é inventado (princípio 4). */}
      {!e.cenarios ? (
        <div style={{ border: `1px dashed ${T.borderDashed}`, borderRadius: "10px", padding: `${SP[3]}px`, ...txt }}>
          {cartaoPosicaoTxt(modo, "sem_cenario")}
        </div>
      ) : (
        <div data-area-cenario="">
          {!operador && e.cenarios.simulador && <SimuladorEstudo e={e} ticker={p.t} modo={modo} />}
          {operador && e.cenarios.payoff && (
            <div style={{ display: "flex", flexDirection: "column", gap: `${SP[3]}px` }}>
              <PayoffOperador e={e} modo={modo} />
              <GradeConta e={e} modo={modo} />
            </div>
          )}
        </div>
      )}

      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: `${SP[2]}px`, flexWrap: "wrap" }}>
        <span style={txt}>
          {leitura.source ? cp.fonteEstruturaLinha(FONTE_LABEL(leitura.source), leitura.at || "—") : cartaoPosicaoTxt(modo, "origem_nao_informada")}
        </span>
        <BotaoAtualizarEstrutura leitura={leitura} onClick={onAtualizar} cp={cp} rotulo={cartaoPosicaoTxt(modo, "atualizar")} />
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: `${SP[2]}px` }}>
        <button
          type="button"
          onClick={bloqueado ? undefined : () => ctx.goOpcoes("oportunidades", { abrirTicker: p.t })}
          aria-disabled={bloqueado}
          aria-describedby={motivoEncerrar ? "encerrar-motivo-" + p.t : undefined}
          aria-label={cp.encerrarAria(p.t)}
          style={{ width: "100%", minHeight: 44, borderRadius: "10px", border: `1px solid ${T.borderSubtle}`, background: "transparent", color: bloqueado ? T.textSecondary : T.textPrimary, fontSize: TIPO_CARD.corpo, fontWeight: 700 }}
        >
          {cartaoPosicaoTxt(modo, "encerrar")}
        </button>
        {motivoEncerrar && <div id={"encerrar-motivo-" + p.t} style={txt}>{motivoEncerrar}</div>}
        {e.abertaSemProposta && e.motivoSemPropostaTexto && <div style={txt}>{e.motivoSemPropostaTexto}</div>}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Fase 46 (CART6-01): card FECHADO v6. Uma anatomia para os dois modos; o modo
// só muda cor de destaque (tokens), rótulo do rodapé e a linha "Bóris explica"
// (D-13). Todo número e frase vêm do backend (leitura do plano / estrutura);
// aqui só se mapeia valor -> posição na régua e se escolhe o glifo (D-01,
// princípio 5). Estilo só com tokens T.*, SP e fontes; tipografia 20/14/12.
// ---------------------------------------------------------------------------
// 46-UAT (2026-10-01, G-01/G-04/G-05): valor do cabeçalho 21px, legenda 11px, chip 11.5px.
const TIPO_CARD = { titulo: "20px", corpo: "14px", rotulo: "12px", valor: "21px", legenda: "11px", chip: "11.5px" };

function ReguaPlano({ p, leitura, cp, modo }) {
  if (p.stop == null || p.alvo == null) return null;
  const dom = dominioRegua([p.stop, p.alvo]);
  if (!dom) return null;
  const preco = leitura && leitura.preco != null ? leitura.preco : null;
  const xAgora = preco != null ? posRegua(preco, dom) : null;
  const ancora = ancoraRotulo(xAgora);
  const posRotulo = ancora === "inicio" ? { left: 0 } : ancora === "fim" ? { right: 0 } : { left: xAgora + "%", transform: "translateX(-50%)" };
  const traco = (v, cor, larg) => (
    <div aria-hidden style={{ position: "absolute", top: "-4px", width: larg + "px", height: "16px", transform: "translateX(-50%)", left: posRegua(v, dom) + "%", background: cor }} />
  );
  const L = cp.estruturaLegenda;
  const dist = (v) => (v == null ? null : <span style={{ fontFamily: MONO, fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary, fontVariantNumeric: "tabular-nums" }}> {pct(v)}</span>);
  const rotuloLeg = { fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary };
  const ariaFallback = cartaoPosicaoTxt(modo, "regua_aria", {
    ticker: p.t, stop: price(p.stop), alvo: price(p.alvo), pm: p.avg == null ? "—" : price(p.avg),
    agora: preco == null ? "—" : "R$ " + price(preco),
  });
  return (
    <div>
      <div
        role="img"
        aria-label={(leitura && leitura.reguaAria) || ariaFallback}
        style={{ position: "relative", marginTop: `${SP[6]}px`, height: "8px", borderRadius: "999px", background: T.knob }}
      >
        <div aria-hidden style={{ position: "absolute", top: `-${SP[6]}px`, ...posRotulo, fontFamily: MONO, fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary, whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" }}>
          {preco != null ? cartaoPosicaoTxt(modo, "agora") + " " + price(preco) : cartaoPosicaoTxt(modo, "agora") + " —"}
        </div>
        {traco(p.stop, T.negative, 3)}
        {traco(p.alvo, T.positive, 3)}
        {p.avg != null && traco(p.avg, T.textSecondary, 2)}
        {xAgora != null && (
          <div aria-hidden style={{ position: "absolute", top: "50%", left: xAgora + "%", width: "16px", height: "16px", borderRadius: "50%", boxSizing: "border-box", transform: "translate(-50%,-50%)", background: T.textPrimary, border: `2px solid ${T.bgCard}` }} />
        )}
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", gap: `${SP[2]}px`, marginTop: `${SP[3]}px`, flexWrap: "wrap" }}>
        <span style={rotuloLeg}>{L.stop} <b style={{ fontFamily: MONO, fontWeight: 700, color: T.negative, fontSize: TIPO_CARD.corpo, fontVariantNumeric: "tabular-nums" }}>{price(p.stop)}</b>{dist(leitura ? leitura.distStopPct : null)}</span>
        <span style={rotuloLeg}>{L.alvo} <b style={{ fontFamily: MONO, fontWeight: 700, color: T.positive, fontSize: TIPO_CARD.corpo, fontVariantNumeric: "tabular-nums" }}>{price(p.alvo)}</b>{dist(leitura ? leitura.distAlvoPct : null)}</span>
      </div>
    </div>
  );
}

function FaixaVencimento({ e, leitura, cp, modo }) {
  const c = e.cenarios;
  const rotulo = { fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary };
  if (!c) {
    return <div style={rotulo}>{cartaoPosicaoTxt(modo, "aguardando_calculo")}</div>;
  }
  // 46-UAT (2026-10-01, G-06): "hoje" vem da cotação ecoada por leitura_plano (nunca da marcação).
  const hoje = leitura && leitura.preco != null ? leitura.preco : null;
  const dom = dominioRegua([c.piso, c.be, c.k, hoje]);
  const xBe = dom && c.be != null ? posRegua(c.be, dom) : null;
  const xK = dom && c.k != null ? posRegua(c.k, dom) : null;
  const xHoje = dom && hoje != null ? posRegua(hoje, dom) : null;
  const seg = (de, ate, cor, op) => (
    <div aria-hidden style={{ position: "absolute", top: 0, bottom: 0, left: de + "%", right: (100 - ate) + "%", background: cor, opacity: op }} />
  );
  // 46-UAT (2026-10-01, G-06): rótulos ancorados ao x do marcador (mesmo padrão do SimuladorEstudo).
  const itensRot = rotulosSemColisao([
    ...(xBe != null ? [{ x: xBe, txt: cartaoPosicaoTxt(modo, "faixa_rot_be", { v: rsNbsp(c.be) }), be: true }] : []),
    ...(xK != null ? [{ x: xK, txt: cartaoPosicaoTxt(modo, "faixa_rot_teto", { v: rsNbsp(c.k) }), be: false }] : []),
  ]);
  const nLinhas = itensRot.reduce((m, it) => Math.max(m, it.linha + 1), 0);
  const posRot = (it) => {
    const a = ancoraRotulo(it.x);
    return a === "inicio" ? { left: 0 } : a === "fim" ? { right: 0 } : { left: it.x + "%", transform: "translateX(-50%)" };
  };
  const rotMono = { position: "absolute", top: 0, fontFamily: MONO, fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary, whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" };
  const notas = (c.piso == null ? " · " + cartaoPosicaoTxt(modo, "sem_piso") : "") + (c.k == null ? " · " + cartaoPosicaoTxt(modo, "sem_teto") : "");
  return (
    <div>
      <div style={rotulo}>{cartaoPosicaoTxt(modo, "faixa_titulo", { ddmm: c.vencimentoTexto == null ? "—" : c.vencimentoTexto })}</div>
      {xBe != null && (
        <>
          <div role="img" aria-label={c.faixaAria} style={{ position: "relative", marginTop: `${SP[4]}px`, height: "6px", borderRadius: "999px", background: T.knob }}>
            <div aria-hidden style={{ position: "absolute", inset: 0, borderRadius: "999px", overflow: "hidden" }}>
              {seg(0, xBe, T.negative, ALFA_ZONA_V6)}
              {xK != null ? seg(xBe, xK, "var(--cv-zona-meio)", ALFA_ZONA_MEIO_V6) : seg(xBe, 100, "var(--cv-zona-meio)", ALFA_ZONA_MEIO_V6)}
              {xK != null && seg(xK, 100, T.positive, ALFA_ZONA_V6)}
            </div>
            <div aria-hidden style={{ position: "absolute", top: "50%", left: xBe + "%", width: "10px", height: "10px", boxSizing: "border-box", background: T.textPrimary, transform: "translate(-50%,-50%) rotate(45deg)" }} />
            {xK != null && <div aria-hidden style={{ position: "absolute", top: "-6px", left: xK + "%", width: "3px", height: "18px", transform: "translateX(-50%)", background: T.positive }} />}
            {xHoje != null && (
              <div aria-hidden style={{ position: "absolute", top: "50%", left: xHoje + "%", width: "16px", height: "16px", borderRadius: "50%", boxSizing: "border-box", transform: "translate(-50%,-50%)", background: T.accent, border: `2px solid ${T.bgCard}` }} />
            )}
          </div>
          {Array.from({ length: nLinhas }, (_, ln) => (
            <div key={ln} aria-hidden style={{ position: "relative", height: "1.6em", fontSize: TIPO_CARD.rotulo, marginTop: `${SP[1]}px` }}>
              {itensRot.filter((it) => it.linha === ln).map((it) => (
                <span key={it.txt} style={{ ...rotMono, ...posRot(it), ...(it.be ? { color: T.textPrimary, fontWeight: 700 } : null) }}>{it.txt}</span>
              ))}
            </div>
          ))}
          <div style={{ ...rotulo, display: "flex", flexWrap: "wrap", gap: `${SP[2]}px`, marginTop: `${SP[2]}px` }}>
            <span>{cartaoPosicaoTxt(modo, "faixa_leg_hoje", { v: hoje == null ? "—" : rsNbsp(hoje) }) + notas}</span>
          </div>
        </>
      )}
    </div>
  );
}

// 46-UAT (2026-10-01, G-03): cadeado 16 px do estado "ações travadas".
function IconeCadeado() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ flex: "0 0 auto" }}>
      <rect x="4" y="11" width="16" height="10" rx="2" />
      <path d="M8 11V7a4 4 0 0 1 8 0v4" />
    </svg>
  );
}

// 46-UAT (2026-10-01, G-03): UM estado por card; extras é sempre [] e é ignorado.
function LinhaEstadoV6({ p, e, leitura, modo }) {
  const { principal } = estadoPrincipalV6({ p, estrutura: e, leituraPlano: leitura });
  if (!principal) return null;
  const corTom = { atencao: T.warn, info: T.borderDashed, encerrada: T.textMuted, neutro: T.borderSubtle };
  const txt = principal.chave === "motor" ? (principal.vals && principal.vals.texto) : cartaoPosicaoTxt(modo, principal.chave, principal.vals);
  if (!txt) return null;
  const info = principal.tom === "info";
  return (
    <div style={{ background: info ? "var(--cv-info-bg)" : T.bgBase, border: `1px solid ${corTom[principal.tom] || T.borderSubtle}`, borderRadius: "10px", padding: `${SP[2]}px ${SP[3]}px`, display: "flex", gap: `${SP[2]}px`, alignItems: "flex-start" }}>
      <span aria-hidden style={{ color: info ? "var(--cv-info-texto)" : T.textSecondary, fontSize: TIPO_CARD.corpo, lineHeight: 1.5, display: "inline-flex" }}>{principal.glifo === "cadeado" ? <IconeCadeado /> : principal.glifo}</span>
      <span style={{ flex: 1, minWidth: 0, fontSize: TIPO_CARD.corpo, fontWeight: 400, color: info ? "var(--cv-info-texto)" : T.textSecondary, lineHeight: 1.5 }}>{txt}</span>
    </div>
  );
}

// quick 261013-29f (2026-10-13): o estado ("Dentro do plano" etc.) vira chip da
// Evolução no card aberto sem estrutura. Mesma fonte (estadoPrincipalV6) e mesmo
// mapa de tom da LinhaEstadoV6; nenhuma lógica de estado nova.
function ChipEstadoV6({ p, leitura, modo }) {
  const { principal } = estadoPrincipalV6({ p, estrutura: null, leituraPlano: leitura });
  if (!principal) return null;
  const corTom = { atencao: T.warn, info: T.borderDashed, encerrada: T.textMuted, neutro: T.borderSubtle };
  const txt = principal.chave === "motor" ? (principal.vals && principal.vals.texto) : cartaoPosicaoTxt(modo, principal.chave, principal.vals);
  if (!txt) return null;
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: `${SP[1]}px`, borderRadius: "999px", background: T.bgBase, border: `1px solid ${corTom[principal.tom] || T.borderSubtle}`, color: T.textSecondary, fontSize: TIPO_CARD.chip, padding: `${SP[1]}px ${SP[2]}px` }}>
      {principal.glifo === "cadeado" ? <IconeCadeado /> : <span aria-hidden>{principal.glifo}</span>}
      <span>{txt}</span>
    </span>
  );
}

// 46-UAT (2026-10-01, G-04): meta como fileira de chips pill que quebram sozinhos.
function ChipsMetaV6({ p, e, vc, modo, textoVence }) {
  const itens = chipsMetaV6({ p, estrutura: e, vc });
  const chipPill = { borderRadius: "999px", background: T.bgBase, color: T.textSecondary, fontSize: TIPO_CARD.chip, padding: `${SP[1]}px ${SP[2]}px`, whiteSpace: "nowrap" };
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: `${SP[2]}px` }}>
      {itens.map((it, i) => <span key={(it.chave || "txt") + i} style={chipPill}>{it.texto || cartaoPosicaoTxt(modo, it.chave, it.vals)}</span>)}
      {vc && vc.ambar && (
        <span style={{ background: T.warnTint10, border: `1px solid ${T.warn}`, color: T.warn, padding: `${SP[1]}px ${SP[2]}px`, borderRadius: "999px", fontSize: TIPO_CARD.rotulo, fontWeight: 700, whiteSpace: "nowrap" }}>{textoVence}</span>
      )}
    </div>
  );
}

// 46-UAT (2026-10-01, G-02): linhas rótulo (sans) / valor (mono, nowrap) com hairline.
function LinhasResultadoV6({ linhas, modo, notas }) {
  const corSinal = (v) => { const s = sinalResultado(v); return s === "pos" ? T.positive : s === "neg" ? T.negative : T.textMuted; };
  return (
    <div style={{ marginTop: `${SP[3]}px` }}>
      {linhas.map((l, i) => (
        <div key={l.chave + i} style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: `${SP[3]}px`, padding: `${SP[2]}px 0`, borderTop: l.total ? `1px solid ${T.borderDashed}` : `1px solid ${T.borderFaint}` }}>
          <span style={{ flex: "1 1 auto", minWidth: 0, overflowWrap: "anywhere", fontSize: TIPO_CARD.rotulo, fontWeight: l.total ? 700 : 400, color: T.textSecondary }}>{cartaoPosicaoTxt(modo, l.chave, l.vals)}</span>
          {l.motivo ? (
            <span style={{ flex: "0 0 auto", whiteSpace: "nowrap", fontFamily: MONO, fontVariantNumeric: "tabular-nums", fontSize: TIPO_CARD.rotulo, color: "var(--cv-pendente-texto)" }}>{cartaoPosicaoTxt(modo, l.motivo)}</span>
          ) : (
            <span style={{ flex: "0 0 auto", whiteSpace: "nowrap", fontFamily: MONO, fontVariantNumeric: "tabular-nums", fontSize: l.total ? TIPO_CARD.corpo : TIPO_CARD.rotulo, fontWeight: l.total ? 700 : 400, color: l.tipo === "pct" ? T.textPrimary : corSinal(l.valor) }}>
              {l.tipo === "pct" ? pctCapitalTexto(l.valor) : rsSinalNbsp(l.valor)}
            </span>
          )}
        </div>
      ))}
      {(notas || []).map((n, i) => (
        <div key={n.chave + i} style={{ paddingTop: `${SP[1]}px`, fontSize: TIPO_CARD.rotulo, color: T.textSecondary, lineHeight: 1.5, overflowWrap: "anywhere" }}>{cartaoPosicaoTxt(modo, n.chave, n.vals)}</div>
      ))}
    </div>
  );
}

// quick 261006-axi (2026-10-06): card do ativo que só tem opção aberta (caso real:
// PUT VALEV731W2 sem VALE3), que antes sumia da Carteira. Nada é fabricado: a
// estrutura vem do motor (a leitura já é pedida por tickersComPernas), nome só de
// fonte real (catálogo/cotação), e não há preço, plano, stop/alvo nem Bóris IA da
// ação (sem ação não há plano de ação). O p sintético tem qty 0 (fato) e
// avg/stop/alvo null. Achado D-6 (patrimônio ignora perna sem `lastro`) NÃO é
// tratado aqui: decisão do Alex.
function CartaoPernaAvulsa({ t, nomeEmpresa, leitura, cp, operador, ctx, data, onAtualizar }) {
  const modo = operador ? "operador" : "estudo";
  const modoLeitura = estadoLeitura(true, leitura);
  const rotulo = { fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary };
  return (
    <div>
      <div style={{ minWidth: 0 }}>
        <div style={{ fontFamily: MONO, fontWeight: 700, fontSize: TIPO_CARD.titulo, lineHeight: 1.2 }}>{t}</div>
        {nomeEmpresa && <div style={{ ...rotulo, overflowWrap: "anywhere" }}>{nomeEmpresa}</div>}
        <div style={{ ...rotulo, marginTop: `${SP[1]}px`, overflowWrap: "anywhere" }}>{cartaoPosicaoTxt(modo, "avulsa_sem_acoes")}</div>
      </div>
      {(modoLeitura === "carregando" || modoLeitura === "falha") && (
        <div role="status" aria-live="polite" style={{ marginTop: `${SP[3]}px`, display: "flex", alignItems: "center", flexWrap: "wrap", gap: `${SP[2]}px`, ...rotulo }}>
          <span>{estruturaCardTxt(modo, modoLeitura === "carregando" ? "lendo" : "indisponivel")}</span>
          {modoLeitura === "falha" && <BotaoAtualizarEstrutura leitura={leitura} onClick={onAtualizar} cp={cp} />}
        </div>
      )}
      {modoLeitura === "estruturada" && (
        <div style={{ marginTop: `${SP[3]}px` }}>
          <CardPosicaoEstruturada p={{ t, qty: 0, avg: null, stop: null, alvo: null, semAcoes: true }} leitura={leitura} cp={cp} operador={operador} ctx={ctx} data={data} onAtualizar={onAtualizar} />
        </div>
      )}
    </div>
  );
}

function CartaoPosicao({ p, nomeEmpresa, modoLeitura, leituraEstrutura, leituraPlano, situacaoPlano, onTentarPlano, cp, operador, ctx, data, total, onAtualizar, histAberto, onHist, editAberto, onEditar, naFolha, onFecharFolha }) {
  // quick 261013-cqk (2026-10-13): na folha da lista o card já nasce aberto e o rodapé fecha a folha.
  const [aberto, setAberto] = useState(!!naFolha);
  // 46-06 (D-17): face e expansor de compras locais por posição; sobrevivem a
  // fechar/abrir na sessão (não persistidos). null = ainda sem escolha do usuário.
  const [faceEscolhida, setFaceEscolhida] = useState(null);
  const [comprasAberto, setComprasAberto] = useState(false);
  const raizRef = useRef(null);
  const modo = operador ? "operador" : "estudo";
  const e = modoLeitura === "estruturada" && leituraEstrutura ? leituraEstrutura.estrutura : null;
  const corDe = (v) => (v == null || sinalResultado(v) === "zero" ? T.textMuted : v > 0 ? T.positive : T.negative);
  const vc = e ? chipVencimento(e) : null;
  const textoVence = vc ? (vc.tipo === "hoje" ? cp.chipVenceHoje : vc.tipo === "vencida" ? cp.chipVencida(vc.ddmm) : cp.chipVence(vc.ddmm, vc.dias == null ? "—" : vc.dias)) : null;
  const rotulo = { fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary };
  // 46-UAT (2026-10-01, G-01/G-02): número do cabeçalho e da linha Estrutura vêm do mesmo helper.
  const pctCap = pctDoCapital(p.qty, leituraPlano ? leituraPlano.preco : null, total);
  const res = linhasResultadoV6({ estrutura: e, leituraPlano, pctCapital: e || aberto ? null : pctCap, situacaoPlano, estruturaPendente: modoLeitura === "carregando" || modoLeitura === "falha" });
  const explica = e ? (e.didatica && e.didatica.borisExplica) : (leituraPlano && leituraPlano.didatica ? leituraPlano.didatica.borisExplica : null);
  const idCorpo = "cartao-corpo-" + p.t;
  // quick 261013-29f (2026-10-13): aberto e sem estrutura, a Evolução (régua, estado,
  // par PM -> atual) substitui o resumo; com estrutura o resumo fica (FaixaVencimento).
  const mostraResumo = !aberto || !!e;
  const nHist = ((data.analysisLog || {})[p.t] || []).length;
  const nPernas = e ? (e.pernas || []).length : 0;
  const face = faceEscolhida || faceInicial(nPernas);
  const faceAcao = (
    <FaceAcao p={p} leitura={leituraPlano} data={data} total={total} modo={modo} cp={cp} onEditarPlano={onEditar} editandoPlano={editAberto} editorPlano={editAberto ? <EditorStopAlvo p={p} ctx={ctx} /> : null} comEstrutura={!!e} onRedefinir={() => ctx.openStopAlvo(p.t)} />
  );
  const txtValor = rsSinalNbsp(res.cabecalho.valor);
  const corValor = res.cabecalho.valor == null ? T.textMuted : sinalResultado(res.cabecalho.valor) === "pos" ? T.positive : sinalResultado(res.cabecalho.valor) === "neg" ? T.negative : T.textMuted;
  const explicaBoris = !operador && explica && (
    <div style={{ marginTop: `${SP[3]}px`, fontSize: TIPO_CARD.corpo, fontWeight: 400, color: T.textSecondary, lineHeight: 1.5 }}>
      <b style={{ fontWeight: 700, color: T.accent }}>{cartaoDidaticaTxt("boris_explica")}</b> {explica}
    </div>
  );
  const btnDisclosure = { display: "flex", width: "100%", justifyContent: "space-between", alignItems: "center", minHeight: 44, background: "transparent", border: "none", borderTop: `1px solid ${T.borderSubtle}`, padding: 0, color: T.textPrimary, fontSize: TIPO_CARD.corpo, fontWeight: 700 };
  return (
    <div ref={raizRef} style={{ overflowAnchor: "none" }}>
      {/* quick 261013-29f (2026-10-13): aberto, ticker + resultado grudam no topo do <main> (único scroller; nenhum ancestral com overflow) */}
      <div style={{ display: "flex", flexWrap: "nowrap", justifyContent: "space-between", alignItems: "flex-start", gap: `${SP[3]}px`, position: aberto ? "sticky" : "static", top: 0, zIndex: aberto ? 2 : "auto", background: aberto ? T.bgCard : "transparent", borderBottom: aberto ? `1px solid ${T.borderFaint}` : "none", ...(aberto ? { paddingTop: `${SP[2]}px`, paddingBottom: `${SP[2]}px`, marginLeft: `-${SP[4]}px`, marginRight: `-${SP[4]}px`, paddingLeft: `${SP[4]}px`, paddingRight: `${SP[4]}px` } : null) }}>
        <div style={{ minWidth: 0, flex: "1 1 auto" }}>
          <div style={{ fontFamily: MONO, fontWeight: 700, fontSize: TIPO_CARD.titulo, lineHeight: 1.2 }}>{p.t}</div>
          {nomeEmpresa && <div style={{ ...rotulo, overflowWrap: "anywhere" }}>{nomeEmpresa}</div>}
        </div>
        <div style={{ flex: "0 0 auto", whiteSpace: "nowrap", textAlign: "right" }}>
          <div style={{ fontFamily: MONO, fontVariantNumeric: "tabular-nums", fontWeight: 700, fontSize: fonteValorCabecalho(txtValor), letterSpacing: "-0.3px", lineHeight: 1.2, color: corValor }}>{txtValor}</div>
          {res.chipCabecalho ? (
            <span style={{ display: "inline-block", marginTop: `${SP[1]}px`, background: "var(--cv-pendente-bg)", color: "var(--cv-pendente-texto)", borderRadius: "999px", fontSize: TIPO_CARD.chip, padding: `${SP[1]}px ${SP[2]}px`, whiteSpace: "nowrap" }}>{cartaoPosicaoTxt(modo, res.chipCabecalho)}</span>
          ) : res.cabecalho.legenda ? (
            <div style={{ fontSize: TIPO_CARD.legenda, color: T.textSecondary, whiteSpace: "nowrap" }}>{cartaoPosicaoTxt(modo, res.cabecalho.legenda, res.cabecalho.legenda === "legenda_resultado_variacao" ? { pct: pct(res.cabecalho.vals.pct) } : res.cabecalho.vals)}</div>
          ) : null}
        </div>
      </div>
      <LinhasResultadoV6 linhas={res.linhas} modo={modo} notas={res.notas} />
      {(situacaoPlano === "falha" || situacaoPlano === "desatualizada") && (
        <div role="status" aria-live="polite" style={{ marginTop: `${SP[3]}px`, display: "flex", alignItems: "center", flexWrap: "wrap", gap: `${SP[2]}px`, ...rotulo }}>
          <span>{cartaoPosicaoTxt(modo, situacaoPlano === "falha" ? "leitura_falhou" : "leitura_desatualizada", { hora: (leituraPlano && leituraPlano._lidaEm) || "—" })}</span>
          <button type="button" onClick={onTentarPlano} style={{ minHeight: 44, background: "transparent", border: "none", color: T.accent, fontSize: TIPO_CARD.corpo, fontWeight: 700 }}>{cartaoPosicaoTxt(modo, "tentar_de_novo")}</button>
        </div>
      )}
      {mostraResumo && (
        <div style={{ marginTop: `${SP[3]}px` }}>
          <ChipsMetaV6 p={p} e={e} vc={vc} modo={modo} textoVence={textoVence} />
        </div>
      )}
      {(modoLeitura === "carregando" || modoLeitura === "falha") && (
        <div role="status" aria-live="polite" style={{ marginTop: `${SP[3]}px`, display: "flex", alignItems: "center", flexWrap: "wrap", gap: `${SP[2]}px`, ...rotulo }}>
          <span>{estruturaCardTxt(modo, modoLeitura === "carregando" ? "lendo" : "indisponivel")}</span>
          {modoLeitura === "falha" && <BotaoAtualizarEstrutura leitura={leituraEstrutura} onClick={onAtualizar} cp={cp} />}
        </div>
      )}
      {mostraResumo && (
        <>
          <div style={{ marginTop: `${SP[3]}px` }}>
            {e ? <FaixaVencimento e={e} leitura={leituraPlano} cp={cp} modo={modo} /> : <ReguaPlano p={p} leitura={leituraPlano} cp={cp} modo={modo} />}
          </div>
          <div style={{ marginTop: `${SP[3]}px` }}>
            <LinhaEstadoV6 p={p} e={e} leitura={leituraPlano} modo={modo} />
          </div>
          {explicaBoris}
        </>
      )}
      <div id={idCorpo} hidden={!aberto}>
        {aberto && (
          <div style={{ display: "flex", flexDirection: "column", gap: `${SP[3]}px`, marginTop: `${SP[3]}px` }}>
            {nPernas > 0 ? (
              <>
                <SeletorFace ticker={p.t} face={face} nPernas={nPernas} onTrocar={(f) => { setFaceEscolhida(f); if (f !== "acao" && editAberto) onEditar(); }} modo={modo} />
                <AreaFlip face={face} render={(f) => (f === "opcoes"
                  ? <CardPosicaoEstruturada p={p} leitura={leituraEstrutura} cp={cp} operador={operador} ctx={ctx} data={data} onAtualizar={onAtualizar} />
                  : faceAcao)} />
              </>
            ) : faceAcao}
            {naFolha && <EvolucaoResultadoPosicao p={p} data={data} modo={modo} comEstrutura={!!e} />}
            {!mostraResumo && explicaBoris}
            {!operador && <TermosTocaveis didatica={e ? e.didatica : (leituraPlano ? leituraPlano.didatica : null)} ctx={ctx} />}
            <BlocoBorisIA p={p} modo={modo} ctx={ctx} />
            <DetalheCompras p={p} data={data} leitura={leituraPlano} modo={modo} aberto={comprasAberto} onToggle={() => setComprasAberto((v) => !v)} />
            <div>
              <button type="button" onClick={onHist} aria-expanded={histAberto} aria-controls={"analises-" + p.t} style={{ ...btnDisclosure, minHeight: 44 }}>
                <span>{cartaoPosicaoTxt(modo, "historico", { n: nHist })}</span>
                <span style={{ color: T.accent }}>{cartaoPosicaoTxt(modo, histAberto ? "ocultar" : "ver")}</span>
              </button>
              <div id={"analises-" + p.t} hidden={!histAberto}>
                {histAberto && <HistoricoAnalises p={p} data={data} />}
              </div>
            </div>
          </div>
        )}
      </div>
      {/* quick 261013-29f (2026-10-13): um só controle abrir/fechar; aberto ele fica DEPOIS do corpo (mesmo elemento, o foco não se perde) */}
      <button
        type="button"
        onClick={() => {
          if (naFolha) { onFecharFolha(); return; }
          const fechando = aberto;
          setAberto((v) => !v);
          if (fechando) requestAnimationFrame(() => { if (raizRef.current) raizRef.current.scrollIntoView({ block: "nearest" }); });
        }}
        aria-expanded={aberto}
        aria-controls={idCorpo}
        style={{ display: "block", width: "100%", minHeight: 44, marginTop: `${SP[3]}px`, background: "transparent", border: "none", borderTop: `1px solid ${T.borderSubtle}`, color: T.accent, fontSize: TIPO_CARD.corpo, fontWeight: 700, textAlign: "center" }}
      >
        {cartaoPosicaoTxt(modo, aberto ? "rodape_fechar" : "rodape_abrir")}
      </button>
      {/* quick 261013-cqk: sob a folha o FAB some (overlayLivre), então a folga seria espaço vazio */}
      {aberto && !naFolha && <div aria-hidden style={{ height: FOLGA_FAB_PET }} />}
    </div>
  );
}

// ---------------------------------------------------------------------------
// quick 261013-cqk (2026-10-13) — lista compacta de posições + folha (opção B).
// Nenhuma conta aqui: ordem e chip vêm de listaPosicoes.js (que lê o MESMO estado
// principal do card, inclusive a proximidade do backend); estas peças só desenham.
// ---------------------------------------------------------------------------
const CORES_TOM_LISTA = { atencao: T.warn, info: T.borderDashed, encerrada: T.textMuted, neutro: T.borderSubtle };

// Texto do chip de atenção: estado do motor/plano, ou o texto de vencimento.
function textoChipAtencao(chip, modo, textoVence) {
  if (!chip) return null;
  if (chip.tipo === "vencimento") return textoVence || null;
  if (chip.chave === "motor") return (chip.vals && chip.vals.texto) || null;
  return cartaoPosicaoTxt(modo, chip.chave, chip.vals) || null;
}

function ChipsOrdenacaoPosicoes({ ordem, onOrdem, modo }) {
  const itens = [["atencao", "ordenar_atencao"], ["resultado", "ordenar_resultado"], ["vencimento", "ordenar_vencimento"]];
  return (
    <div role="group" aria-label={cartaoPosicaoTxt(modo, "ordenar_aria")} style={{ display: "flex", flexWrap: "wrap", gap: `${SP[2]}px`, marginBottom: `${SP[3]}px` }}>
      {itens.map(([c, chave]) => (
        <button key={c} type="button" aria-pressed={ordem === c} onClick={() => onOrdem(c)} style={{ minHeight: 44, borderRadius: "999px", padding: `0 ${SP[3]}px`, background: ordem === c ? T.accentTint : "transparent", border: `1px solid ${ordem === c ? T.accent : T.borderSubtle}`, color: ordem === c ? T.accent : T.textSecondary, fontSize: TIPO_CARD.corpo, ...(ordem === c ? { fontWeight: 700 } : { fontWeight: 400 }) }}>
          {cartaoPosicaoTxt(modo, chave)}
        </button>
      ))}
    </div>
  );
}

function ChipAtencaoLista({ chip, modo, textoVence }) {
  const txt = textoChipAtencao(chip, modo, textoVence);
  if (!chip || !txt) return null;
  if (chip.tipo === "vencimento") {
    return <span style={{ display: "inline-flex", alignItems: "center", background: T.warnTint10, border: `1px solid ${T.warn}`, color: T.warn, padding: `${SP[1]}px ${SP[2]}px`, borderRadius: "999px", fontSize: TIPO_CARD.chip, fontWeight: 700, whiteSpace: "nowrap" }}>{txt}</span>;
  }
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: `${SP[1]}px`, borderRadius: "999px", background: T.bgBase, border: `1px solid ${CORES_TOM_LISTA[chip.tom] || T.borderSubtle}`, color: T.textSecondary, fontSize: TIPO_CARD.chip, padding: `${SP[1]}px ${SP[2]}px` }}>
      {chip.glifo === "cadeado" ? <IconeCadeado /> : <span aria-hidden>{chip.glifo}</span>}
      <span>{txt}</span>
    </span>
  );
}

// Trilho fino stop / PM / agora / alvo; posições só por dominioRegua + posRegua.
function MiniReguaLista({ p, leitura }) {
  if (!p || p.stop == null || p.alvo == null) return null;
  const preco = leitura && leitura.preco != null ? leitura.preco : null;
  if (preco == null) return null;
  const dom = dominioRegua([p.stop, p.alvo, p.avg, preco]);
  if (!dom) return null;
  const traco = (v, cor, larg) => (
    <div aria-hidden style={{ position: "absolute", top: "-3px", width: larg + "px", height: "10px", transform: "translateX(-50%)", left: posRegua(v, dom) + "%", background: cor }} />
  );
  return (
    <div aria-hidden style={{ position: "relative", flex: "1 1 64px", minWidth: "64px", height: "4px", borderRadius: "999px", background: T.knob }}>
      {traco(p.stop, T.negative, 2)}
      {traco(p.alvo, T.positive, 2)}
      {p.avg != null && traco(p.avg, T.textSecondary, 2)}
      <div aria-hidden style={{ position: "absolute", top: "50%", left: posRegua(preco, dom) + "%", width: "10px", height: "10px", borderRadius: "50%", boxSizing: "border-box", transform: "translate(-50%,-50%)", background: T.textPrimary, border: `2px solid ${T.bgCard}` }} />
    </div>
  );
}

// Faixa curta da estrutura (piso/teto vêm do motor).
function textoFaixaLista(e, modo) {
  if (!e || !e.faixa) return null;
  const piso = e.faixa.piso == null ? cartaoPosicaoTxt(modo, "sem_piso") : price(e.faixa.piso);
  const teto = e.faixa.teto == null ? cartaoPosicaoTxt(modo, "sem_teto") : price(e.faixa.teto);
  return cartaoPosicaoTxt(modo, "linha_faixa", { piso, teto });
}

// Corpo comum das linhas: botão único de 2 andares.
function CorpoLinhaLista({ ticker, selo, valorTxt, corValor, chipTopo, legendaTopo, meio, atencao, textoVence, variacao, modo, onAbrir }) {
  const estadoTxt = textoChipAtencao(atencao.chip, modo, textoVence);
  const aria = estadoTxt
    ? cartaoPosicaoTxt(modo, "linha_aria", { ticker, resultado: valorTxt, estado: estadoTxt })
    : cartaoPosicaoTxt(modo, "linha_aria_sem_estado", { ticker, resultado: valorTxt });
  return (
    <button type="button" onClick={onAbrir} aria-haspopup="dialog" aria-label={aria} style={{ display: "block", width: "100%", minHeight: 44, textAlign: "left", background: "transparent", border: "none", padding: `${SP[3]}px`, color: T.textPrimary }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: `${SP[3]}px` }}>
        <div style={{ display: "flex", alignItems: "baseline", flexWrap: "wrap", gap: `${SP[2]}px`, minWidth: 0 }}>
          <span style={{ fontFamily: MONO, fontWeight: 700, fontSize: TIPO_CARD.corpo }}>{ticker}</span>
          {selo && <span style={{ fontSize: TIPO_CARD.legenda, fontWeight: 400, color: T.textSecondary }}>{selo}</span>}
        </div>
        <div style={{ flex: "0 0 auto", textAlign: "right", whiteSpace: "nowrap" }}>
          <div style={{ fontFamily: MONO, fontVariantNumeric: "tabular-nums", fontWeight: 700, fontSize: TIPO_CARD.corpo, color: corValor }}>{valorTxt}</div>
          {chipTopo ? (
            <span style={{ display: "inline-block", marginTop: `${SP[1]}px`, background: "var(--cv-pendente-bg)", color: "var(--cv-pendente-texto)", borderRadius: "999px", fontSize: TIPO_CARD.chip, padding: `${SP[1]}px ${SP[2]}px`, whiteSpace: "nowrap" }}>{cartaoPosicaoTxt(modo, chipTopo)}</span>
          ) : legendaTopo ? (
            <div style={{ fontSize: TIPO_CARD.legenda, fontWeight: 400, color: T.textSecondary }}>{cartaoPosicaoTxt(modo, legendaTopo)}</div>
          ) : null}
        </div>
      </div>
      <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: `${SP[2]}px`, marginTop: `${SP[2]}px` }}>
        {meio}
        <ChipAtencaoLista chip={atencao.chip} modo={modo} textoVence={textoVence} />
        {variacao != null && <span style={{ flex: "1 1 auto", textAlign: "right", fontFamily: MONO, fontVariantNumeric: "tabular-nums", fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary }}>{pct(variacao)}</span>}
      </div>
    </button>
  );
}

function LinhaPosicao({ p, e, res, leitura, atencao, textoVence, modo, onAbrir }) {
  const valor = res.cabecalho.valor;
  const corValor = valor == null ? T.textMuted : sinalResultado(valor) === "pos" ? T.positive : sinalResultado(valor) === "neg" ? T.negative : T.textMuted;
  const valorTxt = valor == null && res.chipCabecalho ? cartaoPosicaoTxt(modo, res.chipCabecalho) : rsSinalNbsp(valor);
  const leg = res.cabecalho.legenda;
  const legendaTopo = leg === "legenda_resultado_so_acoes" || leg === "legenda_resultado_estrutura" ? leg : null;
  const faixa = textoFaixaLista(e, modo);
  const meio = e
    ? (faixa ? <span style={{ fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary }}>{faixa}</span> : null)
    : <MiniReguaLista p={p} leitura={leitura} />;
  const variacao = leitura && leitura.variacaoPct != null ? leitura.variacaoPct : null;
  const selo = e ? cartaoPosicaoTxt(modo, "selo_estrutura", { nome: e.nomeTexto }) : null;
  return (
    <CorpoLinhaLista ticker={p.t} selo={selo} valorTxt={valorTxt} corValor={corValor} chipTopo={res.chipCabecalho} legendaTopo={legendaTopo} meio={meio} atencao={atencao} textoVence={textoVence} variacao={variacao} modo={modo} onAbrir={onAbrir} />
  );
}

function LinhaPernaAvulsa({ t, e, modoLeitura, atencao, textoVence, modo, onAbrir }) {
  const res = linhasResultadoV6({ estrutura: e });
  const valor = e ? res.cabecalho.valor : null;
  const corValor = valor == null ? T.textMuted : sinalResultado(valor) === "pos" ? T.positive : sinalResultado(valor) === "neg" ? T.negative : T.textMuted;
  const lendo = modoLeitura === "carregando" || modoLeitura === "falha";
  const valorTxt = e ? (valor == null ? cartaoPosicaoTxt(modo, "chip_total_suspenso") : rsSinalNbsp(valor)) : (lendo ? estruturaCardTxt(modo, modoLeitura === "carregando" ? "lendo" : "indisponivel") : "—");
  const faixa = textoFaixaLista(e, modo);
  const meio = faixa ? <span style={{ fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary }}>{faixa}</span> : null;
  return (
    <CorpoLinhaLista ticker={t} selo={cartaoPosicaoTxt(modo, "selo_so_opcoes")} valorTxt={valorTxt} corValor={corValor} chipTopo={null} legendaTopo={null} meio={meio} atencao={atencao} textoVence={textoVence} variacao={null} modo={modo} onAbrir={onAbrir} />
  );
}

// ---------------------------------------------------------------------------
// quick 261013-svo (2026-10-13) — painel de atenção/hoje no topo da aba Posições e
// evolução do resultado em aberto da posição na folha. Toda conta, data e junção de
// texto vem pronta de painelPosicoes.js / evolucaoPosicao.js (puros, testados); aqui só
// se formata e se desenha. Nenhuma IA, nenhuma conta financeira no componente. Cotação e
// fechamento sem dado válido não viram número: aparece "—" ou o estado sem dados.
// ---------------------------------------------------------------------------
function ContadoresAtencao({ resumo, filtro, onFiltro, modo }) {
  const corNivel = { 0: T.warn, 1: T.warn, 2: T.warn, 3: T.textSecondary, 4: T.accent, 5: T.textMuted };
  const texto = { fontSize: TIPO_CARD.corpo, fontWeight: 400, color: T.textSecondary };
  return (
    <div role="group" aria-label={cartaoPosicaoTxt(modo, "atn_grupo_aria")} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: `${SP[2]}px` }}>
      {resumo.estado === "lendo" && <div role="status" style={texto}>{cartaoPosicaoTxt(modo, "atn_lendo")}</div>}
      {resumo.estado === "nenhum" && <div style={texto}>{cartaoPosicaoTxt(modo, "atn_nenhuma")}</div>}
      {resumo.estado === "ok" && resumo.grupos.map((g) => {
        const sel = filtro === g.nivel;
        const rotulo = cartaoPosicaoTxt(modo, CHAVE_NIVEL[g.nivel]);
        return (
          <button key={g.nivel} type="button" aria-pressed={sel} aria-label={cartaoPosicaoTxt(modo, "atn_contador_aria", { rotulo, n: g.n })} onClick={() => onFiltro(sel ? null : g.nivel)} style={{ minHeight: 44, display: "inline-flex", alignItems: "center", gap: `${SP[2]}px`, borderRadius: "999px", padding: `0 ${SP[3]}px`, background: sel ? T.accentTint : "transparent", border: `1px solid ${sel ? T.accent : corNivel[g.nivel]}`, color: sel ? T.accent : T.textPrimary, fontSize: TIPO_CARD.corpo, fontWeight: 400 }}>
            <span style={{ fontFamily: MONO, fontWeight: 700, color: corNivel[g.nivel] }}>{g.n}</span>
            <span>{rotulo}</span>
          </button>
        );
      })}
      {filtro !== null && (
        <button type="button" onClick={() => onFiltro(null)} style={{ minHeight: 44, background: "transparent", border: "none", padding: `0 ${SP[2]}px`, color: T.accent, fontSize: TIPO_CARD.corpo, fontWeight: 700 }}>
          {cartaoPosicaoTxt(modo, "atn_ver_todas")}
        </button>
      )}
    </div>
  );
}

function BlocoHoje({ hoje, quotesAt, modo, onEvolucao }) {
  const rotulo = { fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary };
  const lote = quotesAt ? cartaoPosicaoTxt(modo, "hoje_lote_hora", { hora: quotesAt }) : cartaoPosicaoTxt(modo, "hoje_sem_hora");
  const fonteTxt = hoje.tipoFonte === "uma"
    ? cartaoPosicaoTxt(modo, "hoje_fonte_uma", { fonte: hoje.fontesTxt, lote })
    : hoje.tipoFonte === "varias"
      ? cartaoPosicaoTxt(modo, "hoje_fontes", { fontes: hoje.fontesTxt, lote })
      : cartaoPosicaoTxt(modo, "hoje_sem_fonte", { lote });
  const cor = hoje.dia ? (sinalResultado(hoje.dia.valor) === "pos" ? T.positive : sinalResultado(hoje.dia.valor) === "neg" ? T.negative : T.textMuted) : T.textMuted;
  const lista = (titulo, itens, corItem) => (itens.length > 0 ? (
    <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: `${SP[2]}px` }}>
      <span style={rotulo}>{cartaoPosicaoTxt(modo, titulo)}</span>
      {itens.map((i) => <span key={i.t} style={{ fontFamily: MONO, fontSize: TIPO_CARD.corpo, fontWeight: 700, color: corItem }}>{cartaoPosicaoTxt(modo, "hoje_item", { ticker: i.t, pct: pct(i.change) })}</span>)}
    </div>
  ) : null);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: `${SP[2]}px` }}>
      <div style={{ fontSize: TIPO_CARD.corpo, fontWeight: 700, color: T.textPrimary }}>{cartaoPosicaoTxt(modo, "hoje_titulo")}</div>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "baseline", gap: `${SP[2]}px` }}>
        <span style={rotulo}>{cartaoPosicaoTxt(modo, "hoje_carteira_dia")}</span>
        {hoje.dia ? (
          <>
            <span style={{ fontFamily: MONO, fontSize: TIPO_CARD.corpo, fontWeight: 700, color: cor }}>{rsSinalNbsp(hoje.dia.valor)}</span>
            <span style={{ fontFamily: MONO, fontSize: TIPO_CARD.corpo, fontWeight: 400, color: cor }}>{pct(hoje.dia.pct)}</span>
          </>
        ) : (
          <>
            <span style={{ fontFamily: MONO, fontSize: TIPO_CARD.corpo, fontWeight: 700, color: T.textMuted }}>—</span>
            <span style={rotulo}>{cartaoPosicaoTxt(modo, "hoje_sem_dado")}</span>
          </>
        )}
      </div>
      {lista("hoje_altas", hoje.altas, T.positive)}
      {lista("hoje_baixas", hoje.baixas, T.negative)}
      {hoje.semCotacao.length > 0 && <div style={rotulo}>{cartaoPosicaoTxt(modo, "hoje_sem_cotacao", { tickers: hoje.semCotacaoTxt })}</div>}
      <div style={{ fontSize: TIPO_CARD.legenda, fontWeight: 400, color: T.textMuted }}>{fonteTxt}</div>
      <div>
        <button type="button" onClick={onEvolucao} style={{ minHeight: 44, background: "transparent", border: "none", padding: 0, color: T.accent, fontSize: TIPO_CARD.corpo, fontWeight: 700, textAlign: "left" }}>
          {cartaoPosicaoTxt(modo, "hoje_link_evolucao")}
        </button>
      </div>
    </div>
  );
}

function PainelPosicoes({ resumo, filtro, onFiltro, hoje, quotesAt, modo, onEvolucao }) {
  return (
    <div style={{ background: T.bgCard, border: `1px solid ${T.borderSubtle}`, borderRadius: "12px", padding: `${SP[4]}px`, marginBottom: `${SP[4]}px`, display: "flex", flexDirection: "column", gap: `${SP[4]}px` }}>
      <ContadoresAtencao resumo={resumo} filtro={filtro} onFiltro={onFiltro} modo={modo} />
      <BlocoHoje hoje={hoje} quotesAt={quotesAt} modo={modo} onEvolucao={onEvolucao} />
    </div>
  );
}

function GraficoResultadoPosicao({ serie, ticker, modo }) {
  const g = geometriaSerie({ pontos: serie.pontos, marcas: serie.marcas });
  const aria = cartaoPosicaoTxt(modo, "evo_aria", { ticker, inicio: serie.inicioBr, fim: serie.ateBr, min: rsSinalNbsp(serie.min), max: rsSinalNbsp(serie.max), ultimo: rsSinalNbsp(serie.ultimo) });
  const eixo = { fontFamily: MONO, fontSize: TIPO_CARD.legenda, fontWeight: 400, color: T.textMuted };
  const temCompra = serie.marcas.some((mk) => mk.tipo === "compra");
  const temVenda = serie.marcas.some((mk) => mk.tipo === "venda");
  return (
    <div>
      <div style={eixo}>{rsSinalNbsp(serie.max)}</div>
      <svg role="img" aria-label={aria} width="100%" height={g.H} viewBox={`0 0 ${g.W} ${g.H}`} preserveAspectRatio="none" style={{ display: "block", overflow: "visible" }}>
        <line x1={0} x2={g.W} y1={g.yZero} y2={g.yZero} strokeDasharray="4 3" vectorEffect="non-scaling-stroke" style={{ stroke: T.borderSubtle }} />
        <path d={g.d} fill="none" strokeWidth="1.6" vectorEffect="non-scaling-stroke" style={{ stroke: T.textSecondary }} />
        {g.marcas.map((mk, i) => (mk.tipo === "compra"
          ? <path key={i} transform={`translate(${mk.x} ${mk.y})`} d="M0 -5 L-4 3 L4 3 Z" style={{ fill: T.positive }} />
          : <path key={i} transform={`translate(${mk.x} ${mk.y})`} d="M0 5 L-4 -3 L4 -3 Z" style={{ fill: T.negative }} />))}
      </svg>
      <div style={eixo}>{rsSinalNbsp(serie.min)}</div>
      {(temCompra || temVenda) && (
        <div style={{ display: "flex", gap: `${SP[3]}px`, fontSize: TIPO_CARD.legenda, fontWeight: 400 }}>
          {temCompra && <span style={{ color: T.positive }}>{cartaoPosicaoTxt(modo, "evo_leg_compra")}</span>}
          {temVenda && <span style={{ color: T.negative }}>{cartaoPosicaoTxt(modo, "evo_leg_venda")}</span>}
        </div>
      )}
    </div>
  );
}

function EvolucaoResultadoPosicao({ p, data, modo, comEstrutura }) {
  const [tentativa, setTentativa] = useState(0);
  const [carga, setCarga] = useState({ status: "carregando", r: null });
  const rec = reconstruirPosicao({ ticker: p.t, history: data.history, posicao: p });
  const hojeYmd = hojeBRT();
  const periodo = rec.ok ? periodoCandles(rec.inicioYmd, hojeYmd) : null;
  // Candles só ao montar a folha (naFolha), por store.technicals — mesmo caminho do OpsSparkline.
  // Deps primitivas, sem polling; sem reconstrução que feche ou sem período não há o que buscar.
  useEffect(() => {
    if (!periodo) return undefined;
    let vivo = true;
    setCarga({ status: "carregando", r: null });
    store.technicals(p.t, periodo).then((r) => { if (vivo) setCarga({ status: "ok", r }); }).catch(() => { if (vivo) setCarga({ status: "falha", r: null }); });
    return () => { vivo = false; };
  }, [p.t, periodo, tentativa]);
  const texto = { fontSize: TIPO_CARD.corpo, fontWeight: 400, color: T.textSecondary };
  const rotulo = { fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textMuted };
  const semDados = (motivoChave) => (
    <>
      <div style={texto}>{cartaoPosicaoTxt(modo, "evo_sem_dados")}</div>
      <div style={rotulo}>{cartaoPosicaoTxt(modo, motivoChave)}</div>
    </>
  );
  let corpo;
  if (!rec.ok) {
    corpo = semDados(rec.motivo === "sem_compra" ? "evo_motivo_sem_compra" : "evo_motivo_nao_fecha");
  } else if (!periodo) {
    corpo = semDados("evo_motivo_periodo");
  } else if (carga.status === "carregando") {
    corpo = <div role="status" style={rotulo}>{cartaoPosicaoTxt(modo, "evo_carregando")}</div>;
  } else if (carga.status === "falha") {
    corpo = (
      <>
        <div style={texto}>{cartaoPosicaoTxt(modo, "evo_falha")}</div>
        <button type="button" onClick={() => setTentativa((n) => n + 1)} style={{ minHeight: 44, alignSelf: "flex-start", background: "transparent", border: `1px solid ${T.accent}`, borderRadius: "999px", padding: `0 ${SP[3]}px`, color: T.accent, fontSize: TIPO_CARD.corpo, fontWeight: 700 }}>
          {cartaoPosicaoTxt(modo, "tentar_de_novo")}
        </button>
      </>
    );
  } else {
    const serie = serieResultadoPosicao({ ticker: p.t, history: data.history, candles: carga.r && carga.r.candles, posicao: p, hojeYmd });
    if (!serie.ok) {
      corpo = semDados(serie.motivo === "candles_insuficientes" ? "evo_motivo_candles" : "evo_motivo_nao_fecha");
    } else {
      const fonte = carga.r && carga.r.source ? FONTE_LABEL(carga.r.source) : cartaoPosicaoTxt(modo, "evo_fonte_desconhecida");
      corpo = (
        <>
          <GraficoResultadoPosicao serie={serie} ticker={p.t} modo={modo} />
          <div style={rotulo}>{cartaoPosicaoTxt(modo, "evo_fonte", { fonte, data: serie.ateBr })}</div>
          {serie.parcial && <div style={rotulo}>{cartaoPosicaoTxt(modo, "evo_desde_janela", { data: serie.desdeBr })}</div>}
          <div style={rotulo}>{cartaoPosicaoTxt(modo, "evo_explica")}</div>
        </>
      );
    }
  }
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: `${SP[2]}px`, border: `1px solid ${T.borderSubtle}`, borderRadius: "12px", padding: `${SP[3]}px` }}>
      <div style={{ fontSize: TIPO_CARD.corpo, fontWeight: 700, color: T.textPrimary }}>{cartaoPosicaoTxt(modo, "evo_titulo")}</div>
      {comEstrutura && <div style={rotulo}>{cartaoPosicaoTxt(modo, "evo_opcoes_fora")}</div>}
      {corpo}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Fase 46 (46-06, CART6-02): card ABERTO v6 — seletor de face, flip 3D, face
// Ação, bloco BÓRIS IA. Números, estados e ações idênticos nos dois modos; o
// modo muda só cor, rótulos e camada didática (D-13). Todo valor/frase vem do
// backend (leituraPlano/estrutura); aqui só se formata e se dispara handlers
// herdados (nenhum fluxo novo de ordem). Só T.*, SP e tipografia 20/14/12.
// ---------------------------------------------------------------------------
function SeletorFace({ ticker, face, nPernas, onTrocar, modo }) {
  const btn = (id, rotulo) => {
    const sel = face === id;
    return (
      <button
        key={id}
        type="button"
        aria-pressed={sel}
        onClick={() => onTrocar(id)}
        style={{ minHeight: 44, borderRadius: "9px", background: sel ? T.accentTint10 : "transparent", border: sel ? `1px solid ${T.accent}` : "1px solid transparent", color: sel ? T.textPrimary : T.textSecondary, fontSize: TIPO_CARD.corpo, fontWeight: 700 }}
      >
        {rotulo}
      </button>
    );
  };
  return (
    <div role="group" aria-label={cartaoPosicaoTxt(modo, "face_grupo_aria", { ticker })} style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: `${SP[1]}px`, padding: `${SP[1]}px`, border: `1px solid ${T.borderSubtle}`, borderRadius: "11px", background: T.bgBase }}>
      {btn("acao", cartaoPosicaoTxt(modo, "face_acao"))}
      {btn("opcoes", cartaoPosicaoTxt(modo, "face_opcoes", { n: nPernas }))}
    </div>
  );
}

// Flip 3D só da área abaixo do seletor. A preferência de movimento é lida NA HORA
// da troca (D-17): reduzido = troca imediata e sem timer. Só a face exibida é
// montada. Durante a animação `busy` trava; o último alvo vence ao terminar.
function AreaFlip({ face, render }) {
  const [est, setEst] = useState({ exibida: face, fase: "repouso", d: 0 });
  const alvoRef = useRef(face);
  const exibidaRef = useRef(face);
  const busyRef = useRef(false);
  const timersRef = useRef([]);
  const ir = () => {
    const alvo = alvoRef.current;
    if (alvo === exibidaRef.current) return;
    const d = flipDuracaoMs(prefereMovimentoReduzido(window));
    if (d.total === 0) {
      exibidaRef.current = alvo;
      setEst({ exibida: alvo, fase: "repouso", d: 0 });
      return;
    }
    busyRef.current = true;
    setEst((s) => ({ ...s, fase: "saida", d: d.saida }));
    timersRef.current.push(setTimeout(() => {
      exibidaRef.current = alvoRef.current;
      setEst({ exibida: alvoRef.current, fase: "entrada", d: d.entrada });
      timersRef.current.push(setTimeout(() => {
        busyRef.current = false;
        setEst((s) => ({ ...s, fase: "repouso" }));
        ir();
      }, d.entrada));
    }, d.saida));
  };
  useEffect(() => {
    alvoRef.current = face;
    if (!busyRef.current) ir();
  }, [face]);
  useEffect(() => () => { timersRef.current.forEach(clearTimeout); }, []);
  const anim = est.fase === "saida" ? `borisFlipOut ${est.d}ms ease-in forwards` : est.fase === "entrada" ? `borisFlipIn ${est.d}ms ease-out forwards` : "none";
  return (
    <div style={{ perspective: "1100px" }} aria-live="polite" aria-busy={est.fase !== "repouso"}>
      <style>{"@keyframes borisFlipOut{from{transform:rotateY(0deg)}to{transform:rotateY(90deg)}}@keyframes borisFlipIn{from{transform:rotateY(-90deg)}to{transform:rotateY(0deg)}}"}</style>
      <div style={{ animation: anim, backfaceVisibility: "hidden" }}>{render(est.exibida)}</div>
    </div>
  );
}

// quick 261013-29f (2026-10-13): corpo aberto enxuto (opção A). Evolução primeiro
// (par PM -> atual, régua com ✎ Ajustar, chips), Plano só com R:R e setup. Stop e
// alvo aparecem UMA vez (régua, ou texto quando há estrutura) e nunca são vetados:
// Ajustar / Falta definir sempre tocáveis. Sem número novo: tudo vem de p/leitura.
function FaceAcao({ p, leitura, data, total, modo, cp, onEditarPlano, editandoPlano, editorPlano, comEstrutura, onRedefinir }) {
  const L = leitura || {};
  const planoInvalido = !!(L && !L.desatualizada && L.plano === "invalido"); // Fase 50 D-13
  const rotulo = { fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary };
  const tituloBloco = { fontSize: TIPO_CARD.rotulo, fontWeight: 700, color: T.textSecondary };
  const valor = { fontFamily: MONO, fontSize: TIPO_CARD.corpo, fontWeight: 700, color: T.textPrimary, fontVariantNumeric: "tabular-nums" };
  const chipPill = { borderRadius: "999px", background: T.bgBase, color: T.textSecondary, fontSize: TIPO_CARD.chip, padding: `${SP[1]}px ${SP[2]}px`, whiteSpace: "nowrap" };
  const linha = (k, rot, val) => (
    <div key={k} style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: `${SP[2]}px`, minHeight: 44, padding: `${SP[2]}px 0`, boxSizing: "border-box", borderTop: `1px solid ${T.borderSubtle}` }}>
      <span style={{ ...rotulo, flex: "0 0 auto" }}>{rot}</span>
      {val}
    </div>
  );
  const btnDefinir = (
    <button type="button" onClick={onEditarPlano} aria-expanded={!!editandoPlano} style={{ background: "transparent", border: "none", minHeight: 44, padding: 0, color: T.accent, fontSize: TIPO_CARD.corpo, fontWeight: 700 }}>
      {cartaoPosicaoTxt(modo, "falta_definir")}
    </button>
  );
  const btnAjustar = (
    <button type="button" onClick={onEditarPlano} aria-expanded={!!editandoPlano} aria-label={cartaoPosicaoTxt(modo, "ajustar_plano_aria", { ticker: p.t })} style={{ background: "transparent", border: "none", minHeight: 44, padding: 0, color: T.accent, fontSize: TIPO_CARD.corpo, fontWeight: 700 }}>
      {cartaoPosicaoTxt(modo, "ajustar_plano")}
    </button>
  );
  const LEG = (cp && cp.estruturaLegenda) || {};
  const completo = p.stop != null && p.alvo != null;
  const dias = daysSince(openedAt(data.history, p.t, p));
  const pctCap = pctDoCapital(p.qty, L.preco, total);
  const se = p.setupEntrada;
  const gat = L.gatilhoStatus === "valido" ? ["gatilho_valido", T.positive] : L.gatilhoStatus === "invalidado" ? ["gatilho_invalidado", T.negative] : null;
  const numTxt = { fontFamily: MONO, fontWeight: 700, fontSize: TIPO_CARD.corpo, fontVariantNumeric: "tabular-nums" };
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: `${SP[3]}px` }}>
      <div style={{ display: "flex", flexDirection: "column", gap: `${SP[2]}px` }}>
        <div style={tituloBloco}>{cartaoPosicaoTxt(modo, "evolucao_titulo")}</div>
        {!comEstrutura && (
          <div style={{ display: "grid", gridTemplateColumns: "1fr auto 1fr", gap: `${SP[2]}px`, alignItems: "end" }}>
            <div>
              <div style={rotulo}>{cartaoPosicaoTxt(modo, "preco_medio")}</div>
              <div style={valor}>{p.avg == null ? "—" : rsNbsp(p.avg)}</div>
            </div>
            <span aria-hidden style={{ color: T.textSecondary, fontSize: TIPO_CARD.corpo }}>→</span>
            <div style={{ textAlign: "right" }}>
              <div style={rotulo}>{cartaoPosicaoTxt(modo, "cotacao_atual")}</div>
              <div style={valor}>{L.preco == null ? "—" : rsNbsp(L.preco)}</div>
            </div>
          </div>
        )}
        <div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: `${SP[2]}px`, flexWrap: "wrap" }}>
            <span style={tituloBloco}>{cartaoPosicaoTxt(modo, "regua_titulo")}</span>
            {completo ? btnAjustar : (
              <span style={{ display: "inline-flex", alignItems: "center", flexWrap: "wrap", justifyContent: "flex-end", gap: `${SP[2]}px` }}>
                {p.stop != null && <span style={rotulo}>{LEG.stop || "Stop"} <b style={{ ...numTxt, color: T.negative }}>{rsNbsp(p.stop)}</b></span>}
                {p.alvo != null && <span style={rotulo}>{LEG.alvo || "Alvo"} <b style={{ ...numTxt, color: T.positive }}>{rsNbsp(p.alvo)}</b></span>}
                {btnDefinir}
              </span>
            )}
          </div>
          {completo && (comEstrutura ? (
            <div style={rotulo}>
              <b style={{ ...numTxt, color: T.negative }}>{rsNbsp(p.stop)}</b> · <b style={{ ...numTxt, color: T.positive }}>{rsNbsp(p.alvo)}</b>
            </div>
          ) : (
            <ReguaPlano p={p} leitura={L} cp={cp} modo={modo} />
          ))}
        </div>
        {editorPlano}
        <div style={{ display: "flex", flexWrap: "wrap", gap: `${SP[2]}px` }}>
          {!comEstrutura && <ChipEstadoV6 p={p} leitura={L} modo={modo} />}
          {!comEstrutura && <span style={chipPill}>{cartaoPosicaoTxt(modo, "chip_qtd", { qty: String(p.qty) })}</span>}
          <span style={chipPill}>{cartaoPosicaoTxt(modo, "em_operacao") + " " + (dias == null ? "—" : dias === 0 ? "hoje" : dias + (dias > 1 ? " dias" : " dia"))}</span>
          {pctCap != null && <span style={chipPill}>{cartaoPosicaoTxt(modo, "do_capital") + " " + pctCap.toFixed(1).replace(".", ",") + "%"}</span>}
        </div>
      </div>

      {(L.rr != null || L.rrPlano != null || se || planoInvalido) && (
        <div>
          <div style={tituloBloco}>{cartaoPosicaoTxt(modo, "plano_titulo")}</div>
          {planoInvalido && (
            /* Fase 50 (D-13): marcos gravados que o motor recusa — o texto vem pronto do
               backend; o toque abre o modal de marcos (Aplicar fica sempre habilitado). */
            <div role="alert" style={{ padding: `${SP[2]}px 0`, display: "flex", flexDirection: "column", gap: `${SP[2]}px` }}>
              <div style={{ fontSize: TIPO_CARD.corpo, fontWeight: 700, color: T.textPrimary }}>{cartaoPosicaoTxt(modo, "estado_plano_invalido")}</div>
              {L.textoInvalido && <div style={{ fontSize: TIPO_CARD.rotulo, color: T.textSecondary, lineHeight: 1.5, overflowWrap: "anywhere" }}>{L.textoInvalido}</div>}
              <button type="button" onClick={onRedefinir} style={{ minHeight: 44, alignSelf: "flex-start", padding: `0 ${SP[3]}px`, borderRadius: "10px", border: `1px solid ${T.accent}`, background: "transparent", color: T.accent, fontSize: TIPO_CARD.corpo, fontWeight: 700 }}>Redefinir</button>
            </div>
          )}
          {L.rr != null && linha("rr", cartaoPosicaoTxt(modo, "rr_atual"), <span style={valor}>{nf2.format(L.rr)}</span>)}
          {L.rrPlano != null && linha("rrPlano", cartaoPosicaoTxt(modo, "rr_plano"), <span style={valor}>{nf2.format(L.rrPlano)}</span>)}
          {se && linha("setup", cartaoPosicaoTxt(modo, "setup_entrada"), (
            <span style={{ flex: "1 1 auto", minWidth: 0, textAlign: "right", overflowWrap: "anywhere", fontSize: TIPO_CARD.corpo, color: T.textPrimary }}>
              <b style={{ fontWeight: 400 }}>{se.setup || "—"}</b>
              {se.gatilho != null && <span> · <span style={{ fontFamily: MONO, fontVariantNumeric: "tabular-nums" }}>{rsNbsp(se.gatilho)}</span></span>}
              {gat && <span> · <b style={{ fontWeight: 700, color: gat[1] }}>{cartaoPosicaoTxt(modo, gat[0])}</b></span>}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

// quick 261013-29f (2026-10-13): Compras (N) saiu da FaceAcao e virou disclosure
// recolhido no fim do corpo. Conteúdo movido sem mudança de números.
function DetalheCompras({ p, data, leitura, modo, aberto, onToggle }) {
  const L = leitura || {};
  const rotulo = { fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary };
  const cps = comprasDaPosicao(data.history, p.t);
  const idCompras = "compras-" + p.t;
  return (
    <div style={{ borderTop: `1px solid ${T.borderSubtle}` }}>
      {cps.length > 0 ? (
        <>
          <button type="button" onClick={onToggle} aria-expanded={aberto} aria-controls={idCompras} style={{ display: "flex", width: "100%", justifyContent: "space-between", alignItems: "center", minHeight: 44, background: "transparent", border: "none", padding: 0, color: T.textPrimary, fontSize: TIPO_CARD.corpo, fontWeight: 700 }}>
            <span>{cartaoPosicaoTxt(modo, "compras_titulo", { n: cps.length })}</span>
            <span style={{ color: T.accent }}>{cartaoPosicaoTxt(modo, aberto ? "ocultar" : "ver")}</span>
          </button>
          <div id={idCompras} hidden={!aberto}>
            {aberto && (
              <>
                {cps.map((h, i) => (
                  <div key={i} style={{ display: "flex", gap: `${SP[2]}px`, minHeight: 44, alignItems: "center", borderTop: `1px solid ${T.borderSubtle}`, fontFamily: MONO, fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary, fontVariantNumeric: "tabular-nums" }}>
                    <span style={{ flex: 1.2 }}>{String(h.date || "").slice(0, 10)}</span>
                    <span style={{ flex: 1.6 }}>▲ {h.qty} × R$ {price(h.price)}</span>
                    <span style={{ flex: 1, textAlign: "right" }}>{money(totalDaCompra(h))}</span>
                  </div>
                ))}
                {L.notaPm && <div style={{ ...rotulo, lineHeight: 1.5, paddingTop: `${SP[2]}px` }}>{L.notaPm}</div>}
              </>
            )}
          </div>
        </>
      ) : (
        <div style={{ paddingTop: `${SP[2]}px` }}>
          <div style={{ fontSize: TIPO_CARD.corpo, fontWeight: 700, color: T.textPrimary }}>{cartaoPosicaoTxt(modo, "compras_indisponivel")}</div>
          <div style={{ ...rotulo, lineHeight: 1.5 }}>{cartaoPosicaoTxt(modo, "compras_sem_detalhe")}</div>
        </div>
      )}
    </div>
  );
}

// Bloco BÓRIS IA (nos dois modos): plano por IA SEMPRE habilitado (stop/alvo
// nunca são vetados, guardrail), Reanalisar, Histórico e a saída. A saída com 0
// ações livres usa aria-disabled + motivo visível; o backend (store.sell) segue
// recusando lastro (tudo-ou-nada intacto, T-46-18).
function BlocoBorisIA({ p, modo, ctx }) {
  const chavePlano = p.stop == null && p.alvo == null ? "plano_ia_definir" : p.stop == null || p.alvo == null ? "plano_ia_completar" : "plano_ia_ajustar";
  const semLivres = qtyLivre(p) === 0;
  const idMotivo = "saida-motivo-" + p.t;
  return (
    <div style={{ border: `1px solid ${T.borderSubtle}`, borderRadius: "10px", padding: `${SP[3]}px`, display: "flex", flexDirection: "column", gap: `${SP[3]}px` }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: `${SP[2]}px`, flexWrap: "wrap" }}>
        <span style={{ fontSize: TIPO_CARD.rotulo, fontWeight: 700, color: T.accent, letterSpacing: "0.06em" }}>{cartaoPosicaoTxt(modo, "kicker_ia")}</span>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))", gap: `${SP[2]}px` }}>
        <button type="button" onClick={() => ctx.openStopAlvo(p.t)} style={{ minHeight: 44, borderRadius: "10px", border: `1px solid ${T.accent}`, background: T.accent, color: T.onAccent, fontSize: TIPO_CARD.corpo, fontWeight: 700, display: "inline-flex", alignItems: "center", justifyContent: "center", gap: `${SP[1]}px` }}>
          <NavIcon id="evolucao" size={14} color="currentColor" /> {cartaoPosicaoTxt(modo, chavePlano)}
        </button>
        <button type="button" onClick={() => ctx.openAvaliar(p.t)} style={{ minHeight: 44, borderRadius: "10px", border: `1px solid ${T.borderSubtle}`, background: "transparent", color: T.textPrimary, fontSize: TIPO_CARD.corpo, fontWeight: 700 }}>
          {cartaoPosicaoTxt(modo, "reanalisar")}
        </button>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: `${SP[2]}px` }}>
        <button
          type="button"
          disabled={semLivres}
          onClick={semLivres ? undefined : () => ctx.A.openSell(p.t)}
          aria-disabled={semLivres ? "true" : undefined}
          aria-describedby={semLivres ? idMotivo : undefined}
          style={{ width: "100%", minHeight: 44, borderRadius: "10px", border: `1px solid ${semLivres ? T.borderSubtle : T.negative}`, background: semLivres ? "transparent" : T.negativeTint10, color: semLivres ? T.textFaint : T.negative, fontSize: TIPO_CARD.corpo, fontWeight: 700, opacity: semLivres ? 0.6 : 1, cursor: semLivres ? "not-allowed" : "pointer" }}
        >
          {cartaoPosicaoTxt(modo, semLivres ? "saida_sem_livres" : "saida")}
        </button>
        {semLivres && <div id={idMotivo} style={{ fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary, lineHeight: 1.5 }}>{cartaoPosicaoTxt(modo, "saida_motivo_lastro")}</div>}
      </div>
    </div>
  );
}

function HistoricoAnalises({ p, data }) {
  const log = ((data.analysisLog || {})[p.t]) || [];
  const txt = { fontSize: TIPO_CARD.rotulo, fontWeight: 400, lineHeight: 1.5 };
  return (
    <div style={{ padding: `${SP[3]}px`, borderRadius: "10px", background: T.bgBase, border: `1px solid ${T.borderFaint}` }}>
      {log.length === 0 && (
        <div style={{ ...txt, color: T.textSecondary }}>Sem registros ainda — cada análise e cada stop/alvo aplicados ficam guardados aqui, para você comparar o que a IA leu com o que aconteceu.</div>
      )}
      {log.slice().reverse().map((e, i) => (
        <div key={i} style={{ padding: `${SP[2]}px 0`, borderTop: i ? `1px solid ${T.borderFaint}` : "none", ...txt }}>
          <div style={{ display: "flex", justifyContent: "space-between", gap: `${SP[2]}px` }}>
            <b style={{ fontWeight: 700, color: T.textPrimary }}>{e.tipo || "análise"}{e.modelo ? " · " + e.modelo : ""}</b>
            <span style={{ color: T.textSecondary, fontFamily: MONO }}>{e.at || ""}</span>
          </div>
          <div style={{ color: T.textSecondary, marginTop: `${SP[1]}px` }}>
            {e.resumo ? e.resumo + " · " : ""}{e.preco != null ? "preço R$ " + price(e.preco) : ""}{e.stop != null ? " · stop R$ " + price(e.stop) : ""}{e.alvo != null ? " · alvo R$ " + price(e.alvo) : ""}
          </div>
        </div>
      ))}
    </div>
  );
}

// Edição manual de stop/alvo (herdada): sair do campo VAZIO não apaga — um blur
// sem querer (troca de app, notificação) não pode zerar a proteção da posição.
// Limpar de propósito é a ação explícita ✕.
function EditorStopAlvo({ p, ctx }) {
  const A = ctx.A;
  const campo = (chave, rotulo, valor, set) => (
    <div style={{ display: "flex", alignItems: "center", gap: `${SP[1]}px` }}>
      <input key={chave + "-" + p.t + "-" + (valor ?? "vazio")} type="number" step="0.01" placeholder={chave} aria-label={rotulo + " de " + p.t} defaultValue={valor ?? ""}
        onBlur={(ev) => { const v = ev.target.value; if (v.trim() !== "") set(p.t, v); }}
        style={{ ...field, width: "104px", minHeight: 44, fontFamily: MONO, fontSize: TIPO_CARD.corpo }} />
      {valor != null && (
        <button type="button" onClick={() => set(p.t, "")} aria-label={"Limpar " + chave + " de " + p.t}
          style={{ minWidth: 44, minHeight: 44, borderRadius: "7px", border: `1px solid ${T.borderSubtle}`, background: "transparent", color: T.textSecondary, fontSize: TIPO_CARD.corpo }}>✕</button>
      )}
    </div>
  );
  return (
    <div style={{ display: "flex", alignItems: "center", gap: `${SP[2]}px`, flexWrap: "wrap", padding: `${SP[3]}px`, borderRadius: "10px", background: T.bgBase, border: `1px solid ${T.borderFaint}` }}>
      {campo("stop", "Stop", p.stop, A.setStop)}
      {campo("alvo", "Alvo", p.alvo, A.setAlvo)}
      <div style={{ fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary, flex: 1, minWidth: "140px", lineHeight: 1.4 }}>Sai do campo para salvar — deixar vazio não apaga; use ✕ para limpar.</div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Fase 46 (46-07, CART6-03/04): camadas por modo dentro do card aberto.
// Estudo = simulador "e se?" (SimuladorEstudo) + termos tocáveis (TermosTocaveis).
// Operador = payoff no vencimento (PayoffOperador) + grade 3x2 com a conta
// (GradeConta). TODO número, zona, conta e definição vem do backend
// (`estrutura.cenarios` / `didatica`) ou da KB; aqui só se escolhe o ÍNDICE do
// ponto e se mapeia valor -> posição na tela (princípio 5, D-04/D-06/D-08).
// Sem `cenarios` nada é desenhado (princípio 4, D-16).
// ---------------------------------------------------------------------------
function SimuladorEstudo({ e, ticker, modo }) {
  const c = e && e.cenarios;
  const sim = c ? c.simulador : null;
  const [idx, setIdx] = useState(() => {
    const h = indiceNomeado(sim, "hoje");
    if (h != null) return h;
    const q = indiceNomeado(sim, "equilibrio");
    return q != null ? q : 0;
  });
  const ponto = pontoDoIndice(sim, idx);
  if (!sim || !ponto) return null;
  const rotuloTxt = { fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary };
  const zona = (sim.zonas && sim.zonas[ponto.zona]) || null;
  const zv = zonaVisual(ponto.zona);
  const corRes = sinalResultado(ponto.resultado) === "zero" ? T.textMuted : sinalResultado(ponto.resultado) === "pos" ? T.positive : T.negative;
  const dom = { min: sim.min, max: sim.max };
  const xBe = c.be != null ? posRegua(c.be, dom) : null;
  const xK = c.k != null ? posRegua(c.k, dom) : null;
  const xHoje = c.hoje != null ? posRegua(c.hoje, dom) : null;
  const seg = (de, ate, cor, op) => (
    <div aria-hidden style={{ position: "absolute", top: 0, bottom: 0, left: de + "%", right: (100 - ate) + "%", background: cor, opacity: op }} />
  );
  const acima = rotulosSemColisao(xBe != null ? [{ x: xBe, txt: "◆ equilíbrio " + price(c.be) }] : []);
  const abaixo = rotulosSemColisao([
    ...(xK != null ? [{ x: xK, txt: "teto " + price(c.k) }] : []),
    ...(xHoje != null ? [{ x: xHoje, txt: "hoje " + price(c.hoje) + " │" }] : []),
  ]);
  const posRot = (it) => {
    const a = ancoraRotulo(it.x);
    return a === "inicio" ? { left: 0 } : a === "fim" ? { right: 0 } : { left: it.x + "%", transform: "translateX(-50%)" };
  };
  const rotMono = { position: "absolute", fontFamily: MONO, fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary, whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" };
  const chips = ["hoje", "equilibrio", "teto", "alta_forte"]
    .map((nome) => ({ nome, i: indiceNomeado(sim, nome) }))
    .filter((x) => x.i != null);
  return (
    <div style={{ background: T.bgCard, border: `1px solid ${T.borderSubtle}`, borderRadius: "10px", padding: `${SP[3]}px`, display: "flex", flexDirection: "column", gap: `${SP[3]}px` }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: `${SP[2]}px`, flexWrap: "wrap" }}>
        <div style={{ minWidth: 0 }}>
          <div style={rotuloTxt}>{cartaoPosicaoTxt(modo, "sim_lead", { ddmm: c.vencimentoTexto == null ? "—" : c.vencimentoTexto, ticker })}</div>
          <div style={{ fontFamily: MONO, fontSize: TIPO_CARD.titulo, fontWeight: 700, color: T.textPrimary, fontVariantNumeric: "tabular-nums" }}>{money(ponto.preco)}</div>
        </div>
        <div style={{ textAlign: "right" }}>
          <div style={rotuloTxt}>{cartaoPosicaoTxt(modo, "sim_resultado")}</div>
          <div style={{ fontFamily: MONO, fontSize: TIPO_CARD.titulo, fontWeight: 700, color: corRes, fontVariantNumeric: "tabular-nums" }}>{moneySigned(ponto.resultado)}</div>
        </div>
      </div>
      {zona && zona.texto && (
        <div role="status" style={{ background: T.bgBase, border: `1px solid ${T[zv.borda]}`, borderRadius: "10px", padding: `${SP[2]}px ${SP[3]}px`, display: "flex", gap: `${SP[2]}px`, alignItems: "flex-start" }}>
          <span aria-hidden style={{ color: T.textSecondary, fontSize: TIPO_CARD.corpo, lineHeight: 1.5 }}>{zv.glifo}</span>
          <span style={{ flex: 1, minWidth: 0, fontSize: TIPO_CARD.corpo, fontWeight: 400, color: T.textPrimary, lineHeight: 1.5 }}>{zona.texto}</span>
        </div>
      )}
      <div style={{ position: "relative", height: "70px" }}>
        {acima.map((it, i) => (
          <div key={"a" + i} aria-hidden style={{ ...rotMono, top: (it.linha * 16) + "px", ...posRot(it) }}>{it.txt}</div>
        ))}
        <div style={{ position: "absolute", left: 0, right: 0, top: "28px", height: "10px", borderRadius: "999px", background: T.knob }}>
          <div aria-hidden style={{ position: "absolute", inset: 0, borderRadius: "999px", overflow: "hidden" }}>
            {xBe != null && seg(0, xBe, T.negative, ALFA_ZONA_V6)}
            {xBe != null && (xK != null ? seg(xBe, xK, "var(--cv-zona-meio)", ALFA_ZONA_MEIO_V6) : seg(xBe, 100, "var(--cv-zona-meio)", ALFA_ZONA_MEIO_V6))}
            {xK != null && seg(xK, 100, T.positive, ALFA_ZONA_V6)}
          </div>
          {xHoje != null && <div aria-hidden style={{ position: "absolute", top: "-4px", left: xHoje + "%", width: "2px", height: "18px", transform: "translateX(-50%)", background: T.textPrimary }} />}
          <div aria-hidden style={{ position: "absolute", top: "50%", left: posRegua(ponto.preco, dom) + "%", width: "18px", height: "18px", borderRadius: "50%", boxSizing: "border-box", transform: "translate(-50%,-50%)", background: T.accent, border: `3px solid ${T.bgCard}` }} />
        </div>
        {abaixo.map((it, i) => (
          <div key={"b" + i} aria-hidden style={{ ...rotMono, top: (44 + it.linha * 16) + "px", ...posRot(it) }}>{it.txt}</div>
        ))}
      </div>
      <input
        type="range"
        min={0}
        max={sim.pontos.length - 1}
        step={1}
        value={idx}
        onChange={(ev) => setIdx(Number(ev.target.value))}
        aria-label={cartaoPosicaoTxt(modo, "sim_aria", { ticker })}
        aria-valuetext={cartaoPosicaoTxt(modo, "sim_valuetext", { preco: price(ponto.preco), resultado: moneySigned(ponto.resultado), zona: zona && zona.rotulo ? zona.rotulo : "—" })}
        style={{ width: "100%", height: "44px", accentColor: T.accent, margin: 0 }}
      />
      {chips.length > 0 && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: `${SP[2]}px` }}>
          {chips.map((x) => {
            const sel = x.i === idx;
            return (
              <button key={x.nome} type="button" aria-pressed={sel} onClick={() => setIdx(x.i)}
                style={{ minHeight: 44, padding: `0 ${SP[3]}px`, borderRadius: "999px", background: sel ? T.accentTint10 : "transparent", border: `1px solid ${sel ? T.accent : T.borderSubtle}`, color: sel ? T.textPrimary : T.textSecondary, fontSize: TIPO_CARD.corpo, fontWeight: 700 }}>
                {cartaoPosicaoTxt(modo, "chip_" + x.nome)}
              </button>
            );
          })}
        </div>
      )}
      <div style={rotuloTxt}>{cartaoPosicaoTxt(modo, "sim_metodo")}</div>
    </div>
  );
}

function TermosTocaveis({ didatica, ctx }) {
  const [aberto, setAberto] = useState(null);
  const refs = useRef({});
  const segs = didatica && Array.isArray(didatica.paragrafo) ? didatica.paragrafo : null;
  if (!segs || segs.length === 0) return null;
  const emAberto = aberto != null ? segs[aberto] : null;
  const verbete = emAberto && emAberto.termo ? verbeteDoCatalogo(ctx.kbCatalogo, emAberto.kb) : null;
  const fechar = () => {
    const i = aberto;
    setAberto(null);
    setTimeout(() => { const el = refs.current[i]; if (el && el.focus) el.focus(); }, 0);
  };
  return (
    <div style={{ border: `1px solid ${T.borderSubtle}`, borderRadius: "10px", padding: `${SP[3]}px`, display: "flex", flexDirection: "column", gap: `${SP[2]}px` }}>
      <div style={{ fontSize: TIPO_CARD.rotulo, fontWeight: 700, color: T.accent, letterSpacing: "0.06em" }}>{cartaoDidaticaTxt("kicker_termos")}</div>
      <div style={{ fontSize: TIPO_CARD.corpo, fontWeight: 400, color: T.textSecondary, lineHeight: 2 }}>
        {segs.map((seg, i) => {
          if (!seg) return null;
          if (!seg.termo) return <span key={i}>{seg.texto}</span>;
          if (!verbeteDoCatalogo(ctx.kbCatalogo, seg.kb)) return <span key={i}>{seg.rotulo}</span>;
          return (
            <button key={i} type="button" ref={(el) => { refs.current[i] = el; }} aria-expanded={aberto === i}
              onClick={() => setAberto(aberto === i ? null : i)}
              style={{ display: "inline", minHeight: 44, padding: "0 2px", background: "transparent", border: "none", color: T.textPrimary, fontSize: TIPO_CARD.corpo, fontWeight: 700, textDecoration: "underline dotted", textDecorationColor: T.accent, textUnderlineOffset: "3px" }}>
              {seg.rotulo}
            </button>
          );
        })}
      </div>
      {verbete && (
        <div role="status" style={{ border: `1px solid ${T.accent}`, borderRadius: "10px", padding: `${SP[3]}px`, display: "flex", flexDirection: "column", gap: `${SP[2]}px` }}>
          <div style={{ fontSize: TIPO_CARD.corpo, fontWeight: 700, color: T.textPrimary }}>{verbete.titulo}</div>
          <div style={{ fontSize: TIPO_CARD.corpo, fontWeight: 400, color: T.textSecondary, lineHeight: 1.5 }}>{verbete.texto}</div>
          <div style={{ borderTop: `1px solid ${T.borderSubtle}`, paddingTop: `${SP[2]}px`, fontSize: TIPO_CARD.corpo, fontWeight: 400, color: T.textSecondary, lineHeight: 1.5 }}>
            <b style={{ fontWeight: 700, color: T.textPrimary }}>{cartaoDidaticaTxt("no_seu_caso")}</b> {emAberto.noSeuCaso ? emAberto.noSeuCaso : cartaoPosicaoTxt("estudo", "aguardando_calculo")}
          </div>
          <button type="button" onClick={fechar} style={{ minHeight: 44, borderRadius: "10px", border: `1px solid ${T.accent}`, background: "transparent", color: T.accent, fontSize: TIPO_CARD.corpo, fontWeight: 700 }}>{cartaoDidaticaTxt("entendi")}</button>
        </div>
      )}
    </div>
  );
}

function PayoffOperador({ e, modo }) {
  const c = e && e.cenarios;
  const pf = c ? c.payoff : null;
  const refPlot = useRef(null);
  const largura = useLarguraMedida(refPlot, 280);
  const uid = String(useId()).replace(/[^A-Za-z0-9_-]/g, "");
  if (!pf || !Array.isArray(pf.pontos) || pf.pontos.length < 2) return null;
  // Onda H (2026-10-08): eixo Y/X e marcadores numerados em px reais (largura medida),
  // plot de PLOT_H px. Único cálculo permitido: LAYOUT (valor -> px). Nunca altera nem
  // deriva um número financeiro exibido. Rótulos são HTML: o SVG fica sem texto.
  // k ausente = estrutura sem teto (mesma regra do aria "payoff_aria_sem_teto"): sem tick de máximo.
  const rotuloTxt = { fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary };
  const marcadores = [
    c.hoje != null ? { preco: c.hoje, rotulo: cartaoPosicaoTxt(modo, "leg_hoje", { v: price(c.hoje) }) } : null,
    c.be != null ? { preco: c.be, rotulo: cartaoPosicaoTxt(modo, "leg_be", { v: price(c.be) }) } : null,
    c.k != null ? { preco: c.k, rotulo: cartaoPosicaoTxt(modo, "leg_k", { v: price(c.k) }) } : null,
  ].filter((x) => x != null);
  const geo = montarGeometria({ largura, x0: pf.xMin, x1: pf.xMax, yMin: pf.yMin, yMax: pf.yMax, marcadores, semTeto: c.k == null });
  const xDoGrafico = geo.sx;
  const yDoGrafico = (v) => geo.sy(v) - geo.topo;
  const yZero = yDoGrafico(0);
  const pts = pf.pontos.map((q) => [xDoGrafico(q.preco), yDoGrafico(q.resultado)]);
  const dArea = "M" + pts[0][0].toFixed(1) + " " + yZero.toFixed(1) + " "
    + pts.map((q) => "L" + q[0].toFixed(1) + " " + q[1].toFixed(1)).join(" ")
    + " L" + pts[pts.length - 1][0].toFixed(1) + " " + yZero.toFixed(1) + " Z";
  const idPos = "pf-p-" + uid;
  const idNeg = "pf-n-" + uid;
  const idHach = "pf-h-" + uid;
  const ancoraX = { start: "0", middle: "-50%", end: "-100%" };
  const monoRot = { ...rotuloTxt, fontFamily: MONO, fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" };
  return (
    <div style={{ background: T.bgCard, border: `1px solid ${T.borderSubtle}`, borderRadius: "10px", padding: `${SP[3]}px`, display: "flex", flexDirection: "column", gap: `${SP[2]}px` }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: `${SP[2]}px`, flexWrap: "wrap" }}>
        <span style={{ fontSize: TIPO_CARD.corpo, fontWeight: 700, color: T.textPrimary }}>{cartaoPosicaoTxt(modo, "payoff_titulo", { ddmm: c.vencimentoTexto == null ? "—" : c.vencimentoTexto })}</span>
        <span style={rotuloTxt}>{cartaoPosicaoTxt(modo, "payoff_sem_custos")}</span>
      </div>
      <div ref={refPlot} style={{ position: "relative", width: "100%", minWidth: 0 }}>
        <div style={{ position: "relative", height: geo.topo + geo.plotH }}>
          <div aria-hidden style={{ position: "absolute", zIndex: 1, left: 0, top: 0, width: "100%", height: geo.topo }}>
            {geo.marcadores.map((m, i) => (
              <div key={i} style={{ position: "absolute", left: m.cx, top: 4 + m.linha * MARC_LINHA_H, width: MARC_R * 2, height: MARC_R * 2, borderRadius: "50%", background: T.accent, color: T.onAccent, fontSize: TIPO_CARD.rotulo, fontWeight: 700, display: "flex", alignItems: "center", justifyContent: "center", transform: "translateX(-50%)" }}>{m.n}</div>
            ))}
          </div>
          {geo.ticksY.map((t) => (
            <div key={t.chave} aria-hidden style={{ ...monoRot, position: "absolute", zIndex: 1, left: 0, width: geo.ML - 6, top: t.y, textAlign: "right", transform: "translateY(-50%)" }}>{t.rotulo}</div>
          ))}
          {c.k == null && (
            <div aria-hidden style={{ ...monoRot, position: "absolute", zIndex: 1, left: 0, width: geo.ML - 6, top: geo.topo, textAlign: "right" }}>{"\u2191"}</div>
          )}
          <svg role="img" aria-label={pf.aria} viewBox={`0 0 ${geo.W} ${geo.plotH}`} style={{ position: "absolute", left: 0, top: geo.topo, display: "block", width: "100%", height: geo.plotH, background: T.bgBase, border: `1px solid ${T.borderSubtle}`, borderRadius: "10px", boxSizing: "border-box" }}>
            <defs>
              <clipPath id={idPos}><rect x={0} y={0} width={geo.W} height={Math.max(0, yZero)} /></clipPath>
              <clipPath id={idNeg}><rect x={0} y={yZero} width={geo.W} height={Math.max(0, geo.plotH - yZero)} /></clipPath>
              <pattern id={idHach} width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                <line x1="0" y1="0" x2="0" y2="7" style={{ stroke: T.negative }} strokeWidth="2" />
              </pattern>
            </defs>
            <path d={dArea} clipPath={`url(#${idPos})`} style={{ fill: T.positive }} fillOpacity={0.1} />
            <path d={dArea} clipPath={`url(#${idNeg})`} style={{ fill: T.negative }} fillOpacity={0.12} />
            <path d={dArea} clipPath={`url(#${idNeg})`} fill={`url(#${idHach})`} />
            <line x1={geo.ML} x2={geo.W} y1={yZero} y2={yZero} style={{ stroke: T.textMuted }} strokeWidth={1} vectorEffect="non-scaling-stroke" />
            {geo.marcadores.map((m, i) => (
              <line key={i} x1={m.x} x2={m.x} y1={0} y2={geo.plotH} style={{ stroke: T.textSecondary }} strokeWidth={1.5} strokeDasharray="4 3" vectorEffect="non-scaling-stroke" />
            ))}
            <polyline fill="none" style={{ stroke: T.textPrimary }} strokeWidth={2.5} vectorEffect="non-scaling-stroke" strokeLinejoin="round"
              points={pts.map((q) => q[0].toFixed(2) + "," + q[1].toFixed(2)).join(" ")} />
          </svg>
          {c.be != null && (
            <div aria-hidden style={{ position: "absolute", left: xDoGrafico(c.be), top: geo.topo + yZero, width: "10px", height: "10px", boxSizing: "border-box", background: T.textPrimary, transform: "translate(-50%,-50%) rotate(45deg)" }} />
          )}
        </div>
        <div aria-hidden style={{ position: "relative", height: MB_EIXO }}>
          {geo.ticksX.map((t, i) => (
            <div key={i} style={{ ...monoRot, position: "absolute", top: 0, left: t.x, transform: `translateX(${ancoraX[t.ancora]})` }}>{price(t.valor)}</div>
          ))}
        </div>
      </div>
      <LegendaMarcadores itens={geo.marcadores} />
      <div style={rotuloTxt}>{cartaoPosicaoTxt(modo, "leg_eixo", { lo: price(pf.xMin), hi: price(pf.xMax) })}</div>
    </div>
  );
}

function GradeConta({ e, modo }) {
  const [aberta, setAberta] = useState(null);
  const [cols, setCols] = useState(2);
  const boxRef = useRef(null);
  useEffect(() => {
    const el = boxRef.current;
    if (!el || typeof ResizeObserver === "undefined") return undefined;
    const medir = () => {
      const escala = parseFloat(getComputedStyle(document.documentElement).fontSize) / 16;
      setCols(colunasDaGrade(el.clientWidth, escala));
    };
    medir();
    const ro = new ResizeObserver(medir);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const g = e && e.cenarios ? e.cenarios.grade : null;
  if (!Array.isArray(g) || g.length === 0) return null;
  const fmt = (cel) => {
    if (cel.valor == null) return "—";
    if (cel.formato === "preco") return price(cel.valor);
    if (cel.formato === "pct") return pct(cel.valor);
    if (cel.formato === "moeda_sinal") return moneySigned(cel.valor);
    if (cel.formato === "qtd") return Number(cel.valor).toLocaleString("pt-BR");
    return String(cel.valor);
  };
  const corDe = (cel) => (cel.chave === "ganho_max" ? T.positive : cel.chave === "perda_max" ? T.negative : T.textPrimary);
  const sel = aberta != null ? g.find((x) => x && x.chave === aberta) : null;
  return (
    <div ref={boxRef} style={{ display: "flex", flexDirection: "column", gap: `${SP[2]}px` }}>
      <div style={{ display: "grid", gridTemplateColumns: `repeat(${cols}, minmax(0,1fr))`, gap: "1px", background: T.borderSubtle, border: `1px solid ${T.borderSubtle}`, borderRadius: "10px", overflow: "hidden" }}>
        {g.map((cel) => (
          <button key={cel.chave} type="button" aria-expanded={aberta === cel.chave}
            onClick={() => setAberta(aberta === cel.chave ? null : cel.chave)}
            style={{ minHeight: 48, padding: `${SP[2]}px ${SP[3]}px`, background: T.bgCard, border: "none", textAlign: "left", display: "flex", flexDirection: "column", gap: `${SP[1]}px`, overflowWrap: "anywhere" }}>
            <span style={{ fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary, textDecoration: "underline dotted", textDecorationColor: T.accent, textUnderlineOffset: "3px" }}>{cel.rotulo}</span>
            <span style={{ fontFamily: MONO, fontSize: fmt(cel).length > 11 ? TIPO_CARD.rotulo : TIPO_CARD.corpo, fontWeight: 700, color: corDe(cel), fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap", flexShrink: 0 }}>{fmt(cel)}</span>
          </button>
        ))}
      </div>
      {sel && (
        <div role="status" style={{ background: T.bgBase, border: `1px solid ${T.accent}`, borderRadius: "10px", padding: `${SP[2]}px ${SP[3]}px`, display: "flex", flexDirection: "column", gap: `${SP[1]}px` }}>
          {sel.conta ? (
            <>
              <span style={{ fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary }}>{sel.conta.formula}</span>
              <span style={{ fontFamily: MONO, fontSize: TIPO_CARD.corpo, fontWeight: 700, color: T.textPrimary, fontVariantNumeric: "tabular-nums", overflowWrap: "anywhere" }}>{sel.conta.numeros}</span>
            </>
          ) : (
            <span style={{ fontSize: TIPO_CARD.rotulo, fontWeight: 400, color: T.textSecondary }}>{cartaoPosicaoTxt(modo, "conta_sem_formula")}</span>
          )}
        </div>
      )}
    </div>
  );
}

// Fase 32 (32-03, D-01/D-02/D-03): substitui os dois blocos que a tela de
// Posições tinha (OportunidadesOpcoes/CuradoriaEstruturas, que migraram
// para o topo da sub-aba Setups da aba Opções) por UMA linha de chamada
// discreta. Estilo derivado do toggle de PropostaDaPosicao (App.jsx, mesmo
// padrão de `padding: "9px 2px"`/`minHeight: "44px"`), mas sem a seta
// ▴/▾ — esta linha NAVEGA, não expande.
//
// A contagem vem EXCLUSIVAMENTE de `curadoria.top.length`, o MESMO objeto
// que alimenta a lista na aba Opções (D-03) — nenhuma segunda instância do
// hook, nenhum recálculo local. `top` tem teto 4 por desenho do motor
// (`opcoes_curadoria` devolve no máximo "as 4 melhores"): a linha diz
// quantas aparecem na lista, nunca "o total elegível da carteira".
function LinhaChamadaOpcoes({ curadoria, cp, onIr }) {
  const top = (curadoria && curadoria.top) || [];
  const carregando = !!(curadoria && curadoria.carregando);
  const erro = !!(curadoria && curadoria.erro);
  // WR-01 (32-REVIEW.md, 2026-09-16): `curadoria` pode existir com
  // `top: [], carregando: false, erro: false` ANTES de a primeira busca
  // sequer começar (janela entre `curadoriaAtiva` ligar e o efeito de
  // `useCuradoria` rodar) — inclusive `curadoria` pode ser `undefined` na
  // primeira chamada. `!concluido` trata os dois casos como "ainda não
  // medi", nunca como "medi e não achei nada".
  const concluido = !!(curadoria && curadoria.concluido);

  // Precedência: erro > carregando/não-medido > vazio > n≥1. Erro NUNCA
  // mostra contagem (mostrar "0" quando a busca falhou seria inventar
  // valor — princípio 4 do CLAUDE.md). Carregando não mostra o ícone ⚡ —
  // não promete resultado antes de saber. Vazio continua visível e
  // clicável (princípio 9: nunca some).
  let texto, corTexto, corIcone, peso, mostrarIcone = true;
  if (erro) {
    texto = cp.linhaChamadaOpcoesErro; corTexto = T.warn; corIcone = T.warn; peso = 700;
  } else if (carregando || !concluido) {
    texto = cp.linhaChamadaOpcoesCarregando; corTexto = T.textFaint; corIcone = T.textFaint; peso = 700; mostrarIcone = false;
  } else if (top.length === 0) {
    texto = cp.linhaChamadaOpcoesVazia; corTexto = T.textFaint; corIcone = T.textFaint; peso = 400;
  } else {
    texto = cp.linhaChamadaOpcoesTexto(top.length); corTexto = T.textPrimary; corIcone = T.accent; peso = 700;
  }

  return (
    <button
      type="button"
      onClick={onIr}
      aria-label={cp.linhaChamadaOpcoesAria(texto)}
      style={{ display: "flex", width: "100%", alignItems: "center", justifyContent: "space-between", minHeight: "44px", padding: "9px 2px", background: "transparent", border: "none", borderBottom: `1px solid ${T.borderFaint}`, cursor: "pointer" }}
    >
      <span style={{ display: "flex", alignItems: "center", gap: "8px", fontSize: "13px", fontWeight: peso, color: corTexto }}>
        {mostrarIcone && <span style={{ color: corIcone }}>⚡</span>}
        {texto}
      </span>
      <span style={{ color: T.textFaint }}>→</span>
    </button>
  );
}

// Quick 261209-psh (auditoria 2026-12-09, A8): stop/alvo armado com o Operador
// no servidor DESLIGADO — a proteção só é avaliada com o app aberto. Antes isto
// só existia no Diário (Perfil → Logs). Texto de copy.js `protecaoSemOperador`,
// espelho de skill_ref.PROTECAO_SEM_OPERADOR. role="status": anuncia sem roubar
// foco. `onLigar` só na tela do Operador (lá o toggle é o gesto); na Home o card
// do Operador logo abaixo já é o caminho.
function BannerProtecaoSemOperador({ cp, onLigar, busy }) {
  const P = (cp && cp.protecaoSemOperador) || null;
  if (!P) return null;
  return (
    <div role="status" data-testid="aviso-protecao-sem-operador" style={{ marginBottom: "12px", padding: "11px 13px", borderRadius: "10px", border: `1px solid ${T.warn}`, background: "color-mix(in srgb, " + T.warn + " 10%, transparent)" }}>
      <div style={{ fontSize: "13px", fontWeight: 800, color: T.warn }}>{P.aviso_titulo}</div>
      <p style={{ margin: "5px 0 0", fontSize: "12px", lineHeight: 1.5, color: T.textSecondary }}>{P.aviso_texto}</p>
      {onLigar && (
        <button onClick={onLigar} disabled={busy} style={{ marginTop: "9px", padding: "9px 14px", minHeight: "44px", borderRadius: "10px", border: `1px solid ${T.accent}`, background: T.accentTint, color: T.accent, fontWeight: 800, fontSize: "12px", opacity: busy ? 0.6 : 1 }}>
          {P.botao_ligar}
        </button>
      )}
    </div>
  );
}

// Onda K (2026-10-10, quick 261010-f51): cartão de destaque do Operador IA — ele ficava perdido no meio do
// texto como uma linha-link neutra. Estado lido de data.agent como o card-herói do AgenteScreen
// (serverEnabled && logado); NÃO chama agentStatus (sem requisição nova na home). Kill-switch global e
// último ciclo ficam pendentes de decisão: por isso o rótulo diz "Ligado no servidor", nunca "rodando".
function OperadorIACard({ ctx }) {
  const { data, cp, operador } = ctx;
  const est = estadoOperadorIA({ agent: data && data.agent, logado: !!ctx.authUser, operador: !!operador });
  const E = cp.operadorIAEstado || {};
  const linha = (est.modo ? `${E[est.codigo] || ""} · ${E[est.modo] || ""}` : (E[est.codigo] || "")).replace(/^ · | · $/g, "") || "—";
  // 261209-psh (A8): sem requisição nova — regra espelhada de list_protecao_sem_operador
  // sobre o agent e a carteira de `data`, que o getState logado já reconcilia com o servidor (M3).
  const semOperador = protecaoSemOperadorDoEstado(data, !!ctx.authUser);
  return (
    <>
    {semOperador && <BannerProtecaoSemOperador cp={cp} />}
    <button type="button" onClick={() => ctx.goAgente()} aria-label={`${cp.linkOperadorIA || "Abrir o Operador IA"}. ${linha}`}
      style={{ ...card, width: "100%", minHeight: "56px", border: `1px solid ${T.accent}`, padding: `${SP[3]}px ${SP[4]}px`, display: "flex", alignItems: "center", gap: `${SP[3]}px`, textAlign: "left", color: T.textPrimary, cursor: "pointer" }}>
      <span aria-hidden style={{ display: "flex", flexShrink: 0 }}><NavIcon id="agente" size={22} color={T.accent} /></span>
      <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: `${SP[1]}px` }}>
        <span style={{ fontFamily: DISPLAY, fontSize: "15px", fontWeight: 800 }}>{cp.tituloOperadorIA || "Operador IA"}</span>
        <span style={{ fontSize: "12px", fontWeight: 700, color: est.codigo === "ligado" ? T.accent : T.textMuted }}>{linha}</span>
        <span style={{ fontSize: "12px", fontWeight: 400, color: T.textMuted, lineHeight: 1.45 }}>{cp.operadorIACardDescricao}</span>
      </span>
      <span aria-hidden style={{ flexShrink: 0, color: T.accent, fontWeight: 800, fontSize: "13px" }}>{cp.operadorIACardCta || "Abrir"} ›</span>
    </button>
    </>
  );
}

function CarteiraScreen({ ctx }) {
  // FASE 2 (2.5): qual posição está com o histórico de análises aberto
  const [histFor, setHistFor] = useState(null);
  // FASE 3 (mock v2): edição de stop/alvo sob demanda + compras da posição
  const [editFor, setEditFor] = useState(null);
  // quick 261013-cqk (2026-10-13): lista compacta + folha. `ordem` = critério da lista
  // (sem persistência); `abertaT` = ticker cuja folha de detalhe está aberta.
  const [ordem, setOrdem] = useState("atencao");
  const [abertaT, setAbertaT] = useState(null);
  // quick 261013-svo (2026-10-13): nível de atenção filtrado pelo painel (null = todas). O filtro
  // vigente é derivado (filtroVigente): some sozinho quando o nível zera, sem efeito.
  const [filtroNivel, setFiltroNivel] = useState(null);
  const { data, quotes, analysis, A, goMercado, cp, operador } = ctx;   // FASE 8B (B1)
  const themeKey = useThemeKey();
  // Fase 45 (D-01..D-04): leitura da estrutura só para ativos com pernas abertas.
  const { leituras, atualizar: atualizarEstrutura } = useEstruturasPosicao(data, operador, ctx.escopoSeq);
  // Fase 46 (CART6-01): leitura do plano de todas as posições, em lote.
  const plano = useLeiturasPlano(data, quotes, operador, ctx.escopoSeq);
  // 46.1 (2026-10-02, G-07): último nome visto por ticker (cotação some, nome fica).
  const nomesRef = useRef({});
  const comPernas = new Set(tickersComPernas(data.positions, data.optionPositions));
  // quick 261006-axi (2026-10-06): ativo só com opção (sem ações) ganha card próprio.
  const avulsas = tickersSoComPernas(data.positions, data.optionPositions);
  useEffect(() => { track("portfolio_view"); }, []);   // qa/47 (Fase 2)
  // quick 261013-cqk: posição vendida de dentro da folha -> fecha (nunca folha vazia).
  // Guarda `abertaT && !abertaExiste` faz o efeito parar após um único setAbertaT(null); deps primitivas.
  const abertaExiste = !!abertaT && (data.positions.some((x) => x.t === abertaT) || avulsas.includes(abertaT));
  useEffect(() => { if (abertaT && !abertaExiste) setAbertaT(null); }, [abertaT, abertaExiste]);
  // Canal com o App (padrão Radar/Onda J): a folha vira a camada "posicao" do estadoNav.
  useEffect(() => { if (ctx.reportarNavPosicao) ctx.reportarNavPosicao(!!abertaT); }, [abertaT]);
  useEffect(() => {
    if (ctx.registrarFecharPosicao) ctx.registrarFecharPosicao(() => setAbertaT(null));
    return () => {
      if (ctx.registrarFecharPosicao) ctx.registrarFecharPosicao(null);
      if (ctx.reportarNavPosicao) ctx.reportarNavPosicao(false);
    };
  }, []);
  // Fase 32 (32-04): o estado de "qual posição tem o detalhe de opções
  // aberto" (Fase 18, NAV-02) e a chamada do hook de fan-out gate→proposta
  // por ticker (Fase 18/32-03) foram removidos — o card de detalhe de
  // posição, único consumidor dos dois, morreu nesta fase. A fonte de dado
  // que Posições usa agora é `ctx.curadoria` (via
  // `LinhaChamadaOpcoes`, Plano 32-03), não mais este hook.
  const byQ = (t) => quotes[t] || {};
  const m = portfolioMetrics(data.positions, quotes, data.cash, data.caixaReservado || 0, data.optionPositions);
  const positionsValue = m.posVal;
  const total = m.patr;
  const cost = m.cost;
  const openPnL = m.openPnL;
  const openPct = m.openPct;
  const modo = operador ? "operador" : "estudo";
  const textoVenceDe = (e) => {
    const vc = e ? chipVencimento(e) : null;
    return vc ? (vc.tipo === "hoje" ? cp.chipVenceHoje : vc.tipo === "vencida" ? cp.chipVencida(vc.ddmm) : cp.chipVence(vc.ddmm, vc.dias == null ? "—" : vc.dias)) : null;
  };
  const linhas = data.positions.map((p) => {
    const q = byQ(p.t);
    const leitura = leituras[p.t];
    const modoLeitura = estadoLeitura(comPernas.has(p.t), leitura);
    if (q && typeof q.name === "string" && q.name.trim()) nomesRef.current[p.t] = q.name.trim();
    const nomeEmpresa = nomeEmpresaCard(p.t, q, data.catalog, nomesRef.current[p.t]);
    const vig = situacaoLeituraPlano({ status: plano.status, leitura: plano.leituras[p.t], sigAtual: plano.sigs[p.t] });
    const e = modoLeitura === "estruturada" && leitura ? leitura.estrutura : null;
    const res = linhasResultadoV6({ estrutura: e, leituraPlano: vig.leitura, pctCapital: null, situacaoPlano: vig.situacao, estruturaPendente: modoLeitura === "carregando" || modoLeitura === "falha" });
    const atencao = prioridadeAtencao({ p, estrutura: e, leituraPlano: vig.leitura, situacaoPlano: vig.situacao });
    return { p, t: p.t, nivel: atencao.nivel, resultado: res.cabecalho.valor, dias: e ? e.diasParaVencimento : null, leitura, modoLeitura, nomeEmpresa, vig, e, res, atencao, textoVence: textoVenceDe(e) };
  });
  const modeloAvulsa = (t) => {
    const q = byQ(t);
    if (q && typeof q.name === "string" && q.name.trim()) nomesRef.current[t] = q.name.trim();
    const leitura = leituras[t];
    const modoLeitura = estadoLeitura(true, leitura);
    const e = modoLeitura === "estruturada" && leitura ? leitura.estrutura : null;
    const atencao = prioridadeAtencao({ p: null, estrutura: e, leituraPlano: null, situacaoPlano: "ok" });
    return { t, leitura, modoLeitura, e, atencao, textoVence: textoVenceDe(e), nomeEmpresa: nomeEmpresaCard(t, q, data.catalog, nomesRef.current[t]) };
  };
  // quick 261013-svo (2026-10-13): painel de atenção/hoje. Contagem, filtro e ranking vêm de
  // painelPosicoes.js (puro); reusa `m` (nenhuma chamada nova de portfolioMetrics).
  const modelosAvulsas = avulsas.map(modeloAvulsa);
  const resumo = resumoAtencao([
    ...linhas.map((l) => ({ t: l.t, nivel: l.nivel, lendo: l.vig.situacao === "carregando" || l.modoLeitura === "carregando" })),
    ...modelosAvulsas.map((a) => ({ t: a.t, nivel: a.atencao.nivel, lendo: a.modoLeitura === "carregando" })),
  ]);
  const filtro = filtroVigente(filtroNivel, resumo);
  const hoje = painelHoje({ positions: data.positions, quotes, patr: m.patr, dayVal: m.dayVal, rotuloFonte: FONTE_LABEL });
  const avulsasVisiveis = new Set(filtrarPorNivel(modelosAvulsas.map((a) => ({ ...a, nivel: a.atencao.nivel })), filtro).map((a) => a.t));
  const grupoFiltro = filtro !== null && resumo.estado === "ok" ? resumo.grupos.find((g) => g.nivel === filtro) : null;
  // Folha de detalhe (camada "posicao", z 45): o mesmo CartaoPosicao de antes, já aberto.
  const folha = (() => {
    if (!abertaT || !abertaExiste) return null;
    const lin = linhas.find((l) => l.t === abertaT);
    const rotuloFolha = cartaoPosicaoTxt(modo, "folha_aria", { ticker: abertaT });
    const rolagem = { flex: "1 1 auto", minHeight: 0, overflowY: "auto", overscrollBehavior: "contain", width: "100%", maxWidth: CONTENT_MAX_WIDTH, margin: "0 auto", boxSizing: "border-box", background: T.bgCard, padding: `${SP[4]}px`, ...varsCartaoV6(themeKey, modo) };
    if (lin) {
      const p = lin.p;
      return (
        <BottomSheet zIndex={45} onClose={() => setAbertaT(null)} label={rotuloFolha}>
          <div style={rolagem}>
            <CartaoPosicao p={p} nomeEmpresa={lin.nomeEmpresa} modoLeitura={lin.modoLeitura} leituraEstrutura={lin.leitura} leituraPlano={lin.vig.leitura} situacaoPlano={lin.vig.situacao} onTentarPlano={plano.tentarDeNovo} cp={cp} operador={operador} ctx={ctx} data={data} total={total} onAtualizar={() => atualizarEstrutura(p.t)} histAberto={histFor === p.t} onHist={() => setHistFor(histFor === p.t ? null : p.t)} editAberto={editFor === p.t} onEditar={() => setEditFor(editFor === p.t ? null : p.t)} naFolha onFecharFolha={() => setAbertaT(null)} />
          </div>
        </BottomSheet>
      );
    }
    const mA = modeloAvulsa(abertaT);
    return (
      <BottomSheet zIndex={45} onClose={() => setAbertaT(null)} label={rotuloFolha}>
        <div style={rolagem}>
          <CartaoPernaAvulsa t={abertaT} nomeEmpresa={mA.nomeEmpresa} leitura={mA.leitura} cp={cp} operador={operador} ctx={ctx} data={data} onAtualizar={() => atualizarEstrutura(abertaT)} />
        </div>
      </BottomSheet>
    );
  })();
  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "2px", minWidth: 0 }}>
          <h1 style={{ margin: 0, fontSize: "22px", fontWeight: 700, fontFamily: DISPLAY }}>{cp.tituloPortfolio}</h1>
          <InfoDot onClick={ctx.A.openAbout} />
        </div>
      </div>
      {/* qa/34: chave órfã subtituloPortfolio finalmente ligada — "carteira
          SIMULADA" × "posições com plano e risco em R". */}
      <p style={{ margin: "6px 0 0", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "560px" }}>{cp.subtituloPortfolio}</p>
      <div style={{ ...card, padding: `16px ${CARD_PAD_X}px`, margin: "16px 0 18px" }}>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "16px 18px" }}>
          <div>
            <div style={kicker}>PATRIMÔNIO TOTAL</div>
            <div style={{ ...numBody, fontFamily: MONO, color: T.textPrimary }}>{money(total)}</div>
          </div>
          <div>
            <div style={kicker}>RESULTADO ABERTO</div>
            <div style={{ ...numBody, fontFamily: MONO, color: openPnL >= 0 ? T.positive : T.negative }}>{moneySigned(openPnL)}</div>
            <div style={{ ...numMicro, fontFamily: MONO, color: openPnL >= 0 ? T.positive : T.negative }}>{pct(openPct)}</div>
          </div>
          <div>
            <div style={kicker}>CAIXA DISPONÍVEL</div>
            <div style={{ ...numBody, fontFamily: MONO, color: T.textMuted }}>{money(data.cash)}</div>
          </div>
          <div>
            <div style={kicker}>EM POSIÇÕES</div>
            <div style={{ ...numBody, fontFamily: MONO, color: T.textMuted }}>{money(positionsValue)}</div>
          </div>
        </div>
      </div>

      {/* Fase 14 (Plano 07, T-14-28): perna lastreada dentro do patrimônio —
          marcação pelo prêmio de abertura é DITA, nunca apresentada como se
          fosse cotação ao vivo (CLAUDE.md princípio 3). Só aparece quando
          existe ao menos uma perna marcada pelo prêmio de abertura.
          2026-10-06 (quick 261006-bwv): a condição deixou de ser `lastro` — a
          perna avulsa (buy_option) também entra no patrimônio e também é
          marcada pelo prêmio de abertura, então o aviso vale para as duas. */}
      {m.opcoesSemMarcacao > 0 && (
        <div style={{ margin: "-6px 0 18px", fontSize: "11px", color: T.textMuted, display: "flex", alignItems: "center", gap: "6px" }}>
          <span>{cp.linhaPatrimonioOpcoes}</span>
          <b style={{ fontFamily: MONO, color: T.textSecondary }}>{moneySigned(m.opcoesVal)}</b>
        </div>
      )}

      {/* quick 261013-svo (2026-10-13): painel de atenção (contadores que filtram a lista) + "Hoje". */}
      {data.positions.length + avulsas.length > 0 && (
        <PainelPosicoes resumo={resumo} filtro={filtro} onFiltro={setFiltroNivel} hoje={hoje} quotesAt={ctx.quotesAt} modo={modo} onEvolucao={() => A.go("evolucao")} />
      )}

      {(() => {
        const conc = concentracaoMaxima(data.positions, quotes, total);
        if (!(conc && conc.pct > LIMIAR_CONCENTRACAO)) return null;
        const pctArred = Math.round(conc.pct);
        return (
          <div style={{ padding: "13px 14px", borderRadius: "11px", background: "color-mix(in srgb, " + T.warn + " 12%, transparent)", border: `1px solid ${T.warn}`, marginBottom: "14px" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "7px", marginBottom: "8px" }}>
              <svg width="15" height="15" viewBox="0 0 24 24" aria-hidden><circle cx="12" cy="12" r="9.5" fill="none" stroke={T.warn} strokeWidth="1.8" /><path d="M12 11v5M12 7.5h.01" stroke={T.warn} strokeWidth="2" strokeLinecap="round" /></svg>
              <span style={{ fontSize: "11px", fontWeight: 800, color: T.warn, letterSpacing: "0.05em" }}>CONCENTRAÇÃO ALTA</span>
            </div>
            <div style={{ fontSize: "13px", color: T.textPrimary, lineHeight: 1.5 }}>{cp.concentracaoCorpo(conc.t, pctArred)}</div>
            {ctx.didatica && ctx.didatica.ligada && (
              <button type="button" onClick={() => A.abrirVerbete("diversificacao", { ticker: conc.t, pct: pctArred })} style={{ background: "transparent", border: "none", padding: 0, marginTop: "6px", color: T.accent, fontWeight: 700, fontSize: "12px", textDecoration: "none" }}>{cp.concentracaoLink}</button>
            )}
          </div>
        );
      })()}

      {/* Fase 32 (32-03, D-01): os dois blocos cross-carteira que viviam
          aqui (OportunidadesOpcoes/CuradoriaEstruturas) migraram para o
          topo da sub-aba Setups da aba Opções — sobra UMA linha de chamada
          discreta, com contagem real da MESMA fonte (D-03). MESMA guarda de
          antes (`data.positions.length > 0`): o estado vazio de portfólio
          logo abaixo já explica a ausência de posições, duas mensagens pra
          mesma ausência seria ruído (razão herdada da Fase 18). */}
      {data.positions.length > 0 && (
        <LinhaChamadaOpcoes curadoria={ctx.curadoria} cp={cp} onIr={() => ctx.goOpcoes("recomendadas")} />
      )}

      {/* quick 261006-axi (2026-10-06): "Portfólio vazio" só sem ações E sem opção avulsa. */}
      {data.positions.length === 0 && avulsas.length === 0 && (
        <div style={{ background: T.bgCard, border: `1px dashed ${T.borderDashed}`, borderRadius: "12px", padding: "34px 20px", textAlign: "center" }}>
          <div style={{ fontSize: "16px", fontWeight: 700 }}>Portfólio vazio</div>
          <p style={{ margin: "8px auto 16px", color: T.textMuted, fontSize: "13px", maxWidth: "380px", lineHeight: 1.5 }}>{cp.vazioPortfolio}</p>
          <button onClick={goMercado} style={{ padding: "10px 18px", borderRadius: "8px", border: `1px solid ${T.accent}`, background: T.accentTint, color: T.accent, fontWeight: 700, fontSize: "13px" }}>Ir à watchlist →</button>
        </div>
      )}

      {/* quick 261013-cqk (2026-10-13, opção B): lista compacta (uma linha de 2 andares por
          posição) e folha de detalhe com o CartaoPosicao reutilizado já aberto. Ordem e chip
          vêm de listaPosicoes.js; nenhuma conta aqui. */}
      {grupoFiltro && (
        <div role="status" style={{ fontSize: TIPO_CARD.rotulo, color: T.textSecondary, marginBottom: `${SP[3]}px` }}>
          {cartaoPosicaoTxt(modo, "atn_mostrando", { rotulo: cartaoPosicaoTxt(modo, CHAVE_NIVEL[grupoFiltro.nivel]), n: grupoFiltro.n })}
        </div>
      )}
      {data.positions.length + avulsas.length >= 2 && <ChipsOrdenacaoPosicoes ordem={ordem} onOrdem={setOrdem} modo={modo} />}
      <div style={{ display: "flex", flexDirection: "column", gap: "11px" }}>
        {ordenarLinhas(filtrarPorNivel(linhas, filtro), ordem).map((l) => {
          const { p } = l;
          return (
            // id: âncora de scroll — mesmo mecanismo já em produção pro deep
            // link do push (App.jsx:7446-7449, "ativo-"+t). Fase 32 (32-04):
            // o scroll-to-id que a alimentava (a tira agregada do Plano
            // 18-03) perdeu o chamador — a tira mudou de tela na Fase 32
            // (32-03) e a navegação de lá pra cá virou `ctx.goOpcoes`, não
            // mais `scrollIntoView`. A âncora FICA: é o mesmo mecanismo do
            // deep link de push acima, e removê-la quebraria um caminho que
            // não é desta fase.
            <div key={p.t} id={"posicao-" + p.t} style={{ ...card, ...varsCartaoV6(themeKey, operador ? "operador" : "estudo") }}>
              <LinhaPosicao p={p} e={l.e} res={l.res} leitura={l.vig.leitura} atencao={l.atencao} textoVence={l.textoVence} modo={modo} onAbrir={() => setAbertaT(p.t)} />
            </div>
          );
        })}
        {avulsas.map((t) => {
          if (!avulsasVisiveis.has(t)) return null;
          const mA = modeloAvulsa(t);
          return (
            <div key={"avulsa-" + t} id={"posicao-" + t} style={{ ...card, ...varsCartaoV6(themeKey, operador ? "operador" : "estudo") }}>
              <LinhaPernaAvulsa t={t} e={mA.e} modoLeitura={mA.modoLeitura} atencao={mA.atencao} textoVence={mA.textoVence} modo={modo} onAbrir={() => setAbertaT(t)} />
            </div>
          );
        })}
      </div>
      {folha}
    </div>
  );
}

function HistoricoScreen({ ctx }) {
  const { data, A } = ctx;
  const head = (flex, text, right) => (<div style={{ flex, textAlign: right ? "right" : "left" }}>{text}</div>);
  // Fase 2 (MERC-02..04, T-02-27/T-02-28): confirmação em DOIS passos, um id
  // por vez (por construção do estado — abrir a de outra linha fecha a
  // anterior). `enviando` trava os dois botões enquanto a chamada está em
  // voo, para que um duplo toque não dispare duas chamadas de cancelamento
  // (T-02-28 — o servidor recusaria a segunda com 404, mas a UI não deve
  // provocar essa corrida).
  const [confirmando, setConfirmando] = useState(null);
  const [enviando, setEnviando] = useState(false);
  const pendentes = data.pendingOrders || [];
  return (
    <div>
      <h1 style={{ margin: "0 0 16px", fontSize: "22px", fontWeight: 700, fontFamily: DISPLAY }}>Histórico de operações</h1>
      {/* Fase 2 (MERC-02/03, D-09): SEM estado vazio próprio — a seção só
          existe quando há pelo menos 1 ordem pendente (UI-SPEC). O caixa
          reservado some da tela junto com a última pendente cancelada/
          executada; não é um bloco fixo do histórico. */}
      {pendentes.length > 0 && (
        <div style={{ ...card, overflow: "hidden", marginBottom: "16px" }}>
          <div style={{ padding: "11px 15px 9px", background: T.bgPanel, borderBottom: `1px solid ${T.borderSubtle}` }}>
            <div style={{ fontSize: "10px", letterSpacing: "0.06em", color: T.textFaint, fontFamily: MONO, fontWeight: 700 }}>Pendentes</div>
            <div style={{ fontSize: "12px", color: T.textMuted, marginTop: "3px", lineHeight: 1.4 }}>
              {money(data.caixaReservado || 0)} reservado(s) — volta ao caixa (ou à posição, na venda) se a ordem for cancelada.
            </div>
          </div>
          <div style={{ display: "flex", gap: "10px", padding: "9px 15px", background: T.bgPanel, borderBottom: `1px solid ${T.borderSubtle}`, fontSize: "10px", letterSpacing: "0.06em", color: T.textFaint, fontFamily: MONO }}>
            {head(1.6, "DATA")}{head(1, "TIPO")}{head(0.9, "ATIVO")}{head(0.6, "QTD", true)}{head(1, "PREÇO", true)}{head(1.1, "", true)}
          </div>
          {pendentes.map((o) => (
            <div key={o.id}>
              <div style={{ display: "flex", gap: "10px", alignItems: "center", padding: "12px 15px", borderBottom: `1px solid ${T.borderFaint}`, fontFamily: MONO, fontSize: "13px" }}>
                <div style={{ flex: 1.6, color: T.textMuted, fontSize: "12px" }}>{o.criadaEm}</div>
                <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: "3px" }}>
                  {/* T-02-31: cor SEMPRE T.warn aqui — as cores semânticas de
                      compra/venda CONCLUÍDA significariam "já executou"; esta
                      ordem ainda não. */}
                  <span style={{ width: "fit-content", padding: "3px 9px", borderRadius: "999px", fontSize: "11px", fontWeight: 800, color: T.warn, background: "color-mix(in srgb, " + T.warn + " 14%, transparent)" }}>{ctx.cp.ordemPendentePill}</span>
                  <span style={{ fontSize: "10px", fontWeight: 700, color: T.textFaint }}>{o.tipo}</span>
                </div>
                <div style={{ flex: 0.9, fontWeight: 700 }}>{o.t}</div>
                <div style={{ flex: 0.6, textAlign: "right", color: T.textSecondary }}>{o.qty}</div>
                <div style={{ flex: 1, textAlign: "right", color: T.textSecondary, fontSize: "12px" }}>{o.precoReferencia != null ? "ref. R$ " + price(o.precoReferencia) : "—"}</div>
                <div style={{ flex: 1.1, textAlign: "right" }}>
                  <button type="button" onClick={() => setConfirmando((c) => (c === o.id ? null : o.id))} aria-label={"Cancelar ordem pendente de " + o.t}
                    style={{ width: "44px", height: "44px", borderRadius: "50%", border: `1px solid ${T.borderSubtle}`, background: "transparent", color: T.textFaint, fontSize: "15px", display: "inline-flex", alignItems: "center", justifyContent: "center" }}>✕</button>
                </div>
              </div>
              {/* princípio 4: uma ordem que tentou executar e falhou não some
                  em silêncio — o motivo fica visível na própria linha. */}
              {o.ultimoErro && (
                <div style={{ padding: "0 15px 9px", fontSize: "11px", color: T.warn, lineHeight: 1.4 }}>
                  Última tentativa{o.ultimaTentativaEm ? " (" + o.ultimaTentativaEm + ")" : ""} falhou: {o.ultimoErro}
                </div>
              )}
              {confirmando === o.id && (
                <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px", padding: "10px 15px", borderBottom: `1px solid ${T.borderFaint}`, background: T.bgBase }}>
                  <span style={{ flex: "1 1 220px", fontSize: "12px", color: T.textMuted, lineHeight: 1.4 }}>
                    {o.tipo === "COMPRA"
                      ? "Cancelar esta ordem? O caixa reservado (" + money(o.caixaReservado || 0) + ") volta a ficar disponível imediatamente."
                      : "Cancelar esta ordem? As " + o.qty + " cotas reservadas voltam à posição imediatamente."}
                  </span>
                  <button type="button" disabled={enviando} onClick={() => setConfirmando(null)}
                    style={{ padding: "9px 13px", borderRadius: "9px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textMuted, fontWeight: 700, fontSize: "13px" }}>Manter ordem</button>
                  <button type="button" disabled={enviando} onClick={async () => {
                    setEnviando(true);
                    try { await A.cancelPendingOrder(o.id); } finally { setEnviando(false); setConfirmando(null); }
                  }} style={{ padding: "9px 13px", borderRadius: "9px", border: `1px solid ${T.negative}`, background: "transparent", color: T.negative, fontWeight: 700, fontSize: "13px" }}>Confirmar cancelamento</button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
      {data.history.length === 0 ? (
        <div style={{ background: T.bgCard, border: `1px dashed ${T.borderDashed}`, borderRadius: "12px", padding: "34px 20px", textAlign: "center" }}>
          <div style={{ fontSize: "16px", fontWeight: 700 }}>Nenhuma operação ainda</div>
          <p style={{ margin: "8px auto 0", color: T.textMuted, fontSize: "13px", maxWidth: "380px", lineHeight: 1.5 }}>{ctx.cp.vazioHistorico}</p>
        </div>
      ) : (
        <div style={{ ...card, overflow: "hidden" }}>
          <div style={{ display: "flex", gap: "10px", padding: "11px 15px", background: T.bgPanel, borderBottom: `1px solid ${T.borderSubtle}`, fontSize: "10px", letterSpacing: "0.06em", color: T.textFaint, fontFamily: MONO }}>
            {head(1.6, "DATA")}{head(1, "TIPO")}{head(0.9, "ATIVO")}{head(0.6, "QTD", true)}{head(1, "PREÇO", true)}{head(1.1, "RESULTADO", true)}
          </div>
          {data.history.map((h, i) => {
            // FIX-C02 (Plano 04-05): entrada LEGADA (sem `status`) é tratada
            // como executada — histórico não se reescreve. A condição é
            // SEMPRE === "rejeitada", nunca !== "executada" (T-04-02/paridade).
            const rejeitada = h.status === "rejeitada";
            // Quick 260906-vf9 (C-06, REPORT-01), escopo reduzido: uma frase
            // determinística em português simples por operação EXECUTADA —
            // calculada uma vez por linha, não duas.
            const resumo = !rejeitada ? resumoOperacao(h) : null;
            return (
              <div key={i}>
                <div style={{ display: "flex", gap: "10px", alignItems: "center", padding: "12px 15px", borderBottom: `1px solid ${T.borderFaint}`, fontFamily: MONO, fontSize: "13px" }}>
                  <div style={{ flex: 1.6, color: T.textMuted, fontSize: "12px" }}>{h.date}</div>
                  <div style={{ flex: 1, display: "flex", alignItems: "center", gap: "6px" }}>
                    {/* 2026-12-21: vencimento de opção é liquidação do sistema — pill neutra "VENCIMENTO", não compra/venda. */}
                    <span style={{ fontSize: "11px", fontWeight: 700, padding: "3px 7px", borderRadius: "5px", color: (rejeitada || ehVencimentoOpcao(h)) ? T.textFaint : (h.type === "COMPRA" ? T.positive : T.negative), background: (rejeitada || ehVencimentoOpcao(h)) ? T.bgPanel : (h.type === "COMPRA" ? T.positiveTint : T.negativeTint) }}>{rotuloTipoHistorico(h)}</span>
                    {rejeitada && <span style={{ padding: "3px 9px", borderRadius: "999px", fontSize: "11px", fontWeight: 800, color: T.warn, background: "color-mix(in srgb, " + T.warn + " 14%, transparent)" }}>REJEITADA</span>}
                  </div>
                  <div style={{ flex: 0.9, fontWeight: 700 }}>{h.t}</div>
                  <div style={{ flex: 0.6, textAlign: "right", color: T.textSecondary }}>{h.qty}</div>
                  <div style={{ flex: 1, textAlign: "right", color: T.textSecondary }}>{h.price == null ? "—" : "R$ " + price(h.price)}</div>
                  <div style={{ flex: 1.1, textAlign: "right", fontWeight: 600, color: rejeitada ? T.textFaint : (h.pnl == null ? T.textFaint : h.pnl >= 0 ? T.positive : T.negative) }}>{rejeitada ? "—" : (h.pnl == null ? "—" : moneySigned(h.pnl))}</div>
                </div>
                {/* princípio 4: uma ordem rejeitada não some em silêncio — o
                    motivo fica visível na própria linha, mesmo padrão do
                    ultimoErro das pendentes acima. */}
                {rejeitada && h.motivo && (
                  <div style={{ padding: "0 15px 9px", fontSize: "11px", color: T.warn, lineHeight: 1.4 }}>
                    Rejeitada: {h.motivo}
                  </div>
                )}
                {/* Quick 260906-vf9 (C-06, REPORT-01), escopo reduzido: uma
                    frase determinística em português simples por operação
                    EXECUTADA — traduz o log técnico de colunas (qty/price/
                    pnl) já mostradas acima. T.textMuted (frase pedagógica),
                    NÃO T.warn (isto não é aviso). Mutuamente exclusivo com o
                    bloco de rejeitada acima. */}
                {!rejeitada && resumo && (
                  <div style={{ padding: "0 15px 9px", fontSize: "11px", color: T.textMuted, lineHeight: 1.4 }}>
                    {resumo}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

// F2 — o app ENSINA o mecanismo: cada critério de trailing diz o que observa e
// o que isso implica. Vocabulário descritivo, sem verbo de ordem de operação
// (guardrail regulatório), e sem prometer resultado.
const TRAILING_CRITERIOS = [
  ["percentual", "Percentual", "O stop acompanha o preço a uma distância fixa em %. Simples e previsível, mas ignora se o papel está calmo ou agitado — a mesma distância vale para os dois casos."],
  ["atr", "Volatilidade (ATR)", "A distância vem do ATR(14), que mede a oscilação típica do papel. Em pregões agitados o stop fica mais longe; em pregões calmos, mais perto."],
  ["estrutura", "Estrutura", "O stop vai para a menor mínima das últimas velas — o nível cuja perda invalidaria a tese de alta. Segue o desenho do gráfico, não uma conta sobre o preço."],
];

function AgenteScreen({ ctx }) {
  const { data, A, cycleBusy } = ctx;
  const ag = data.agent;
  // FASE 3.2 — parâmetros do agente server-side (age com o app FECHADO; exige conta)
  const logged = !!ctx.authUser;
  const rules = (ag.rules && typeof ag.rules === "object") ? ag.rules : {};
  const putAg = (patch) => A.putAgent(patch);
  // Fase A (trava Modo Estudo): "Executar" só existe em Modo Operador — o
  // backend (agent.agent_params/store.set_agent) já trava a leitura e a
  // escrita; aqui é só a UI não OFERECER o que o servidor vai recusar.
  const { operador } = ctx;
  // FASE 6 (fix 4): a ativação/teste do push moraram aqui e na Observabilidade —
  // agora vivem na CENTRAL de notificações (Perfil → Conta & preferências).
  // Este atalho só leva o usuário para lá.
  // BLOCO D3 — só o necessário para CONFIRMAR o toggle (o resto da
  // observabilidade — status detalhado, Diário, passadas do scheduler —
  // mudou para Perfil → Observabilidade, a pedido do Alex).
  const [srv, setSrv] = useState(null);
  const [srvBusy, setSrvBusy] = useState(false);      // FASE 3: ativação confirmada (sem estado fantasma)
  const loadSrv = useCallback(async () => {
    try { setSrv(await store.agentStatus()); } catch { /* a confirmação do toggle é best-effort aqui */ }
  }, []);
  useEffect(() => { loadSrv(); const id = setInterval(loadSrv, 20000); return () => clearInterval(id); }, [loadSrv]);
  // Defensivo: se o dado local ainda tem "executar" salvo de antes desta
  // migração (ou não sincronizou), a UI mostra "sinalizar" mesmo assim —
  // nunca exibe um estado que o backend já rejeitou.
  // Quick 261014-upj: com conta, o modo exibido é o do SERVIDOR
  // (`srv.meuModo`, /api/agent/status). No iPhone o `doc.agent.mode` local
  // nunca relê o servidor: depois que a saída do Operador rebaixou a conta
  // para "sinalizar" (store.set_config), a tela seguia mostrando "Executar" e
  // os stops viravam só sinal — o defeito de 14/10. Fora do Operador segue
  // caindo para "sinalizar".
  const modoServidor = logged && srv && (srv.meuModo === "executar" || srv.meuModo === "sinalizar") ? srv.meuModo : null;
  const modoEfetivo = operador ? (modoServidor || ag.mode || (ag.autonomous ? "executar" : "sinalizar")) : "sinalizar";
  // Grava o modo e RELÊ o servidor (o `modoEfetivo` acima vem dele): sem a
  // releitura, o botão tocado voltaria ao estado antigo até o próximo poll.
  const escolherModo = async (m) => {
    try { await putAg({ mode: m }); }
    catch (e) { A.flash && A.flash("Não deu para mudar o modo: " + ((e && e.message) || String(e))); }
    finally { loadSrv(); }
  };
  // Quick 261014-upj: aviso de rebaixamento. Só em Operador (implica termo
  // aceito) e só com o marcador do servidor — quem ESCOLHEU sinalizar não vê
  // nada. Cada parte só aparece enquanto ainda é verdade no servidor.
  const reb = operador && logged && srv ? srv.meuRebaixamento : null;
  const rebExec = !!(reb && reb.execucao && srv.meuModo === "sinalizar");
  const rebEntrada = !!(reb && reb.entradaAuto && !srv.minhaEntradaAuto);
  const cpReb = copyFor("operador").rebaixamentoOperador;
  // 261209-psh (A8): o booleano do SERVIDOR (`minhaProtecaoSemOperador`) manda
  // quando o status chegou; antes dele, a regra espelhada sobre o doc local.
  const semOperador = logged && (srv && typeof srv.minhaProtecaoSemOperador === "boolean"
    ? srv.minhaProtecaoSemOperador
    : protecaoSemOperador({ agent: ag, positions: data.positions, logado: logged }));
  const cienteEntrada = async () => {
    try { await putAg({ entradaAuto: false }); }
    catch (e) { A.flash && A.flash("Não deu para registrar: " + ((e && e.message) || String(e))); }
    finally { loadSrv(); }
  };
  // FASE 3 — fim do timeout fantasma: a flag do SERVIDOR só muda com resposta
  // do servidor (caminho LIVE no persistence.js) e é reconfirmada pelo status.
  const setServer = async (on) => {
    if (srvBusy) return;
    setSrvBusy(true);
    try {
      await A.putAgent({ serverEnabled: on });
      await loadSrv();
      A.flash && A.flash("Operador no servidor " + (on ? "ATIVADO ✓ (confirmado)" : "desativado."));
    } catch (e) {
      const msg = (e && e.message) || String(e);
      A.flash && A.flash("Não deu para " + (on ? "ativar" : "desativar") + ": " + msg + (/(timeout|abort)/i.test(msg) ? " — o servidor pode estar ocupado numa varredura; veja Perfil → Logs & debug (os requests lentos aparecem como [slow] nos logs do Railway). Tente de novo em instantes." : ""));
      loadSrv();
    } finally { setSrvBusy(false); }
  };
  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", gap: "2px", marginTop: "14px" }}>
        <h1 style={{ margin: 0, fontSize: "22px", fontWeight: 700, fontFamily: DISPLAY }}>Operador IA</h1>
        <InfoDot onClick={A.openAbout} />
      </div>
      <p style={{ margin: "6px 0 0", color: T.textMuted, fontSize: "13px", maxWidth: "600px", lineHeight: 1.5 }}>
        Seu operador autônomo da carteira SIMULADA: monitora as posições, protege stop/alvo pelas regras que você define e registra cada decisão — no servidor, mesmo com o app fechado. Status detalhado, Diário e testes ficam em <b>Perfil → Logs & debug</b>.
      </p>
      {/* DEDUP-02 (Fase 21, 2026-09-05): link de troca de modo relocado do
          card de status C-19 removido (ver
          web/tests/test_fase3_c19_card_status.mjs para a nota completa da
          reversão) — mesmo texto, mesmo handler, mesma cor; só o container
          mudou. */}
      <button onClick={() => A.go("perfil")} style={{ background: "transparent", border: "none", padding: "8px 0 0", color: T.accent, fontWeight: 800, fontSize: "12px", textDecoration: "underline" }}>
        Trocar modo →
      </button>

      {/* qa/34 (§7 da auditoria, aprovado): CARD-HERÓI — um ESTADO dominante no
          topo (ATIVO/INATIVO · modo), o toggle como único CTA de peso. As regras
          e tetos desceram para o card "Regras & limites"; o link de notificações
          foi para o rodapé. NADA foi removido — só reorganizado. */}
      <div style={{ marginTop: "16px", ...card, padding: `18px ${CARD_PAD_X}px`, border: `1px solid ${(ag.serverEnabled && logged) ? T.accent : T.borderSubtle}` }}>
        <div style={{ fontSize: "11px", fontWeight: 800, letterSpacing: "0.06em", color: T.textFaint }}>OPERADOR NO SERVIDOR <span style={{ color: T.accent }}>· 24×5</span></div>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "14px", marginTop: "8px" }}>
          <div>
            <div style={{ fontSize: "21px", fontWeight: 800, letterSpacing: "-0.01em", color: (ag.serverEnabled && logged) ? T.accent : T.textFaint }}>
              {(ag.serverEnabled && logged) ? "ATIVO" : "INATIVO"}
              <span style={{ fontSize: "13px", fontWeight: 700, color: T.textMuted }}> · {modoEfetivo === "executar" ? "Executar" : "Apenas sinalizar"}</span>
            </div>
            <p style={{ margin: "5px 0 0", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "440px" }}>
              {logged ? "Roda no servidor a cada ciclo do pregão, mesmo com o app fechado. As regras do card abaixo valem para ele." : "Requer conta: sem login, o agente segue funcionando apenas com o app aberto (modo atual)."}
            </p>
          </div>
          <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: "4px" }}>
            <Toggle on={!!ag.serverEnabled && logged} onClick={() => logged && setServer(!ag.serverEnabled)} label="Agente no servidor" />
            {srvBusy && <span style={{ fontSize: "10px", color: T.accent, fontWeight: 800 }}>confirmando…</span>}
            {!srvBusy && logged && srv && <span style={{ fontSize: "10px", fontWeight: 800, color: srv.meuServerEnabled ? T.positive : T.textFaint }}>{srv.meuServerEnabled ? "✓ confirmado no servidor" : "inativo no servidor"}</span>}
          </div>
        </div>
        <div style={{ marginTop: "14px", paddingTop: "13px", borderTop: `1px solid ${T.borderFaint}`, display: "flex", gap: "8px", flexWrap: "wrap" }}>
          {["executar", "sinalizar"].map((m) => {
            const on = modoEfetivo === m;
            const desabilitado = m === "executar" && !operador;
            return (
              // qa/audit-2026-08-07: `title` sozinho é invisível em toque (WKWebView
              // não tem hover) — o botão desabilitado não podia depender só dele.
              // O aviso visível abaixo agora tem um link direto pra onde a troca de
              // verdade acontece; antes explicava o motivo mas não dizia onde ir.
              // FIX-C18 (2026-09-06): o `title` invisível em toque já tinha sido
              // resolvido acima; faltava o vínculo semântico com o parágrafo de
              // explicação para quem navega por leitor de tela — aria-describedby
              // fecha esse lado.
              <button key={m} onClick={() => !desabilitado && escolherModo(m)} disabled={desabilitado} aria-describedby={desabilitado ? "executar-gate-hint" : undefined}
                style={{ flex: 1, minWidth: "140px", padding: "10px", borderRadius: "10px", border: `1px solid ${on ? T.accent : T.borderSubtle}`, background: on ? T.accentTint : T.bgBase, color: desabilitado ? T.textFaint : (on ? T.accent : T.textSecondary), fontWeight: 800, fontSize: "12px", opacity: desabilitado ? 0.6 : 1, cursor: desabilitado ? "not-allowed" : "pointer" }}>
                {m === "executar" ? "Executar (vende no stop/alvo)" : "Apenas sinalizar"}
              </button>
            );
          })}
        </div>
        {!operador && (
          <p id="executar-gate-hint" style={{ margin: "9px 0 0", fontSize: "12px", lineHeight: 1.5, color: T.textFaint }}>
            Disponível no Modo Operador — em Modo Estudo o agente só orienta, nunca vende sozinho.{" "}
            <button onClick={() => A.go("perfil")} style={{ background: "transparent", border: "none", padding: 0, color: T.accent, fontWeight: 800, fontSize: "12px", textDecoration: "underline" }}>
              Trocar para Modo Operador →
            </button>
          </p>
        )}
        {semOperador && (
          <div style={{ marginTop: "12px" }}>
            <BannerProtecaoSemOperador cp={ctx.cp} busy={srvBusy} onLigar={() => setServer(true)} />
          </div>
        )}
        {/* Quick 261014-upj: a saída do Modo Operador desliga execução e
            entrada automática e a volta NÃO religa (decisão travada no
            servidor). Este aviso é o que impede o rebaixamento de ser
            silencioso. role="status": leitor de tela anuncia sem roubar foco. */}
        {(rebExec || rebEntrada) && (
          <div role="status" data-testid="aviso-rebaixamento-operador" style={{ marginTop: "12px", padding: "11px 13px", borderRadius: "10px", border: `1px solid ${T.warn}`, background: "color-mix(in srgb, " + T.warn + " 10%, transparent)" }}>
            <div style={{ fontSize: "13px", fontWeight: 800, color: T.warn }}>{cpReb.aviso_titulo}</div>
            {rebExec && <p style={{ margin: "5px 0 0", fontSize: "12px", lineHeight: 1.5, color: T.textSecondary }}>{cpReb.aviso_execucao}</p>}
            {rebEntrada && <p style={{ margin: "5px 0 0", fontSize: "12px", lineHeight: 1.5, color: T.textSecondary }}>{cpReb.aviso_entrada}</p>}
            <div style={{ marginTop: "9px", display: "flex", gap: "8px", flexWrap: "wrap" }}>
              {rebExec && (
                <button onClick={() => escolherModo("executar")} style={{ padding: "9px 14px", minHeight: "44px", borderRadius: "10px", border: `1px solid ${T.accent}`, background: T.accentTint, color: T.accent, fontWeight: 800, fontSize: "12px" }}>
                  {cpReb.botao_religar}
                </button>
              )}
              {rebExec && (
                <button onClick={() => escolherModo("sinalizar")} style={{ padding: "9px 14px", minHeight: "44px", borderRadius: "10px", border: `1px solid ${T.borderSubtle}`, background: T.bgBase, color: T.textSecondary, fontWeight: 700, fontSize: "12px" }}>
                  {cpReb.botao_manter}
                </button>
              )}
              {!rebExec && rebEntrada && (
                <button onClick={cienteEntrada} style={{ padding: "9px 14px", minHeight: "44px", borderRadius: "10px", border: `1px solid ${T.borderSubtle}`, background: T.bgBase, color: T.textSecondary, fontWeight: 700, fontSize: "12px" }}>
                  {cpReb.botao_ciente}
                </button>
              )}
            </div>
          </div>
        )}
      </div>

      {/* qa/34: REGRAS & LIMITES — agrupamento das regras (stop/alvo/trailing),
          tetos e intervalo do ciclo do servidor, antes soltos no card do toggle. */}
      <div style={{ marginTop: "16px", ...card, padding: `16px ${CARD_PAD_X}px` }}>
        <div style={{ fontSize: "11px", fontWeight: 800, letterSpacing: "0.06em", color: T.textFaint }}>REGRAS & LIMITES</div>
        <div style={{ marginTop: "11px", display: "flex", gap: "8px", flexWrap: "wrap" }}>
          {[["stop", "Regra: stop"], ["alvo", "Regra: alvo"], ["trailing", "Trailing (sobe o stop)"]].map(([k, lb]) => {
            const on = k === "trailing" ? !!rules[k] : rules[k] !== false;
            return (
              <button key={k} onClick={() => putAg({ rules: { [k]: !on } })} style={{ padding: "8px 12px", borderRadius: "999px", border: `1px solid ${on ? T.accent : T.borderSubtle}`, background: on ? T.accentTint : T.bgBase, color: on ? T.accent : T.textMuted, fontWeight: 700, fontSize: "12px" }}>
                {on ? "✓ " : ""}{lb}
              </button>
            );
          })}
        </div>
        {/* F2 — critério do trailing. Só aparece com o trailing LIGADO: sem ele
            o seletor seria decoração. E só o campo do critério escolhido é
            exibido — três campos simultâneos, dois deles inertes, ensinariam
            errado sobre o que está governando o stop. */}
        {!!rules.trailing && (
          <div style={{ marginTop: "14px", paddingTop: "13px", borderTop: `1px solid ${T.borderFaint}` }}>
            <div style={{ fontSize: "12px", color: T.textMuted }}>Critério do trailing <span style={{ color: T.textFaint }}>· o que define até onde o stop sobe</span></div>
            <div style={{ display: "flex", gap: "8px", marginTop: "8px", flexWrap: "wrap" }}>
              {TRAILING_CRITERIOS.map(([m, lb]) => {
                const on = (ag.trailingMode || "percentual") === m;
                return (
                  <button key={m} onClick={() => putAg({ trailingMode: m })} style={{ flex: 1, minWidth: "104px", padding: "10px", borderRadius: "10px", border: `1px solid ${on ? T.accent : T.borderSubtle}`, background: on ? T.accentTint : T.bgBase, color: on ? T.accent : T.textSecondary, fontWeight: 800, fontSize: "12px" }}>
                    {lb}
                  </button>
                );
              })}
            </div>
            <p style={{ margin: "9px 0 0", fontSize: "12px", lineHeight: 1.5, color: T.textFaint }}>
              {(TRAILING_CRITERIOS.find(([m]) => m === (ag.trailingMode || "percentual")) || TRAILING_CRITERIOS[0])[2]}
            </p>
            <div style={{ marginTop: "10px", maxWidth: "260px" }}>
              {(ag.trailingMode || "percentual") === "percentual" && (
                <label style={{ fontSize: "12px", color: T.textMuted }}>
                  Distância do preço (%)
                  <input type="number" min="1" max="20" step="0.5" value={ag.trailingPct ?? 5} onChange={(e) => putAg({ trailingPct: +e.target.value })} style={{ ...field, marginTop: "5px" }} />
                </label>
              )}
              {(ag.trailingMode || "percentual") === "atr" && (
                <label style={{ fontSize: "12px", color: T.textMuted }}>
                  Múltiplo do ATR(14)
                  <input type="number" min="1" max="4" step="0.5" value={ag.trailingAtrMult ?? 2} onChange={(e) => putAg({ trailingAtrMult: +e.target.value })} style={{ ...field, marginTop: "5px" }} />
                </label>
              )}
              {(ag.trailingMode || "percentual") === "estrutura" && (
                <label style={{ fontSize: "12px", color: T.textMuted }}>
                  Velas consideradas na mínima
                  <input type="number" min="2" max="20" step="1" value={ag.trailingLookback ?? 5} onChange={(e) => putAg({ trailingLookback: +e.target.value })} style={{ ...field, marginTop: "5px" }} />
                </label>
              )}
            </div>
            <p style={{ margin: "9px 0 0", fontSize: "11px", lineHeight: 1.5, color: T.textFaint }}>
              Em qualquer critério o stop só sobe — nunca desce. Se o dado técnico faltar num ciclo, a mesa usa o percentual e registra isso no Diário.
            </p>
          </div>
        )}
        {/* F3 — alvo dinâmico: só aparece com a regra de alvo LIGADA. Sem
            parâmetro extra (critério fixo: ATR, no máx. 2 extensões por
            posição) — decisão do Alex (2026-08-03) foi manter o v1 simples. */}
        {rules.alvo !== false && (
          <div style={{ marginTop: "14px", paddingTop: "13px", borderTop: `1px solid ${T.borderFaint}` }}>
            <div style={{ fontSize: "12px", color: T.textMuted }}>Alvo dinâmico <span style={{ color: T.textFaint }}>· estende o alvo em vez de fechar, quando o preço já bate com força</span></div>
            <div style={{ marginTop: "8px" }}>
              <button onClick={() => putAg({ alvoDinamico: !ag.alvoDinamico })} style={{ padding: "8px 12px", borderRadius: "999px", border: `1px solid ${ag.alvoDinamico ? T.accent : T.borderSubtle}`, background: ag.alvoDinamico ? T.accentTint : T.bgBase, color: ag.alvoDinamico ? T.accent : T.textMuted, fontWeight: 700, fontSize: "12px" }}>
                {ag.alvoDinamico ? "✓ " : ""}Alvo dinâmico ligado
              </button>
            </div>
            <p style={{ margin: "9px 0 0", fontSize: "12px", lineHeight: 1.5, color: T.textFaint }}>
              Quando o preço bate o alvo, se ainda sobrar 1,5× o ATR(14) de fôlego e o R:R recalculado continuar ≥ {RR_MIN_TXT}:1 (Princípio 5), o alvo é estendido — no máximo 2 vezes por posição. Depois disso, ou sem esse fôlego, o fechamento simulado da posição acontece normalmente.
            </p>
          </div>
        )}
        <div style={{ marginTop: "13px", display: "flex", gap: "12px", flexWrap: "wrap" }}>
          <label style={{ flex: 1, minWidth: "150px", fontSize: "12px", color: T.textMuted }}>
            Teto de operações/dia
            <input type="number" min="1" max="20" value={ag.maxOpsDia || 3} onChange={(e) => putAg({ maxOpsDia: +e.target.value })} style={{ ...field, marginTop: "5px" }} />
          </label>
          <label style={{ flex: 1, minWidth: "150px", fontSize: "12px", color: T.textMuted }}>
            Valor máx. por operação (R$, 0 = sem teto)
            <input type="number" min="0" step="100" value={ag.maxValorOp || 0} onChange={(e) => putAg({ maxValorOp: +e.target.value })} style={{ ...field, marginTop: "5px" }} />
          </label>
        </div>
        {/* Intervalo do ciclo POR USUÁRIO (agent.intervalMin): com que frequência
            o Operador no servidor reavalia as posições durante o pregão. O laço do
            servidor acorda na cadência base e só roda o ciclo deste usuário quando
            passou o intervalo escolhido (granularidade mínima = cadência base). */}
        <div style={{ marginTop: "14px", paddingTop: "13px", borderTop: `1px solid ${T.borderFaint}` }}>
          <div style={{ fontSize: "12px", color: T.textMuted }}>Intervalo do ciclo <span style={{ color: T.textFaint }}>· com que frequência a mesa reavalia durante o pregão</span></div>
          <div style={{ display: "flex", gap: "8px", marginTop: "8px", flexWrap: "wrap" }}>
            {[5, 15, 30, 60].map((mn) => {
              const on = (ag.intervalMin || 15) === mn;
              return (
                <button key={mn} onClick={() => putAg({ intervalMin: mn })} style={{ flex: 1, minWidth: "64px", padding: "10px", borderRadius: "10px", border: `1px solid ${on ? T.accent : T.borderSubtle}`, background: on ? T.accentTint : T.bgBase, color: on ? T.accent : T.textSecondary, fontWeight: 800, fontSize: "12px" }}>
                  {mn} min
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* Fase C (docs/plano-operador-entrada-e-modos.md) — entrada automática:
          mesma trava condicional de exibição/uso que a Fase A já estabeleceu
          para o botão "Executar" (seção inteira desabilitada fora do
          Operador, com o mesmo tipo de texto explicativo). O slider allocPct
          que morava solto no card "Modo local" (decorativo até a Fase B)
          agora mora aqui — é aqui que ele passou a ter efeito real. */}
      <div style={{ marginTop: "16px", ...card, padding: `16px ${CARD_PAD_X}px` }}>
        <div style={{ fontSize: "11px", fontWeight: 800, letterSpacing: "0.06em", color: T.textFaint }}>ENTRADA AUTOMÁTICA</div>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "14px", marginTop: "8px" }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: "15px" }}>{ag.entradaAuto && operador ? "Entrar automaticamente" : "Apenas avisar"}</div>
            <p style={{ margin: "4px 0 0", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "440px" }}>
              Quando o gatilho de entrada dispara para um plano de COMPRA da watchlist, decide se a mesa compra sozinha (lote redondo, dentro do teto abaixo) ou só avisa, como hoje.
            </p>
            {/* ADR-017 Bloco 4 (Plano 08-02) · realocado DEDUP-02 (Fase 21,
                2026-09-05): a entrada automática deixou de ser suspensão
                cega e virou gate por elegibilidade medida — esta linha é a
                transparência exigida pelo 08-UI-SPEC (aditiva, read-only,
                nenhum toggle novo). O número do contraste é referência FIXA
                de backtest (ADR-016/017), nunca cálculo vivo — os dois
                números moram na MESMA string de copy.js, nunca separados.
                Este é o único card da tela sobre entrada automática — lar
                tematicamente correto após a saída do card de status C-19. */}
            <div>
              <div style={{ fontSize: "11px", color: T.textMuted, lineHeight: 1.45 }}>{ctx.cp.entradaAuto.regra}</div>
              <div style={{ fontSize: "11px", color: T.textFaint, lineHeight: 1.45, marginTop: "2px" }}>{ctx.cp.entradaAuto.contraste}</div>
            </div>
          </div>
          <Toggle on={!!ag.entradaAuto && operador} disabled={!operador} onClick={() => operador && putAg({ entradaAuto: !ag.entradaAuto })} label="Entrar automaticamente" />
        </div>
        <div style={{ marginTop: "16px", paddingTop: "15px", borderTop: `1px solid ${T.borderFaint}`, opacity: operador ? 1 : 0.6 }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <label htmlFor="alloc" style={{ fontWeight: 600, fontSize: "14px" }}>Alocação por operação</label>
            <span style={{ fontFamily: MONO, fontSize: "15px", fontWeight: 600, color: T.accent }}>{ag.allocPct}%</span>
          </div>
          <input id="alloc" type="range" min="1" max="20" step="1" value={ag.allocPct} disabled={!operador} onChange={(e) => A.setAlloc(+e.target.value)} style={{ width: "100%", marginTop: "10px", accentColor: T.accent }} />
          <div style={{ fontSize: "12px", color: T.textFaint, marginTop: "4px" }}>Quando ligado, cada entrada automática usa até {ag.allocPct}% do caixa disponível — nunca mais, mesmo que o valor não feche num lote redondo (aí a entrada não acontece naquele ciclo).</div>
        </div>
        <p style={{ margin: "12px 0 0", fontSize: "12px", lineHeight: 1.5, color: T.textFaint }}>
          Só entra sozinha em plano de COMPRA — um setup de baixa (VENDER) nunca vira ordem automática, continua só aviso, em qualquer modo.
        </p>
        {!operador && (
          <p style={{ margin: "9px 0 0", fontSize: "12px", lineHeight: 1.5, color: T.textFaint }}>
            Disponível no Modo Operador — em Modo Estudo a entrada continua só por aviso.{" "}
            <button onClick={() => A.go("perfil")} style={{ background: "transparent", border: "none", padding: 0, color: T.accent, fontWeight: 800, fontSize: "12px", textDecoration: "underline" }}>
              Trocar para Modo Operador →
            </button>
          </p>
        )}
      </div>

      <div style={{ marginTop: "16px", ...card, padding: `16px ${CARD_PAD_X}px` }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "14px" }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: "15px" }}>Modo local (com o app aberto)</div>
            <p style={{ margin: "4px 0 0", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "440px" }}>Complemento do operador no servidor: com o app aberto, o ciclo local também protege stop/alvo. Sem conta, é o único modo disponível.</p>
          </div>
          <Toggle on={ag.autonomous} onClick={() => A.toggleAuto(!ag.autonomous)} label="Modo autônomo" />
        </div>

        <div style={{ marginTop: "16px", paddingTop: "15px", borderTop: `1px solid ${T.borderFaint}` }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", flexWrap: "wrap" }}>
            <div>
              <div style={{ fontWeight: 600, fontSize: "14px" }}>Intervalo entre execuções</div>
              <p style={{ margin: "3px 0 0", color: T.textFaint, fontSize: "12px", lineHeight: 1.5, maxWidth: "420px" }}>Com o modo autônomo ligado, o ciclo roda sozinho nesta frequência {ag.autonomous ? "" : "(ligue o modo autônomo para ativar)"}.</p>
            </div>
            <span style={{ fontFamily: MONO, fontSize: "15px", fontWeight: 700, color: ag.autonomous ? T.accent : T.textFaint }}>{ag.intervalMin || 15} min</span>
          </div>
          <div style={{ display: "flex", gap: "7px", marginTop: "11px", flexWrap: "wrap" }}>
            {[5, 10, 15, 30, 60].map((m) => {
              const on = (ag.intervalMin || 15) === m;
              return (
                <button key={m} onClick={() => A.setAgentInterval(m)} aria-pressed={on} style={{ flex: 1, minWidth: "56px", minHeight: "44px", padding: "8px", borderRadius: "8px", fontSize: "13px", fontWeight: 700, border: `1px solid ${on ? T.accent : T.borderSubtle}`, background: on ? T.accentTint : T.bgPanel, color: on ? T.accent : T.textMuted }}>{m}m</button>
              );
            })}
          </div>
        </div>

        <button onClick={A.cycle} disabled={cycleBusy} style={{ marginTop: "16px", width: "100%", padding: "12px", borderRadius: "9px", border: `1px solid ${T.accent}`, background: T.accent, color: T.onAccent, fontWeight: 800, fontSize: "14px", display: "flex", alignItems: "center", justifyContent: "center", gap: "8px" }}>
          {cycleBusy && <Spinner size={14} color={T.bgBase} />} Executar ciclo agora
        </button>
      </div>

      <div style={{ marginTop: "16px" }}>
        <div style={{ fontSize: "12px", fontWeight: 700, letterSpacing: "0.04em", color: T.textMuted, marginBottom: "10px" }}>EVENTOS E AVISOS RECENTES</div>
        <div style={{ display: "flex", flexDirection: "column", gap: "9px" }}>
          {ag.events.map((e, i) => (
            <div key={i} style={{ display: "flex", gap: "11px", ...card, borderRadius: "10px", padding: "12px 14px" }}>
              <span style={{ width: "8px", height: "8px", borderRadius: "50%", background: e.kind === "warn" ? T.accent : e.kind === "buy" ? T.positive : T.textFaint, marginTop: "5px", flex: "none" }} />
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: "13px", lineHeight: 1.5, color: T.textSecondary }}>{e.text}</div>
                <div style={{ fontFamily: MONO, fontSize: "11px", color: T.textFaint, marginTop: "4px" }}>{e.time}</div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* qa/34: rodapé da aba — link de notificações (antes no meio do card do
          toggle) + disclaimer. Mesmos destinos, hierarquia mais calma. */}
      <div style={{ marginTop: "18px", paddingTop: "13px", borderTop: `1px solid ${T.borderFaint}` }}>
        {logged && (
          <button onClick={() => A.openNotifCentral()} style={{ background: "transparent", border: "none", color: T.accent, fontWeight: 700, fontSize: "12px", padding: 0 }}>
            Notificações e push → central única em Perfil → Conta & preferências
          </button>
        )}
        <div style={{ marginTop: "8px", fontSize: "11px", color: T.textFaint, lineHeight: 1.5 }}>Opera somente a carteira simulada. Conteúdo educacional — nenhuma ação é recomendação de investimento.</div>
      </div>
    </div>
  );
}

// Widget de informações do push (servidor): estado da conta lido de
// /api/push/info — nada calculado aqui, só exibição. `refreshKey` força
// recarga após ativar/testar. Estados: carregando, erro, vazio, ok.
function PushInfoWidget({ refreshKey }) {
  const [st, setSt] = useState({ loading: true, info: null, err: "" });
  const carregar = () => {
    setSt((o) => ({ ...o, loading: true, err: "" }));
    store.pushInfo()
      .then((info) => setSt({ loading: false, info, err: "" }))
      .catch((e) => setSt({ loading: false, info: null, err: (e && e.message) || "falha ao ler o push" }));
  };
  useEffect(() => { carregar(); }, [refreshKey]);
  const fmt = (t) => { try { return new Date(t * 1000).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }); } catch { return "—"; } };
  const { info } = st;
  const selo = (txt, ok) => (
    <span style={{ padding: "2px 8px", borderRadius: "999px", fontSize: "11px", fontWeight: 700, border: `1px solid ${ok ? T.positive : T.negative}`, color: ok ? T.positive : T.negative }}>{txt}</span>
  );
  const classes = [["gatilho", "Gatilho"], ["radar", "Radar"], ["execucao", "Execuções"], ["protecao", "Proteção"], ["fechamento", "Fechamento"]];
  return (
    <div role="region" aria-label="Informações do push" style={{ marginTop: "14px", padding: "12px", borderRadius: "10px", background: T.bgBase, border: `1px solid ${T.borderFaint}` }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px" }}>
        <div style={{ fontSize: "11px", fontWeight: 800, letterSpacing: "0.05em", color: T.textSecondary }}>INFORMAÇÕES DO PUSH</div>
        <button onClick={carregar} disabled={st.loading} style={{ background: "transparent", border: "none", color: T.accent, fontSize: "12px", fontWeight: 700, opacity: st.loading ? 0.6 : 1 }}>{st.loading ? "atualizando…" : "↻ atualizar"}</button>
      </div>
      {st.err && <div style={{ marginTop: "8px", fontSize: "12px", color: T.negative, lineHeight: 1.4 }}>{st.err}</div>}
      {!info && !st.err && st.loading && <div style={{ marginTop: "8px", fontSize: "12px", color: T.textFaint }}>carregando…</div>}
      {info && (
        <>
          <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", marginTop: "9px" }}>
            {selo(info.configurado ? "APNs configurado" : "APNs NÃO configurado", info.configurado)}
            {selo(info.aparelhos > 0 ? info.aparelhos + " aparelho(s)" : "nenhum aparelho", info.aparelhos > 0)}
            <span style={{ padding: "2px 8px", borderRadius: "999px", fontSize: "11px", fontWeight: 700, border: `1px solid ${T.borderSubtle}`, color: T.textMuted }}>{info.ambiente}</span>
          </div>
          <div style={{ marginTop: "9px", fontSize: "12px", color: T.textMuted, lineHeight: 1.5 }}>
            Avisos ligados: {classes.filter(([k]) => info.prefs && info.prefs[k]).map(([, l]) => l).join(", ") || "nenhum"}
          </div>
          <div style={{ marginTop: "4px", fontSize: "12px", color: T.textMuted }}>
            Último envio com sucesso: {info.ultimoOk ? fmt(info.ultimoOk) : "nenhum ainda"}
          </div>
          <div style={{ marginTop: "9px" }}>
            {(info.ultimos || []).length === 0 && <div style={{ fontSize: "12px", color: T.textFaint }}>Nenhuma mensagem enviada ainda. Use “Testar push” para ver uma aqui.</div>}
            {(info.ultimos || []).slice(0, 5).map((e, i) => (
              <div key={i} style={{ padding: "6px 0", borderTop: `1px dashed ${T.borderFaint}`, fontSize: "12px", lineHeight: 1.4 }}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: "8px" }}>
                  <span style={{ fontWeight: 700, color: T.textSecondary, minWidth: 0 }}>{e.titulo}</span>
                  <span style={{ color: e.enviados > 0 ? T.positive : T.negative, fontFamily: MONO, whiteSpace: "nowrap" }}>{e.enviados}/{e.total} · {fmt(e.at)}</span>
                </div>
                {e.corpo && <div style={{ color: T.textMuted }}>{e.corpo}</div>}
                {e.erro && <div style={{ color: T.negative }}>{e.erro}</div>}
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

// FASE 6 (fix 4) — CENTRAL ÚNICA de notificações. Antes os controles viviam em
// três lugares (Config = locais; Operador IA = ativar push; Observabilidade =
// testar push) e o "Pedir permissão" parecia morto: depois de UMA negativa o
// iOS nunca pergunta de novo (requestPermissions volta "denied" na hora) — o
// único caminho é Ajustes, e agora há botão direto para lá. Tudo num painel:
// permissão do sistema → preferências locais → push do servidor → testes.
function NotifSection({ ctx }) {
  const { data, A } = ctx;
  const c = data.config || {};
  const nf = c.notif || { enabled: false, stop: true, alvo: true, agente: true, variacao: true };
  const sectionTitle = { fontSize: "13px", fontWeight: 800, letterSpacing: "0.04em", color: T.accent };
  const [perm, setPerm] = useState("default"); // granted | denied | default | unsupported
  const [msg, setMsg] = useState("");
  const refreshPerm = () => { notify.getPermission().then(setPerm).catch(() => setPerm("unsupported")); };
  useEffect(() => {
    refreshPerm();
    const onVis = () => { if (typeof document !== "undefined" && document.visibilityState === "visible") refreshPerm(); };
    if (typeof document !== "undefined") document.addEventListener("visibilitychange", onVis);
    return () => { if (typeof document !== "undefined") document.removeEventListener("visibilitychange", onVis); };
  }, []);
  const statusText = {
    granted: "Permissão concedida.",
    denied: "Permissão negada — o iOS só pergunta UMA vez; reative em Ajustes → Notificações → Boris+ (botão abaixo).",
    default: "Permissão ainda não solicitada — toque em Pedir permissão.",
    unsupported: isNative ? "Indisponível neste app — recompile (npm install + cap sync) para registrar o plugin." : "Seu navegador não suporta notificações.",
  }[perm] || "";
  const statusColor = perm === "granted" ? T.positive : (perm === "denied" || perm === "unsupported") ? T.negative : T.textMuted;
  const onMaster = async () => { setMsg(""); await A.setNotif({ enabled: !nf.enabled }); refreshPerm(); };
  const onRequestPermission = async () => {
    setMsg("Solicitando permissão do sistema…");
    const p = await notify.requestPermission();
    setPerm(p);
    setMsg(p === "granted" ? "Permissão concedida. Agora use o teste agendado." : (p === "denied" ? "O iOS não vai perguntar de novo — use o botão Abrir Ajustes e ative Notificações → Boris+." : "Plugin ou navegador não suportou a permissão."));
  };
  // FASE 6 (fix 4): caminho REAL quando a permissão já foi negada — o pedido
  // via app nunca mais dispara; só os Ajustes resolvem. Com o plugin ausente
  // no build, degrada para o passo a passo manual.
  const onOpenSettings = async () => {
    const okOpen = await notify.openSettings();
    if (!okOpen) setMsg("Não deu para abrir os Ajustes automaticamente (recompile o app com npm install + cap sync). Caminho manual: Ajustes → Notificações → Boris+ → Permitir.");
    else setMsg("Nos Ajustes: Notificações → Permitir notificações. Ao voltar, o status atualiza sozinho.");
  };
  // FASE 6 (fix 4): PUSH DO SERVIDOR unificado aqui (antes vivia no Operador
  // IA e o teste na Observabilidade). Exige conta; cada etapa reporta o
  // resultado exato.
  const logged = !!ctx.authUser;
  const [pushMsg, setPushMsg] = useState("");
  const [pushBusy, setPushBusy] = useState(false);
  const [pushRev, setPushRev] = useState(0);
  useEffect(() => { if (!pushBusy) setPushRev((n) => n + 1); }, [pushBusy]);
  const onAtivarPush = async () => {
    setPushBusy(true); setPushMsg("registrando este aparelho no push…");
    try {
      const r = await notify.registerPush((tk) => store.registerPushToken(tk));
      setPushMsg(r.ok ? (r.apnsConfigured ? "push ativo neste aparelho ✓" : "token salvo — falta configurar as chaves APNs no Railway (APNS-PUSH.md)") : (r.reason || "falhou"));
    } finally { setPushBusy(false); }
  };
  const onTestarPush = async () => {
    setPushBusy(true); setPushMsg("enviando push de teste…");
    try { const r = await store.pushTest(); setPushMsg("push de teste enviado (" + r.enviados + "/" + r.total + " aparelho(s)) ✓ — coloque o app em segundo plano para ver o banner"); }
    catch (e) { setPushMsg((e && e.message) || String(e)); }
    finally { setPushBusy(false); }
  };
  const onTest = async () => {
    const id = await notify.schedule("Boris+ · teste imediato", "Teste técnico de notificação local.", new Date(Date.now() + (isNative ? 5000 : 500)));
    setMsg(id != null
      ? (isNative ? "Teste agendado para 5s. Coloque o app em segundo plano para ver o banner; com app aberto, o iOS pode apenas registrar a entrega." : "Notificação de teste enviada/agendada.")
      : "Não foi possível enviar agora — verifique permissão, plugin e recompilação do app.");
  };
  const onTestScheduled = async () => {
    // BLOCO 1: 30s à frente — tempo suficiente para mandar o app para segundo
    // plano OU fechá-lo de vez (a entrega é do SISTEMA; independe do WebView).
    const id = await notify.schedule("Teste agendado", "Esta notificação foi agendada há 30 segundos.", new Date(Date.now() + 30000));
    setMsg(id != null
      ? (isNative ? "Agendada para daqui a 30s (id " + id + "). Mande o app para segundo plano — ou feche-o — para validar a entrega pelo sistema." : "Agendada para daqui a 30s (mantenha esta aba aberta).")
      : "Não foi possível agendar agora — verifique a permissão acima.");
  };
  // BLOCO A: diagnóstico NO APARELHO, sem Safari/Mac. Interpreta o diag() e dá
  // o veredito em linguagem simples — inclusive o caso "plugin fora do build"
  // (app nem aparece em Ajustes → Notificações porque o pedido de permissão
  // nativo nunca chegou a existir no binário instalado).
  const [diag, setDiag] = useState(null);
  const onDiag = async () => {
    setMsg("");
    const raw = await notify.diag();
    let veredito;
    if (isNative && raw.pendingCount == null && !raw.error) {
      veredito = { ok: false, texto: "Este build é ANTIGO (não tem o campo pendingCount). As correções de notificação não estão instaladas — rode scripts/instalar-iphone.sh e reinstale pelo Xcode." };
    } else if (isNative && !raw.pluginLoaded) {
      veredito = { ok: false, texto: "O plugin de notificações NÃO está dentro do app instalado — por isso o Boris+ nem aparece em Ajustes → Notificações. Rode scripts/instalar-iphone.sh (ele faz build + cap sync + abre o Xcode) e reinstale no aparelho." };
    } else if (raw.permission !== "granted") {
      veredito = { ok: false, texto: "Plugin ok, mas sem permissão do sistema. Toque em Pedir permissão (SEMPRE toque nele primeiro — depois de reinstalar o app, é este pedido que faz o Boris+ voltar a aparecer em Ajustes → Notificações). Se o iOS não perguntar, aí sim use Abrir Ajustes." };
    } else {
      veredito = { ok: true, texto: "Tudo pronto: plugin no build e permissão concedida. Use o teste agendado (30s) e feche o app — a entrega passa a ser responsabilidade do iOS (confira Foco/Resumo Programado se não chegar)." };
    }
    setDiag({ raw, veredito });
  };
  const row = (key, label, desc) => (
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "12px", padding: "10px 0", opacity: nf.enabled ? 1 : 0.45 }}>
      <div style={{ minWidth: 0 }}>
        <div style={{ fontSize: "13px", fontWeight: 600 }}>{label}</div>
        <div style={{ fontSize: "12px", color: T.textFaint, lineHeight: 1.4 }}>{desc}</div>
      </div>
      <Toggle on={nf.enabled && nf[key] !== false} onClick={() => nf.enabled && A.setNotif({ [key]: !(nf[key] !== false) })} label={label} />
    </div>
  );
  // Variante OPT-IN: `row` acima trata ausente como LIGADO (opt-out), o que é
  // adequado para avisos sobre a SUA carteira. O aviso de condição atingida é
  // outra coisa — é a única classe disparada por evento de MERCADO, e a única
  // que chega sem você ter feito nada. Classe assim nasce desligada.
  const rowOptIn = (key, label, desc) => (
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "12px", padding: "10px 0", opacity: nf.enabled ? 1 : 0.45 }}>
      <div style={{ minWidth: 0 }}>
        <div style={{ fontSize: "13px", fontWeight: 600 }}>{label}</div>
        <div style={{ fontSize: "12px", color: T.textFaint, lineHeight: 1.4 }}>{desc}</div>
      </div>
      <Toggle on={nf.enabled && nf[key] === true} onClick={() => nf.enabled && A.setNotif({ [key]: !(nf[key] === true) })} label={label} />
    </div>
  );
  // 260824-kc2 — TRÊS helpers, três mestres diferentes. O quarto que alguém
  // escrever vai copiar um destes, então a distinção mora aqui:
  //   `row`           = classe LOCAL (stop/alvo/agente/variação), opt-out, sob
  //                     o mestre local `nf.enabled`.
  //   a variante OPT-IN logo acima (a do gatilho) = classe de MERCADO, opt-in,
  //                     também sob o mestre local. O nome dela não aparece
  //                     escrito aqui de propósito: o critério de aceite conta
  //                     as ocorrências para provar que a classe antiga não
  //                     regrediu, e um comentário não pode inflar essa conta.
  //   `rowPushClasse` = classe do push do SERVIDOR, cujo mestre é o TOKEN
  //                     registrado (`onAtivarPush`) — outro mestre, outra
  //                     linha.
  //
  // A única razão de este helper existir é NÃO ser gated pelo mestre local:
  // nem na opacidade, nem no onClick, nem no estado do Toggle. Gatear aqui
  // conflacionaria os dois mestres e faria quem registrou push, mas nunca
  // ligou o interruptor local, parar de receber execução e proteção — avisos
  // que essa pessoa recebe hoje. Ausente = LIGADO (`!== false`), casando com o
  // default do servidor (`push.PREFS_PADRAO`).
  //
  // O rótulo vai para o `Toggle`, que já emite role="switch", aria-checked e
  // aria-label — princípio 10 sem markup novo. O texto fica hardcoded aqui,
  // como as cinco linhas locais acima: `skill_ref`↔`copy.js` é o vocabulário
  // DO PRODUTO por modo (veredito, timing, decisão), e rótulo de interruptor
  // não afirma nada sobre o mercado nem muda entre Estudo e Operador.
  const rowPushClasse = (key, label, desc) => (
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "12px", padding: "10px 0" }}>
      <div style={{ minWidth: 0 }}>
        <div style={{ fontSize: "13px", fontWeight: 600 }}>{label}</div>
        <div style={{ fontSize: "12px", color: T.textFaint, lineHeight: 1.4 }}>{desc}</div>
      </div>
      <Toggle on={nf[key] !== false} onClick={() => A.setNotif({ [key]: !(nf[key] !== false) })} label={label} />
    </div>
  );
  return (
    <div style={{ ...card, padding: `17px ${CARD_PAD_X}px`, marginBottom: "16px" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "12px" }}>
        <div>
          <div style={sectionTitle}>NOTIFICAÇÕES</div>
          <div style={{ fontSize: "12px", color: T.textMuted, marginTop: "5px", maxWidth: "420px", lineHeight: 1.5 }}>Avisos <b>locais</b> sobre movimentos da carteira simulada. Pediremos a permissão do sistema ao ativar.</div>
        </div>
        <Toggle on={!!nf.enabled} onClick={onMaster} label="Ativar notificações" />
      </div>

      <div style={{ marginTop: "10px", display: "flex", alignItems: "center", gap: "7px", fontSize: "12px", color: statusColor }}>
        <span style={{ width: 7, height: 7, borderRadius: "50%", background: statusColor, flex: "none" }} />
        {statusText}
      </div>

      <div style={{ marginTop: "8px", borderTop: `1px solid ${T.borderFaint}` }}>
        {row("stop", "Stop acionado", "Quando o preço cai até o seu stop.")}
        {row("alvo", "Alvo atingido", "Quando o preço alcança o seu alvo.")}
        {row("agente", "Operações do agente", "Compra/venda automática do agente autônomo.")}
        {row("variacao", "Movimentos fortes", "Variação relevante de uma posição no dia (±5%).")}
        {rowOptIn("gatilho", "Condição de estudo atingida",
          "Quando uma vela de 15 min FECHA no gatilho de um ativo que você acompanha. "
          + "Vem com ~15 min de atraso do feed e nunca é ordem — no máximo 6 avisos por dia, "
          + "1 por ativo. Exige conta e push ativo neste aparelho.")}
      </div>

      <div style={{ display: "flex", alignItems: "center", gap: "10px", marginTop: "12px", flexWrap: "wrap" }}>
        {/* FASE 8B (R1 — fix da regressão): "Pedir permissão" fica disponível
            SEMPRE que não está concedida (default E denied). Motivo: após
            REINSTALAR o app, o iOS pode reportar "denied" herdado e o Boris+
            some de Ajustes → Notificações até um novo requestPermissions —
            só mostrar "Abrir Ajustes" criava um beco sem saída. Pedir com
            denied é inofensivo e re-registra o app na lista de Ajustes. */}
        {perm !== "granted" && perm !== "unsupported" && <button onClick={onRequestPermission} style={{ padding: "9px 14px", borderRadius: "8px", border: `1px solid ${T.accent}`, background: T.accentTint, color: T.accent, fontWeight: 800, fontSize: "13px" }}>Pedir permissão</button>}
        {perm === "denied" && isNative && <button onClick={onOpenSettings} style={{ padding: "9px 14px", borderRadius: "8px", border: `1px solid ${T.accent}`, background: T.accent, color: T.onAccent, fontWeight: 800, fontSize: "13px" }}>Abrir Ajustes →</button>}
        <button onClick={onTest} disabled={perm !== "granted"} style={{ padding: "9px 14px", borderRadius: "8px", border: `1px solid ${perm === "granted" ? T.accent : T.borderSubtle}`, background: perm === "granted" ? T.accentTint : T.bgPanel, color: perm === "granted" ? T.accent : T.textFaint, fontWeight: 700, fontSize: "13px" }}>Testar notificação</button>
        <button onClick={onTestScheduled} disabled={perm !== "granted"} style={{ padding: "9px 14px", borderRadius: "8px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: perm === "granted" ? T.textSecondary : T.textFaint, fontWeight: 700, fontSize: "13px" }}>Testar agendada (30s)</button>
        <button onClick={onDiag} style={{ padding: "9px 14px", borderRadius: "8px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 700, fontSize: "13px" }}>Diagnóstico</button>
        {msg && <span style={{ fontSize: "12px", color: T.textMuted, flex: 1, minWidth: "180px", lineHeight: 1.4 }}>{msg}</span>}
      </div>

      {/* FASE 6 (fix 4): PUSH DO SERVIDOR (APNs) — unificado nesta central */}
      {isNative && (
        <div style={{ marginTop: "14px", paddingTop: "12px", borderTop: `1px solid ${T.borderFaint}` }}>
          <div style={{ fontSize: "11px", fontWeight: 800, letterSpacing: "0.05em", color: T.textSecondary }}>PUSH DO SERVIDOR (app fechado)</div>
          <div style={{ fontSize: "12px", color: T.textMuted, marginTop: "5px", lineHeight: 1.5, maxWidth: "480px" }}>
            Avisos das ações do Operador no servidor chegam por push (APNs) mesmo com o app fechado. Exige conta e a permissão acima concedida.
          </div>
          {!logged && <div style={{ marginTop: "9px", fontSize: "12px", color: T.textFaint }}>Entre na sua conta para ativar o push deste aparelho.</div>}
          {logged && (
            <div style={{ display: "flex", alignItems: "center", gap: "10px", marginTop: "10px", flexWrap: "wrap" }}>
              <button onClick={onAtivarPush} disabled={pushBusy || perm !== "granted"} style={{ padding: "9px 14px", borderRadius: "8px", border: `1px solid ${perm === "granted" ? T.accent : T.borderSubtle}`, background: perm === "granted" ? T.accentTint : T.bgPanel, color: perm === "granted" ? T.accent : T.textFaint, fontWeight: 800, fontSize: "13px", opacity: pushBusy ? 0.6 : 1 }}>Ativar push neste aparelho</button>
              <button onClick={onTestarPush} disabled={pushBusy} style={{ padding: "9px 14px", borderRadius: "8px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 700, fontSize: "13px", opacity: pushBusy ? 0.6 : 1 }}>Testar push</button>
              {pushMsg && <span style={{ fontSize: "12px", color: T.textMuted, flex: 1, minWidth: "180px", lineHeight: 1.4 }}>{pushMsg}</span>}
            </div>
          )}
        </div>
      )}

      {logged && <PushInfoWidget refreshKey={pushRev} />}

      {/* 260824-kc2: O QUE o push do servidor pode avisar. Bloco PRÓPRIO,
          separado do de classes locais lá em cima, porque o mestre é outro
          (token registrado, não `nf.enabled`).

          Renderiza sob `logged`, não sob `isNative`: a preferência é da CONTA
          e pode ser entregue no iPhone da MESMA conta, então o web logado
          precisa dos mesmos interruptores. Os botões "Ativar push neste
          aparelho"/"Testar push" continuam sob `isNative` acima — aqueles sim
          são do aparelho. Não logado, a linha que já existe naquele bloco
          cobre o estado; duplicá-la aqui seria ruído. */}
      {logged && (
        <div style={{ marginTop: "14px", paddingTop: "12px", borderTop: `1px solid ${T.borderFaint}` }}>
          <div style={{ fontSize: "11px", fontWeight: 800, letterSpacing: "0.05em", color: T.textSecondary }}>O QUE O SERVIDOR AVISA</div>
          {/* Estado explicado sem chamada de rede nova (princípio 4: não
              afirmar o que não se sabe). Os controles seguem operáveis —
              configurar antes de ativar o push é legítimo. */}
          <div style={{ fontSize: "12px", color: T.textMuted, marginTop: "5px", lineHeight: 1.5, maxWidth: "480px" }}>
            A escolha vale para a sua conta, em qualquer aparelho. Enquanto nenhum aparelho tiver o push ativo, nada é enviado — dá para escolher agora e ativar depois.
          </div>
          <div style={{ marginTop: "4px" }}>
            {rowPushClasse("radar", "Radar",
              "A prévia do dia, antes da abertura: os ativos de maior confluência na varredura. Leitura de estudo, não ordem.")}
            {rowPushClasse("execucao", "Execução",
              "Ordem executada ou cancelada pelo Operador no servidor — sempre simulada.")}
            {rowPushClasse("protecao", "Proteção",
              "Stop ou alvo acionado numa posição sua, inclusive de opção — sempre simulada.")}
            {isNative && ctx.diaNaBolsa && ctx.diaNaBolsa.payload && ctx.diaNaBolsa.payload.fechamento && (
              /* Fase 51 (D-13): grava só pela rota de convite, nunca por putConfig({notif}) */
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "12px", padding: "10px 0" }}>
                <div style={{ fontSize: "13px", fontWeight: 600 }}>{diaNaBolsaTxt("estudo", "config_rotulo")}</div>
                <Toggle on={!!ctx.diaNaBolsa.payload.fechamento.ligado} onClick={async () => { try { await store.decidirFechamento(!ctx.diaNaBolsa.payload.fechamento.ligado); await ctx.recarregarDiaNaBolsa(); } catch { /* o toggle volta ao estado do servidor */ } }} label={diaNaBolsaTxt("estudo", "config_rotulo")} />
              </div>
            )}
          </div>
        </div>
      )}

      {diag && (
        <div style={{ marginTop: "12px", padding: "12px 13px", borderRadius: "10px", background: T.bgBase, border: `1px solid ${diag.veredito.ok ? T.borderSubtle : T.negative}` }}>
          <div style={{ fontSize: "11px", fontWeight: 800, letterSpacing: "0.05em", color: diag.veredito.ok ? T.positive : T.negative }}>DIAGNÓSTICO DO SISTEMA</div>
          <div style={{ fontFamily: MONO, fontSize: "12px", color: T.textSecondary, marginTop: "8px", lineHeight: 1.7 }}>
            <div>plugin nativo carregado: <b style={{ color: diag.raw.pluginLoaded ? T.positive : T.negative }}>{String(diag.raw.pluginLoaded)}</b></div>
            <div>permissão do sistema: <b style={{ color: diag.raw.permission === "granted" ? T.positive : T.negative }}>{String(diag.raw.permission)}</b></div>
            <div>agendamentos pendentes no iOS: <b>{diag.raw.pendingCount != null ? diag.raw.pendingCount : "n/d (build antigo)"}</b></div>
            {diag.raw.error && <div>erro: {diag.raw.error}</div>}
          </div>
          <div style={{ fontSize: "12px", color: diag.veredito.ok ? T.textMuted : T.negative, marginTop: "9px", lineHeight: 1.55 }}>{diag.veredito.texto}</div>
        </div>
      )}

      <div style={{ fontSize: "11px", color: T.textFaint, marginTop: "11px", lineHeight: 1.5 }}>
        Notificações <b>locais</b> são disparadas pelo próprio app (stop/alvo/variação com o app aberto ou em segundo plano); o <b>push do servidor</b> cobre as ações do Operador com o app fechado. Para validar um banner de teste no iOS, coloque o app em segundo plano após tocar em testar.
      </div>
    </div>
  );
}

// FASE 2: rótulos/ajuda dos prompts conhecidos. Chaves extras (adicionadas no
// futuro) aparecem com o próprio nome — a interface não precisa mudar.
const PROMPT_META = {
  carteiraStopAlvo: {
    label: "Prompt — Stop/alvo · Modo Estudo (professor)",
    hint: "Usado no popup de stop/alvo quando o app está no Modo Estudo. Mantenha o enquadramento educacional: sugestão por perfil, nunca recomendação de compra ou venda.",
  },
  // FASE 8B (N4): cada modo tem o seu prompt — edite os dois separadamente.
  carteiraStopAlvoOperador: {
    label: "Prompt — Stop/alvo · Modo Operador (mesa)",
    hint: `Usado no popup de stop/alvo quando o app está no Modo Operador. Voz de mesa: stop na invalidação técnica, R:R mínimo de ${RR_MIN_TXT}:1, execução sempre do usuário. O guardrail de mesa é aplicado por cima automaticamente.`,
  },
};

// FASE 8B (R2) — INSTRUÇÕES DO AGENTE por skill/modo, selecionáveis pelo NOME.
// "skill" = professor (Modo Estudo, seção original); "skillOperador" = mesa.
// A skill do modo ATIVO é usada automaticamente nas análises; aqui o usuário
// escolhe pelo nome qual editar (abre na do modo em uso).
function SkillSection({ ctx, sectionTitle }) {
  const { data, A } = ctx;
  const modoAtivo = ctx.operador ? "operador" : "estudo"; // FIX-C21: lê a fonte única
  const [alvo, setAlvo] = useState(modoAtivo);   // estudo | operador
  const sk = alvo === "operador" ? (data.skillOperador || { name: "Mesa B3 - Operador v1", text: "" }) : (data.skill || { name: "", text: "" });
  const emUso = alvo === modoAtivo;
  return (
    <div style={{ marginTop: "14px", ...card, padding: `17px ${CARD_PAD_X}px` }}>
      <div style={sectionTitle}>INSTRUÇÕES DO AGENTE (SKILLS)</div>
      <p style={{ margin: "6px 0 12px", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "580px" }}>
        Cada modo de trabalho tem a SUA instrução, selecionada pelo nome abaixo. A análise usa automaticamente a skill do modo ativo.
      </p>
      <label style={{ display: "block", marginBottom: "12px" }}>
        <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Skill (pelo nome)</span>
        <select value={alvo} onChange={(e) => setAlvo(e.target.value)} style={{ ...field, fontFamily: MONO }}>
          <option value="estudo">{(data.skill && data.skill.name) || "Mesa B3 - Educacional v1"} · Estudo</option>
          <option value="operador">{(data.skillOperador && data.skillOperador.name) || "Mesa B3 - Operador v1"} · Operador</option>
        </select>
      </label>
      <div style={{ display: "inline-flex", alignItems: "center", gap: "6px", padding: "4px 10px", borderRadius: "999px", background: emUso ? T.accentTint : T.bgBase, border: `1px solid ${emUso ? T.accent : T.borderSubtle}`, color: emUso ? T.accent : T.textFaint, fontSize: "11px", fontWeight: 800, marginBottom: "12px" }}>
        {emUso ? "EM USO no modo atual" : "usada só no modo " + (alvo === "operador" ? "Operador" : "Estudo")}
      </div>
      <label style={{ display: "block", marginBottom: "14px" }}>
        <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Nome do skill</span>
        <input type="text" value={sk.name || ""} onChange={(e) => A.editSkill({ name: e.target.value }, alvo)} style={{ ...field, fontFamily: MONO }} />
      </label>
      <label style={{ display: "block" }}>
        <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Instruções</span>
        <textarea value={sk.text || ""} onChange={(e) => A.editSkill({ text: e.target.value }, alvo)} rows={12} style={{ width: "100%", padding: "12px 13px", background: T.bgBase, border: `1px solid ${T.borderSubtle}`, borderRadius: "8px", color: T.textBright, fontFamily: MONO, fontSize: "13px", lineHeight: 1.6 }} />
      </label>
      <div style={{ display: "flex", gap: "8px", marginTop: "13px" }}>
        <button onClick={() => A.saveSkill(alvo)} style={{ padding: "10px 18px", borderRadius: "8px", border: `1px solid ${T.accent}`, background: T.accent, color: T.onAccent, fontWeight: 800, fontSize: "13px" }}>Salvar</button>
        <button onClick={() => A.restoreSkill(alvo)} style={{ padding: "10px 16px", borderRadius: "8px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 600, fontSize: "13px" }}>Restaurar padrão</button>
      </div>
    </div>
  );
}

function PromptsSection({ ctx }) {
  const { data, A } = ctx;
  const sectionTitle = { fontSize: "13px", fontWeight: 800, letterSpacing: "0.04em", color: T.accent };
  const prompts = (data && data.llmPrompts) || {};
  const known = Object.keys(PROMPT_META);
  const extra = Object.keys(prompts).filter((k) => !known.includes(k));
  const keys = [...known, ...extra];
  return (
    <div style={{ marginTop: "14px", ...card, padding: `17px ${CARD_PAD_X}px` }}>
      <div style={sectionTitle}>CONFIG DE LLMs E PROMPTS</div>
      <p style={{ margin: "6px 0 16px", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "580px" }}>Prompts que guiam as funções de IA da solução. Edite com cuidado — mantenha sempre o enquadramento educacional (sugestão por perfil, nunca recomendação de compra ou venda).</p>
      {keys.map((key) => {
        const meta = PROMPT_META[key] || { label: key, hint: "" };
        const value = typeof prompts[key] === "string" ? prompts[key] : "";
        return (
          <div key={key} style={{ marginBottom: "18px" }}>
            <label style={{ display: "block" }}>
              <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px", fontWeight: 600 }}>{meta.label}</span>
              <textarea value={value} onChange={(e) => A.editPrompt(key, e.target.value)} rows={11} style={{ width: "100%", padding: "12px 13px", background: T.bgBase, border: `1px solid ${T.borderSubtle}`, borderRadius: "8px", color: T.textBright, fontFamily: MONO, fontSize: "13px", lineHeight: 1.6 }} />
            </label>
            {meta.hint && <div style={{ fontSize: "11px", color: T.textFaint, marginTop: "6px", lineHeight: 1.5 }}>{meta.hint}</div>}
            <div style={{ display: "flex", gap: "8px", marginTop: "11px" }}>
              <button onClick={() => A.savePrompt(key)} style={{ padding: "10px 18px", borderRadius: "8px", border: `1px solid ${T.accent}`, background: T.accent, color: T.onAccent, fontWeight: 800, fontSize: "13px" }}>Salvar</button>
              <button onClick={() => A.restorePrompt(key)} style={{ padding: "10px 16px", borderRadius: "8px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 600, fontSize: "13px" }}>Restaurar default</button>
            </div>
          </div>
        );
      })}
    </div>
  );
}

// F10-20260809 — BÓRIS: voz, presença do FAB e o único aviso espontâneo do
// app, todos aqui porque é aqui que "Configurações de IA" já vive. Decisão
// tomada com o Alex sobre as três colisões desta tela:
//   1. O prompt/modelo que o Boris usa para CONVERSAR é o MESMO configurado
//      acima em "Modelo de IA do agente" (assistente.py chama llm._call_llm
//      com esse config) — não duplica campo nenhum. As REGRAS de conduta do
//      Boris (vocabulário por modo, limites do que ele pode afirmar,
//      disclaimer) são fixas por desenho em skill_ref.py: cache de prompt
//      (10% do preço) e enquadramento educacional/regulatório não são um
//      texto livre editável por usuário — texto solto ali é risco de
//      compliance, não um campo de config.
//   2. O aviso espontâneo NÃO é um canal novo — é o MESMO `notif.gatilho`
//      que já existe em Perfil → Notificações ("Condição de estudo
//      atingida"). Continua valendo "só um canal proativo" (o resumo do
//      audit de 2026-08-08); isto é um SEGUNDO PONTO DE ACESSO ao mesmo
//      interruptor, não um segundo canal.
//   3. FAB visível por padrão nos DOIS modos — preserva a Fase 1 de hoje
//      (facd836); o interruptor é pra quem quiser esconder, não reversão.
function BorisConfigSection({ ctx, sectionTitle }) {
  const { data, A } = ctx;
  const c = data.config || {};
  const nf = c.notif || {};
  const vozAtiva = c.vozAtiva !== false;   // default LIGADO
  const fabVisivel = c.fabVisivel !== false; // default LIGADO nos dois modos
  const [vozes, setVozes] = useState([]);
  useEffect(() => {
    let vivo = true;
    listarVozes().then((vs) => { if (vivo) setVozes(vs); }).catch(() => {});
    return () => { vivo = false; };
  }, []);
  const row = (label, desc, child) => (
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "12px", padding: "11px 0", borderTop: `1px solid ${T.borderFaint}` }}>
      <div style={{ minWidth: 0 }}>
        <div style={{ fontSize: "13px", fontWeight: 600 }}>{label}</div>
        <div style={{ fontSize: "12px", color: T.textFaint, lineHeight: 1.4, maxWidth: "420px" }}>{desc}</div>
      </div>
      {child}
    </div>
  );
  return (
    <div style={{ marginTop: "14px", ...card, padding: `17px ${CARD_PAD_X}px` }}>
      <div style={sectionTitle}>BÓRIS — VOZ, PRESENÇA E AVISOS</div>
      <p style={{ margin: "6px 0 4px", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "580px" }}>
        O Boris conversa com o modelo configurado acima, em "Modelo de IA do agente" — não há um segundo modelo só dele.
        As regras de conduta (vocabulário por modo, o que ele pode e não pode afirmar) são fixas, para manter o
        enquadramento educacional em qualquer conta.
      </p>

      {row("Falar as respostas", "Lê em voz alta cada resposta do chat.",
        <Toggle on={vozAtiva} onClick={() => A.saveConfig({ vozAtiva: !vozAtiva })} label="Falar as respostas" />)}

      {vozAtiva && (
        vozes.length > 0 ? (
          <div style={{ padding: "11px 0", borderTop: `1px solid ${T.borderFaint}` }}>
            <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Voz</span>
            <select value={c.vozId || ""} onChange={(e) => A.saveConfig({ vozId: e.target.value })} style={field}>
              <option value="">Padrão do sistema</option>
              {vozes.map((v) => <option key={v.id} value={v.id}>{v.nome}</option>)}
            </select>
          </div>
        ) : (
          <div style={{ padding: "11px 0", borderTop: `1px solid ${T.borderFaint}`, fontSize: "12px", color: T.textFaint, lineHeight: 1.4 }}>
            Nenhuma voz em português encontrada neste aparelho — o Boris usa a voz padrão do sistema.
          </div>
        )
      )}

      {row("Assistente na tela", "O Boris flutuante (FAB), disponível em qualquer aba, nos dois modos de trabalho.",
        <Toggle on={fabVisivel} onClick={() => A.saveConfig({ fabVisivel: !fabVisivel })} label="Mostrar o Boris na tela" />)}

      {row("Avisos espontâneos", nf.enabled
        ? "Quando uma condição de estudo que você acompanha é atingida — o mesmo aviso de Perfil → Notificações."
        : "Exige notificações ativas — ligue em Perfil → Notificações antes de usar este interruptor.",
        <Toggle on={!!(nf.enabled && nf.gatilho === true)} onClick={() => nf.enabled && A.setNotif({ gatilho: !(nf.gatilho === true) })} label="Avisar sobre condições atingidas" />)}
    </div>
  );
}

// qa/32 — CONFIGURAÇÕES DE IA: modelo/provedor do agente + skills por modo +
// prompts, que antes viviam espalhados dentro de "Conta & preferências"
// (monólito de 7 seções). Reorganizado a pedido do Alex.
// 25-06 (Fase 5 do 25-CONTEXT) — PLANO DA CONTA. Sub-tela do Perfil, no molde
// de AiConfigScreen. Compõe o que já existe e não inventa nada: `plan` vem de
// `/api/auth/me` (já no `authUser`), e os DOIS limites vêm das rotas de cota,
// que desde o 25-04 publicam o número EFETIVO do plano — a mesma fonte que o
// gate aplica, então a tela não pode divergir do que barra.
//
// O que esta tela deliberadamente NÃO tem: CTA de upgrade (não existe
// loja/IAP — ADR-010, decisão 4), tabela comparativa Free x Pro, contagem
// regressiva ("só resta 1!") e qualquer cor de P&L.
//
// Custo reconhecido: são 2 chamadas de rede ao abrir. Não é grátis, e é por
// isso que elas acontecem AQUI (tela aberta de propósito, raríssimo) e não no
// boot nem num badge global.
function PlanoLinha({ texto, quota, count, indisponivel }) {
  // Mesma semântica de 3 estados do `QuotaSeg`, um nível acima: `undefined`
  // (carregando) omite a linha inteira — sem flash de travessão; `null`
  // (falhou) diz o MOTIVO em vez de mostrar número estimado (princípio 4 do
  // CLAUDE.md); `limit == null` (plano sem teto) omite, porque o app nunca
  // escreve a palavra que significa "sem teto" (D-03 da Fase 13).
  if (quota === undefined) return null;
  if (quota === null) return <div style={{ fontSize: "12px", color: T.textFaint, lineHeight: 1.5, marginTop: "8px" }}>{indisponivel}</div>;
  if (quota.limit == null) return null;
  return (
    <div style={{ fontSize: "13px", color: T.textSecondary, lineHeight: 1.6, marginTop: "8px" }}>
      {texto}<QuotaSeg quota={quota} count={count} prefix=" " suffix="" />
    </div>
  );
}

function PlanoScreen({ ctx }) {
  const { cp } = ctx;
  const planId = (ctx.authUser && ctx.authUser.plan) || null;
  const [aiq, setAiq] = useState(undefined);
  const [wlq, setWlq] = useState(undefined);
  useEffect(() => {
    let vivo = true;
    // Catches SEPARADOS: a falha de um não pode apagar o outro (mesmo cuidado
    // de AtividadeIAScreen — o limite da watchlist tem de aparecer mesmo se a
    // cota de análises não responder).
    store.aiQuota().then((r) => { if (vivo) setAiq(r); }).catch(() => { if (vivo) setAiq(null); });
    store.watchlistQuota().then((r) => { if (vivo) setWlq(r); }).catch(() => { if (vivo) setWlq(null); });
    return () => { vivo = false; };
  }, []);
  // `{ limit }` adapta os dois formatos ({monthUsed,monthLimit} e
  // {count,limit,planId}) ao contrato único que o QuotaSeg espera — a lógica
  // de cor/omissão continua morando nele, não aqui.
  const aiQuotaObj = aiq === undefined ? undefined : (aiq === null ? null : { limit: aiq.monthLimit });
  const aiCount = (aiq && typeof aiq.monthUsed === "number") ? aiq.monthUsed : null;
  const wlQuotaObj = wlq === undefined ? undefined : (wlq === null ? null : { limit: wlq.limit });
  const wlCount = (wlq && typeof wlq.count === "number") ? wlq.count : null;
  return (
    <div>
      <h1 style={{ margin: "0 0 6px", fontSize: "22px", fontWeight: 700, fontFamily: DISPLAY }}>{cp.planoTituloTela}</h1>
      <p style={{ margin: "0 0 18px", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "560px" }}>{cp.planoDescricao}</p>
      <div style={{ ...card, padding: `17px ${CARD_PAD_X}px` }}>
        <div style={{ fontSize: "11px", fontWeight: 800, letterSpacing: "0.05em", color: T.textSecondary, textTransform: "uppercase" }}>{cp.planoRotulo}</div>
        <div style={{ fontFamily: MONO, fontSize: "18px", fontWeight: 800, color: T.accent, marginTop: "5px" }}>{cp.planoNome(planId)}</div>
        <PlanoLinha texto={cp.planoEntitlementAnalises(aiQuotaObj && aiQuotaObj.limit)} quota={aiQuotaObj} count={aiCount} indisponivel={cp.planoLimiteIndisponivel} />
        <PlanoLinha texto={cp.planoEntitlementWatchlist(wlQuotaObj && wlQuotaObj.limit)} quota={wlQuotaObj} count={wlCount} indisponivel={cp.planoLimiteIndisponivel} />
      </div>
    </div>
  );
}

function AiConfigScreen({ ctx }) {
  const { data, A, test } = ctx;
  const c = data.config;
  // qa/49 (pedido do Alex): catálogo de modelos (fonte única no servidor) → a UI
  // vira uma listbox por provedor + os parâmetros que CADA modelo aceita (temp,
  // teto de saída), com defaults editáveis e armazenados. Fallback p/ texto livre
  // se o catálogo não carregar (offline / servidor não configurado).
  const [catalogo, setCatalogo] = useState(null);
  useEffect(() => {
    let vivo = true;
    // guarda: se o store não expõe aiModels (build antigo), cai no fallback de
    // texto livre em vez de derrubar a tela ("aiModels is not a function").
    if (typeof store.aiModels === "function") {
      store.aiModels().then((r) => { if (vivo) setCatalogo(r); }).catch(() => {});
    }
    return () => { vivo = false; };
  }, []);
  const modelos = (catalogo && catalogo.catalog && catalogo.catalog[c.provider]) || [];
  const specAtual = modelos.find((m) => m.id === c.model) || null;
  const modeloCustom = !!c.model && !specAtual && modelos.length > 0;
  const aceitaTemp = specAtual ? specAtual.temperature : true; // custom/desconhecido: permissivo
  const tempDefault = (catalogo && catalogo.temperatureDefault != null) ? catalogo.temperatureDefault : 0.2;
  const tetoDefault = specAtual ? specAtual.maxTokens : "";
  const tetoCap = specAtual ? specAtual.maxTokensCap : undefined;   // #3: teto máximo por modelo
  const tempMaxUI = specAtual ? specAtual.tempMax : 2;              // #2: Anthropic só até 1.0
  const sectionTitle = { fontSize: "13px", fontWeight: 800, letterSpacing: "0.04em", color: T.accent };
  const seg = (on) => ({ flex: 1, padding: "10px", borderRadius: "8px", fontWeight: 600, fontSize: "13px", border: `1px solid ${on ? T.accent : T.borderSubtle}`, background: on ? T.accentTint : T.bgPanel, color: on ? T.accent : T.textMuted });
  const testColor = test.status === "ok" ? T.positive : test.status === "error" ? T.negative : T.accent;
  const testBg = test.status === "ok" ? T.positiveTint10 : test.status === "error" ? T.negativeTint10 : T.accentTint10;
  // qa/48: recomenda o modelo rápido/barato primeiro. Modelos que "raciocinam"
  // (sonnet-5/opus…) são mais lentos e caros por análise — bom p/ profundidade,
  // não p/ uso corriqueiro. Nomes atualizados p/ a linha atual.
  const suggest = { anthropic: "Recomendado: claude-haiku-4-5 (rápido/barato) · claude-sonnet-5 (raciocina, +caro)", openai: "Recomendado: gpt-4o-mini (barato) · gpt-4o", google: "Recomendado: gemini-2.5-flash (barato) · gemini-2.5-pro", local: "Ex.: llama-3.1-70b · qwen2.5-72b" }[c.provider];
  return (
    <div>
      <h1 style={{ margin: "0 0 6px", fontSize: "22px", fontWeight: 700, fontFamily: DISPLAY }}>IA & Boris</h1>
      <p style={{ margin: "0 0 18px", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "560px" }}>
        Modelo/provedor do agente, instruções (skills) por modo, prompts, e o Boris — voz, presença na tela e avisos.
      </p>

      {/* A) Modelo de IA */}
      <div style={{ ...card, padding: `17px ${CARD_PAD_X}px` }}>
        <div style={sectionTitle}>MODELO DE IA DO AGENTE</div>
        <p style={{ margin: "6px 0 16px", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "560px" }}>Provedor e modelo usados para gerar as análises. A chave nunca é exibida depois de salva e fica apenas {isNative ? "neste aparelho" : "no servidor"}.</p>

        <label style={{ display: "block", marginBottom: "14px" }}>
          <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Provedor</span>
          <select value={c.provider} onChange={(e) => { const p = e.target.value; const lst = (catalogo && catalogo.catalog && catalogo.catalog[p]) || []; A.saveConfig({ provider: p, model: lst[0] ? lst[0].id : "" }); }} style={field}>
            <option value="anthropic">Anthropic</option>
            <option value="openai">OpenAI</option>
            <option value="google">Google</option>
            <option value="local">Compatível / Local</option>
          </select>
        </label>

        <label style={{ display: "block", marginBottom: "14px" }}>
          <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Modelo</span>
          {modelos.length > 0 ? (
            <>
              <select
                value={modeloCustom ? "__custom__" : (c.model || "")}
                onChange={(e) => { const v = e.target.value; if (v === "__custom__") { A.saveConfig({ model: "" }); return; } A.saveConfig({ model: v, maxTokens: null, temperature: null }); }}
                style={field}
              >
                {(!c.model || modeloCustom) && <option value="">Escolha um modelo…</option>}
                {modelos.map((m) => <option key={m.id} value={m.id}>{m.label} — {m.tier}</option>)}
                <option value="__custom__">Personalizado (digitar)…</option>
              </select>
              {(modeloCustom || !c.model) && (
                <input type="text" value={c.model} onChange={(e) => A.editConfig({ model: e.target.value })} onBlur={(e) => A.saveConfig({ model: e.target.value })} placeholder="nome-do-modelo" style={{ ...field, fontFamily: MONO, marginTop: "8px" }} />
              )}
              <span style={{ display: "block", fontSize: "11px", color: T.textFaint, marginTop: "5px", lineHeight: 1.4 }}>{modeloCustom ? suggest : "A lista traz os modelos testados. Ao escolher, os parâmetros abaixo já vêm com o default seguro do modelo."}</span>
            </>
          ) : (
            <>
              <input type="text" value={c.model} onChange={(e) => A.editConfig({ model: e.target.value })} onBlur={(e) => A.saveConfig({ model: e.target.value })} placeholder="nome-do-modelo" style={{ ...field, fontFamily: MONO }} />
              <span style={{ display: "block", fontSize: "11px", color: T.textFaint, marginTop: "5px", fontFamily: MONO }}>{suggest}</span>
            </>
          )}
        </label>

        {/* qa/49: parâmetros que ESTE modelo aceita — defaults do catálogo, editáveis e armazenados. */}
        {!!c.model && (
          <div style={{ display: "flex", gap: "10px", marginBottom: "14px", flexWrap: "wrap" }}>
            <label style={{ flex: 1, minWidth: "140px" }}>
              <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Teto de saída (max tokens)</span>
              <input type="number" min="256" step="256" max={tetoCap || undefined}
                value={c.maxTokens != null ? c.maxTokens : (tetoDefault || "")}
                onChange={(e) => A.editConfig({ maxTokens: e.target.value === "" ? null : Number(e.target.value) })}
                onBlur={(e) => A.saveConfig({ maxTokens: e.target.value === "" ? null : Number(e.target.value) })}
                placeholder={String(tetoDefault || "")} style={{ ...field, fontFamily: MONO }} />
              {specAtual && specAtual.thinking && <span style={{ display: "block", fontSize: "11px", color: T.textFaint, marginTop: "4px", lineHeight: 1.35 }}>Modelo raciocina — precisa de folga; o servidor não deixa abaixo do mínimo seguro.</span>}
              {tetoCap ? <span style={{ display: "block", fontSize: "11px", color: T.textFaint, marginTop: "4px" }}>máx. {tetoCap}</span> : null}
            </label>
            <label style={{ flex: 1, minWidth: "140px" }}>
              <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Temperatura</span>
              {aceitaTemp ? (
                <input type="number" min="0" max={tempMaxUI} step="0.1"
                  value={c.temperature != null ? c.temperature : tempDefault}
                  onChange={(e) => A.editConfig({ temperature: e.target.value === "" ? null : Number(e.target.value) })}
                  onBlur={(e) => A.saveConfig({ temperature: e.target.value === "" ? null : Number(e.target.value) })}
                  style={{ ...field, fontFamily: MONO }} />
              ) : (
                <div style={{ ...field, color: T.textFaint, fontSize: "12px", lineHeight: 1.35, background: T.bgBase, height: "auto" }}>
                  Este modelo raciocina — usa a temperatura padrão (o parâmetro não é aceito na API).
                </div>
              )}
            </label>
          </div>
        )}

        <div style={{ marginBottom: "14px" }}>
          <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Origem da chave</span>
          <div style={{ display: "flex", gap: "8px" }}>
            <button onClick={() => A.saveConfig({ keySource: "env" })} aria-pressed={c.keySource === "env"} style={seg(c.keySource === "env")}>Variável de ambiente</button>
            <button onClick={() => A.saveConfig({ keySource: "manual" })} aria-pressed={c.keySource === "manual"} style={seg(c.keySource === "manual")}>Digitar aqui</button>
          </div>
        </div>

        {c.keySource === "env" && (
          <div style={{ background: T.bgBase, border: `1px solid ${T.borderSubtle}`, borderRadius: "8px", padding: "12px 13px", marginBottom: "14px", fontSize: "13px", color: T.textSecondary, lineHeight: 1.5 }}>
            Lendo a chave da variável <span style={{ fontFamily: MONO, color: T.accent }}>{c.envVar}</span> (ou <span style={{ fontFamily: MONO, color: T.accent }}>B3_AGENTE_API_KEY</span>) no servidor. O valor nunca é exibido.
          </div>
        )}
        {c.keySource === "manual" && c.keyStored && (
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", background: T.bgBase, border: `1px solid ${T.borderSubtle}`, borderRadius: "8px", padding: "11px 13px", marginBottom: "14px" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "9px" }}>
              <span style={{ fontFamily: MONO, letterSpacing: "2px", color: T.textMuted }}>••••••••••••</span>
              <span style={{ fontSize: "11px", color: T.positive, fontWeight: 700, display: "inline-flex", alignItems: "center", gap: "5px" }}><NavIcon id="checado" size={13} color="currentColor" />chave configurada <span style={{ color: T.textFaint, fontWeight: 500 }}>{isNative ? "(neste aparelho)" : "(no servidor)"}</span></span>
            </div>
            <button onClick={A.clearKey} style={{ padding: "7px 12px", borderRadius: "7px", border: `1px solid ${T.borderSubtle}`, background: "transparent", color: T.textSecondary, fontSize: "12px", fontWeight: 600 }}>Substituir</button>
          </div>
        )}
        {c.keySource === "manual" && !c.keyStored && (
          <div style={{ display: "flex", gap: "8px", marginBottom: "14px" }}>
            <input type="password" value={ctx.keyDraft} onChange={(e) => ctx.setKeyDraft(e.target.value)} placeholder="cole a chave de API" aria-label="Chave de API" style={{ ...field, flex: 1, fontFamily: MONO }} />
            <button onClick={A.saveKey} style={{ padding: "10px 15px", borderRadius: "8px", border: `1px solid ${T.accent}`, background: T.accentTint, color: T.accent, fontWeight: 700, fontSize: "13px" }}>Salvar chave</button>
          </div>
        )}

        {c.provider === "local" && (
          <label style={{ display: "block", marginBottom: "14px" }}>
            <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Base URL</span>
            <input type="text" value={c.baseUrl} onChange={(e) => A.editConfig({ baseUrl: e.target.value })} onBlur={(e) => A.saveConfig({ baseUrl: e.target.value })} placeholder="http://localhost:11434/v1" style={{ ...field, fontFamily: MONO }} />
          </label>
        )}

        <div style={{ display: "flex", alignItems: "center", gap: "12px", flexWrap: "wrap" }}>
          <button onClick={A.test} disabled={test.status === "testing"} style={{ padding: "10px 16px", borderRadius: "8px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textPrimary, fontWeight: 600, fontSize: "13px", display: "flex", alignItems: "center", gap: "8px" }}>
            {test.status === "testing" && <Spinner size={13} />} {test.status === "testing" ? "Testando…" : "Testar conexão"}
          </button>
          {(test.status === "ok" || test.status === "error") && (
            <div style={{ display: "flex", alignItems: "center", gap: "8px", padding: "8px 12px", borderRadius: "8px", background: testBg, border: `1px solid ${testColor}` }}>
              <span style={{ width: "8px", height: "8px", borderRadius: "50%", background: testColor }} />
              <span style={{ fontSize: "13px", color: testColor, whiteSpace: "pre-wrap", lineHeight: 1.45 }}>{test.msg}</span>
            </div>
          )}
        </div>
      </div>

      {/* B) Skill — FASE 8B (R2): UMA instrução do agente POR SKILL/MODO,
          selecionada PELO NOME. O seletor abre por padrão na skill do modo
          ativo; a análise usa automaticamente a skill do modo em uso. */}
      <SkillSection ctx={ctx} sectionTitle={sectionTitle} />

      {/* C) Config de LLMs e Prompts (FASE 2) */}
      <PromptsSection ctx={ctx} />

      {/* D) Boris — voz, presença do FAB, aviso espontâneo (F10-20260809) */}
      <BorisConfigSection ctx={ctx} sectionTitle={sectionTitle} />
    </div>
  );
}

// qa/32 — NOTIFICAÇÕES: área dedicada (antes era só mais uma seção dentro de
// "Conta & preferências"). NotifSection já era autossuficiente — só ganhou
// uma tela própria.
function NotificacoesScreen({ ctx }) {
  return (
    <div>
      <h1 style={{ margin: "0 0 18px", fontSize: "22px", fontWeight: 700, fontFamily: DISPLAY }}>Notificações</h1>
      <NotifSection ctx={ctx} />
    </div>
  );
}

// qa/45 — ATIVIDADE DA IA: custo estimado (R$) acumulado + histórico de cada
// chamada (Radar/Análise/Carteira). Tokens vêm capturados por chamada (qa/42);
// o servidor converte em R$ (estimativa). Esta tela só lê.
function AtividadeIAScreen({ ctx }) {
  const logged = !!ctx.authUser;
  const [ati, setAti] = useState(null);
  const [err, setErr] = useState("");
  // FASE 13 (13-03, CAP-06): "análises deste mês" — mesma semântica de 3
  // valores de wlQuota em App(). Catch SEPARADO do de aiActivity: a falha de
  // um não pode apagar o outro (o contador de análises tem que aparecer
  // mesmo se o custo estimado falhar, e vice-versa).
  const [aiq, setAiq] = useState(undefined);
  const carregar = useCallback(async () => {
    try { setAti(await store.aiActivity()); setErr(""); }
    catch (e) { setErr((e && e.message) || String(e)); }
    try { setAiq(await store.aiQuota()); }
    catch { setAiq(null); }
  }, []);
  useEffect(() => { carregar(); }, [carregar]);
  // `limit: aiq.monthLimit` adapta o formato {monthUsed,monthLimit} de
  // aiQuota() para o contrato {count,limit} que QuotaSeg espera (mesmo campo
  // usado por wlQuota). `showAiQuota` some a linha INTEIRA (não só o
  // fragmento) quando o segmento seria omitido — undefined (ainda
  // carregando) ou limit==null (Pro/anônimo) — evitando um rótulo
  // "análises deste mês:" órfão sem número.
  const aiQuotaObj = aiq === undefined ? undefined : (aiq === null ? null : { limit: aiq.monthLimit });
  const aiCount = (aiq && typeof aiq.monthUsed === "number") ? aiq.monthUsed : null;
  const showAiQuota = aiQuotaObj !== undefined && !(aiQuotaObj && aiQuotaObj.limit == null);
  const brl = (v) => "R$ " + (Number(v || 0)).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const kfmt = (n) => (n >= 1000 ? (n / 1000).toFixed(1).replace(".", ",") + "k" : String(n || 0));
  const t = (ati && ati.total) || {};
  const hoje = (ati && ati.hoje) || {};
  const recentes = (ati && ati.recentes) || [];
  const dataStr = (iso) => { try { const d = new Date(iso); const p = (x) => String(x).padStart(2, "0"); return `${p(d.getDate())}/${p(d.getMonth() + 1)} ${p(d.getHours())}:${p(d.getMinutes())}`; } catch { return ""; } };
  const cellStat = (label, valor, cor) => (
    <div style={{ flex: "1 1 90px", minWidth: "84px" }}>
      <div style={{ fontFamily: MONO, fontSize: "18px", fontWeight: 800, color: cor || T.textPrimary }}>{valor}</div>
      <div style={{ fontSize: "10px", color: T.textFaint, fontWeight: 700, letterSpacing: "0.04em" }}>{label}</div>
    </div>
  );
  return (
    <div>
      <h1 style={{ margin: 0, fontSize: "22px", fontWeight: 700, fontFamily: DISPLAY }}>Atividade da IA</h1>
      <p style={{ margin: "6px 0 0", color: T.textMuted, fontSize: "13px", maxWidth: "600px", lineHeight: 1.5 }}>
        Quanto a IA gastou (estimativa em R$) e o histórico de cada leitura — Radar, Análise e Carteira. O custo real depende do provedor/modelo; aqui é uma estimativa por tokens.
      </p>
      <div style={{ marginTop: "16px", ...card, padding: "14px 16px" }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", marginBottom: "10px" }}>
          <div style={{ fontSize: "11px", fontWeight: 800, color: T.textSecondary, letterSpacing: "0.05em" }}>CUSTO ESTIMADO</div>
          <button onClick={carregar} style={{ background: "transparent", border: "none", color: T.textFaint, fontSize: "11px", fontWeight: 800, padding: "4px" }}>↻ atualizar</button>
        </div>
        {err && <div style={{ color: T.negative, fontSize: "12px" }}>indisponível: {err}</div>}
        {!err && !ati && <div style={{ color: T.textFaint, fontSize: "12px" }}>carregando…</div>}
        {ati && (
          <>
            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
              {cellStat("ACUMULADO", brl(t.custo), T.accent)}
              {cellStat("HOJE", brl(hoje.custo), (hoje.custo || 0) > 0 ? T.textPrimary : T.textFaint)}
              {cellStat("CHAMADAS", kfmt(t.calls), T.textSecondary)}
              {cellStat("TOKENS", kfmt((t.inTok || 0) + (t.outTok || 0)), T.textSecondary)}
            </div>
            <div style={{ fontSize: "10px", color: T.textFaint, lineHeight: 1.5, marginTop: "9px" }}>
              Estimativa por preço de tabela dos modelos × câmbio (US$ 1 ≈ R$ {(ati.usdBrl || 5.4).toFixed(2).replace(".", ",")}). BYOK ou gerenciado. Não é fatura — é referência.
            </div>
          </>
        )}
        {showAiQuota && (
          <div style={{ fontSize: "13px", color: T.textFaint, marginTop: "9px" }}>análises deste mês: <QuotaSeg quota={aiQuotaObj} count={aiCount} /></div>
        )}
      </div>

      {ati && recentes.length > 0 && (
        <div style={{ marginTop: "14px", ...card, padding: "14px 16px" }}>
          <div style={{ fontSize: "11px", fontWeight: 800, color: T.textSecondary, letterSpacing: "0.05em", marginBottom: "8px" }}>HISTÓRICO</div>
          {recentes.map((r, i) => (
            <div key={i} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", padding: "8px 0", borderTop: i ? `1px solid ${T.borderFaint}` : "none" }}>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: "13px", color: T.textPrimary, fontWeight: 700 }}>
                  <span style={{ fontFamily: MONO }}>{r.ticker || "—"}</span>
                  <span style={{ color: T.textFaint, fontWeight: 600 }}> · {r.tipo}</span>
                </div>
                <div style={{ fontSize: "11px", color: T.textFaint, marginTop: "2px" }}>{dataStr(r.at)} · {kfmt((r.inTok || 0) + (r.outTok || 0))} tok · {(r.model || "").replace(/^claude-/, "")}</div>
              </div>
              <div style={{ fontFamily: MONO, fontSize: "13px", fontWeight: 700, color: T.textSecondary, whiteSpace: "nowrap" }}>{brl(r.custo)}</div>
            </div>
          ))}
        </div>
      )}
      {ati && recentes.length === 0 && !err && (
        <div style={{ marginTop: "14px", fontSize: "12px", color: T.textFaint, lineHeight: 1.5 }}>Nenhuma leitura de IA registrada ainda. Use "Aprofundar com IA" no Radar, "Análise" na Watchlist ou "Stop/alvo" na Carteira — cada uma aparece aqui com o custo estimado.</div>
      )}
      <div style={{ marginTop: "14px", fontSize: "11px", color: T.textFaint, lineHeight: 1.5 }}>
        Só chamadas de IA gerenciada e BYOK que retornam uso de tokens entram na conta. A estimativa reinicia o "hoje" à meia-noite; o acumulado é desde o primeiro uso.
      </div>
    </div>
  );
}

// qa/32 (Fase A) — EFICIÊNCIA DA IA: área dedicada, extraída da antiga
// Observabilidade. Quanto das análises (Plano da mesa/N1 + Aprofundar/N2 com
// stop/alvo definidos) bateram o alvo, o stop, ou expiraram a favor/contra em
// 10 pregões — autoavaliação da IA contra o que o ativo realmente fez depois.
// Job do servidor roda 1x/dia; esta tela só lê o resultado (nada calcula aqui).
function EficienciaIAScreen({ ctx }) {
  const logged = !!ctx.authUser;
  const [efic, setEfic] = useState(null);
  const [eficErr, setEficErr] = useState("");
  const [csvSt, setCsvSt] = useState("");
  const loadEficiencia = useCallback(async () => {
    try { setEfic(await store.analysisOutcomesStats()); setEficErr(""); }
    catch (e) { setEficErr((e && e.message) || String(e)); }
  }, []);
  useEffect(() => { if (logged) loadEficiencia(); }, [logged, loadEficiencia]);
  // qa/35 (P2): export CSV — compartilha (iOS share sheet) com fallback de
  // copiar pra área de transferência.
  const exportCsv = async () => {
    setCsvSt("gerando…");
    try {
      const csv = await store.analysisOutcomesCsv();
      if (navigator.share) {
        try { await navigator.share({ title: "Boris+ — eficiência da IA (CSV)", text: csv }); setCsvSt("compartilhado ✓"); return; } catch { /* usuário cancelou — cai pro clipboard */ }
      }
      await navigator.clipboard.writeText(csv);
      setCsvSt("CSV copiado ✓ — cole numa planilha");
    } catch (e) { setCsvSt("falhou: " + ((e && e.message) || String(e))); }
  };
  // qa/35 (P2c): linha de UMA célula de calibração — respeita o n mínimo do
  // servidor ("n insuficiente" em vez de % enganosa; regra do produto).
  const celula = (rotulo, c) => (
    <div key={rotulo} style={{ display: "flex", justifyContent: "space-between", gap: "8px", fontSize: "12px", padding: "4px 0", color: T.textMuted }}>
      <span>{rotulo} <span style={{ color: T.textFaint, fontFamily: MONO }}>n={c.n}</span></span>
      {c.insuficiente
        ? <span style={{ color: T.textFaint }}>n insuficiente (mín. {(efic && efic.minN) || 10})</span>
        : <b style={{ fontFamily: MONO, color: c.taxaAcerto >= 50 ? T.positive : T.negative }}>{c.taxaAcerto}%{c.rMedio != null ? ` · ${c.rMedio >= 0 ? "+" : ""}${c.rMedio}R` : ""}</b>}
    </div>
  );
  if (!logged) {
    return (
      <div>
        <h1 style={{ margin: 0, fontSize: "22px", fontWeight: 700, fontFamily: DISPLAY }}>Eficiência da IA</h1>
        <p style={{ margin: "10px 0 0", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "480px" }}>
          Entre na conta para ver a autoavaliação da IA — quanto das análises com stop/alvo definidos bateram o alvo, o stop, ou expiraram, calculado no servidor.
        </p>
      </div>
    );
  }
  return (
    <div>
      <h1 style={{ margin: 0, fontSize: "22px", fontWeight: 700, fontFamily: DISPLAY }}>Eficiência da IA</h1>
      <p style={{ margin: "6px 0 0", color: T.textMuted, fontSize: "13px", maxWidth: "600px", lineHeight: 1.5 }}>
        Autoavaliação da IA contra o que o ativo realmente fez depois — nada aqui é garantia de resultado futuro.
      </p>
      <div style={{ marginTop: "16px", ...card, padding: "14px 16px" }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", marginBottom: "9px" }}>
          <div style={{ fontSize: "11px", fontWeight: 800, color: T.textSecondary, letterSpacing: "0.05em" }}>EFICIÊNCIA DA IA</div>
          <button onClick={loadEficiencia} style={{ background: "transparent", border: "none", color: T.textFaint, fontSize: "11px", fontWeight: 800, padding: "4px" }}>↻ atualizar</button>
        </div>
        {eficErr && <div style={{ color: T.negative, fontSize: "12px" }}>indisponível: {eficErr}</div>}
        {!eficErr && !efic && <div style={{ color: T.textFaint, fontSize: "12px" }}>carregando…</div>}
        {efic && efic.totalAnalises === 0 && (
          <div style={{ fontSize: "12px", color: T.textFaint, lineHeight: 1.5 }}>Nenhuma análise com plano de stop/alvo definido ainda. Use "Plano da mesa (IA)" no Radar ou "Aprofundar com IA" num ativo — cada uma entra aqui e é conferida 10 pregões depois.</div>
        )}
        {efic && efic.totalAnalises > 0 && (
          <>
            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
              <div style={{ flex: "1 1 90px", minWidth: "80px" }}>
                <div style={{ fontFamily: MONO, fontSize: "18px", fontWeight: 800, color: efic.taxaAcerto == null ? T.textFaint : (efic.taxaAcerto >= 50 ? T.positive : T.negative) }}>{efic.taxaAcerto == null ? "—" : efic.taxaAcerto + "%"}</div>
                <div style={{ fontSize: "10px", color: T.textFaint, fontWeight: 700, letterSpacing: "0.04em" }}>TAXA DE ACERTO</div>
              </div>
              <div style={{ flex: "1 1 90px", minWidth: "80px" }}>
                <div style={{ fontFamily: MONO, fontSize: "18px", fontWeight: 800, color: efic.rMedio == null ? T.textFaint : (efic.rMedio >= 0 ? T.positive : T.negative) }}>{efic.rMedio == null ? "—" : (efic.rMedio >= 0 ? "+" : "") + efic.rMedio + "R"}</div>
                <div style={{ fontSize: "10px", color: T.textFaint, fontWeight: 700, letterSpacing: "0.04em" }}>R MÉDIO / ANÁLISE</div>
              </div>
              <div style={{ flex: "1 1 90px", minWidth: "80px" }}>
                <div style={{ fontFamily: MONO, fontSize: "18px", fontWeight: 800, color: T.textSecondary }}>{efic.avaliadas}</div>
                <div style={{ fontSize: "10px", color: T.textFaint, fontWeight: 700, letterSpacing: "0.04em" }}>AVALIADAS</div>
              </div>
              <div style={{ flex: "1 1 90px", minWidth: "80px" }}>
                <div style={{ fontFamily: MONO, fontSize: "18px", fontWeight: 800, color: T.textSecondary }}>{efic.pendentes}</div>
                <div style={{ fontSize: "10px", color: T.textFaint, fontWeight: 700, letterSpacing: "0.04em" }}>AGUARDANDO PRAZO</div>
              </div>
            </div>
            {efic.porSetup && Object.keys(efic.porSetup).length > 0 && (
              <p style={{ marginTop: "9px", marginBottom: 0, fontSize: "11px", color: T.textMuted, lineHeight: 1.6 }}>
                Por setup:{" "}
                {Object.entries(efic.porSetup).map(([s, v], i, arr) => (
                  <span key={s} style={{ fontFamily: MONO }}>{s} <b>{v.acerto}/{v.total}</b>{i < arr.length - 1 ? " · " : ""}</span>
                ))}
              </p>
            )}
            <p style={{ marginTop: "8px", marginBottom: 0, fontSize: "11px", color: T.textFaint, lineHeight: 1.5 }}>
              Prazo fixo de 10 pregões por análise; conta só quem tinha stop e alvo definidos. Isto é autoavaliação estatística da IA sobre dados passados — não é garantia de resultado futuro.
            </p>
          </>
        )}
      </div>

      {/* qa/35 (P2a): EXPECTÂNCIA — a vantagem esperada por análise, em R.
          Cálculo 100% no servidor (analysis_outcomes.compute_stats).
          qa/35-fix: gate por totalAnalises (não avaliadas) — o card precisa
          aparecer JÁ com "n insuficiente" enquanto as análises não resolvem
          (10 pregões); antes sumia inteiro e parecia feature faltando. */}
      {efic && efic.totalAnalises > 0 && (
        <div style={{ marginTop: "14px", ...card, padding: "14px 16px" }}>
          <div style={{ fontSize: "11px", fontWeight: 800, color: T.textSecondary, letterSpacing: "0.05em", marginBottom: "9px" }}>EXPECTÂNCIA</div>
          {efic.expectanciaInsuficiente ? (
            <div style={{ fontSize: "12px", color: T.textFaint, lineHeight: 1.5 }}>{efic.avaliadas === 0 ? `Aguardando o prazo — expectância e profit factor aparecem quando ${efic.minN || 10} análises completarem os 10 pregões (avaliadas até agora: 0).` : `n insuficiente — expectância e profit factor aparecem a partir de ${efic.minN || 10} análises avaliadas (hoje: ${efic.avaliadas}).`}</div>
          ) : (
            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
              <div style={{ flex: "1 1 110px", minWidth: "100px" }}>
                <div style={{ fontFamily: MONO, fontSize: "18px", fontWeight: 800, color: efic.expectancia == null ? T.textFaint : (efic.expectancia >= 0 ? T.positive : T.negative) }}>{efic.expectancia == null ? "—" : (efic.expectancia >= 0 ? "+" : "") + efic.expectancia + "R"}</div>
                <div style={{ fontSize: "10px", color: T.textFaint, fontWeight: 700, letterSpacing: "0.04em" }}>EXPECTÂNCIA / ANÁLISE</div>
              </div>
              <div style={{ flex: "1 1 110px", minWidth: "100px" }}>
                <div style={{ fontFamily: MONO, fontSize: "18px", fontWeight: 800, color: efic.profitFactor == null ? T.textFaint : ((efic.profitFactor === "inf" || efic.profitFactor >= 1) ? T.positive : T.negative) }}>{efic.profitFactor == null ? "—" : efic.profitFactor === "inf" ? "∞" : efic.profitFactor}</div>
                <div style={{ fontSize: "10px", color: T.textFaint, fontWeight: 700, letterSpacing: "0.04em" }}>PROFIT FACTOR</div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* qa/35 (P2c): CALIBRAÇÃO — a confiança que a IA declarou bate com o
          acerto real? Cada célula respeita o n mínimo do servidor.
          qa/35-fix: idem — gate por totalAnalises, com aviso de prazo quando
          nada resolveu ainda. */}
      {efic && efic.totalAnalises > 0 && (
        <div style={{ marginTop: "14px", ...card, padding: "14px 16px" }}>
          <div style={{ fontSize: "11px", fontWeight: 800, color: T.textSecondary, letterSpacing: "0.05em", marginBottom: "6px" }}>CALIBRAÇÃO DA CONFIANÇA</div>
          <p style={{ margin: "0 0 8px", fontSize: "11px", color: T.textFaint, lineHeight: 1.5 }}>Acerto real por confiança declarada — se "alta" não acerta mais que "baixa", a confiança da IA está descalibrada.</p>
          {efic.avaliadas === 0 ? (
            <div style={{ fontSize: "12px", color: T.textFaint, lineHeight: 1.5 }}>Aguardando o prazo — a calibração aparece conforme as análises completam os 10 pregões.</div>
          ) : (
            <>
              {["alta", "moderada", "baixa", "—"].filter((k) => efic.porConfianca && efic.porConfianca[k]).map((k) => celula(k === "—" ? "sem declaração" : "confiança " + k, efic.porConfianca[k]))}
              {efic.porDecisao && Object.keys(efic.porDecisao).length > 0 && (
                <div style={{ marginTop: "10px", paddingTop: "9px", borderTop: `1px solid ${T.borderFaint}` }}>
                  <div style={{ fontSize: "10px", fontWeight: 800, color: T.textFaint, letterSpacing: "0.05em", marginBottom: "4px" }}>POR DECISÃO</div>
                  {Object.entries(efic.porDecisao).map(([k, c]) => celula(k, c))}
                </div>
              )}
            </>
          )}
        </div>
      )}

      {/* qa/37 (P2e): CURVA DE R ACUMULADO + DRAWDOWN — a "equity curve" em R
          das análises resolvidas (soma dos R-múltiplos na ordem de resolução).
          Cálculo 100% no servidor. Sem comparação com IBOV (R de análise não
          compara com retorno de índice). */}
      {efic && efic.totalAnalises > 0 && (
        <div style={{ marginTop: "14px", ...card, padding: "14px 16px" }}>
          <div style={{ fontSize: "11px", fontWeight: 800, color: T.textSecondary, letterSpacing: "0.05em", marginBottom: "6px" }}>CURVA DE R ACUMULADO</div>
          {(!efic.curvaR || efic.curvaR.length === 0) ? (
            <div style={{ fontSize: "12px", color: T.textFaint, lineHeight: 1.5 }}>Aguardando o prazo — a curva aparece conforme as análises completam os 10 pregões.</div>
          ) : (
            <>
              <RCurve pts={efic.curvaR} />
              <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", marginTop: "10px" }}>
                <div style={{ flex: "1 1 90px", minWidth: "80px" }}>
                  <div style={{ fontFamily: MONO, fontSize: "18px", fontWeight: 800, color: efic.rAcumulado == null ? T.textFaint : (efic.rAcumulado >= 0 ? T.positive : T.negative) }}>{efic.rAcumulado == null ? "—" : (efic.rAcumulado >= 0 ? "+" : "") + efic.rAcumulado + "R"}</div>
                  <div style={{ fontSize: "10px", color: T.textFaint, fontWeight: 700, letterSpacing: "0.04em" }}>R ACUMULADO</div>
                </div>
                <div style={{ flex: "1 1 90px", minWidth: "80px" }}>
                  <div style={{ fontFamily: MONO, fontSize: "18px", fontWeight: 800, color: efic.drawdownMax == null ? T.textFaint : T.negative }}>{efic.drawdownMax == null ? "n insuf." : "−" + efic.drawdownMax + "R"}</div>
                  <div style={{ fontSize: "10px", color: T.textFaint, fontWeight: 700, letterSpacing: "0.04em" }}>DRAWDOWN MÁX.</div>
                </div>
              </div>
              <div style={{ fontSize: "10px", color: T.textFaint, lineHeight: 1.5, marginTop: "8px" }}>Soma dos R-múltiplos na ordem de resolução. Drawdown = maior queda do pico, em R. Autoavaliação sobre dados passados, não é garantia de resultado.</div>
            </>
          )}
        </div>
      )}

      {/* qa/35 (P2): export CSV do registro bruto */}
      {efic && efic.totalAnalises > 0 && (
        <div style={{ marginTop: "14px", display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
          <button onClick={exportCsv} style={{ padding: "9px 14px", borderRadius: "8px", border: `1px solid ${T.accent}`, background: T.accentTint10, color: T.accent, fontWeight: 700, fontSize: "12px" }}>Exportar CSV</button>
          {csvSt && <span style={{ fontSize: "11px", color: T.textMuted }}>{csvSt}</span>}
        </div>
      )}
    </div>
  );
}

// qa/37 (P2e): mini-gráfico da curva de R acumulado. Linha de base 0 tracejada;
// cor pela ponta (verde >=0, vermelho <0). usePalette() (hex resolvido — var()
// não resolve em atributo SVG neste WebKit, mesmo padrão do Sparkline).
function RCurve({ pts, width = 300, height = 64 }) {
  const P = usePalette();
  const vals = (pts || []).filter((v) => typeof v === "number" && isFinite(v));
  if (!vals.length) return null;
  const serie = vals.length === 1 ? [0, vals[0]] : [0, ...vals]; // ancora em 0
  const mn = Math.min(0, ...serie), mx = Math.max(0, ...serie), sp = (mx - mn) || 1;
  const x = (i) => (i / (serie.length - 1)) * (width - 2) + 1;
  const y = (v) => (height - 3) - ((v - mn) / sp) * (height - 6);
  const d = serie.map((v, i) => (i ? "L" : "M") + x(i).toFixed(1) + "," + y(v).toFixed(1)).join(" ");
  const up = vals[vals.length - 1] >= 0;
  const y0 = y(0);
  return (
    <svg width="100%" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" style={{ display: "block", height: height }} aria-hidden>
      <line x1="1" y1={y0.toFixed(1)} x2={width - 1} y2={y0.toFixed(1)} stroke={P.textFaint} strokeWidth="1" strokeDasharray="3 3" opacity="0.6" />
      <path d={d} fill="none" stroke={up ? P.positive : P.negative} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

// qa/32 — LOGS & DEBUG: fusão de duas telas técnicas que viviam separadas —
// "Servidor do app" + "Diagnóstico QA" (antes dentro de Conta & preferências,
// disponíveis mesmo sem login) e "Observabilidade" (status do servidor,
// Diário do operador, logs detalhados — exige login). Mesmo comportamento de
// antes, só que reunido num único lugar de "coisas técnicas".
function LogsDebugScreen({ ctx }) {
  const { data, A } = ctx;
  const c = data.config;
  const logged = !!ctx.authUser;
  const sectionTitle = { fontSize: "13px", fontWeight: 800, letterSpacing: "0.04em", color: T.accent };

  // --- Diagnóstico QA (ex-ConfigScreen) ---
  const [diagState, setDiagState] = useState({ status: null, text: "" });
  const runFullDiagnostic = async () => {
    setDiagState({ status: "testing", text: "Executando diagnóstico…" });
    const lines = [];
    const stamp = new Date().toISOString();
    lines.push("Boris+ · Diagnóstico iOS/WebView");
    lines.push("Gerado em: " + stamp);
    lines.push("");
    try {
      const rt = describeRuntimeConfig();
      lines.push("[Runtime]");
      lines.push("nativeMode=" + rt.nativeMode);
      lines.push("apiBase=" + rt.apiBase);
      lines.push("serverUrlConfig=" + (c.serverUrl || "(vazio)"));
      lines.push("");
    } catch (e) { lines.push("[Runtime] ERRO: " + (e.message || e)); }
    try {
      const srv = await testServer(c.serverUrl);
      lines.push("[Servidor /api/health]");
      lines.push((srv.ok ? "OK" : "FALHA") + " - " + srv.message);
      lines.push("");
    } catch (e) { lines.push("[Servidor] ERRO: " + (e.message || e)); lines.push(""); }
    try {
      const ia = await store.testConfig();
      lines.push("[IA /api/config/test]");
      lines.push((ia.ok ? "OK" : "FALHA") + " - " + (ia.message || "sem mensagem"));
      if (ia.provider || ia.model || ia.keySource) lines.push("config=" + [ia.provider ? "provider=" + ia.provider : "", ia.model ? "model=" + ia.model : "", ia.keySource ? "keySource=" + ia.keySource : ""].filter(Boolean).join(", "));
      if (ia.action) lines.push("ação=" + ia.action);
      if (ia.hint) lines.push("dica=" + ia.hint);
      lines.push("");
    } catch (e) { lines.push("[IA] ERRO: " + (e.message || e)); lines.push(""); }
    try {
      const nd = await notify.diag();
      lines.push("[Notificações]");
      lines.push("isNative=" + nd.isNative);
      lines.push("pluginLoaded=" + nd.pluginLoaded);
      lines.push("hasSchedule=" + !!nd.hasSchedule);
      lines.push("hasRequest=" + !!nd.hasRequest);
      lines.push("permission=" + nd.permission);
      if (nd.error) lines.push("erro=" + nd.error);
      if (nd.permission === "granted") {
        const id = await notify.schedule("Boris+ · teste QA", "Validação técnica de notificação local agendada.", new Date(Date.now() + 8000));
        lines.push("scheduledTestId=" + (id == null ? "falhou" : id));
        lines.push("ação=se estiver no iPhone, mande o app para segundo plano por 8 segundos para ver o banner.");
      } else {
        lines.push("ação=ative a permissão em Configurações → Notificações e rode o teste novamente.");
      }
      lines.push("");
    } catch (e) { lines.push("[Notificações] ERRO: " + (e.message || e)); lines.push(""); }
    lines.push("Checklist de correção rápida:");
    lines.push("1. API base deve ser URL absoluta, ex.: https://boris.semente.dev");
    lines.push("2. Se keySource=manual no iPhone, a chave precisa estar salva no próprio app.");
    lines.push("3. Se permissão=denied, corrigir em Ajustes do iOS → Notificações → Boris+.");
    lines.push("4. Reinstale/recompile após mudanças de plugin: npm install && npx cap sync ios.");
    setDiagState({ status: "done", text: lines.join("\n") });
  };
  const copyDiag = async () => {
    try {
      await navigator.clipboard.writeText(diagState.text || "");
      setDiagState((d) => ({ ...d, status: "done", text: (d.text || "") + "\n\n[UI] Relatório copiado para a área de transferência." }));
    } catch {
      setDiagState((d) => ({ ...d, status: "done", text: (d.text || "") + "\n\n[UI] Não foi possível copiar automaticamente. Selecione e copie o texto acima." }));
    }
  };

  // --- Observabilidade: status do servidor, Diário, logs (ex-ObservabilidadeScreen) ---
  const [srv, setSrv] = useState(null);
  const [srvErr, setSrvErr] = useState("");
  const [diario, setDiario] = useState(null);
  const [runSt, setRunSt] = useState("");
  const [pushSt, setPushSt] = useState("");
  // FASE 5: logs detalhados do servidor (restritos ao admin — 403 esconde a seção)
  const [obs, setObs] = useState(null);          // { logs, stats } | null
  const [obsDenied, setObsDenied] = useState(false);
  const [obsLevel, setObsLevel] = useState("");  // "" (tudo) | warn | error
  const loadSrv = useCallback(async () => {
    try { setSrv(await store.agentStatus()); setSrvErr(""); }
    catch (e) { setSrvErr((e && e.message) || String(e)); }
  }, []);
  const loadDiario = useCallback(async () => {
    try { setDiario(await store.agentLog(60)); } catch { /* diário é observabilidade; não quebra a tela */ }
  }, []);
  const loadObs = useCallback(async () => {
    try { setObs(await store.obsLogs(120, obsLevel || undefined)); setObsDenied(false); }
    catch (e) {
      const msg = (e && e.message) || "";
      if (/403|restrito|administrador/i.test(msg)) setObsDenied(true); // conta não-admin: seção some
      /* erro de rede: mantém o que tem — logs são observabilidade, não quebram a tela */
    }
  }, [obsLevel]);
  // F5 (2026-08-02, v1 SÓ VER): mesmo padrão do obsDenied acima — 403 esconde
  // a seção inteira em vez de mostrar erro (é o mesmo portão de admin que os
  // logs já usam; quem não é admin nem sabe que a seção existiria).
  const [admin, setAdmin] = useState(null);
  const [adminDenied, setAdminDenied] = useState(false);
  const loadAdmin = useCallback(async () => {
    try { setAdmin(await store.adminSummary()); setAdminDenied(false); }
    catch (e) {
      const msg = (e && e.message) || "";
      if (/403|restrito|administrador/i.test(msg)) setAdminDenied(true);
    }
  }, []);
  useEffect(() => {
    loadSrv(); loadDiario(); loadObs(); loadAdmin();
    const id = setInterval(() => { loadSrv(); loadDiario(); loadObs(); loadAdmin(); }, 15000);
    return () => clearInterval(id);
  }, [loadSrv, loadDiario, loadObs, loadAdmin]);
  const rodarAgora = async () => {
    setRunSt("disparando…");
    try {
      const s = await store.agentRunNow();
      setRunSt(s.mensagem || "ciclo iniciado — acompanhe o Diário abaixo");
      setTimeout(() => { loadDiario(); loadSrv(); }, 3000);
      setTimeout(() => { loadDiario(); A.putAgent({}); }, 10000);
    } catch (e) { setRunSt((e && e.message) || String(e)); }
  };
  const testarPush = async () => {
    setPushSt("testando…");
    try { const r = await store.pushTest(); setPushSt("push de teste enviado (" + r.enviados + "/" + r.total + " aparelho(s)) ✓"); loadDiario(); }
    catch (e) { setPushSt((e && e.message) || String(e)); loadDiario(); }
  };

  return (
    <div>
      <h1 style={{ margin: "0 0 6px", fontSize: "22px", fontWeight: 700, fontFamily: DISPLAY }}>Diagnóstico</h1>
      <p style={{ margin: "0 0 18px", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "580px" }}>
        Diagnóstico técnico e — para quem tem conta — status do Operador no servidor, Diário e logs detalhados.
      </p>

      {/* qa/35 (P1): RASTREABILIDADE — o snapshotId saiu das telas de consumo
          (Radar/N2/stop-alvo/posições) e vive SÓ aqui: uma linha por análise
          recente com o hash do STU, para auditar qual snapshot embasou o quê. */}
      {(() => {
        const rows = [];
        for (const [t, a] of Object.entries(ctx.analysis || {})) {
          if (a && a.snapshotId) rows.push({ t, kind: "análise", id: a.snapshotId, at: a.snapshotAt || a.at || "" });
        }
        for (const [t, s] of Object.entries(ctx.stopAlvo || {})) {
          if (s && s.snapshotId) rows.push({ t, kind: "stop/alvo", id: s.snapshotId, at: s.snapshotAt || s.at || "" });
        }
        if (!rows.length) return null;
        rows.sort((x, y) => String(y.at).localeCompare(String(x.at)));
        return (
          <div style={{ ...card, padding: `17px ${CARD_PAD_X}px`, marginBottom: "16px" }}>
            <div style={sectionTitle}>SNAPSHOTS DAS ANÁLISES</div>
            <p style={{ margin: "6px 0 10px", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "560px" }}>
              Hash do snapshot técnico (STU) que embasou cada análise recente — rastreabilidade de QA; não aparece nas telas de uso.
            </p>
            {rows.slice(0, 20).map((r2, i) => (
              <div key={i} style={{ display: "flex", justifyContent: "space-between", gap: "8px", fontFamily: MONO, fontSize: "11px", color: T.textFaint, padding: "4px 0", borderTop: i ? `1px solid ${T.borderFaint}` : "none" }}>
                <span style={{ color: T.textMuted }}>{r2.t} · {r2.kind}</span>
                <span>snapshot #{r2.id}{r2.at ? " · " + r2.at : ""}</span>
              </div>
            ))}
          </div>
        );
      })()}

      <div style={{ ...card, padding: `17px ${CARD_PAD_X}px`, marginBottom: "16px" }}>
        <div style={sectionTitle}>DIAGNÓSTICO QA · iOS / IA / NOTIFICAÇÕES</div>
        <p style={{ margin: "6px 0 14px", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "560px" }}>
          Executa um teste integrado da URL do servidor, configuração da IA e plugin de notificações. Use este relatório para entender exatamente onde está a falha.
        </p>
        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
          <button onClick={runFullDiagnostic} disabled={diagState.status === "testing"} style={{ padding: "10px 14px", borderRadius: "8px", border: `1px solid ${T.accent}`, background: T.accentTint, color: T.accent, fontWeight: 800, fontSize: "13px", display: "inline-flex", alignItems: "center", gap: "8px" }}>
            {diagState.status === "testing" && <Spinner size={13} />} Rodar diagnóstico completo
          </button>
          {diagState.text && (
            <button onClick={copyDiag} style={{ padding: "10px 14px", borderRadius: "8px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 700, fontSize: "13px" }}>Copiar relatório</button>
          )}
        </div>
        {diagState.text && (
          <pre style={{ marginTop: "12px", maxHeight: "260px", overflow: "auto", whiteSpace: "pre-wrap", wordBreak: "break-word", background: T.bgBase, border: `1px solid ${T.borderSubtle}`, borderRadius: "10px", padding: "12px", color: T.textSecondary, fontFamily: MONO, fontSize: "11px", lineHeight: 1.5 }}>{diagState.text}</pre>
        )}
      </div>

      {!logged && (
        <div style={{ ...card, padding: "14px 16px" }}>
          <div style={{ fontSize: "11px", fontWeight: 800, color: T.textSecondary, letterSpacing: "0.05em", marginBottom: "6px" }}>STATUS DO SERVIDOR</div>
          <p style={{ margin: 0, color: T.textMuted, fontSize: "13px", lineHeight: 1.5 }}>
            Entre na conta para ver o status do Operador no servidor, o Diário de ações/push e os logs detalhados — sem conta, o agente roda só em foreground e não há nada do servidor para observar.
          </p>
        </div>
      )}

      {logged && (
        <>
          <div style={{ ...card, padding: "14px 16px" }}>
            <div style={{ fontSize: "11px", fontWeight: 800, color: T.textSecondary, letterSpacing: "0.05em", marginBottom: "9px" }}>STATUS DO SERVIDOR</div>
            {srvErr && <div style={{ color: T.negative, fontSize: "12px" }}>status indisponível: {srvErr}</div>}
            {!srvErr && !srv && <div style={{ color: T.textFaint, fontSize: "12px" }}>consultando o servidor…</div>}
            {srv && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: "6px 14px", color: T.textMuted, fontSize: "12px" }}>
                {/* Fase 2 (MERC-01): `srv.pregaoAberto` (diagnóstico do Operador)
                    e `ctx.mercado`/MarketStatusBadge (status público, pré/pós-
                    login) COEXISTEM de propósito — não é duplicação a unificar.
                    `srv.pregaoAberto` é o status do SERVIDOR (inclui kill-switch
                    e heartbeat do agente); `ctx.mercado` é só "a B3 está aberta
                    agora?" (pregao.py), sem nenhum estado de agente. */}
                <span>pregão: <b style={{ color: srv.pregaoAberto ? T.positive : T.textFaint }}>{srv.pregaoAberto ? "aberto" : "fechado"}</b></span>
                <span>ciclo: <b style={{ color: T.textSecondary, fontFamily: MONO }}>{Math.round((srv.intervaloS || 300) / 60)} min</b></span>
                <span>kill-switch: <b style={{ color: srv.killSwitch ? T.negative : T.positive }}>{srv.killSwitch ? "LIGADO" : "desligado"}</b></span>
                <span>usuários com o operador ligado: <b style={{ color: T.textSecondary, fontFamily: MONO }}>{srv.usuariosHabilitados ?? "—"}</b></span>
                <span>último ciclo: <b style={{ color: T.textSecondary, fontFamily: MONO }}>{(srv.ultimoCiclo || {}).at || "ainda não rodou"}{(srv.passadas && srv.passadas[0]) ? ` (${srv.passadas[0].duracaoS}s)` : ""}</b></span>
                {srv.proximaPassadaEmS != null && <span>próxima passada: <b style={{ color: T.textSecondary, fontFamily: MONO }}>~{srv.proximaPassadaEmS >= 60 ? Math.round(srv.proximaPassadaEmS / 60) + " min" : srv.proximaPassadaEmS + "s"}</b></span>}
                {(srv.ultimoCiclo || {}).erro && <span style={{ color: T.negative }}>erro: <b>{srv.ultimoCiclo.erro}</b></span>}
                <span>push: <b style={{ color: (srv.push || {}).configurado ? T.positive : T.textFaint }}>{(srv.push || {}).configurado ? "configurado" : "não configurado"}</b>{(srv.push || {}).meusAparelhos ? ` · ${srv.push.meusAparelhos} aparelho(s) meu(s)` : ""}</span>
              </div>
            )}
            <div style={{ display: "flex", gap: "8px", marginTop: "11px", flexWrap: "wrap", alignItems: "center" }}>
              <button onClick={rodarAgora} style={{ padding: "8px 13px", borderRadius: "9px", border: `1px solid ${T.accent}`, background: T.accent, color: T.onAccent, fontWeight: 800, fontSize: "12px" }}>▶ Rodar ciclo agora (servidor)</button>
              <button onClick={testarPush} style={{ padding: "8px 13px", borderRadius: "9px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 700, fontSize: "12px" }}>Testar push agora</button>
              {runSt && <span style={{ color: T.textMuted, fontSize: "12px" }}>{runSt}</span>}
              {pushSt && <span style={{ color: T.textMuted, fontSize: "12px" }}>{pushSt}</span>}
            </div>
          </div>

          {/* DIÁRIO DO OPERADOR: o log vivo do servidor — o que rodou, quanto
              demorou, o que falhou e por quê (inclui as tentativas de push). */}
          <div style={{ marginTop: "14px", ...card, padding: "14px 16px" }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", marginBottom: "8px" }}>
              <div style={{ fontSize: "11px", fontWeight: 800, color: T.textSecondary, letterSpacing: "0.05em" }}>DIÁRIO DO OPERADOR (servidor)</div>
              <button onClick={loadDiario} style={{ background: "transparent", border: "none", color: T.textFaint, fontSize: "11px", fontWeight: 800, padding: "4px" }}>↻ atualizar</button>
            </div>
            {!diario && <div style={{ fontSize: "12px", color: T.textFaint }}>carregando o diário…</div>}
            {diario && (!diario.log || diario.log.length === 0) && (
              <div style={{ fontSize: "12px", color: T.textFaint, lineHeight: 1.5 }}>Nenhum registro ainda — ligue o operador no servidor (Operador IA, dentro do Portfólio), toque em "Rodar ciclo agora" ou "Testar push agora"; cada tentativa entra aqui com o resultado exato.</div>
            )}
            {diario && (diario.log || []).slice(0, 30).map((e, i) => {
              const kc = e.kind === "buy" ? T.positive : e.kind === "warn" ? T.warn : e.kind === "error" ? T.negative : T.textFaint;
              return (
                <div key={i} style={{ display: "flex", gap: "9px", alignItems: "flex-start", padding: "7px 0", borderTop: i ? `1px solid ${T.borderFaint}` : "none" }}>
                  <span style={{ width: 7, height: 7, borderRadius: "50%", background: kc, flex: "none", marginTop: "5px" }} />
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontSize: "12px", color: e.kind === "error" ? T.negative : T.textSecondary, lineHeight: 1.5 }}>{e.text}</div>
                    <div style={{ fontFamily: MONO, fontSize: "10px", color: T.textFaint, marginTop: "1px" }}>{e.time || ""}</div>
                  </div>
                </div>
              );
            })}
            {srv && srv.passadas && srv.passadas.length > 0 && (
              <div style={{ marginTop: "11px", paddingTop: "9px", borderTop: `1px solid ${T.borderFaint}` }}>
                <div style={{ fontSize: "10px", fontWeight: 800, color: T.textFaint, letterSpacing: "0.05em", marginBottom: "5px" }}>PASSADAS DO SCHEDULER (todas as contas)</div>
                {srv.passadas.slice(0, 5).map((p, i) => (
                  <div key={i} style={{ display: "flex", gap: "10px", fontFamily: MONO, fontSize: "11px", color: T.textMuted, padding: "3px 0" }}>
                    <span>{p.at}</span><span>{p.duracaoS}s</span><span>{p.usuarios} usuário(s)</span><span>{p.executadas} exec.</span>
                    {p.erros && p.erros.length > 0 && <span style={{ color: T.negative }}>{p.erros.length} erro(s)</span>}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* FASE 5 — LOGS DETALHADOS DO SERVIDOR: toda request (rota, status,
              duração), lentidões, erros e eventos de auth/agente, direto do ring
              buffer do backend — sem precisar abrir o painel do Railway. Restrito
              ao admin (B3_ADMIN_EMAILS ou a primeira conta criada). */}
          {!obsDenied && (
            <div style={{ marginTop: "14px", ...card, padding: "14px 16px" }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", marginBottom: "8px", flexWrap: "wrap" }}>
                <div style={{ fontSize: "11px", fontWeight: 800, color: T.textSecondary, letterSpacing: "0.05em" }}>LOGS DO SERVIDOR (detalhado)</div>
                <div style={{ display: "flex", gap: "6px", alignItems: "center" }}>
                  {["", "warn", "error"].map((lv) => (
                    <button key={lv || "all"} onClick={() => setObsLevel(lv)} style={{ padding: "4px 9px", borderRadius: "999px", border: `1px solid ${obsLevel === lv ? T.accent : T.borderSubtle}`, background: obsLevel === lv ? T.accentTint : "transparent", color: obsLevel === lv ? T.accent : T.textFaint, fontSize: "11px", fontWeight: 800 }}>
                      {lv === "" ? "tudo" : lv === "warn" ? "lentos+erros" : "só erros"}
                    </button>
                  ))}
                  <button onClick={loadObs} style={{ background: "transparent", border: "none", color: T.textFaint, fontSize: "11px", fontWeight: 800, padding: "4px" }}>↻</button>
                </div>
              </div>
              {obs && obs.stats && (
                <div style={{ display: "flex", flexWrap: "wrap", gap: "5px 12px", color: T.textFaint, fontSize: "11px", fontFamily: MONO, marginBottom: "8px" }}>
                  <span>uptime {Math.floor((obs.stats.uptimeS || 0) / 3600)}h{Math.floor(((obs.stats.uptimeS || 0) % 3600) / 60)}m</span>
                  {Object.entries(obs.stats.porCategoria || {}).map(([c2, lv]) => (
                    <span key={c2}>{c2}: {Object.entries(lv).map(([k, v]) => k + "=" + v).join(" ")}</span>
                  ))}
                </div>
              )}
              {!obs && <div style={{ fontSize: "12px", color: T.textFaint }}>carregando logs do servidor…</div>}
              {obs && (obs.logs || []).length === 0 && <div style={{ fontSize: "12px", color: T.textFaint }}>nenhum evento registrado {obsLevel ? "neste filtro" : "desde o boot"}.</div>}
              <div style={{ maxHeight: "300px", overflowY: "auto" }}>
                {obs && (obs.logs || []).map((e, i) => {
                  const lc = e.level === "error" ? T.negative : e.level === "warn" ? T.warn : T.textFaint;
                  return (
                    <div key={i} style={{ display: "flex", gap: "8px", alignItems: "flex-start", padding: "4px 0", borderTop: i ? `1px solid ${T.borderFaint}` : "none", fontFamily: MONO, fontSize: "11px", lineHeight: 1.5 }}>
                      <span style={{ color: T.textFaint, flex: "none" }}>{e.ts}</span>
                      <span style={{ color: lc, fontWeight: 800, flex: "none", minWidth: "36px" }}>{e.cat}</span>
                      <span style={{ color: e.level === "error" ? T.negative : T.textMuted, wordBreak: "break-word" }}>{e.msg}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* F5 (2026-08-02) — PAINEL DE ADMINISTRAÇÃO, v1 SÓ VER (decisão do
              Alex: sem ação nenhuma nesta versão — nenhum botão aqui muda
              estado de ninguém). Mesmo portão de admin dos logs acima. */}
          {!adminDenied && admin && (
            <div style={{ marginTop: "14px", ...card, padding: "14px 16px" }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", marginBottom: "10px" }}>
                <div style={{ fontSize: "11px", fontWeight: 800, color: T.textSecondary, letterSpacing: "0.05em" }}>ADMINISTRAÇÃO</div>
                <button onClick={loadAdmin} style={{ background: "transparent", border: "none", color: T.textFaint, fontSize: "11px", fontWeight: 800, padding: "4px" }}>↻</button>
              </div>

              <div style={{ display: "flex", flexWrap: "wrap", gap: "5px 14px", color: T.textFaint, fontSize: "11px", fontFamily: MONO, marginBottom: "12px" }}>
                <span>{admin.totalUsuarios} usuário(s) cadastrado(s)</span>
                <span>IA gerenciada: {admin.usoIA.iaGerenciadaAtiva ? "ativa" : "desligada"}</span>
                <span>cadastro obrigatório: {admin.gate.ativo ? admin.gate.hostsFechados.join(", ") : "nenhum domínio (todos abertos)"}</span>
              </div>

              <div style={{ fontSize: "11px", fontWeight: 800, color: T.textMuted, marginBottom: "6px" }}>USUÁRIOS</div>
              <div style={{ maxHeight: "220px", overflowY: "auto", marginBottom: "12px" }}>
                {admin.usuarios.length === 0 && <div style={{ fontSize: "12px", color: T.textFaint }}>nenhum usuário cadastrado ainda.</div>}
                {admin.usuarios.map((u, i) => (
                  <div key={u.id} style={{ display: "flex", justifyContent: "space-between", gap: "8px", padding: "4px 0", borderTop: i ? `1px solid ${T.borderFaint}` : "none", fontFamily: MONO, fontSize: "11px" }}>
                    <span style={{ color: T.textMuted, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{u.email || "(sem e-mail)"} · {u.provider}</span>
                    <span style={{ color: T.textFaint, flex: "none" }}>{u.created_at}</span>
                  </div>
                ))}
              </div>

              <div style={{ fontSize: "11px", fontWeight: 800, color: T.textMuted, marginBottom: "6px" }}>USO DE IA (hoje)</div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "5px 14px", color: T.textFaint, fontSize: "11px", fontFamily: MONO, marginBottom: "12px" }}>
                <span>cota/usuário/dia: {admin.usoIA.cotaPorUsuarioDia ?? "—"}</span>
                <span>teto global/dia: {admin.usoIA.tetoGlobalDia ?? "ilimitado"}</span>
                {admin.usoIA.legacyAnalyze && admin.usoIA.legacyAnalyze.count > 0 && (
                  <span style={{ color: T.warn }}>rota legada: {admin.usoIA.legacyAnalyze.count} chamada(s) desde o deploy</span>
                )}
              </div>

              <div style={{ fontSize: "11px", fontWeight: 800, color: T.textMuted, marginBottom: "6px" }}>AGENTE (servidor)</div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "5px 14px", color: T.textFaint, fontSize: "11px", fontFamily: MONO }}>
                <span>kill switch: {admin.agente.killSwitch ? "ligado (parado)" : "desligado (rodando)"}</span>
                <span>intervalo: {admin.agente.intervaloS}s</span>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}

// qa/45 (Decisão 1): FONTE DE DADOS nasce da extração de dois blocos que
// moravam soltos — o override de servidor (estava em "Logs & debug",
// misturado com diagnóstico) e o painel de fonte de cotações (estava atrás
// do portão de admin, dentro de "Administração"). Mesmo conteúdo, mesma
// regra de quem vê o quê (override: qualquer conta no iPhone; cotações:
// só admin) — só o endereço muda.
function FonteDadosScreen({ ctx }) {
  const { data, A } = ctx;
  const c = data.config;
  const sectionTitle = { fontSize: "13px", fontWeight: 800, letterSpacing: "0.04em", color: T.accent };

  const [srvTest, setSrvTest] = useState({ status: null, msg: "" });
  const handleTestServer = async () => {
    setSrvTest({ status: "testing", msg: "Testando…" });
    const r = await testServer(c.serverUrl);
    setSrvTest({ status: r.ok ? "ok" : "error", msg: r.message });
  };
  const srvColor = srvTest.status === "ok" ? T.positive : srvTest.status === "error" ? T.negative : T.accent;

  const [admin, setAdmin] = useState(null);
  const [adminDenied, setAdminDenied] = useState(false);
  const loadAdmin = useCallback(async () => {
    try { setAdmin(await store.adminSummary()); setAdminDenied(false); }
    catch (e) {
      const msg = (e && e.message) || "";
      if (/403|restrito|administrador/i.test(msg)) setAdminDenied(true); // conta não-admin: seção some
    }
  }, []);
  useEffect(() => {
    loadAdmin();
    const id = setInterval(loadAdmin, 15000);
    return () => clearInterval(id);
  }, [loadAdmin]);

  const candles = (!adminDenied && admin && admin.usoIA && admin.usoIA.candles) ? admin.usoIA.candles : null;
  const orc = candles && candles.orcamentoBrapi;
  const proj = orc && orc.projecaoMes;
  const rl = orc && orc.headerRateLimit;

  // ADR-008 (controle de utilização, pedido do Alex): o intervalo do spot é
  // PARAMETRIZÁVEL aqui — mudar o campo SIMULA (GET, sem aplicar) quantas
  // chamadas/mês aquele intervalo custaria; só grava ao tocar "Aplicar"
  // (POST aplicar:true). Nunca aplica sozinho enquanto o admin digita.
  const [intervaloInput, setIntervaloInput] = useState("");
  const [intervaloSeeded, setIntervaloSeeded] = useState(false);
  const [sim, setSim] = useState(null);   // resposta do GET: { vigenteS, projecao, aplicado }
  const [simBusy, setSimBusy] = useState(false);
  const [simErr, setSimErr] = useState("");
  const [applyBusy, setApplyBusy] = useState(false);
  const [applyMsg, setApplyMsg] = useState("");
  useEffect(() => {
    if (!intervaloSeeded && orc && orc.spotIntervaloS != null) {
      setIntervaloInput(String(orc.spotIntervaloS));
      setIntervaloSeeded(true);
    }
  }, [intervaloSeeded, orc]);
  useEffect(() => {
    if (!intervaloSeeded) return;
    const n = parseInt(intervaloInput, 10);
    if (!Number.isFinite(n) || n < 30) { setSim(null); return; }
    setSimErr("");
    const id = setTimeout(async () => {
      setSimBusy(true);
      try { setSim(await store.brapiProjecao(n)); }
      catch (e) { setSimErr((e && e.message) || String(e)); }
      finally { setSimBusy(false); }
    }, 450); // debounce: não simula a cada tecla, só quando o admin pausa
    return () => clearTimeout(id);
  }, [intervaloInput, intervaloSeeded]);
  const intervaloNum = parseInt(intervaloInput, 10);
  const intervaloValido = Number.isFinite(intervaloNum) && intervaloNum >= 30;
  const intervaloInalterado = !!(orc && intervaloValido && intervaloNum === orc.spotIntervaloS);
  const simProj = sim && sim.projecao;
  const aplicarIntervalo = async () => {
    if (!intervaloValido) { setApplyMsg("Informe um intervalo válido (mínimo 30s)."); return; }
    setApplyBusy(true);
    setApplyMsg("");
    try {
      const r = await store.brapiProjecaoAplicar(intervaloNum);
      setApplyMsg(`Aplicado — intervalo vigente agora: ${r.vigenteS}s.`);
      loadAdmin();
    } catch (e) {
      setApplyMsg((e && e.message) || String(e));
    } finally {
      setApplyBusy(false);
    }
  };

  return (
    <div>
      <h1 style={{ margin: "0 0 6px", fontSize: "22px", fontWeight: 700, fontFamily: DISPLAY }}>Fonte de dados</h1>
      <p style={{ margin: "0 0 18px", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "580px" }}>
        Servidor do app e a fonte das cotações usadas no simulador — provedor ativo, backup e orçamento de requisições.
      </p>

      {isNative && (
        <div style={{ ...card, padding: `17px ${CARD_PAD_X}px`, marginBottom: "16px" }}>
          <div style={sectionTitle}>SERVIDOR DO APP</div>
          <p style={{ margin: "6px 0 14px", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "560px" }}>
            O app já vem apontado para o servidor de <b>produção</b> — não precisa configurar nada para usar (login, cotações e IA funcionam de fábrica). Este campo é um <b>override de desenvolvimento</b>: preencha só para testar contra um Mac na rede local; deixe vazio para voltar à produção. Vale para o aparelho inteiro (qualquer conta).
          </p>
          <label style={{ display: "block", marginBottom: "12px" }}>
            <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Override do servidor (opcional — vazio = produção)</span>
            <input type="text" value={c.serverUrl || ""} onChange={(e) => A.editConfig({ serverUrl: e.target.value })} onBlur={(e) => A.saveConfig({ serverUrl: e.target.value })} placeholder="vazio = produção · dev: http://192.168.0.12:8787" style={{ ...field, fontFamily: MONO }} />
          </label>
          <div style={{ margin: "0 0 12px", fontFamily: MONO, fontSize: "11px", color: T.textFaint }}>em uso agora: {getApiBase()}</div>
          <button onClick={handleTestServer} style={{ padding: "9px 14px", borderRadius: "8px", border: `1px solid ${T.accent}`, background: T.accentTint10, color: T.accent, fontWeight: 700, fontSize: "13px" }}>Testar conexão</button>
          {srvTest.status && srvTest.status !== "testing" && (
            <div style={{ marginTop: "10px", fontSize: "13px", color: srvColor }}>{srvTest.msg}</div>
          )}
          {srvTest.status === "testing" && <div style={{ marginTop: "10px", fontSize: "13px", color: T.textMuted }}><Spinner /> {srvTest.msg}</div>}
        </div>
      )}

      {candles && (
        <div style={{ ...card, padding: `17px ${CARD_PAD_X}px` }}>
          <div style={sectionTitle}>FONTE DE COTAÇÕES</div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "5px 14px", color: T.textFaint, fontSize: "11px", fontFamily: MONO, marginTop: "10px", marginBottom: orc ? "6px" : 0 }}>
            <span>provedor: {FONTE_LABEL(candles.provedor)}{candles.fallback ? " (backup: " + FONTE_LABEL(candles.fallback) + ")" : ""}</span>
            <span style={candles.alerta ? { color: T.negative } : undefined}>
              falha ({candles.janelaDias}d): {(candles.taxaFalha * 100).toFixed(1)}%{candles.alerta ? " ⚠ acima do limiar" : ""}
            </span>
          </div>
          {orc && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: "5px 14px", color: T.textFaint, fontSize: "11px", fontFamily: MONO }}>
              <span>orçamento brapi: {orc.total}/{orc.tetoDia} hoje · cota {orc.cotaMes}/mês</span>
              <span>intervalo do spot: {orc.spotIntervaloS}s</span>
              {/* C-30 (REPORT-01): estado degradado (TTL 3x) do spot era invisível —
                  espelha o idioma condicional já usado em candles.alerta acima. */}
              <span style={orc.fatias && orc.fatias.spot && orc.fatias.spot.degradado ? { color: T.warn } : undefined}>
                estado do orçamento: {orc.fatias && orc.fatias.spot && orc.fatias.spot.degradado ? "degradado (TTL 3×)" : "normal"}
              </span>
              {proj && (
                <span style={proj.cabeNaCota === false ? { color: T.negative } : undefined}>
                  projeção do mês: {proj.chamadasMes}/{proj.cotaMes} ({proj.percentualDaCota}%){proj.cabeNaCota === false ? " · NÃO CABE" : ""}
                </span>
              )}
              {rl && rl["x-ratelimit-remaining"] && (
                <span>brapi diz: {rl["x-ratelimit-remaining"]}/{rl["x-ratelimit-limit"] || "?"} restantes</span>
              )}
              <span>{orc.emPregao ? "em pregão" : "fora do pregão"}</span>
            </div>
          )}

          {orc && (
            <div style={{ marginTop: "16px", paddingTop: "14px", borderTop: `1px solid ${T.borderFaint}` }}>
              <div style={{ fontSize: "11px", fontWeight: 800, color: T.textMuted, marginBottom: "8px" }}>AJUSTAR INTERVALO DO SPOT</div>
              <p style={{ margin: "0 0 10px", color: T.textFaint, fontSize: "12px", lineHeight: 1.5, maxWidth: "520px" }}>
                Mude o intervalo (segundos, mínimo 30) para ver na hora quantas chamadas/mês ele custaria — a conta só simula; grava só ao tocar "Aplicar".
              </p>
              <div style={{ display: "flex", gap: "8px", alignItems: "center", flexWrap: "wrap" }}>
                <input type="number" min={30} step={10} value={intervaloInput} onChange={(e) => setIntervaloInput(e.target.value)} style={{ ...field, width: "110px", fontFamily: MONO }} />
                <span style={{ fontSize: "12px", color: T.textFaint }}>segundos</span>
                <button onClick={aplicarIntervalo} disabled={applyBusy || simBusy || !intervaloValido || intervaloInalterado} style={{ padding: "8px 13px", borderRadius: "8px", border: `1px solid ${T.accent}`, background: T.accent, color: T.onAccent, fontWeight: 800, fontSize: "12px", opacity: (applyBusy || simBusy || !intervaloValido || intervaloInalterado) ? 0.5 : 1 }}>
                  {applyBusy ? "Aplicando…" : "Aplicar"}
                </button>
              </div>
              {intervaloInput !== "" && !intervaloValido && (
                <div style={{ marginTop: "6px", fontSize: "11px", color: T.negative }}>mínimo 30s</div>
              )}
              {simBusy && <div style={{ marginTop: "8px", fontSize: "12px", color: T.textFaint }}><Spinner size={12} /> simulando…</div>}
              {simErr && <div style={{ marginTop: "8px", fontSize: "12px", color: T.negative }}>{simErr}</div>}
              {!simBusy && simProj && (
                <div style={{ marginTop: "10px", display: "flex", flexWrap: "wrap", gap: "5px 14px", color: T.textFaint, fontSize: "11px", fontFamily: MONO }}>
                  <span style={{ color: simProj.cabeNaCota === false ? T.negative : T.positive }}>
                    simulação: {simProj.chamadasMes}/{simProj.cotaMes} por mês ({simProj.percentualDaCota}%){simProj.cabeNaCota === false ? " · NÃO CABE NA COTA" : " · cabe na cota"}
                  </span>
                  <span>spot {simProj.detalhe.spot} · delta {simProj.detalhe.delta} · fundamentos {simProj.detalhe.fundamentos}</span>
                  {simProj.cabeNaCota === false && simProj.intervaloMinimoSeguro != null && (
                    <span>intervalo mínimo seguro: {simProj.intervaloMinimoSeguro}s</span>
                  )}
                </div>
              )}
              {applyMsg && <div style={{ marginTop: "8px", fontSize: "12px", color: T.textMuted }}>{applyMsg}</div>}
            </div>
          )}
        </div>
      )}

      {!isNative && !candles && (
        <div style={{ ...card, padding: "14px 16px" }}>
          <p style={{ margin: 0, color: T.textMuted, fontSize: "13px", lineHeight: 1.5 }}>
            O provedor de cotações (mydata no diário, com brapi e Yahoo de reserva) e o orçamento de requisições são visíveis aqui para contas de administração; o override de servidor só existe no app iOS.
          </p>
        </div>
      )}
    </div>
  );
}

/* BLOCO 3 — Radar de mercado. Varre o universo no SERVIDOR (cache-first) e
   lista, por ativo, as condições técnicas detectadas pelo motor de sinais.
   Linguagem 100% descritiva/educacional (nada de "compre/venda/entre agora");
   o score é INTENSIDADE de sinais, não direção. Período = candlePeriod da
   Config (mesma config nos dois stores). */
const RADAR_PERIOD_LABEL = { "1mo": "1M", "3mo": "3M", "6mo": "6M", "1y": "1A", "2y": "2A" };
// qa/mock v2: SPARKLINE inline (série de fechamentos vinda do scan — campo
// `spark`) para os cards da Watchlist. Cor pela direção do período. usePalette()
// dá o hex resolvido (var(--x) não resolve em atributo SVG neste WebKit).
function Sparkline({ data, width = 84, height = 22 }) {
  const P = usePalette();
  const vals = (data || []).filter((v) => typeof v === "number" && isFinite(v));
  if (vals.length < 2) return null;
  const mn = Math.min(...vals), mx = Math.max(...vals), sp = (mx - mn) || 1;
  const up = vals[vals.length - 1] >= vals[0];
  const pts = vals.map((v, i) => [(i / (vals.length - 1)) * width, (height - 2) - ((v - mn) / sp) * (height - 4)]);
  const d = pts.map((pt, i) => (i ? "L" : "M") + pt[0].toFixed(1) + "," + pt[1].toFixed(1)).join(" ");
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} style={{ flex: "none", display: "block" }} aria-hidden>
      <path d={d} fill="none" stroke={up ? P.positive : P.negative} strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

// qa/mock v2: ANEL de confluência — substitui a barra plana. Cor por tier
// (forte/moderada/fraca), % no centro. Usa usePalette() (hex resolvido, já com
// override do Modo Operador) — var(--x) não resolve em atributo SVG neste WebKit.
function ConfluenceRing({ conf, size = 54, label = true, ariaLabel }) {
  const P = usePalette();
  const c = Math.max(0, Math.min(100, Number(conf) || 0));
  const cx = size / 2;
  const r = cx - 4;
  const C = 2 * Math.PI * r;
  const off = C * (1 - c / 100);
  // Fase 42 (D-05): arco na paleta de tier (mesma fonte do TierDot) — verde de
  // COMPRAR ao lado de uma manchete VENDER lia como boa notícia. Tier é outro
  // eixo semântico (ver comentário de tierOf).
  const col = TIER_FILL[tierOf(c)[0]] || TIER_FILL.neutra;
  // Fase 42 (42-03, D-09): prop opcional `ariaLabel` — o SinalChip primario
  // passa o rótulo completo (%·tier·lado·setup, `rotuloAnel`/sinal.js) sem
  // recompor a string aqui; default preservado para o carrossel da home
  // (App.jsx ≈2133, fora do escopo desta fase) e qualquer outro chamador sem
  // rótulo textual ao lado.
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} style={{ flex: "none" }} role="img" aria-label={ariaLabel || `Confluência ${c}%`}>
      <circle cx={cx} cy={cx} r={r} fill="none" stroke={P.borderFaint} strokeWidth="4" />
      <circle cx={cx} cy={cx} r={r} fill="none" stroke={col} strokeWidth="4" strokeLinecap="round"
        strokeDasharray={C.toFixed(1)} strokeDashoffset={off.toFixed(1)} transform={`rotate(-90 ${cx} ${cx})`} />
      {label && <text x={cx} y={cx} textAnchor="middle" dominantBaseline="central" fontFamily={MONO} fontSize={Math.round(size * 0.26)} fontWeight="800" fill={P.textPrimary}>{c}%</text>}
    </svg>
  );
}

// ADR-017 Bloco 3 (Fase 8, Plano 03) — vitrine, no nível do TICKER, da
// elegibilidade medida do melhor setup (Bloco 1, Phase 7 já entrega
// `setupHistorico`/`setupElegivel` em cada resultado de /api/scan). Sinal
// SECUNDÁRIO (UI-SPEC "Focal point"): entra DEPOIS de melhorSetup/confluência
// na linha de chips, nunca antes do ConfluenceRing. Contrato de cor é o
// UI-SPEC aprovado — não escolha do implementador.
const HISTORICO_PILL_STYLE = {
  elegivel: [T.textPrimary, "transparent"],
  // Fase 42 (COR-01/D-03/D-04): REVISÃO DELIBERADA do contrato do 08-UI-SPEC (v1.1) — inelegível sai do vermelho de VENDER/prejuízo para o âmbar de honestidade de dado; elegível vira neutro + ✓ (sem verde). Má notícia continua com cor, nunca dim.
  inelegivel: [T.warn, T.warnTint10],
  insuficiente: [T.textFaint, T.bgBase],
  nunca_medido: [T.textFaint, T.bgBase],
  aposentado: [T.textMuted, T.bgCard], // único estado com borda tracejada, ver pillStyle abaixo
};
// Fase 43 (HIER-03, D-07/D-09): três formas mutuamente exclusivas além do
// chip — números crus (default, listas por setup onde se compara lado a
// lado), compacto (só chip) e microtexto (frase por modo, só a linha de
// elegibilidade do AtivoCard). expR sai da linha no Estudo mas segue no
// aria-label (historicoTxt).
function HistoricoPill({ historico, elegivel, aposentado, operador, hojeYmd, compacto, microtexto, A, didatica, dados }) {
  // `elegivel` existe só por paridade defensiva com o par que
  // `regime._elegibilidade` devolve (server/app/regime.py:231-253): as três
  // saídas possíveis são (None,None), (historico,None) e (historico,bool(...))
  // — `elegivel` NUNCA vem não-nulo com `historico` nulo. `historico` é a
  // ÚNICA fonte do estado; não há ramo de reconciliação para uma divergência
  // que o backend não produz.
  const estado = historicoEstado(historico, aposentado);
  const modoJS = operador ? "operador" : "estudo";
  const cp = copyFor(modoJS);
  const rotulo = cp.historicoRotulo[estado];
  // hojeYmd default: derivado no ponto de USO, em horário LOCAL (nunca UTC —
  // o componente aceita o argumento de fora só para permanecer testável).
  const hoje = hojeYmd || (() => {
    const d = new Date();
    const p2 = (n) => String(n).padStart(2, "0");
    return d.getFullYear() + "-" + p2(d.getMonth() + 1) + "-" + p2(d.getDate());
  })();
  const refBruto = historico && (historico.medidoAte || historico.calculadoEm);
  const refYmd = refBruto ? String(refBruto).slice(0, 10) : null;
  const velho = historicoDesatualizado(historico, hoje);
  let ariaLabel = historicoTxt(modoJS, estado, { janela: historico && historico.janelaRef, medidoAte: refYmd });
  if (velho) ariaLabel += " " + historicoTxt(modoJS, "desatualizado", { medidoAte: refYmd });
  const expRJanela = historico && typeof historico.expRJanela === "number" ? historico.expRJanela : null;
  const nJanela = historico && typeof historico.nJanela === "number" ? historico.nJanela : null;
  const janelaRef = historico && historico.janelaRef ? historico.janelaRef : null;
  // reconciliacaoTxt devolve SÓ o fato (D-08) — a cláusula "por que importa"
  // é uma string SEPARADA (reconciliacaoPorQueImporta), nunca concatenada
  // no backend/copy.js: o front precisa da fronteira entre as duas para
  // tornar só a segunda tocável (D-11). Compor a fronteira aqui (split de
  // string) violaria "o front não compõe vocabulário" (didatica-boris) —
  // por isso são DUAS strings prontas, não uma cortada.
  const fato = microtexto
    ? reconciliacaoTxt(modoJS, estado, { n: nJanela, janela: janelaRef, expR: expRJanela })
    : null;
  // Fase 47 (2026-10-06, DIDA-02): números do caso para o conceito
  // expectativa-matematica; `estado` aqui é o do HISTÓRICO e sobrepõe o do
  // timing só nesta folha (o conceito filtra parágrafos por estado); null
  // nunca vira 0 — conceitos._valores descarta e o parágrafo cai.
  const dadosExpectativa = { ...(dados || {}), n: nJanela, janela: janelaRef, expR: expRJanela, estado };
  return (
    <span style={{ display: "inline-flex", alignItems: microtexto ? "flex-start" : "center", gap: SP[2], flexWrap: "wrap" }}>
      {/* Fase 42 (CHIP-01): o pill deixa de ter receita própria de
          borda/fundo/cor — é um SinalChip peso="contexto" com `estado`.
          Contrato de cor/borda/aria idêntico ao de antes, só mudou de casa
          (ban-list COR-01/D-04 continua valendo, agora dentro de SinalChip). */}
      <SinalChip peso="contexto" estado={estado} value={rotulo} ariaLabel={ariaLabel} />
      {microtexto && fato && (
        <span style={{ fontSize: "12px", fontWeight: 400, lineHeight: 1.4, color: T.textSecondary, flex: "1 1 auto", minWidth: "0" }}>
          {fato}
          {/* D-12: Operador não recebe a cláusula — fato curto basta.
              Fase 47: destino do toque = expectativa-matematica (antes confluencia) */}
          {!operador && (
            <>
              {" — "}
              <SetorAlvo setorId="expectativa" rotulo={reconciliacaoPorQueImportaRotulo} A={A} didatica={didatica} dados={dadosExpectativa} style={{ display: "inline" }}>
                <span style={SUBLINHADO}>{reconciliacaoPorQueImporta}</span>
              </SetorAlvo>
            </>
          )}
        </span>
      )}
      {/* números da janela: null NUNCA vira 0 — a métrica ausente simplesmente
          não é desenhada (regra de casa: null, nunca 0.0). */}
      {!microtexto && !compacto && (expRJanela != null || nJanela != null || janelaRef) && (
        <span style={{ fontSize: "11px", fontFamily: MONO, fontWeight: 800, color: T.textSecondary }}>
          {expRJanela != null ? (expRJanela >= 0 ? "+" : "−") + Math.abs(expRJanela).toFixed(3).replace(".", ",") + "R" : ""}
          {nJanela != null ? " n=" + nJanela : ""}
          {janelaRef ? " " + janelaRef : ""}
        </span>
      )}
      {velho && refYmd && (
        <span style={{ fontSize: "11px", fontWeight: 400, lineHeight: 1.4, color: T.textDim }}>⏱ {refYmd}</span>
      )}
    </span>
  );
}

function RadarScreen({ ctx }) {
  const operador = ctx.operador; // quick 261015: copy do aviso de IA fora, por modo
  const { data, cp } = ctx;   // FASE 8B (B1): fraseologia por modo
  const period = (data.config && data.config.candlePeriod) || "1y";
  // Onda B (2026-10-08): scan/busca/leituras sobem para a memória de UI da sessão
  // (uiMemo) e sobrevivem à troca de aba. O `res` restaurado mantém o carimbo/fonte
  // que ele próprio carrega (princípio 3); nada é recalculado nem inventado.
  const [st, setSt] = useEstadoMemorizado(ctx.uiMemo, "radar.scan", { busy: false, res: null, error: "" }, (v) => ({ ...v, busy: false }));
  const [busca, setBusca] = useEstadoMemorizado(ctx.uiMemo, "radar.busca", "");
  const [showModel, setShowModel] = useState(false);
  const [openTicker, setOpenTicker] = useState(null);
  // Fase 23 (MOTION-01): tickers já renderizados NESTA montagem da lista.
  // `useRef`, não `useState`: marcar "visto" não pode disparar re-render.
  // Não é persistido — "inédito" é relativo à sessão de visualização, e
  // trocar de aba DESMONTA a tela ({tab === "..." && <...>}), zerando o
  // conjunto de propósito. Instância própria (não compartilhada com
  // MercadoScreen): são listas diferentes.
  const vistosRef = useRef(new Set());
  const isNovo = (t) => !vistosRef.current.has(t);
  // FASE 2 (2.1): aprofundamento IA (N1) — leituras por ativo + lote top-N
  const [deep, setDeep] = useEstadoMemorizado(ctx.uiMemo, "radar.deep", {}, (d) => Object.fromEntries(Object.entries(d || {}).filter(([, x]) => x && !x.loading)));         // ticker -> {loading,res,error,cache,disclaimer}
  const [deepFor, setDeepFor] = useState(null); // ticker do modal aberto
  // Onda J (J-D6): relata card/DeepModal abertos ao App e registra o fechamento (mesmos setters dos botões).
  useEffect(() => { if (ctx.reportarNavRadar) ctx.reportarNavRadar(!!openTicker, !!deepFor); }, [openTicker, deepFor]);
  useEffect(() => {
    if (ctx.registrarFecharRadar) ctx.registrarFecharRadar((alvo) => { if (alvo === "deep") setDeepFor(null); else if (alvo === "card") setOpenTicker(null); });
    return () => { if (ctx.registrarFecharRadar) ctx.registrarFecharRadar(null); if (ctx.reportarNavRadar) ctx.reportarNavRadar(false, false); };
  }, []);
  const [batch, setBatch] = useState({ stage: "idle", busy: false, est: null, error: "" });
  const runDeep = useCallback(async (t) => {
    setDeepFor(t);
    const itemRadar = ((st.res && st.res.results) || []).find((x) => x.ticker === t);
    const setupRadar = (itemRadar && (itemRadar.melhorSetup || (itemRadar.plano && itemRadar.plano.setup))) || null;
    store.registrarVistos([t], "radar").catch(() => {});
    track("radar_result_opened", { ticker: t, setup: setupRadar }); // qa/47 (Fase 2): "Aprofundar" — abrir a leitura completa do resultado
    setDeep((d) => (d[t] && (d[t].res || d[t].loading)) ? d : ({ ...d, [t]: { loading: true } }));
    try {
      const cur = deep[t];
      if (cur && cur.res) return;                       // já aprofundado nesta sessão
      const r = await store.scanDeep({ period, tickers: t, topN: 1 });
      const item = (r.results || [])[0];
      if (!item || !item.deep) throw new Error(r.iaIndisponivel ? iaIndisponivelTxt(r.iaIndisponivel, operador) : ((r.errors && r.errors[0] && r.errors[0].erro) || ("sem leitura para " + t)));
      setDeep((d) => ({ ...d, [t]: { loading: false, res: item.deep, cache: !!item.cache, disclaimer: r.disclaimer } }));
    } catch (e) {
      setDeep((d) => ({ ...d, [t]: { loading: false, error: (e && e.message) || String(e) } }));
    }
  }, [period, deep, operador, st.res]);
  // BLOCO B1/B2: enquanto o scan roda, sonda /api/scan/progress p/ o gauge
  const [prog, setProg] = useState(null);
  useEffect(() => {
    if (!st.busy) { setProg(null); return; }
    let alive = true;
    const tick = async () => {
      try { const p = await store.scanProgress(); if (alive && p && p.ativo) setProg(p); } catch { /* gauge é best-effort */ }
    };
    tick();
    const id = setInterval(tick, 900);
    return () => { alive = false; clearInterval(id); };
  }, [st.busy]);
  const runBatch = useCallback(async () => {
    if (batch.stage !== "confirm") {
      // 1º toque: mostra o CUSTO (chamadas novas de IA) antes de rodar
      setBatch({ stage: "confirm", busy: true, est: null, error: "" });
      try { const est = await store.scanDeepEstimate(period); setBatch({ stage: "confirm", busy: false, est, error: "" }); }
      catch (e) { setBatch({ stage: "idle", busy: false, est: null, error: (e && e.message) || String(e) }); }
      return;
    }
    setBatch((b) => ({ ...b, busy: true }));
    try {
      const r = await store.scanDeep({ period });
      const next = {};
      for (const it of (r.results || [])) if (it.deep) next[it.ticker] = { loading: false, res: it.deep, cache: !!it.cache, disclaimer: r.disclaimer };
      setDeep((d) => ({ ...d, ...next }));
      setBatch({ stage: "idle", busy: false, est: null, error: r.iaIndisponivel ? iaIndisponivelTxt(r.iaIndisponivel, operador) : "" });
    } catch (e) { setBatch({ stage: "idle", busy: false, est: null, error: (e && e.message) || String(e) }); }
  }, [batch.stage, period, operador]);
  const ranFor = useRef(null);
  const run = useCallback(async (p, force) => {
    // FASE 4 (1.3): sem force = serve o RESULTADO DO DIA armazenado no servidor
    // (instantâneo); force = varredura manual, que recomputa e vira a "do dia".
    setSt((s) => ({ ...s, busy: true, error: "" }));
    try {
      const r = await store.scan(p, undefined, force);
      setSt({ busy: false, res: r, error: "" });
      track("radar_scan_run", { trigger: force ? "manual" : "auto", period: p }); // qa/47 (Fase 2)
    } catch (e) {
      setSt((s) => ({ ...s, busy: false, error: (e && e.message) || String(e) }));
    }
  }, []);
  useEffect(() => {
    // varre ao abrir a aba e sempre que o período da Config mudar; o servidor
    // segura repetições (resultado cacheado por 60s por período+universo).
    if (ranFor.current === period) return;
    ranFor.current = period;
    run(period);
  }, [period, run]);
  const res = st.res;
  const results = (res && res.results) || [];
  // BLOCO x55 (feature): busca textual client-side por ticker — só por
  // r.ticker, o payload de scanner.py não expõe nome/setor (CLAUDE.md
  // princípio 4, não inventar campo). Sem chamada de rede nova.
  const buscaNorm = busca.trim().toUpperCase();
  const resultsFiltrados = buscaNorm ? results.filter((r) => r.ticker.toUpperCase().includes(buscaNorm)) : results;
  // O commit é EFEITO, nunca render: com React.StrictMode (main.jsx) o corpo
  // do componente roda 2x por render em dev; mutar o Set durante o render
  // faria a 2ª passada ler "já visto" e a animação nunca apareceria.
  useEffect(() => { resultsFiltrados.forEach((r) => vistosRef.current.add(r.ticker)); });
  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "12px", marginBottom: "6px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "2px", minWidth: 0 }}>
          <h1 style={{ margin: 0, fontSize: "24px", fontWeight: 700, letterSpacing: "-0.01em", fontFamily: DISPLAY }}>{cp.tituloRadar}</h1>
          <InfoDot onClick={ctx.A.openAbout} />
        </div>
        <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
          <button onClick={runBatch} disabled={batch.busy || st.busy || !res} style={{ minHeight: "44px", padding: "7px 12px", borderRadius: "10px", border: `1px solid ${T.accent}`, background: batch.stage === "confirm" ? T.accent : T.accentTint, color: batch.stage === "confirm" ? T.onAccent : T.accent, fontWeight: 800, fontSize: "12px", whiteSpace: "nowrap", opacity: (batch.busy || st.busy || !res) ? 0.6 : 1 }}>
            {batch.busy ? "…" : batch.stage === "confirm" && batch.est ? `Confirmar: ${batch.est.chamadas} chamada${batch.est.chamadas === 1 ? "" : "s"} de IA` : "IA no top-N"}
          </button>
          <IconBtn label="Varrer novamente" onClick={() => run(period, true)} busy={st.busy}>↻</IconBtn>
        </div>
      </div>
      {batch.stage === "confirm" && batch.est && (
        <div style={{ margin: "0 0 10px", fontSize: "12px", color: T.textMuted, lineHeight: 1.5 }}>
          Top {batch.est.topN}: {(batch.est.selecionados || []).join(", ")} · {(batch.est.emCache || []).length} já no cache de hoje (grátis) · toque de novo para confirmar.
        </div>
      )}
      {batch.error && <div style={{ margin: "0 0 10px", fontSize: "12px", color: T.negative }}>{batch.error}</div>}
      <p style={{ margin: "0 0 12px", color: T.textMuted, fontSize: "13px", maxWidth: "560px", lineHeight: 1.55 }}>{cp.subtituloRadar}</p>
      {/* Fase 38 (38-05, KB-02): link "saiba mais" fixo (D-07/D-08) — mesmo
          portão do precedente de Portfólio (diversificacao, ~L4275). */}
      {ctx.didatica && ctx.didatica.ligada && verbeteDoCatalogo(ctx.kbCatalogo, ANCORAS_KB.radar) && (
        <div style={{ marginBottom: "12px" }}>
          <button type="button" onClick={() => ctx.A.abrirVerbeteKb(ANCORAS_KB.radar)} style={{ background: "transparent", border: "none", padding: 0, marginTop: "6px", color: T.accent, fontWeight: 700, fontSize: "12px", textDecoration: "none" }}>{cp.saibaMais}</button>
        </div>
      )}
      <input
        value={busca}
        onChange={(e) => setBusca(e.target.value)}
        placeholder="Buscar ticker..."
        aria-label="Buscar ticker no Radar"
        style={{ ...field, maxWidth: "260px", marginBottom: "10px" }}
      />
      <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap", marginBottom: "14px" }}>
        <span style={{ display: "inline-flex", alignItems: "center", gap: "6px", padding: "6px 10px", borderRadius: "999px", background: T.accentTint, border: `1px solid ${T.accent}`, color: T.accent, fontSize: "11px", fontWeight: 800, letterSpacing: "0.05em" }}>
          PERÍODO EM USO: {RADAR_PERIOD_LABEL[period] || period}{res ? " · " + res.periodBars + " pregões" : ""}
        </span>
        {res && res.scanAtLabel && (
          <span style={{ display: "inline-flex", alignItems: "center", gap: "6px", padding: "6px 10px", borderRadius: "999px", background: T.bgBase, border: `1px solid ${T.borderSubtle}`, color: T.textMuted, fontSize: "11px", fontWeight: 700 }}>
            {res.scanOrigem === "revalidação"
              ? "↻ Releitura após o fechamento"
              : res.scanAuto
                ? <><NavIcon id="radar" size={13} color="currentColor" />Varredura automática de hoje</>
                : "↻ Última varredura (manual)"} · {res.scanAtLabel}
          </span>
        )}
        {res && (
          <span style={{ fontSize: "12px", color: T.textFaint }}>
            {res.scanned}/{res.universeSize} ativos varridos{res.errors && res.errors.length ? " · " + res.errors.length + " sem dados" : ""}{/* Polish Radar: o servidor manda ISO cru (formato travado pelo guardião de fuso); a tela mostra "dd/mm hh:mm" e omite quando o chip de varredura acima já traz o mesmo carimbo. */}{res.scanAtLabel ? "" : " · " + String(res.timestamp || "").replace(/^\d{4}-(\d{2})-(\d{2})T(\d{2}:\d{2}).*$/, "$2/$1 $3")}
          </span>
        )}
      </div>

      {res && res.modelo && (
        <div style={{ ...card, padding: "13px 16px", marginBottom: "14px" }}>
          <button onClick={() => setShowModel(!showModel)} style={{ display: "flex", width: "100%", justifyContent: "space-between", alignItems: "center", background: "transparent", border: "none", color: T.textSecondary, fontSize: "12px", fontWeight: 800, letterSpacing: "0.05em", padding: 0 }}>
            {/* qa/34: título e corpo na voz do modo — "O veredito é sempre de
                estudo, nunca uma ordem" aparecia ATÉ na mesa do Operador. */}
            <span>{cp.comoAnalisaTitulo}</span><span style={{ color: T.accent }}>{showModel ? "−" : "+"}</span>
          </button>
          {showModel && (
            <div style={{ marginTop: "10px" }}>
              <p style={{ margin: "0 0 10px", color: T.textMuted, fontSize: "12px", lineHeight: 1.55 }}>
                {cp.comoAnalisaCorpo}
              </p>
              {res.modelo.map((m, i) => (
                <div key={i} style={{ padding: "8px 0", borderTop: i ? `1px solid ${T.borderFaint}` : "none" }}>
                  <div style={{ fontSize: "12px", fontWeight: 700 }}>{m.nome}</div>
                  <div style={{ fontSize: "12px", color: T.textMuted, lineHeight: 1.5, marginTop: "2px" }}>{m.descricao}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {st.busy && !res && (
        <div style={{ ...card, padding: `18px ${CARD_PAD_X}px`, marginBottom: "14px" }}>
          <SweepGauge progress={prog} label="Varrendo o universo…" steps={["carregando históricos para o cache", "calculando indicadores e setups", "rankeando por confluência"]} />
          <p style={{ margin: "10px 0 0", color: T.textMuted, fontSize: "12px", lineHeight: 1.5 }}>
            A primeira varredura do dia aquece o cache de todos os ativos; as próximas só atualizam a análise e voltam em segundos.
          </p>
        </div>
      )}
      {st.error && (
        <div style={{ ...card, padding: `16px ${CARD_PAD_X}px`, marginBottom: "14px", border: `1px solid ${T.negative}` }}>
          <div style={{ fontSize: "13px", fontWeight: 700, color: T.negative }}>A varredura falhou</div>
          <p style={{ margin: "6px 0 10px", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, whiteSpace: "pre-wrap" }}>{st.error}</p>
          <button onClick={() => run(period)} style={{ padding: "10px 16px", borderRadius: "8px", border: `1px solid ${T.accent}`, background: T.accentTint, color: T.accent, fontWeight: 700, fontSize: "13px" }}>Tentar de novo</button>
        </div>
      )}

      {buscaNorm && resultsFiltrados.length === 0 ? (
        <div style={{ ...card, padding: `16px ${CARD_PAD_X}px`, color: T.textMuted, fontSize: "13px" }}>
          {"Nenhum ativo encontrado para \"" + busca + "\"."}
        </div>
      ) : (
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(300px,1fr))", gap: "14px" }}>
        {resultsFiltrados.map((r) => {
          // UM ATIVO, UMA LEITURA: o preço/variação sai da MESMA fonte que a
          // Watchlist usa (/api/quotes). Antes o Radar injetava `r.close` e
          // `r.variacaoPeriodoPct` — a variação do PERÍODO INTEIRO (1 ano) — no
          // mesmo slot onde a Watchlist põe a variação do DIA, com a mesma
          // formatação e sem rótulo: TIMS3 aparecia −0,74% numa tela e −11,72%
          // na outra. Fora da watchlist não há cotação viva; aí mostramos o
          // fechamento do snapshot, dito com todas as letras.
          const qViva = (ctx.quotes || {})[r.ticker];
          const temCotacao = !!(qViva && qViva.price != null);
          const qR = temCotacao
            ? { price: qViva.price, change: qViva.change, error: false }
            : { price: r.close, change: null, error: false, fechamento: true,
                changePeriodo: r.variacaoPeriodoPct };
          const chColor = ((temCotacao ? qViva.change : r.variacaoPeriodoPct) || 0) >= 0 ? T.positive : T.negative;
          const [vColor, vBg] = REC_STYLE[r.veredito] || [T.textMuted, T.bgBase];
          const isOpen = openTicker === r.ticker;
          // FASE 3 (mock v2): posição no portfólio + presença na watchlist + plano do setup
          const posR = (data.positions || []).find((p) => p.t === r.ticker);
          const naWl = (data.watchlist || []).includes(r.ticker);
          // FASE 7 (F7.1) — Modo Operador: decisão direta + plano do servidor.
          // O plano vem SEMPRE no payload (determinístico, do setups.py); a UI
          // só o exibe neste modo — o Estudo permanece intocado.
          const operador = ctx.operador; // FIX-C21: lê a fonte única
          // qa/49 (v11, incremento 2): o Radar usa o CARD ÚNICO no cabeçalho
          // (identidade + preço + manchete). O corpo rico do Radar (plano,
          // confluence ring, aprofundar, critérios) segue como children.
          const decMr = decisaoDoModo(r, operador);
          const [decColorR, decBgR] = REC_STYLE[decMr] || [vColor, vBg];
          const nameR = (data.catalog.find((c) => c.t === r.ticker) || {}).n || r.ticker;
          // P&L pelo MESMO preço que o card exibe — senão o Radar mostra um
          // resultado e a Carteira mostra outro para a mesma posição.
          const precoR = temCotacao ? qViva.price : r.close;
          const pnlR = posR && precoR != null ? (precoR - posR.avg) * posR.qty : null;
          const pnlPctR = posR && precoR != null && posR.avg > 0 ? (precoR / posR.avg - 1) * 100 : null;
          // Fase 42 (HIER-02/D-09/D-01): o card passou a narrar plano,
          // contexto (regime+alinhamento+fundamento) e o lado do padrão — os
          // campos entram um a um, ainda SUBCONJUNTO explícito; `r` inteiro
          // continua proibido (reintroduziria no card campos que o Radar
          // decidiu não mostrar).
          const radarVm = { t: r.ticker, name: nameR, q: qR, chColor, sc: { spark: r.spark, confluencia: r.confluencia, melhorSetup: r.melhorSetup, setupHistorico: r.setupHistorico, setupElegivel: r.setupElegivel, close: r.close, plano: r.plano, setups: r.setups, regime: r.regime, gatilhoAlinhado: r.gatilhoAlinhado, fundamento: r.fundamento }, pos: posR, cur: precoR, pnl: pnlR, pnlPct: pnlPctR, fscore: r.fundamento && r.fundamento.score, decM: decMr, decColor: decColorR, decBg: decBgR, quotesLoading: false, operador, A: ctx.A, cp, data: ctx.data, didatica: ctx.didatica, overlayLivre: ctx.overlayLivre, isNovo: isNovo(r.ticker) };
          return (
            <AtivoCard key={r.ticker} vm={radarVm} contexto="radar">
              {/* Fase 42 (HIER-01/HIER-02): manchete+anel, timing, plano,
                  contexto e elegibilidade são renderizados pelo AtivoCard
                  (mesma ordem da Watchlist); aqui fica só a cauda do Radar.
                  "x/y critérios" saiu do cabeçalho (D-09) — os critérios
                  seguem em "+ Ver critérios do setup". */}
              {/* FASE 2 (2.1): jornada — aprofundar (N1) ou avaliar por completo (N2) */}
              <div style={{ display: "flex", gap: "8px", marginTop: "12px" }}>
                <button onClick={() => runDeep(r.ticker)} style={{ flex: 1, minHeight: "44px", padding: "8px", borderRadius: "10px", border: `1px solid ${T.accent}`, background: (deep[r.ticker] && deep[r.ticker].res) ? T.accent : T.accentTint10, color: (deep[r.ticker] && deep[r.ticker].res) ? T.onAccent : T.accent, fontWeight: 700, fontSize: "12px" }}>
                  {deep[r.ticker] && deep[r.ticker].loading ? "IA lendo…" : deep[r.ticker] && deep[r.ticker].res ? "Leitura da IA ✓" : cp.btnAprofundar}
                </button>
                {/* qa/34: CTA de monitoramento na voz do modo ("+ Watchlist" ×
                    "+ Monitorar") — antes hardcodado. */}
                {naWl ? (
                  <button disabled style={{ flex: 1, minHeight: "44px", padding: "8px", borderRadius: "10px", border: `1px solid ${T.borderSubtle}`, background: T.bgBase, color: T.textFaint, fontWeight: 700, fontSize: "12px" }}>
                    {cp.jaMonitorado}
                  </button>
                ) : (
                  <button onClick={() => ctx.A.addToWatchlist(r.ticker)} style={{ flex: 1, minHeight: "44px", padding: "8px", borderRadius: "10px", border: "none", background: T.accent, color: T.onAccent, fontWeight: 800, fontSize: "12px" }}>
                    {cp.btnAddMonitor}
                  </button>
                )}
              </div>
              {r.setups && r.setups.length > 0 && (
                <button onClick={() => {
                  if (!isOpen) track("setup_alert_opened", { ticker: r.ticker }); // qa/47 (Fase 2)
                  setOpenTicker(isOpen ? null : r.ticker);
                }} style={{ marginTop: "10px", background: "transparent", border: "none", color: T.accent, fontSize: "12px", fontWeight: 700, padding: 0 }}>
                  {isOpen ? "− Ocultar critérios" : "+ Ver critérios do setup"}
                </button>
              )}
              {isOpen && (r.setups || []).map((s, si) => {
                // ADR-017 Bloco 3/4 (Fase 8, Plano 04): histórico medido POR
                // SETUP (não só a confluência) — reusa o MESMO HistoricoPill
                // do nível ticker (Plano 08-03), com os números da janela
                // visíveis (compacto=false: esta é a superfície de estudo do
                // setup). "aposentado ≠ apagado" (ADR-017 Decisão 1): o setup
                // continua na lista, com nome/critérios intactos — nenhum
                // esmaecimento, risco ou remoção do item.
                const estadoSetup = historicoEstado(s.historico, s.aposentado);
                const modoJSSetup = operador ? "operador" : "estudo";
                // predicado IDÊNTICO ao gate real do 08-02 (_avaliar_entradas):
                // "elegivel is True" é a ÚNICA condição de "disponivel"; todo
                // o resto (inelegivel/insuficiente/nunca_medido/aposentado)
                // cai em "bloqueado" — a tela nunca promete mais que o gate.
                const estadoGate = estadoSetup === "elegivel" ? "disponivel" : "bloqueado";
                const refBrutoSetup = s.historico && (s.historico.medidoAte || s.historico.calculadoEm);
                const refYmdSetup = refBrutoSetup ? String(refBrutoSetup).slice(0, 10) : null;
                const hojeYmdSetup = (() => {
                  const d = new Date();
                  const p2 = (n) => String(n).padStart(2, "0");
                  return d.getFullYear() + "-" + p2(d.getMonth() + 1) + "-" + p2(d.getDate());
                })();
                const velhoSetup = historicoDesatualizado(s.historico, hojeYmdSetup);
                return (
                <div key={si} style={{ marginTop: "9px", padding: "10px 11px", borderRadius: "10px", background: T.bgBase, border: `1px solid ${T.borderFaint}` }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", fontSize: "12px", fontWeight: 700, flexWrap: "wrap" }}>
                    <span>{s.nome}</span>
                    <span style={{ display: "inline-flex", alignItems: "center", gap: "8px" }}>
                      <span style={{ fontFamily: MONO, color: T.textSecondary }}>{s.confluencia}%</span>
                      <HistoricoPill historico={s.historico} aposentado={s.aposentado} operador={operador} compacto={false} />
                    </span>
                  </div>
                  {refYmdSetup && (
                    <div style={{ marginTop: "4px", fontSize: "11px", color: velhoSetup ? T.textDim : T.textFaint }}>
                      {velhoSetup ? "⏱ " : ""}Medido até {refYmdSetup}
                    </div>
                  )}
                  {operador && (
                    <div style={{ marginTop: "4px", fontSize: "11px", lineHeight: 1.45, color: T.textMuted }}>
                      {entradaAutoTxt(modoJSSetup, estadoGate, { setup: s.nome, janelaRef: s.historico && s.historico.janelaRef })}
                    </div>
                  )}
                  {(s.criterios || []).map((cr, ci) => (
                    <div key={ci} style={{ display: "flex", gap: "7px", alignItems: "flex-start", marginTop: "6px", fontSize: "12px", lineHeight: 1.45 }}>
                      <span style={{ color: cr.ok ? T.positive : T.textFaint, fontWeight: 800, flex: "none" }}>{cr.ok ? "✓" : "○"}</span>
                      <span style={{ color: cr.ok ? T.textSecondary : T.textFaint }}>{cr.criterio}</span>
                    </div>
                  ))}
                </div>
                );
              })}
              {r.condicoes_detectadas && r.condicoes_detectadas.length > 0 && (
                <div style={{ display: "flex", flexWrap: "wrap", gap: "6px", marginTop: "11px" }}>
                  {r.condicoes_detectadas.slice(0, isOpen ? 99 : 3).map((cnd, i) => (
                    <span key={i} style={{ padding: "5px 9px", borderRadius: "999px", background: T.bgBase, border: `1px solid ${T.borderSubtle}`, color: T.textSecondary, fontSize: "11px", fontWeight: 600, lineHeight: 1.35 }}>{cnd}</span>
                  ))}
                  {!isOpen && r.condicoes_detectadas.length > 3 && (
                    <button onClick={() => setOpenTicker(r.ticker)} style={{ minHeight: "44px", padding: "5px 9px", borderRadius: "999px", background: "transparent", border: `1px dashed ${T.borderSubtle}`, color: T.textFaint, fontSize: "11px", fontWeight: 700 }}>+{r.condicoes_detectadas.length - 3} condições</button>
                  )}
                </div>
              )}
            </AtivoCard>
          );
        })}
      </div>
      )}

      <div style={{ ...card, padding: "13px 16px", marginTop: "16px", background: T.bgPanel }}>
        {/* FASE 7 (F7.1): no Modo Operador vale o aviso da persona (risco real) */}
        <div style={{ fontSize: "12px", color: T.accent, lineHeight: 1.55 }}>{ctx.operador ? DISCLAIMERS.operador : DISCLAIMERS.radar}</div>
      </div>
      {deepFor && <DeepModal t={deepFor} d={deep[deepFor] || {}} cp={cp} onClose={() => setDeepFor(null)} onAvaliar={() => { const t = deepFor; setDeepFor(null); ctx.openAvaliar(t); }} />}
    </div>
  );
}

// BLOCO B2 — SweepGauge: o "radar girando" do Boris+. Um componente para TODA
// operação longa. Dois modos: determinado (progress {feitos,total,atual,fase,
// ultimos} do /api/scan/progress) e indeterminado (steps: etapas nomeadas que
// rotacionam). Anel cônico com varredura, ticker pulsando no centro, contador
// e micro-log — a espera vira informação, não congelamento.
function SweepGauge({ progress, steps, label, compact }) {
  const [stepIx, setStepIx] = useState(0);
  useEffect(() => {
    if (!steps || !steps.length) return;
    const id = setInterval(() => setStepIx((i) => (i + 1) % steps.length), 1800);
    return () => clearInterval(id);
  }, [steps]);
  const det = progress && progress.total > 0;
  const pct = det ? Math.min(100, Math.round((progress.feitos / progress.total) * 100)) : null;
  const size = compact ? 44 : 92;
  const ring = det
    ? `conic-gradient(${T.accent} ${pct * 3.6}deg, ${T.borderFaint} 0deg)`
    : `conic-gradient(from 0deg, transparent 0deg, ${T.accent} 40deg, transparent 80deg)`;
  const center = det ? (progress.atual || "…") : (label || "…");
  return (
    <div role="status" aria-live="polite" style={{ display: "flex", alignItems: "center", gap: compact ? "10px" : "14px", padding: compact ? "2px 0" : "6px 0" }}>
      <div style={{ position: "relative", width: size, height: size, flex: "none" }}>
        <div style={{ position: "absolute", inset: 0, borderRadius: "50%", background: ring, animation: det ? "none" : "sweepspin 1.3s linear infinite" }} />
        <div style={{ position: "absolute", inset: compact ? "5px" : "8px", borderRadius: "50%", background: T.bgPanel, display: "flex", alignItems: "center", justifyContent: "center" }}>
          <span style={{ fontFamily: MONO, fontWeight: 800, fontSize: compact ? "9px" : "12px", color: T.accent, animation: "sweeppulse 1.2s ease-in-out infinite", maxWidth: "90%", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            {det ? center : (pct != null ? pct + "%" : "IA")}
          </span>
        </div>
      </div>
      <div style={{ minWidth: 0 }}>
        {det ? (
          <>
            <div style={{ fontSize: compact ? "12px" : "14px", fontWeight: 800 }}>
              {progress.fase || "varrendo"} <span style={{ fontFamily: MONO, color: T.accent }}>{progress.feitos}/{progress.total}</span>
            </div>
            {!compact && (progress.ultimos || []).length > 0 && (
              <div style={{ fontSize: "11px", color: T.textFaint, marginTop: "3px", fontFamily: MONO }}>
                {(progress.ultimos || []).join(" · ")}
              </div>
            )}
          </>
        ) : (
          <>
            <div style={{ fontSize: compact ? "12px" : "14px", fontWeight: 800 }}>{label || "Trabalhando…"}</div>
            {steps && steps.length > 0 && (
              <div style={{ fontSize: "11px", color: T.textMuted, marginTop: "3px" }}>{steps[stepIx]}</div>
            )}
          </>
        )}
      </div>
      <style>{`@keyframes sweepspin{to{transform:rotate(360deg)}}@keyframes sweeppulse{0%,100%{opacity:1}50%{opacity:0.45}}`}</style>
    </div>
  );
}

// FASE 2 (2.1) — leitura aprofundada da IA (N1) de UM ativo do Radar.
// Renderiza o JSON estruturado do analyze_deep: leitura por setup (critérios
// presentes/ausentes), cenários de ESTUDO, riscos, invalidação e o bloco
// educacional "Modelos utilizados". Vocabulário fixo — nunca ordem de operação.
// FASE 4 (1.4): seção colapsável do DeepModal — o resumo fica aberto; o resto
// abre sob demanda (mesmo padrão do "+ Modelos utilizados" que já existia).
function Fold({ title, count, children, open0 }) {
  const [open, setOpen] = useState(!!open0);
  return (
    <div style={{ marginBottom: "9px" }}>
      <button onClick={() => setOpen(!open)} style={{ background: "transparent", border: "none", color: T.accent, fontSize: "12px", fontWeight: 800, padding: 0, letterSpacing: "0.03em" }}>
        {(open ? "− " : "+ ") + title + (count != null ? " (" + count + ")" : "")}
      </button>
      {open && <div style={{ marginTop: "7px" }}>{children}</div>}
    </div>
  );
}

function DeepModal({ t, d, onClose, onAvaliar, cp }) {
  const [showModels, setShowModels] = useState(false);
  const r = d.res || {};
  const cen = r.cenarios || {};
  return (
    <div onClick={onClose} style={{ position: "fixed", inset: 0, zIndex: 55, background: T.scrim, display: "flex", alignItems: "center", justifyContent: "center", padding: "18px" }}>
      <div onClick={(e) => e.stopPropagation()} style={{ width: "100%", maxWidth: "520px", maxHeight: "86vh", display: "flex", flexDirection: "column", overflow: "hidden", ...card, borderRadius: "14px" }}>
        <div style={{ padding: "15px 18px", borderBottom: `1px solid ${T.borderSubtle}`, flexShrink: 0 }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px" }}>
            <div style={{ fontSize: "16px", fontWeight: 800, fontFamily: MONO }}>{cp ? cp.tituloLeituraIA(t) : t + " · leitura da IA"}</div>
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              {r.planoEstudo && <span style={{ padding: "4px 10px", borderRadius: "999px", background: T.accentTint, color: T.accent, fontSize: "11px", fontWeight: 800 }}>{r.planoEstudo}</span>}
              {/* FASE 4 (1.4): fechar SEMPRE visível — o rodapé pode sair da tela em leituras longas */}
              <button onClick={onClose} aria-label="Fechar" style={{ width: "44px", height: "44px", borderRadius: "999px", border: `1px solid ${T.borderSubtle}`, background: T.bgBase, color: T.textSecondary, fontSize: "15px", fontWeight: 700, lineHeight: 1, flexShrink: 0 }}>✕</button>
            </div>
          </div>
          <div style={{ fontSize: "12px", color: T.textMuted, marginTop: "4px" }}>
            {d.cache ? "Resultado do cache de hoje (sem custo de IA)" : "Aprofundamento educacional"}{r.confianca ? " · confiança " + r.confianca : ""}
          </div>
        </div>
        <div style={{ padding: "15px 18px", overflowY: "auto", flex: 1, minHeight: 0, WebkitOverflowScrolling: "touch", overscrollBehavior: "contain" }}>
          {d.loading && <SweepGauge label={t + " · leitura profunda"} steps={["consultando o histórico", "montando o pacote técnico", "IA lendo os setups detectados"]} />}
          {d.error && <div style={{ fontSize: "13px", color: T.negative, lineHeight: 1.5, whiteSpace: "pre-wrap" }}>{d.error}</div>}
          {!d.loading && !d.error && !r.resumo && !(r.leituraSetups || []).length && <div style={{ fontSize: "13px", color: T.textSecondary, lineHeight: 1.5 }}>Não há dados suficientes para concluir.</div>}
          {/* FASE 6 (fix 2): resumo renderizado em BLOCO (parágrafos, títulos e
              listas) — o MdInline colapsava quebras de linha e a leitura chegava
              "amassada". Se o servidor sinalizou parse parcial, avisa e oferece
              rodar de novo em vez de exibir texto quebrado como se fosse normal. */}
          {r.parseFalhou && (
            <div style={{ margin: "0 0 10px", padding: "9px 11px", borderRadius: "9px", background: T.accentTint10, border: `1px solid ${T.accent}`, fontSize: "12px", color: T.accent, lineHeight: 1.5 }}>
              A leitura veio incompleta do modelo (abaixo, o resumo recuperado). Toque em "Aprofundar com IA" de novo para a versão completa.
            </div>
          )}
          {r.resumo && <div style={{ margin: "0 0 12px", fontSize: "13px", color: T.textPrimary, lineHeight: 1.6 }}><Markdown text={r.resumo} /></div>}
          {(r.leituraSetups || []).length > 0 && (
          <Fold title="Leitura por setup" count={(r.leituraSetups || []).length}>
          {(r.leituraSetups || []).map((s, i) => (
            <div key={i} style={{ padding: "11px 12px", borderRadius: "10px", background: T.bgBase, border: `1px solid ${T.borderFaint}`, marginBottom: "9px" }}>
              <div style={{ fontSize: "13px", fontWeight: 800 }}>{s.setup}</div>
              {s.leitura && <div style={{ fontSize: "12px", color: T.textSecondary, lineHeight: 1.55, marginTop: "4px" }}><MdInline text={s.leitura} /></div>}
              {(s.criteriosPresentes || []).map((c, ci) => (
                <div key={"p" + ci} style={{ display: "flex", gap: "7px", marginTop: "5px", fontSize: "12px", lineHeight: 1.45 }}><span style={{ color: T.positive, fontWeight: 800 }}>✓</span><span style={{ color: T.textSecondary }}><MdInline text={c} /></span></div>
              ))}
              {(s.criteriosAusentes || []).map((c, ci) => (
                <div key={"a" + ci} style={{ display: "flex", gap: "7px", marginTop: "5px", fontSize: "12px", lineHeight: 1.45 }}><span style={{ color: T.textFaint, fontWeight: 800 }}>○</span><span style={{ color: T.textFaint }}><MdInline text={c} /></span></div>
              ))}
            </div>
          ))}
          </Fold>
          )}
          {(cen.alta || cen.baixa || cen.neutro) && (
            <Fold title="Cenários de estudo">
            <div style={{ marginBottom: "9px" }}>
              {cen.alta && <div style={{ fontSize: "12px", lineHeight: 1.55, marginBottom: "5px" }}><b style={{ color: T.positive }}>Alta:</b> <span style={{ color: T.textSecondary }}><MdInline text={cen.alta} /></span></div>}
              {cen.baixa && <div style={{ fontSize: "12px", lineHeight: 1.55, marginBottom: "5px" }}><b style={{ color: T.negative }}>Baixa:</b> <span style={{ color: T.textSecondary }}><MdInline text={cen.baixa} /></span></div>}
              {cen.neutro && <div style={{ fontSize: "12px", lineHeight: 1.55 }}><b style={{ color: T.textMuted }}>Neutro:</b> <span style={{ color: T.textSecondary }}><MdInline text={cen.neutro} /></span></div>}
            </div>
            </Fold>
          )}
          {(r.riscos || []).length > 0 && (
            <Fold title="Riscos" count={(r.riscos || []).length}>
            <div style={{ marginBottom: "9px" }}>
              {(r.riscos || []).map((x, i) => <div key={i} style={{ fontSize: "12px", color: T.textSecondary, lineHeight: 1.55, marginBottom: "4px" }}>• <MdInline text={x} /></div>)}
            </div>
            </Fold>
          )}
          {r.invalidacao && <div style={{ fontSize: "12px", lineHeight: 1.55, marginBottom: "9px" }}><b style={{ color: T.textSecondary }}>Invalidação da tese:</b> <span style={{ color: T.textMuted }}><MdInline text={r.invalidacao} /></span></div>}
          {(r.modelosUtilizados || []).length > 0 && (
            <div style={{ marginTop: "4px" }}>
              <button onClick={() => setShowModels(!showModels)} style={{ background: "transparent", border: "none", color: T.accent, fontSize: "12px", fontWeight: 700, padding: 0 }}>
                {showModels ? "− Modelos utilizados" : "+ Modelos utilizados (o que a IA usou e por quê)"}
              </button>
              {showModels && (r.modelosUtilizados || []).map((m, i) => (
                <div key={i} style={{ padding: "9px 0", borderTop: i ? `1px solid ${T.borderFaint}` : "none", marginTop: i ? "4px" : "8px" }}>
                  <div style={{ fontSize: "12px", fontWeight: 700 }}>{m.nome}</div>
                  <div style={{ fontSize: "12px", color: T.textMuted, lineHeight: 1.5, marginTop: "2px" }}><MdInline text={[m.oQueE, m.oQueMede && ("· Mede: " + m.oQueMede), m.limitacoes && ("· Limitações: " + m.limitacoes)].filter(Boolean).join(" ")} /></div>
                </div>
              ))}
            </div>
          )}
          {d.disclaimer && !d.loading && <div style={{ marginTop: "12px", fontSize: "11px", color: T.textFaint, lineHeight: 1.5 }}>{d.disclaimer}</div>}
        </div>
        <div style={{ padding: "13px 18px", paddingBottom: "calc(13px + env(safe-area-inset-bottom, 0px))", borderTop: `1px solid ${T.borderSubtle}`, display: "flex", gap: "9px", justifyContent: "flex-end", flexShrink: 0 }}>
          <button onClick={onClose} style={{ padding: "10px 16px", borderRadius: "8px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 600, fontSize: "13px" }}>Fechar</button>
          {/* Navegação só por clique explícito: o modal já é o resultado da análise profunda. */}
          <button onClick={onAvaliar} style={{ padding: "10px 16px", borderRadius: "8px", border: `1px solid ${T.borderSubtle}`, background: "transparent", color: T.accent, fontWeight: 600, fontSize: "13px" }}>Abrir na aba Mercado →</button>
        </div>
      </div>
    </div>
  );
}

// FASE 29 (D2) — card do flag de opção a descoberto em Preferências.
// Componente próprio (não inline em ConfigScreen) porque precisa de um
// useState (termoOpen) para o modal — mesma solução de ModoTrabalhoCard.
// Assimetria deliberada: LIGAR sempre passa pelo termo; DESLIGAR é um toque
// direto, sem modal, sem confirmação — mesma simetria de "voltar ao Estudo
// é livre" do Modo Operador (App.jsx:2240).
function OpcaoDescobertoCard({ ctx }) {
  const { data, A } = ctx;
  const c = data.config || {};
  const [termoOpen, setTermoOpen] = useState(false);
  const ligado = !!c.permitirOpcaoADescoberto;
  const onToggle = () => {
    if (!ligado) { setTermoOpen(true); return; } // LIGAR: sempre pelo termo
    A.saveConfig({ permitirOpcaoADescoberto: false }); // DESLIGAR: livre, sem modal
  };
  return (
    <div style={{ ...card, padding: `17px ${CARD_PAD_X}px`, marginBottom: "16px" }}>
      <div style={{ fontSize: "13px", fontWeight: 800, letterSpacing: "0.04em", color: T.accent }}>OPÇÕES A DESCOBERTO</div>
      <p style={{ margin: "6px 0 14px", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "560px" }}>
        O padrão desta conta é operar opção COM lastro de ações. Ligar isto libera abrir
        posição de opção SEM lastro, que pode perder o prêmio inteiro — inclusive por
        vencimento a zero, sem nenhum stop ter sido rompido.
      </p>
      <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
        <Toggle on={ligado} onClick={onToggle} label="Operar opções a descoberto" />
        <div style={{ fontSize: "13px", fontWeight: 600 }}>Operar opções a descoberto</div>
      </div>
      <div style={{ fontSize: "12px", color: T.textMuted, marginTop: "9px", lineHeight: 1.5 }}>
        {ligado
          ? <>Termo aceito em {(c.descobertoTermo || {}).aceitoEm ? String(c.descobertoTermo.aceitoEm).slice(0, 10) : "—"} (v{(c.descobertoTermo || {}).versao || "?"}).</>
          : <>Desligado — a compra a seco em Watchlist/Radar é recusada até você ligar aqui.</>}
      </div>
      {termoOpen && <TermoDescobertoModal ctx={ctx} onClose={() => setTermoOpen(false)} />}
    </div>
  );
}

function ConfigScreen({ ctx }) {
  const { data, A, themePref } = ctx;
  const c = data.config;
  const sectionTitle = { fontSize: "13px", fontWeight: 800, letterSpacing: "0.04em", color: T.accent };
  const seg = (on) => ({ flex: 1, padding: "10px", borderRadius: "8px", fontWeight: 600, fontSize: "13px", border: `1px solid ${on ? T.accent : T.borderSubtle}`, background: on ? T.accentTint : T.bgPanel, color: on ? T.accent : T.textMuted });
  return (
    <div>
      <h1 style={{ margin: "0 0 18px", fontSize: "22px", fontWeight: 700, fontFamily: DISPLAY }}>Preferências</h1>

      {/* Personalização — nome e aparência (tema) */}
      <div style={{ ...card, padding: `17px ${CARD_PAD_X}px`, marginBottom: "16px" }}>
        <div style={sectionTitle}>PERSONALIZAÇÃO</div>
        <div style={{ marginTop: "14px" }}>
          <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Seu nome</span>
          <input value={c.userName || ""} onChange={(e) => A.saveName(e.target.value)} placeholder="Como prefere ser chamado" maxLength={40} style={field} />
        </div>
        <div style={{ marginTop: "16px" }}>
          <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "8px" }}>Aparência</span>
          <div style={{ display: "flex", gap: "8px" }}>
            {[["light", "Claro"], ["dark", "Escuro"], ["system", "Sistema"]].map(([val, lab]) => (
              <button key={val} onClick={() => A.setTheme(val)} style={seg(themePref === val)}>{lab}</button>
            ))}
          </div>
          <div style={{ fontSize: "12px", color: T.textFaint, marginTop: "8px", lineHeight: 1.5 }}>
            "Sistema" segue o tema do iPhone. O tema escuro mantém a identidade da mesa; o claro é a versão legível dela.
          </div>
        </div>
      </div>

      {/* Objetivo 4: período de candles do gráfico e da análise */}
      <div style={{ ...card, padding: `17px ${CARD_PAD_X}px`, marginBottom: "16px" }}>
        <div style={sectionTitle}>PERÍODO DE DADOS (CANDLES)</div>
        <p style={{ margin: "6px 0 14px", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "560px" }}>
          Janela de candles exibida no gráfico e enviada à IA na análise. Os indicadores
          (médias, RSI, MACD…) seguem calculados sobre um histórico maior — só a janela
          exibida/analisada muda.
        </p>
        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
          {[["1mo", "1M"], ["3mo", "3M"], ["6mo", "6M"], ["1y", "1A"], ["2y", "2A"]].map(([val, lab]) => (
            <button key={val} onClick={() => A.saveConfig({ candlePeriod: val })} style={seg((c.candlePeriod || "1y") === val)}>{lab}</button>
          ))}
        </div>
      </div>

      {/* Orçamento inicial SIMULADO — vira o caixa e entra no contexto da IA */}
      <div style={{ ...card, padding: `17px ${CARD_PAD_X}px`, marginBottom: "16px" }}>
        <div style={sectionTitle}>ORÇAMENTO DE INVESTIMENTO</div>
        <p style={{ margin: "6px 0 14px", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "560px" }}>
          Quanto você quer simular como capital inicial. Vira o caixa da carteira e
          entra no contexto da IA, para que tamanho de posição, stop e alvo fiquem
          coerentes com este valor e com o seu perfil de risco.
        </p>
        <div style={{ display: "flex", gap: "10px", alignItems: "flex-end", flexWrap: "wrap" }}>
          <div style={{ flex: "1 1 200px" }}>
            <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>Orçamento disponível (R$)</span>
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <span style={{ fontFamily: MONO, color: T.textDim, fontSize: "15px" }}>R$</span>
              <input
                type="number" min="100" step="100" inputMode="decimal"
                value={Number.isFinite(data.config.initialBudget) ? data.config.initialBudget : 10000}
                onChange={(e) => { const v = parseFloat(e.target.value); A.saveBudget(Number.isFinite(v) ? v : 0); }}
                // Sair do campo não pode depender só do relógio de 600ms — os
                // outros campos deste mesmo padrão (model/baseUrl/serverUrl)
                // já flusheiam no blur; este era o único que não tinha.
                onBlur={A.flushCfg}
                style={{ ...field, fontFamily: MONO, fontWeight: 700, fontSize: "16px" }}
              />
            </div>
          </div>
          <button
            onClick={() => { if (window.confirm("Recomeçar do zero? A carteira volta ao orçamento (R$ " + money(data.config.initialBudget) + ") e zera posições e histórico.")) A.resetPortfolio(); }}
            style={{ padding: "11px 14px", borderRadius: "8px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textMuted, fontWeight: 600, fontSize: "13px", whiteSpace: "nowrap" }}
          >
            ↺ Recomeçar do zero
          </button>
        </div>
        <div style={{ fontSize: "11px", color: T.accent, marginTop: "10px" }}>{DISCLAIMERS.budget}</div>
      </div>

      {/* Perfil do operador — entra no prompt da IA */}
      {(() => {
        const pf = data.profile || {};
        const selStyle = { ...field, fontWeight: 600 };
        const Lab = ({ children }) => <span style={{ display: "block", fontSize: "12px", color: T.textMuted, marginBottom: "6px" }}>{children}</span>;
        return (
          <div style={{ ...card, padding: `17px ${CARD_PAD_X}px`, marginBottom: "16px" }}>
            <div style={sectionTitle}>PERFIL DO OPERADOR</div>
            <p style={{ margin: "6px 0 16px", color: T.textMuted, fontSize: "13px", lineHeight: 1.5, maxWidth: "560px" }}>
              Estes parâmetros compõem o prompt enviado à IA. As recomendações, o stop e o alvo passam a ser adaptados ao seu perfil — um conservador recebe leitura diferente de um agressivo para o mesmo ativo.
            </p>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(150px,1fr))", gap: "12px" }}>
              <label>
                <Lab>Perfil de risco</Lab>
                <select value={pf.risco || "moderado"} onChange={(e) => A.saveProfile({ risco: e.target.value })} style={selStyle}>
                  <option value="conservador">Conservador</option>
                  <option value="moderado">Moderado</option>
                  <option value="agressivo">Agressivo</option>
                </select>
              </label>
              <label>
                <Lab>Horizonte</Lab>
                <select value={pf.horizonte || "swing"} onChange={(e) => A.saveProfile({ horizonte: e.target.value })} style={selStyle}>
                  <option value="intraday">Intraday (day trade)</option>
                  <option value="swing">Swing (dias/semanas)</option>
                  <option value="posicao">Posição (semanas/meses)</option>
                </select>
              </label>
              <label>
                <Lab>Objetivo</Lab>
                <select value={pf.objetivo || "crescimento"} onChange={(e) => A.saveProfile({ objetivo: e.target.value })} style={selStyle}>
                  <option value="preservacao">Preservação de capital</option>
                  <option value="renda">Renda</option>
                  <option value="crescimento">Crescimento</option>
                </select>
              </label>
              <label>
                <Lab>Experiência</Lab>
                <select value={pf.experiencia || "intermediario"} onChange={(e) => A.saveProfile({ experiencia: e.target.value })} style={selStyle}>
                  <option value="iniciante">Iniciante</option>
                  <option value="intermediario">Intermediário</option>
                  <option value="avancado">Avançado</option>
                </select>
              </label>
              <label>
                <Lab>Tolerância a perda por operação (%)</Lab>
                <input type="number" min="0.5" max="20" step="0.5" value={pf.toleranciaPerdaPct ?? 2}
                  onChange={(e) => A.saveProfile({ toleranciaPerdaPct: Number(e.target.value) })}
                  style={{ ...field, fontFamily: MONO }} />
              </label>
            </div>
          </div>
        );
      })()}

      <OpcaoDescobertoCard ctx={ctx} />

      {/* Ponto único do aviso completo + boas-vindas */}
      <div style={{ display: "flex", gap: "10px", marginTop: "16px", flexWrap: "wrap" }}>
        <button onClick={ctx.openWelcomeAuth} style={{ flex: "1 1 160px", padding: "14px", borderRadius: "12px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 600, fontSize: "13px", display: "flex", alignItems: "center", justifyContent: "center", gap: "8px" }}>
          <LogoMark size={18} /> Tela de boas-vindas
        </button>
        <button onClick={A.openAbout} style={{ flex: "1 1 160px", padding: "14px", borderRadius: "12px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 600, fontSize: "13px", display: "flex", alignItems: "center", justifyContent: "center", gap: "8px" }}>
          <span aria-hidden style={{ fontWeight: 700, color: T.accent }}>ⓘ</span> Sobre · Aviso legal
        </button>
      </div>
      <div style={{ textAlign: "center", fontSize: "11px", color: T.textFaint, marginTop: "12px" }}>Boris+ · simulador educacional · {DISCLAIMERS.short}</div>
    </div>
  );
}

function CatalogModal({ ctx }) {
  const { data, catalogSel, setCatalogSel, addState, setAddState, A, wlQuota, catalogLimite, cp } = ctx;
  const painelRef = useDialogA11y(true, A.closeCatalog);
  const [tk, setTk] = useState("");
  const toggle = (t) => setCatalogSel((sel) => (sel.includes(t) ? sel.filter((x) => x !== t) : [...sel, t]));
  const submit = async () => {
    const v = tk.trim().toUpperCase();
    if (v.length < 4 || addState.busy) return;
    const ok = await A.addTicker(v);
    if (ok) setTk("");
  };
  return (
    <div onClick={A.closeCatalog} style={{ position: "fixed", inset: 0, zIndex: 50, background: T.scrim, display: "flex", alignItems: "center", justifyContent: "center", padding: "18px" }}>
      <div onClick={(e) => e.stopPropagation()} ref={painelRef} tabIndex={-1} className={REDUCE_MOTION ? undefined : "sheet-enter"} role="dialog" aria-modal="true" aria-label="Editar watchlist" style={{ outline: "none", width: "100%", maxWidth: "520px", maxHeight: "82vh", display: "flex", flexDirection: "column", ...card, borderRadius: "14px" }}>
        <div style={{ padding: "16px 18px", borderBottom: `1px solid ${T.borderSubtle}` }}>
          <div style={{ fontSize: "16px", fontWeight: 700 }}>Editar watchlist</div>
          <div style={{ fontSize: "13px", color: T.textMuted, marginTop: "3px" }}>
            {catalogSel.length} de {data.catalog.length} selecionados
            <QuotaSeg quota={wlQuota} count={catalogSel.length} prefix=" · " suffix={" do plano " + ((wlQuota && wlQuota.planId) || "free")} />
          </div>
        </div>

        <div style={{ padding: "12px 18px", borderBottom: `1px solid ${T.borderSubtle}` }}>
          {/* C-11 (REPORT-01): mesma correção de proveniência — validate_outcome
              consulta candle_provider.get_quote, que segue brapi→Yahoo (o
              mydata cobre só o histórico diário, get_history, ADR-020). */}
          <div style={{ fontSize: "12px", color: T.textMuted, marginBottom: "7px" }}>Adicionar outro ativo da B3 — digite o código; a existência é confirmada no provedor de cotações (brapi/Yahoo).</div>
          <div style={{ display: "flex", gap: "8px" }}>
            <input
              value={tk}
              onChange={(e) => { setTk(e.target.value.toUpperCase()); if (addState.msg || addState.limite) setAddState({ busy: false, msg: "", limite: null }); }}
              onKeyDown={(e) => { if (e.key === "Enter") submit(); }}
              placeholder="ex.: TAEE11"
              maxLength={8}
              aria-label="Adicionar ticker"
              style={{ ...field, fontFamily: MONO }}
            />
            <button onClick={submit} disabled={addState.busy || tk.trim().length < 4} style={{ padding: "0 16px", minHeight: "44px", borderRadius: "8px", border: `1px solid ${T.accent}`, background: T.accentTint, color: T.accent, fontWeight: 800, fontSize: "13px", display: "flex", alignItems: "center", gap: "7px", whiteSpace: "nowrap" }}>
              {addState.busy ? <Spinner size={13} /> : null}Validar e adicionar
            </button>
          </div>
          {addState.msg && <div style={{ marginTop: "8px", fontSize: "12px", color: addState.msg.startsWith("✓") ? T.positive : T.negative }}>{addState.msg}</div>}
          {/* 25-06: recusa por limite do plano, INLINE no ponto da tentativa
              (o campo de adicionar), em T.warn — não é erro técnico nem
              prejuízo. Ver `LimiteAtingido`. */}
          <LimiteAtingido erro={addState.limite} cp={cp} />
        </div>

        <div style={{ overflowY: "auto", padding: "12px 14px", display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(150px,1fr))", gap: "8px" }}>
          {data.catalog.map((cat) => {
            const on = catalogSel.includes(cat.t);
            const custom = !(data.custom == null) && (data.custom || []).some((x) => x.t === cat.t);
            return (
              <button key={cat.t} onClick={() => toggle(cat.t)} aria-pressed={on} style={{ textAlign: "left", padding: "10px 11px", borderRadius: "9px", border: `1px solid ${on ? T.accent : T.borderSubtle}`, background: on ? T.accentTint : T.bgPanel }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "6px" }}>
                  <span style={{ fontFamily: MONO, fontWeight: 700, fontSize: "14px", color: on ? T.accent : T.textPrimary }}>{cat.t}{custom ? " •" : ""}</span>
                  <span style={{ width: "16px", height: "16px", borderRadius: "5px", border: `1px solid ${on ? T.accent : T.borderSubtle}`, background: on ? T.accent : "transparent", color: T.onAccent, fontSize: "12px", fontWeight: 800, display: "flex", alignItems: "center", justifyContent: "center" }}>{on ? "✓" : ""}</span>
                </div>
                <div style={{ fontSize: "11px", color: T.textMuted, marginTop: "3px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{cat.n}</div>
              </button>
            );
          })}
        </div>
        <div style={{ padding: "14px 18px", borderTop: `1px solid ${T.borderSubtle}` }}>
          {/* 25-06: a recusa da gravação EM MASSA aparece junto do botão que a
              produziu — nunca como toast, que some antes de ser lido. */}
          <LimiteAtingido erro={catalogLimite} cp={cp} />
          <div style={{ display: "flex", gap: "8px", justifyContent: "flex-end", marginTop: catalogLimite ? "10px" : 0 }}>
          <button onClick={A.closeCatalog} style={{ padding: "10px 16px", borderRadius: "8px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 600, fontSize: "13px" }}>Cancelar</button>
          <button onClick={A.saveCatalog} style={{ padding: "10px 18px", borderRadius: "8px", border: `1px solid ${T.accent}`, background: T.accent, color: T.onAccent, fontWeight: 800, fontSize: "13px" }}>Salvar watchlist</button>
          </div>
        </div>
      </div>
    </div>
  );
}

// FASE 2 (2.2): quantidade sugerida (lotes de 100) pelo caixa e apetite de
// risco do onboarding — conservador 15%, moderado 25%, agressivo 40% do caixa.
function suggestedQty(cash, priceV, risco) {
  if (!priceV || priceV <= 0 || !cash || cash <= 0) return 100;
  const frac = risco === "conservador" ? 0.15 : risco === "agressivo" ? 0.4 : 0.25;
  const q = Math.floor((cash * frac) / priceV / 100) * 100;
  return Math.max(100, q);
}

function BuyModal({ ctx }) {
  const { buyModal, quotes, data, A, setBuyModal } = ctx;
  const painelRef = useDialogA11y(true, A.closeBuy);
  const t = buyModal.t;
  const q = quotes[t] || {};
  const name = (data.catalog.find((c) => c.t === t) || {}).n || t;
  const cost = (q.price || 0) * buyModal.qty;
  const ok = cost <= data.cash && q.price != null;
  // Fase 2 (MERC-02/03, D-01/T-02-30): SEMPRE ctx.mercado — fonte única do
  // badge (plano 02-05), nunca uma segunda consulta aqui. `fechado` decide o
  // disclaimer/pill de PENDENTE; `statusIndisponivel` mostra o aviso de nova
  // tentativa SEM bloquear o Confirmar (CLAUDE.md princípio 4: nunca chuta,
  // nunca trava por dado ausente).
  const fechado = ctx.mercado && ctx.mercado.aberto === false;
  const statusIndisponivel = !!(ctx.mercado && ctx.mercado.erro);
  // quick 261026-epr: prévia da proteção do MOTOR antes de comprar (fonte única
  // com a gravação em /api/buy). Números só do servidor; o usuário escolhe
  // gravar ou entrar sem stop/alvo (autorização explícita quando o motor não traçou).
  const modoP = ctx.operador ? "operador" : "estudo";
  const [previa, setPrevia] = useState({ status: "loading", m: null, motivo: null });
  const [recalcTick, setRecalcTick] = useState(0);
  const [gravar, setGravar] = useState(true);
  const [autoriza, setAutoriza] = useState(false);
  const [aviso, setAviso] = useState(null);
  const precoBruto = q.price != null ? q.price : null;
  // R2: o preço entra nas dependências já arredondado a 2 casas (tick de 1 centavo
  // refaz a prévia; ruído abaixo disso não) e a busca tem debounce de ~800 ms.
  const precoPrevia = precoBruto != null ? Math.round(precoBruto * 100) / 100 : null;
  const setupPrevia = (buyModal.meta && buyModal.meta.lado !== "baixa" && buyModal.meta.setup) || undefined;
  // R3: posição que já tem stop e alvo — o servidor mantém os marcos do usuário na soma de lote.
  const posAtual = (data.positions || []).find((p) => p.t === t);
  const mantemMarcos = !!(posAtual && posAtual.stop && posAtual.alvo) && !buyModal.reprevia;
  const primeiraBusca = useRef(true);
  useEffect(() => {
    if (mantemMarcos) { setPrevia({ status: "mantem", m: null, motivo: null }); return undefined; }
    // sem preço ainda = carregando (não é erro: não exige autorização)
    if (precoPrevia == null) { setPrevia({ status: "loading", m: null, motivo: null }); return undefined; }
    let vivo = true;
    setPrevia((p) => (p.status === "loading" ? p : { status: "loading", m: null, motivo: null }));
    const espera = primeiraBusca.current ? 0 : 800;
    primeiraBusca.current = false;
    const timer = setTimeout(() => {
      store.marcos(t, { compra: true, setup: setupPrevia, preco: precoPrevia })
        .then((m) => { if (vivo) setPrevia(m && m.valido ? { status: "ok", m, motivo: null } : { status: "invalid", m: m || null, motivo: (m && m.motivo) || null }); })
        .catch((e) => { if (vivo) setPrevia({ status: "error", m: null, motivo: (e && e.message) || null }); });
    }, espera);
    return () => { vivo = false; clearTimeout(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [t, setupPrevia, recalcTick, precoPrevia, mantemMarcos]);
  // R1: o servidor respondeu 409 `previa_mudou` — substitui a prévia pelos marcos novos,
  // volta a exigir marcação e avisa. Nada foi comprado.
  const reprevia = buyModal.reprevia;
  useEffect(() => {
    if (!reprevia) return;
    const m = reprevia.marcos || {};
    setPrevia(m.valido ? { status: "ok", m, motivo: null } : { status: "invalid", m, motivo: m.motivo || null });
    setGravar(true); setAutoriza(false); setAviso(reprevia.mensagem || null);
  }, [reprevia]);
  // R2: autorização vale só para o estado em que foi dada — status ou par stop/alvo mudou, zera.
  const parPrevia = previa.m ? previa.m.stop + "/" + previa.m.alvo : "";
  useEffect(() => { setAutoriza(false); }, [previa.status, parPrevia]);
  const previaOk = previa.status === "ok";
  const previaFalhou = previa.status === "invalid" || previa.status === "error";
  // "ok" + gravar marcado -> motor; "mantem" -> motor (servidor não troca os marcos); resto -> sem.
  const protecaoEscolhida = (previaOk && gravar) || previa.status === "mantem" ? "motor" : "sem";
  const exigeAutorizacao = previaFalhou || (previaOk && !gravar);
  const faltaAutorizacao = exigeAutorizacao && !autoriza;
  const previaEnviada = previaOk && gravar ? { stop: previa.m.stop, alvo: previa.m.alvo } : null; // SÓ para o servidor comparar (T-50-13)
  const mp = (k) => marcosPlanoTxt(modoP, k);
  return (
    <div onClick={A.closeBuy} style={{ position: "fixed", inset: 0, zIndex: 50, background: T.scrim, display: "flex", alignItems: "center", justifyContent: "center", padding: "18px" }}>
      <div onClick={(e) => e.stopPropagation()} ref={painelRef} tabIndex={-1} className={REDUCE_MOTION ? undefined : "sheet-enter"} role="dialog" aria-modal="true" aria-label={"Compra simulada de " + t} style={{ outline: "none", width: "100%", maxWidth: "420px", ...card, borderRadius: "14px", padding: "20px" }}>
        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: "10px" }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <div style={{ fontSize: "11px", color: T.textFaint, letterSpacing: "0.06em" }}>COMPRA SIMULADA</div>
              {fechado && <span style={{ padding: "3px 9px", borderRadius: "999px", background: "color-mix(in srgb, " + T.warn + " 14%, transparent)", color: T.warn, fontSize: "11px", fontWeight: 800, whiteSpace: "nowrap" }}>{ctx.cp.ordemPendentePill}</span>}
            </div>
            <div style={{ display: "flex", alignItems: "baseline", gap: "8px", marginTop: "3px" }}>
              <span style={{ fontFamily: MONO, fontWeight: 700, fontSize: "19px" }}>{t}</span>
              <span style={{ color: T.textMuted, fontSize: "13px" }}>{name}</span>
            </div>
          </div>
          <div style={{ textAlign: "right", fontFamily: MONO }}>
            <div style={{ fontSize: "10px", color: T.textFaint }}>PREÇO</div>
            <div style={{ fontSize: "16px", fontWeight: 600 }}>R$ {price(q.price)}</div>
          </div>
        </div>
        <div style={{ marginTop: "18px" }}>
          <div style={{ fontSize: "12px", color: T.textMuted, marginBottom: "8px" }}>Quantidade (lotes de 100)</div>
          <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
            <button onClick={() => setBuyModal((b) => ({ ...b, qty: Math.max(100, b.qty - 100) }))} aria-label="Diminuir" style={{ width: "44px", height: "44px", borderRadius: "9px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textPrimary, fontSize: "20px", fontWeight: 600 }}>−</button>
            <div style={{ flex: 1, textAlign: "center", fontFamily: MONO, fontSize: "22px", fontWeight: 600 }}>{buyModal.qty}</div>
            <button onClick={() => setBuyModal((b) => ({ ...b, qty: b.qty + 100 }))} aria-label="Aumentar" style={{ width: "44px", height: "44px", borderRadius: "9px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textPrimary, fontSize: "20px", fontWeight: 600 }}>+</button>
          </div>
        </div>
        <div style={{ display: "flex", justifyContent: "space-between", marginTop: "16px", padding: "12px 13px", background: T.bgBase, border: `1px solid ${T.borderSubtle}`, borderRadius: "9px", fontFamily: MONO }}>
          <span style={{ color: T.textMuted, fontSize: "13px" }}>Custo estimado</span>
          {/* Fase 23 (MOTION-02): o pulso é do VALOR da ordem que EXECUTOU.
              Pendente e rejeitada não passam por aqui (o portão está em
              confirmBuy/confirmSell), e o "Resultado estimado" (SellModal)
              nunca pulsa — sinal de sucesso sobre P&L negativo seria
              manipulação visual. */}
          <span className={buyModal.confirmado ? "value-pulse" : undefined} style={{ fontWeight: 700, fontSize: "15px" }}>{money(cost)}</span>
        </div>
        {!ok && q.price != null && <div style={{ fontSize: "12px", color: T.negative, marginTop: "8px" }}>Caixa insuficiente. Disponível: {money(data.cash)}</div>}
        {/* Achado ao vivo 2026-09-07 (staging, iPhone): o aviso de pendente
            vinha diluído no mesmo slot T.textFaint 11px da frase de execução
            tudo-ou-nada e o usuário passou batido — achou que a compra de
            100 ABEV3 tinha executado com o mercado fechado. Bloco próprio
            reusa a linguagem visual do pill PENDENTE (T.warn a 14%) pra dar
            peso de mudança de estado real (caixa já reservado agora). */}
        {fechado && <div style={{ marginTop: "8px", padding: "10px 12px", borderRadius: "9px", background: "color-mix(in srgb, " + T.warn + " 14%, transparent)", color: T.warn, fontSize: "13px", fontWeight: 700, lineHeight: 1.45 }}>{ctx.cp.ordemPendenteAvisoCompra(ctx.mercado.abertura)}</div>}
        <div style={{ fontSize: "11px", color: T.textFaint, marginTop: "8px" }}>{fechado ? "Esta simulação executa por completo ou não executa — não há preenchimento parcial de ordem." : "O preço final é o da cotação no momento da confirmação (servidor). Esta simulação executa por completo ou não executa — não há preenchimento parcial de ordem."}</div>
        {statusIndisponivel && (
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px", marginTop: "10px", padding: "9px 11px", borderRadius: "9px", background: "color-mix(in srgb, " + T.warn + " 12%, transparent)", border: `1px solid ${T.warn}` }}>
            <span style={{ fontSize: "12px", color: T.warn, lineHeight: 1.4 }}>{ctx.cp.mercadoStatusFalhouNaOrdem}</span>
            <button type="button" onClick={ctx.recarregarMercado} style={{ flex: "none", padding: "6px 10px", borderRadius: "7px", border: `1px solid ${T.warn}`, background: "transparent", color: T.warn, fontWeight: 700, fontSize: "12px" }}>↻ Tentar de novo</button>
          </div>
        )}
        <div style={{ marginTop: "12px", padding: "11px 12px", borderRadius: "9px", background: T.bgBase, border: `1px solid ${T.borderSubtle}` }}>
          {aviso && <div role="alert" style={{ marginBottom: "8px", padding: "8px 10px", borderRadius: "8px", background: "color-mix(in srgb, " + T.warn + " 14%, transparent)", color: T.warn, fontSize: "12px", fontWeight: 700, lineHeight: 1.45 }}>{aviso}</div>}
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px" }}>
            <span aria-live="polite" style={{ fontSize: "11px", fontWeight: 700, letterSpacing: "0.04em", color: T.textMuted }}>{previa.status === "loading" ? mp("modal_calculando") : mp("compra_previa_titulo")}</span>
            <button type="button" onClick={() => { setAutoriza(false); setAviso(null); setRecalcTick((n) => n + 1); }} disabled={previa.status === "loading" || previa.status === "mantem" || buyModal.confirmado} style={{ minHeight: 44, padding: "6px 10px", borderRadius: "8px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 600, fontSize: "12px" }}>{mp("compra_previa_recalcular")}</button>
          </div>
          {previaOk && (
            <>
              <div style={{ display: "flex", gap: "10px", marginTop: "8px", fontFamily: MONO }}>
                <div style={{ flex: 1 }}><div style={{ fontSize: "10px", color: T.textFaint }}>STOP</div><div style={{ fontWeight: 700, color: T.negative }}>R$ {price(previa.m.stop)}</div></div>
                <div style={{ flex: 1 }}><div style={{ fontSize: "10px", color: T.textFaint }}>ALVO</div><div style={{ fontWeight: 700, color: T.positive }}>R$ {price(previa.m.alvo)}</div></div>
                <div style={{ flex: 1 }}><div style={{ fontSize: "10px", color: T.textFaint }}>R:R</div><div style={{ fontWeight: 700 }}>{previa.m.rr != null ? String(previa.m.rr).replace(".", ",") + ":1" : "—"}</div></div>
              </div>
              {previa.m.precoRef != null && previa.m.calculadoEm && <div style={{ marginTop: "6px", fontSize: "11px", color: T.textFaint }}>{marcosPlanoTxt(modoP, "compra_previa_carimbo", { preco: price(previa.m.precoRef), hora: String(previa.m.calculadoEm).split(" ").pop() })}</div>}
              {previa.m.parecer && <div style={{ marginTop: "8px", fontSize: "12px", color: T.textSecondary, lineHeight: 1.5 }}>{previa.m.parecer}</div>}
              <label style={{ marginTop: "8px", minHeight: 44, display: "flex", alignItems: "flex-start", gap: "10px", fontSize: "12px", color: T.textSecondary, lineHeight: 1.5, cursor: "pointer" }}>
                <input type="checkbox" checked={gravar} onChange={(e) => { setGravar(e.target.checked); setAutoriza(false); }} style={{ width: 22, height: 22, flex: "0 0 auto", marginTop: 1 }} />
                <span>{mp("compra_gravar_protecao")}</span>
              </label>
            </>
          )}
          {previa.status === "mantem" && <div aria-live="polite" style={{ marginTop: "8px", fontSize: "12px", color: T.textSecondary, lineHeight: 1.5 }}>{mp("compra_previa_mantem_marcos")}</div>}
          {previaFalhou && <div aria-live="polite" style={{ marginTop: "8px", fontSize: "12px", color: T.textSecondary, lineHeight: 1.5 }}>{mp("compra_sem_protecao_motivo")}{previa.motivo ? " " + previa.motivo : ""}</div>}
          {exigeAutorizacao && (
            <label style={{ marginTop: "8px", minHeight: 44, display: "flex", alignItems: "flex-start", gap: "10px", fontSize: "12px", color: T.textSecondary, lineHeight: 1.5, cursor: "pointer" }}>
              <input type="checkbox" checked={autoriza} onChange={(e) => setAutoriza(e.target.checked)} style={{ width: 22, height: 22, flex: "0 0 auto", marginTop: 1 }} />
              <span>{mp("compra_sem_protecao_check")}</span>
            </label>
          )}
        </div>
        <div style={{ fontSize: "11px", color: T.textFaint, lineHeight: 1.4, marginTop: "10px" }}>{DISCLAIMERS.trade}</div>
        <div style={{ display: "flex", gap: "8px", marginTop: "16px" }}>
          <button onClick={A.closeBuy} style={{ flex: 1, padding: "11px", borderRadius: "9px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 600, fontSize: "14px" }}>Cancelar</button>
          <button onClick={() => A.confirmBuy(protecaoEscolhida, previaEnviada)} aria-describedby={faltaAutorizacao ? "buy-falta-autorizacao" : undefined} disabled={!ok || !!buyModal.confirmado || previa.status === "loading" || faltaAutorizacao} style={{ flex: 1.4, padding: "11px", borderRadius: "9px", border: `1px solid ${ok && !faltaAutorizacao ? T.positive : T.borderSubtle}`, background: ok && !faltaAutorizacao ? T.positive : T.knob, color: ok && !faltaAutorizacao ? T.confirmOkText : T.textFaint, fontWeight: 800, fontSize: "14px" }}>{ctx.cp.confirmarCompra}</button>
        </div>
        {faltaAutorizacao && <div id="buy-falta-autorizacao" style={{ marginTop: "8px", fontSize: "12px", color: T.textMuted, lineHeight: 1.4, textAlign: "right" }}>{mp("compra_falta_autorizacao")}</div>}
      </div>
    </div>
  );
}

// FASE 2 (2.4): venda simulada TOTAL ou PARCIAL (lotes de 100) com confirmação
// e prévia do resultado — espelha o BuyModal; o preço final é o do servidor.
function SellModal({ ctx }) {
  const { sellModal, setSellModal, quotes, data, A } = ctx;
  const painelRef = useDialogA11y(true, A.closeSell); // antes do `return null` (regra dos hooks)
  const t = sellModal.t;
  const pos = (data.positions || []).find((p) => p.t === t);
  if (!pos) return null;
  const q = quotes[t] || {};
  const cur = markPrice(q, pos);
  // Fase 14 (Plano 07, T-14-26): teto de venda é a quantidade LIVRE, nunca
  // `pos.qty` — a parte travada como lastro de uma CALL coberta não pode ser
  // vendida por aqui. `qtyLivre` é a FONTE ÚNICA (finance.js, gêmea de
  // `store.qty_livre`) — nenhuma subtração local. A guarda do servidor
  // (store.py:sell) continua existindo como segunda camada.
  const livre = qtyLivre(pos);
  const qty = livre > 0 ? Math.min(livre, Math.max(100, sellModal.qty)) : 0;
  const total = livre > 0 && qty >= livre; // "venda total" = vender tudo o que está LIVRE
  // Com trava ativa (qtyTravada > 0), vender tudo o que é LIVRE nunca fecha a
  // posição — sobra a parte travada em `positions`. `fechaAPosicao` só é true
  // quando não há nada travado (comportamento idêntico ao de antes do plano
  // 14-07 no caso comum). Rastreado por trace concreto (pos.qty=200,
  // qtyTravada=100 → livre=100 → total=true, mas a posição continua com 100
  // ações) — achado durante verificação, não estava no plano original.
  const fechaAPosicao = total && !(pos.qtyTravada > 0);
  const restam = pos.qty - qty;
  const valor = qty * cur;
  const pnl = (cur - pos.avg) * qty;
  const pnlColor = pnl >= 0 ? T.positive : T.negative;
  const step = (dir) => setSellModal((m) => ({ ...m, qty: Math.min(livre, Math.max(100, (m.qty || livre) + dir * 100)) }));
  // Fase 2 (MERC-02/03, D-01/T-02-30): mesmo par derivado do BuyModal, mesma
  // fonte única (ctx.mercado).
  const fechado = ctx.mercado && ctx.mercado.aberto === false;
  const statusIndisponivel = !!(ctx.mercado && ctx.mercado.erro);
  return (
    <div onClick={A.closeSell} style={{ position: "fixed", inset: 0, zIndex: 50, background: T.scrim, display: "flex", alignItems: "center", justifyContent: "center", padding: "18px" }}>
      <div onClick={(e) => e.stopPropagation()} ref={painelRef} tabIndex={-1} className={REDUCE_MOTION ? undefined : "sheet-enter"} role="dialog" aria-modal="true" aria-label={"Venda simulada de " + t} style={{ outline: "none", width: "100%", maxWidth: "420px", ...card, borderRadius: "14px", padding: "20px" }}>
        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: "10px" }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <div style={{ fontSize: "11px", color: T.textFaint, letterSpacing: "0.06em" }}>VENDA SIMULADA</div>
              {fechado && <span style={{ padding: "3px 9px", borderRadius: "999px", background: "color-mix(in srgb, " + T.warn + " 14%, transparent)", color: T.warn, fontSize: "11px", fontWeight: 800, whiteSpace: "nowrap" }}>{ctx.cp.ordemPendentePill}</span>}
            </div>
            <div style={{ display: "flex", alignItems: "baseline", gap: "8px", marginTop: "3px" }}>
              <span style={{ fontFamily: MONO, fontWeight: 700, fontSize: "19px" }}>{t}</span>
              <span style={{ color: T.textMuted, fontSize: "13px" }}>{pos.qty} cotas · PM R$ {price(pos.avg)}</span>
            </div>
          </div>
          <div style={{ textAlign: "right", fontFamily: MONO }}>
            <div style={{ fontSize: "10px", color: T.textFaint }}>PREÇO ATUAL</div>
            <div style={{ fontSize: "16px", fontWeight: 600 }}>R$ {price(cur)}</div>
          </div>
        </div>
        <div style={{ marginTop: "10px", fontSize: "12px", fontWeight: 400, color: T.textSecondary, lineHeight: 1.5 }}>{cartaoPosicaoTxt(ctx.operador ? "operador" : "estudo", "apoio_saida")}</div>
        <div style={{ marginTop: "18px" }}>
          <div style={{ fontSize: "12px", color: T.textMuted, marginBottom: "8px" }}>Quantidade a vender (lotes de 100)</div>
          <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
            <button onClick={() => step(-1)} aria-label="Diminuir" style={{ width: "44px", height: "44px", borderRadius: "9px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textPrimary, fontSize: "20px", fontWeight: 600 }}>−</button>
            <div style={{ flex: 1, textAlign: "center", fontFamily: MONO, fontSize: "22px", fontWeight: 600 }}>{qty}</div>
            <button onClick={() => step(1)} aria-label="Aumentar" style={{ width: "44px", height: "44px", borderRadius: "9px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textPrimary, fontSize: "20px", fontWeight: 600 }}>+</button>
          </div>
          <button onClick={() => setSellModal((m) => ({ ...m, qty: livre }))} disabled={livre <= 0} style={{ marginTop: "8px", width: "100%", minHeight: "44px", padding: "7px", borderRadius: "9px", border: `1px dashed ${total ? T.accent : T.borderSubtle}`, background: total ? T.accentTint10 : "transparent", color: total ? T.accent : T.textMuted, fontWeight: 700, fontSize: "12px" }}>
            {/* Com trava ativa, vender tudo o que está LIVRE nunca encerra a
                posição (sobra a parte travada) — dizer "TOTAL (encerra a
                posição)" nesse caso seria resultado apresentado de forma
                manipulada (CLAUDE.md). */}
            {fechaAPosicao ? "Venda TOTAL (encerra a posição)" : total ? "Vender tudo o disponível (" + livre + ")" : "Vender tudo (" + livre + ")"}
          </button>
          {/* Guardrail do repositório: stop/alvo NUNCA são vetados pela trava
              — só a VENDA é limitada aqui. Este aviso não desabilita nada
              fora deste modal. */}
          {pos.qtyTravada > 0 && (
            <div style={{ marginTop: "8px", fontSize: "11px", color: T.textMuted, lineHeight: 1.5 }}>{ctx.cp.avisoTravaNaVenda(pos.qtyTravada)}</div>
          )}
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: "6px", marginTop: "16px", padding: "12px 13px", background: T.bgBase, border: `1px solid ${T.borderSubtle}`, borderRadius: "9px", fontFamily: MONO }}>
          {/* Fase 23 (MOTION-02): o pulso é do VALOR da ordem que EXECUTOU.
              Pendente e rejeitada não passam por aqui (o portão está em
              confirmBuy/confirmSell) — ver comentário gêmeo no BuyModal. */}
          <div style={{ display: "flex", justifyContent: "space-between" }}><span style={{ color: T.textMuted, fontSize: "13px" }}>Valor estimado</span><span className={sellModal.confirmado ? "value-pulse" : undefined} style={{ fontWeight: 700, fontSize: "15px" }}>{money(valor)}</span></div>
          {/* "Resultado estimado" (P&L) nunca pulsa — sinal de sucesso sobre
              um prejuízo seria manipulação visual (CLAUDE.md). */}
          <div style={{ display: "flex", justifyContent: "space-between" }}><span style={{ color: T.textMuted, fontSize: "13px" }}>Resultado estimado</span><span style={{ fontWeight: 700, fontSize: "15px", color: pnlColor }}>{moneySigned(pnl)}</span></div>
        </div>
        {restam > 0 && <div style={{ fontSize: "11px", color: T.textMuted, marginTop: "8px", lineHeight: 1.5 }}>Venda parcial: ficam {restam} cotas com o mesmo preço médio.</div>}
        {/* Achado ao vivo 2026-09-07 (staging, iPhone): mesmo defeito do
            BuyModal — aviso de pendente diluído no slot T.textFaint 11px
            passava batido. Bloco próprio gêmeo, reusando a linguagem visual
            do pill PENDENTE (T.warn a 14%). */}
        {fechado && <div style={{ marginTop: "8px", padding: "10px 12px", borderRadius: "9px", background: "color-mix(in srgb, " + T.warn + " 14%, transparent)", color: T.warn, fontSize: "13px", fontWeight: 700, lineHeight: 1.45 }}>{ctx.cp.ordemPendenteAvisoVenda(ctx.mercado.abertura)}</div>}
        <div style={{ fontSize: "11px", color: T.textFaint, marginTop: "6px" }}>{fechado ? "Esta simulação executa por completo ou não executa — não há preenchimento parcial de ordem." : "O preço final é o da cotação no momento da confirmação (servidor). Registro vai para o histórico do ativo. Esta simulação executa por completo ou não executa — não há preenchimento parcial de ordem."}</div>
        {statusIndisponivel && (
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px", marginTop: "10px", padding: "9px 11px", borderRadius: "9px", background: "color-mix(in srgb, " + T.warn + " 12%, transparent)", border: `1px solid ${T.warn}` }}>
            <span style={{ fontSize: "12px", color: T.warn, lineHeight: 1.4 }}>{ctx.cp.mercadoStatusFalhouNaOrdem}</span>
            <button type="button" onClick={ctx.recarregarMercado} style={{ flex: "none", padding: "6px 10px", borderRadius: "7px", border: `1px solid ${T.warn}`, background: "transparent", color: T.warn, fontWeight: 700, fontSize: "12px" }}>↻ Tentar de novo</button>
          </div>
        )}
        <div style={{ fontSize: "11px", color: T.textFaint, lineHeight: 1.4, marginTop: "10px" }}>{DISCLAIMERS.trade}</div>
        <div style={{ display: "flex", gap: "8px", marginTop: "16px" }}>
          <button onClick={A.closeSell} style={{ flex: 1, padding: "11px", borderRadius: "9px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 600, fontSize: "14px" }}>Cancelar</button>
          <button onClick={A.confirmSell} disabled={livre <= 0 || !!sellModal.confirmado} style={{ flex: 1.4, padding: "11px", borderRadius: "9px", border: `1px solid ${livre > 0 ? T.negative : T.borderSubtle}`, background: livre > 0 ? T.negativeTint10 : T.bgPanel, color: livre > 0 ? T.negative : T.textFaint, fontWeight: 800, fontSize: "14px" }}>{ctx.cp.confirmarVenda}{fechaAPosicao ? " total" : " de " + qty}</button>
        </div>
      </div>
    </div>
  );
}

// v2: a tela solta de opções (OptionsScreen) e seu ajudante Metric foram
// removidos aqui — a camada de opções passou a viver DENTRO do AtivoCard
// (OpcoesCamada) e nada mais navegava até a tela: o botão de entrada saiu com
// a v2 e a rota `tab === "opcoes"` ficou órfã. O backend que ela consumia
// (/api/options/chain e /api/options/analyze) continua no ar.

/* --------------------------------- App ----------------------------------- */
export default function App() {
  const [data, setData] = useState(null);
  const [loadErr, setLoadErr] = useState(null);
  const [quotes, setQuotes] = useState({});
  const [quotesAt, setQuotesAt] = useState(null);
  const [quotesLoading, setQuotesLoading] = useState(false);
  const [tab, setTab] = useState("evolucao");
  const [carteiraView, setCarteiraView] = useState("main"); // main | historico | agente
  const [perfilView, setPerfilView] = useState("hub");       // hub | plano | config | ia | notificacoes | eficiencia | logs | guia
  const [guiaAbertura, setGuiaAbertura] = useState(null);     // {id, visao, n} quando o guia abriu pelo Bóris; null = Perfil → Ajuda (quick 261012-09v)
  // Zera ao sair do guia por qualquer caminho (voltar do sistema/swipe passam por subirNivel, não por onClose).
  useEffect(() => { if (tab !== "perfil" || perfilView !== "guia") setGuiaAbertura(null); }, [tab, perfilView]);
  const navigate = (t) => { setCarteiraView("main"); setPerfilView("hub"); setTab(t); };
  // Onda B (2026-10-08): nível das Opções relatado pelo filho (OpcoesScreen) e o "voltar" dele.
  const [opcoesNav, setOpcoesNav] = useState({ nivel: "hub", temTicker: false });
  const opcoesVoltarRef = useRef(null);
  const [radarNav, setRadarNav] = useState({ card: false, deep: false }); // Onda J: RadarScreen relata card aberto/DeepModal
  const radarFecharRef = useRef(null);
  // quick 261013-cqk (2026-10-13): CarteiraScreen relata a folha de detalhe da posição (camada "posicao") e registra como fechá-la.
  const [posicaoNav, setPosicaoNav] = useState(false);
  const posicaoFecharRef = useRef(null);
  // Fase 39 (NAV-01): pedido one-shot de aba inicial da tela Opções —
  // consumido e limpo pelo OpcoesScreen no mount; não é persistência (isso é
  // a Fase 40, ESTADO-01— que persiste em sessão via `opcoesMemoria` abaixo).
  const [opcoesAbaInicial, setOpcoesAbaInicial] = useState(null);
  // Fase 45 (D-05): ticker one-shot para abrir o painel de Oportunidades já
  // em t (botão "Encerrar estrutura…" do card). Validado contra a carteira no destino.
  const [opcoesAbrirTicker, setOpcoesAbrirTicker] = useState(null);
  // Fase 40 (ESTADO-01, D-01): memória em sessão do ticker + aba ativa da
  // tela Opções — sobrevive ao unmount/remount de OpcoesScreen (App.jsx,
  // linha do render abaixo) mas NÃO entra em deviceStore/serverStore (evita
  // o guardrail de paridade dos dois stores por um requirement que não pediu
  // persistência entre reloads). `escopoOpcoes` é a key que remonta a tela
  // na troca de escopo (login/logout/etc — cenário C2 do UI-SPEC).
  const [opcoesMemoria, setOpcoesMemoria] = useState(null); // { ticker, aba } | null
  const [escopoOpcoes, setEscopoOpcoes] = useState(0);
  // Fase 32 (32-02), Decisão A: flag monotônica que autoriza o hook de
  // curadoria a buscar — liga ao visitar Posições (carteiraView main) ou
  // Opções, NUNCA desliga, NUNCA liga sozinha em boot. Guarda
  // `if (curadoriaAtiva) return;` evita re-setar o mesmo valor a cada
  // render de tab/carteiraView.
  const [curadoriaAtiva, setCuradoriaAtiva] = useState(false);
  useEffect(() => {
    if (curadoriaAtiva) return;
    if (tab === "opcoes" || (tab === "carteira" && carteiraView === "main")) setCuradoriaAtiva(true);
  }, [tab, carteiraView]);
  // Chamado UMA vez — o resultado vai para ctx.curadoria, lido por
  // CarteiraScreen e (Plano 32-03) por OpcoesScreen (D-03: mesmo dado
  // alimenta a contagem em Posições e a lista em Opções).
  const curadoria = useCuradoria(curadoriaAtiva);
  const [analysis, setAnalysis] = useState({});
  const [expanded, setExpanded] = useState({});
  const [analysisModel, setAnalysisModel] = useState("completo");
  const [toast, setToast] = useState(null);
  const [catalogOpen, setCatalogOpen] = useState(false);
  const [catalogSel, setCatalogSel] = useState([]);
  const [buyModal, setBuyModal] = useState(null);
  const buyEnvioRef = useRef(false); // R7 (quick 261026-epr): envio de compra em voo (duplo toque)
  const [sellModal, setSellModal] = useState(null);   // FASE 2 (2.4): venda total/parcial com confirmação
  const [wlScan, setWlScan] = useState(null);          // FASE 2 (2.3): scan do STU restrito à watchlist
  const [wlScanLoading, setWlScanLoading] = useState(false);
  const [destaque, setDestaque] = useState({ stage: "idle" }); // FASE 2 (2.2): oportunidade do dia
  const [techFor, setTechFor] = useState(null);
  const [keyDraft, setKeyDraft] = useState("");
  const [test, setTest] = useState({ status: null, msg: "" });
  const [cycleBusy, setCycleBusy] = useState(false);
  const [addState, setAddState] = useState({ busy: false, msg: "", limite: null });
  // 25-06: recusa por limite da gravação EM MASSA da watchlist (PUT). Estado
  // separado do `addState` de propósito: são dois pontos de tentativa
  // diferentes dentro do mesmo modal (o campo de adicionar, no topo; o botão
  // de salvar, no rodapé) e o aviso tem de aparecer onde a pessoa tocou.
  const [catalogLimite, setCatalogLimite] = useState(null);
  // FASE 13 (13-03, CAP-06): par uso/limite da watchlist (QuotaSeg acima).
  // `undefined` = ainda não carregou (boot), `null` = falha ao confirmar
  // (nunca reexibe valor antigo), objeto `{ count, limit, planId }` = dado
  // real, lido ao vivo pelo store (sem cache local, D-05).
  const [wlQuota, setWlQuota] = useState(undefined);
  // Tema: preferência (dark|light|system) vinda da config; resolvido p/ dark|light.
  const sysDark = () => (typeof window !== "undefined" && window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)").matches : true);
  const [sysIsDark, setSysIsDark] = useState(sysDark);
  const [aboutOpen, setAboutOpen] = useState(false);
  const [tourOpen, setTourOpen] = useState(false);  // qa/38 (Help): tour de primeiro uso
  // Camada de entendimento: catálogo (buscado 1x) e a folha aberta no momento.
  // `didatica.ligada` vem do backend — desligar em produção é variável de
  // ambiente, não build de iOS.
  const [didatica, setDidatica] = useState(null);
  const [conceitoAberto, setConceitoAberto] = useState(null);  // {cid, dados}
  // Fase 38 (38-03): catálogo GENÉRICO da KB (kb.py) — fonte separada do
  // catálogo de conceitos.py acima (`didatica`). Três estados honestos:
  // `undefined` = carregando, `null` = falhou (a ConceitoSheet mostra erro
  // com retry — nunca lista parcial/inventada, princípio 4), objeto = pronto.
  const [kbCatalogo, setKbCatalogo] = useState(undefined);
  const [petOpen, setPetOpen] = useState(false);               // folha do pet (mascote)
  // F6: fonte ÚNICA que liga o pet — o FAB e o "Conversar agora" da
  // apresentação chamam a MESMA função (nunca duplicam a chamada que abre),
  // preservando o invariante "o pet só abre por ação explícita" que
  // `test_pet_ui.mjs` já trava contando ocorrências literais.
  const abrirPet = () => setPetOpen(true);
  // Quick 261012-09v (D4): "Me mostra esta tela" do PetSheet. Fecha a folha do Bóris, leva ao
  // Perfil → guia e passa o id da tela corrente (guiaIdDaTelaApp usa os estados do App, não
  // infere). `n` novo por toque remonta o GuiaTelas mesmo com o guia já aberto.
  const abrirGuiaDaTela = () => {
    const id = guiaIdDaTelaApp({ tab, carteiraView, opcoesNivel: opcoesNav && opcoesNav.nivel, operador: appMode === "operador" });
    setPetOpen(false);
    setGuiaAbertura((prev) => novaAberturaBoris(prev, id));
    setPerfilView("guia");
    setTab("perfil");
  };
  const [borisIntroOpen, setBorisIntroOpen] = useState(false); // F6: apresentação do Boris (1x)
  const [welcomeOpen, setWelcomeOpen] = useState(false);
  const [stopAlvoFor, setStopAlvoFor] = useState(null); // FASE 3: ticker do popup de stop/alvo (individual)
  const [stopAlvo, setStopAlvo] = useState({}); // FASE 3: resultados por ticker { loading, stop, alvo, explicacao, operar, error }
  // FASE 2: conta opcional. authUser=null => anônimo (app abre normalmente).
  const [authUser, setAuthUser] = useState(null);
  const [authOpen, setAuthOpen] = useState(false);
  const [welcomeAuthOpen, setWelcomeAuthOpen] = useState(false); // tela de abertura (login)
  // Fase 2 (MERC-01, D-08): status real do pregão — UM estado no root, ÚNICA
  // fonte para os dois pontos de render (WelcomeAuthScreen pré-login, Topbar
  // pós-login). null = 1ª consulta em voo (o badge não afirma nada enquanto
  // isso); { erro: true } = falha de rede (badge cai em "indisponível", nunca
  // "chuta" aberto/fechado — CLAUDE.md princípio 4). A rota é pública
  // (server/app/main.py:833), então a consulta roda ANTES de qualquer login.
  const [mercado, setMercado] = useState(null);
  // Fase 2 (02-06, T-02-30): ref para a MESMA função de consulta do efeito
  // abaixo — expor ctx.recarregarMercado (botão "tentar de novo" nos modais
  // de compra/venda quando o status falhou) sem criar uma segunda consulta
  // nem duplicar a lógica de aberto/fechado/indisponível.
  const consultarMercadoRef = useRef(null);
  useEffect(() => {
    let alive = true;
    const consultarMercado = async () => {
      try {
        const r = await store.marketStatus();
        if (alive) setMercado(r);
      } catch {
        // falha de rede não é erro do usuário: sem flash, cai em "indisponível".
        if (alive) setMercado({ erro: true });
      }
    };
    consultarMercadoRef.current = consultarMercado;
    consultarMercado();
    // Reconsulta quando o app volta pro primeiro plano — sem isso, quem
    // deixa a tela aberta desde antes da abertura veria "fechado" às 10h05.
    // Nome PRÓPRIO (não "onVisible" genérico): o guardião de
    // test_config_debounce_flush.mjs faz match posicional pelo primeiro
    // "onVisible" do arquivo — reusar o mesmo nome aqui quebraria aquele
    // teste ao "roubar" o match do efeito de flush do debounce, mais abaixo.
    const onVisibleMercado = () => { if (document.visibilityState === "visible") consultarMercado(); };
    document.addEventListener("visibilitychange", onVisibleMercado);
    window.addEventListener("focus", consultarMercado);
    // 60s é suficiente: a granularidade do dado é de minutos, não de segundos.
    const id = setInterval(consultarMercado, 60000);
    return () => {
      alive = false;
      document.removeEventListener("visibilitychange", onVisibleMercado);
      window.removeEventListener("focus", consultarMercado);
      clearInterval(id);
    };
  }, []);
  const tourShownRef = useRef(false); // qa/38 (Help): tour aparece 1x no 1º uso
  const welcomeShownRef = useRef(false);
  const borisIntroShownRef = useRef(false); // F6: apresentação do Boris aparece 1x por boot
  const themePref = (data && data.config && data.config.theme) || (typeof localStorage !== "undefined" && localStorage.getItem("b3-theme")) || "dark";
  const themeKey = themePref === "system" ? (sysIsDark ? "dark" : "light") : themePref;
  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const on = (e) => setSysIsDark(e.matches);
    try { mq.addEventListener("change", on); } catch { mq.addListener(on); }
    return () => { try { mq.removeEventListener("change", on); } catch { mq.removeListener(on); } };
  }, []);
  // FASE 8B (B2): o modo é uma CLASSE por cima do tema — os overrides de
  // var(--x) trocam a identidade inteira (verde-mercado × âmbar/azul) e o
  // theme-color/status bar acompanham.
  const appMode = (data && data.config && data.config.appMode) === "operador" ? "operador" : "estudo";
  const carregarDiaNaBolsaRef = useRef(null); // Fase 51: o handler do toque no push (registrado 1x no boot) lê a versão atual
  // FASE 8B (B1): fraseologia por modo — definida ANTES do useMemo(A), que a
  // usa em toasts (recriado junto, pois deriva de `data`, que está nas deps).
  const cp = copyFor(appMode);
  useEffect(() => {
    if (typeof document === "undefined") return;
    const html = document.documentElement;
    html.classList.remove("b3-theme-dark", "b3-theme-light");
    html.classList.add("b3-theme-" + themeKey);
    // transição suave APENAS durante a troca de identidade
    if (html.classList.contains("b3-mode-operador") !== (appMode === "operador")) {
      html.classList.add("b3-mode-switch");
      setTimeout(() => html.classList.remove("b3-mode-switch"), 450);
    }
    html.classList.toggle("b3-mode-operador", appMode === "operador");
    try { localStorage.setItem("b3-theme", themePref); } catch { /* ignore */ }
    try {
      const meta = document.querySelector('meta[name="theme-color"]');
      // Lê o bgBase que a UI está de fato usando (tema × modo) em vez de
      // repetir hex à mão — era assim que o #f3f4f7 do light antigo sobrevivia
      // aqui depois da paleta mudar, e que o Operador no tema CLARO pintava a
      // barra do navegador de escuro (usava o bgBase do Operador dark sempre).
      const esquema = appMode === "operador"
        ? { ...PALETTE[themeKey], ...MODE_OPERADOR[themeKey] }
        : PALETTE[themeKey];
      if (meta) meta.setAttribute("content", esquema.bgBase);
    } catch { /* ignore */ }
  }, [themeKey, themePref, appMode]);
  const cfgTimer = useRef(null);
  // Bug confirmado (2026-08-09): orçamento (e nome, e qualquer campo editado
  // via editConfig) definido e perdido no restart. O debounce de 600ms só
  // guardava o TIMER, não o PATCH pendente — três caminhos descartavam a
  // escrita sem nunca mandá-la pro store: (1) saveConfig cancelava o timer
  // pendente de outro campo sem enviá-lo, então editar orçamento e em
  // seguida tocar em candlePeriod/provider/model perdia o orçamento em
  // silêncio; (2) fechar/backgroundear o app dentro da janela de 600ms mata
  // o setTimeout sem nunca escrever — exatamente o que "reiniciar do zero
  // logo depois de mudar o valor" testa; (3) o campo de orçamento não tinha
  // onBlur, então sair do campo não flusheava nada. cfgPending guarda o
  // patch acumulado; flushCfg() (definido em A, abaixo) é o único lugar que
  // decide "hora de mandar" — chamado pelo timer, por saveConfig antes de
  // aplicar o próprio patch, pelo onBlur do campo, e pelo listener de
  // background/app-state. Sem isso, closures diferentes.
  const cfgPending = useRef(null);
  const cycleRef = useRef(null);
  // Quick 261013-vai (2026-10-14), D3/D4: ref espelho de `mercado` para o setInterval do modo
  // autônomo e para os A.* de opções lerem o pregão SEM pôr `mercado` nas deps do useMemo de A
  // (guardadas por test_wiring_deps.mjs).
  const mercadoRef = useRef(null);
  mercadoRef.current = mercado;
  // Pull-to-refresh (mobile) sobre o scroller principal.
  const mainRef = useRef(null);
  const [pullY, setPullY] = useState(0);
  const pullYRef = useRef(0); pullYRef.current = pullY;
  const refreshRef = useRef(null);

  const flash = useCallback((msg) => {
    setToast(msg);
    setTimeout(() => setToast((cur) => (cur === msg ? null : cur)), 2600);
  }, []);

  // Objetivo 2: notificações locais aparecem MESMO com o app aberto. No iOS o
  // banner do sistema é suprimido em foreground; aqui mostramos um aviso in-app
  // (toast) quando uma notificação dispara com o app aberto. A notificação do
  // sistema segue valendo para quando o app está em segundo plano.
  useEffect(() => {
    notify.setForegroundHandler((title, body) => flash(body ? (title + " — " + body) : title));
    notify.setup();
    return () => notify.setForegroundHandler(null);
  }, [flash]);

  const loadState = useCallback(async () => {
    try {
      const s = await store.getState();
      setData(s);
      if (s.analyses && typeof s.analyses === "object") {
        const seed = {};
        for (const t of Object.keys(s.analyses)) {
          const a = s.analyses[t] || {};
          seed[t] = { loading: false, text: a.text || a.analysis || "", markdown: a.markdown || a.text || a.analysis || "", kpis: a.kpis || null, detail: a.detail || null, proposal: a.proposal || null, model: a.model || null, modelLabel: a.modelLabel || null, technicalContext: a.technicalContext || null, candlesSentToLLM: a.candlesSentToLLM || null, snapshotId: a.snapshotId || null, snapshotAt: a.snapshotAt || null, promptFp: a.promptFp || null, fundamento: a.fundamento || null, confiancaFinal: a.confiancaFinal || null, rebaixadoPorFundamento: !!a.rebaixadoPorFundamento, at: a.at || null };
        }
        if (Object.keys(seed).length) setAnalysis((cur) => ({ ...seed, ...cur }));
      }
      setLoadErr(null);
    } catch (e) {
      setLoadErr(e.message || String(e));
    }
  }, []);

  const refreshQuotes = useCallback(async () => {
    setQuotesLoading(true);
    try {
      const r = await store.getQuotes();
      setQuotes(r.quotes || {});
      setQuotesAt(r.at || null);
    } catch (e) {
      flash("Cotações: " + (e.message || e));
    } finally {
      setQuotesLoading(false);
    }
  }, [flash]);

  // FASE 13 (13-03, CAP-06): mesma cadência de refreshQuotes (chamada de rede
  // a cada disparo, sem cache) — falha explícita vira `null` (estado
  // indisponível), nunca mantém o valor anterior nem chuta um número.
  const refreshWlQuota = useCallback(async () => {
    try { setWlQuota(await store.watchlistQuota()); } catch { setWlQuota(null); }
  }, []);

  useEffect(() => {
    track("session_start", { trigger: "boot" }); // qa/47 (Fase 2)
    loadState();
  }, [loadState]);
  // qa/audit-2026-08-08: getState() só rodava no boot — qualquer mudança feita
  // só do lado do servidor (Operador autônomo com o app fechado, opção
  // negociada, reset por outro aparelho da mesma conta) nunca voltava pra
  // tela até a próxima compra/venda LOCAL. Reconfirma o estado sempre que o
  // app volta pro primeiro plano: `visibilitychange` cobre o navegador; no
  // iOS nativo o WKWebView nem sempre dispara esse evento de forma confiável
  // ao voltar de segundo plano, então soma-se o listener do plugin
  // `@capacitor/app` (import dinâmico — só existe runtime no nativo).
  useEffect(() => {
    // Bug confirmado (2026-08-09): orçamento (e outros campos deste debounce)
    // editado e perdido no restart — "reiniciar do zero logo depois de mudar
    // o valor" mata o setTimeout pendente de flushCfg ANTES dos 600ms, e a
    // escrita nunca chega no store. Indo pra SEGUNDO PLANO — o instante em
    // que o app pode ser encerrado a qualquer momento — flusheia o que
    // estiver pendente. Mesmo par de fontes que já cobre "voltar pro
    // primeiro plano" logo abaixo: visibilitychange no navegador,
    // appStateChange no WKWebView (nem sempre dispara visibilitychange).
    const onVisible = () => {
      if (document.visibilityState === "visible") { track("session_start", { trigger: "resume" }); loadState(); } // qa/47
      else { track("session_end"); flushAnalytics(); if (flushCfgRef.current) flushCfgRef.current(); } // qa/47: flush antes de ir a background — no iOS o processo pode ser encerrado logo depois
    };
    document.addEventListener("visibilitychange", onVisible);
    let removeAppListener = null;
    if (isNative) {
      import("@capacitor/app").then(({ App: CapApp }) => {
        CapApp.addListener("appStateChange", ({ isActive }) => {
          if (isActive) { track("session_start", { trigger: "resume" }); loadState(); } // qa/47
          else { track("session_end"); flushAnalytics(); if (flushCfgRef.current) flushCfgRef.current(); } // qa/47
        })
          .then((h) => { removeAppListener = () => h.remove(); });
      }).catch(() => { /* plugin ausente: visibilitychange segue cobrindo */ });
    }
    return () => {
      document.removeEventListener("visibilitychange", onVisible);
      if (removeAppListener) removeAppListener();
    };
  }, [loadState]);
  // Controles de voz da tela de config do Boris (1º e 2º) chegam em
  // vozBoris.js por SETTER, não por prop — BorisChat já recebe
  // falarTexto/calarVoz como import direto do módulo, não via ctx, então
  // prop-drilling exigiria mudar essa cadeia inteira. Mesmo padrão de
  // setApiBase/setAuthToken (api.js/sync.js): módulo externo, sincronizado
  // aqui sempre que a config muda.
  useEffect(() => {
    if (!data || !data.config) return;
    setVozConfig({ ativa: data.config.vozAtiva !== false, vozId: data.config.vozId || "" });
  }, [data && data.config && data.config.vozAtiva, data && data.config && data.config.vozId]);
  // Quick 261209-psh (auditoria 2026-12-09, A4): com conta e permissão JÁ
  // concedida, o token APNs é (re)registrado sozinho a cada login/boot — antes
  // só o botão "Ativar push" registrava, e reinstalar o app ou a Apple renovar
  // o token deixava a conta sem aparelho (o push do stop morria calado).
  // `silent` só LÊ a permissão: nunca pergunta sem gesto do usuário. Falha aqui
  // é silenciosa de propósito — o diagnóstico mora no Perfil → Push.
  useEffect(() => {
    if (!isNative || !(authUser && authUser.id)) return;
    notify.registerPush((tk) => store.registerPushToken(tk), { silent: true })
      .catch(() => { /* best-effort: o botão manual segue disponível */ });
  }, [authUser && authUser.id]);
  // Toque no aviso de condição atingida → a tela do ativo, não a aba inicial.
  // Registrado UMA vez, no boot. `reservarDonoProativo` garante que, se for a
  // estreia da pessoa no conceito, a explicação venha com os números do ativo
  // que a interrompeu — e não do primeiro card que a rede devolver.
  useEffect(() => {
    notify.onPushTap(async (t, kind) => {
      if (kind === "fechamento") {
        // Fase 51: resumo das 17:15 — abre o Acompanhar (sem ticker).
        track("notification_tapped", { kind });
        setTab("evolucao");
        if (carregarDiaNaBolsaRef.current) carregarDiaNaBolsaRef.current();
        return;
      }
      track("notification_tapped", { ticker: t, kind }); // qa/47 (Fase 2)
      // O universo do push é watchlist ∪ POSIÇÕES, mas a tela lista só a
      // watchlist — e "tem posição, não está na watchlist" é estado normal
      // (o modal do catálogo SUBSTITUI a lista inteira). Sem garantir o ativo
      // aqui, o toque levaria a uma tela sem ele em lugar nenhum.
      try {
        const s = await store.getState();
        const wl = (s && s.watchlist) || [];
        if (!wl.includes(t)) await store.putWatchlist([...wl, t]);
      } catch { /* sem rede o scroll falha; a navegação ainda vale */ }
      setTab("mercado");
      // A reserva da eleição só vale se o card EXISTE. Reservar antes de
      // confirmar prenderia `_proativoDono` num ticker que nunca monta, e
      // nenhum outro card conseguiria abrir a folha proativa até a pessoa
      // deslogar — o push mataria a estreia da camada que ele alimenta.
      for (const ms of [300, 1200]) {
        setTimeout(() => {
          const el = document.getElementById("ativo-" + t);
          if (!el) return;
          reservarDonoProativo(t);
          el.scrollIntoView({ behavior: "smooth", block: "center" });
        }, ms);
      }
    });
  }, []);
  // Camada de entendimento: catálogo buscado UMA vez por modo. Custo zero (é
  // texto determinístico do backend, sem LLM). Falha aqui é silêncio proposital
  // — sem catálogo o app segue inteiro, apenas sem as afordâncias de explicação.
  const modoApp = appMode; // FIX-C21: lê a fonte única (variável local desta função)
  useEffect(() => {
    let alive = true;
    store.conceitos(modoApp)
      .then((r) => { if (alive) setDidatica(r); })
      .catch(() => { if (alive) setDidatica({ ligada: false, conceitos: [] }); });
    return () => { alive = false; };
  }, [modoApp]);
  // Fase 38 (38-03): catálogo da KB (kb.py) — fonte separada, buscado igual
  // (1x por modo, custo zero). `carregarKb` fica memoizada em `modoApp` para
  // poder ser reusada como retry explícito via ctx.recarregarKb (mesmo padrão
  // de ctx.recarregarMercado), sem duplicar a lógica de busca.
  const carregarKb = useCallback(() => {
    let alive = true;
    setKbCatalogo(undefined);
    store.kbCatalogo(modoApp)
      .then((r) => { if (alive) setKbCatalogo(catalogoKbValido(r) ? r : null); })
      .catch(() => { if (alive) setKbCatalogo(null); });
    return () => { alive = false; };
  }, [modoApp]);
  useEffect(() => {
    return carregarKb();
  }, [modoApp]);
  // qa/38 (Help): abre o 1º uso UMA vez — depois que o portão de abertura (login)
  // fecha e só se `tourSeen` ainda não foi marcado. Guardado por ref para não
  // reabrir. Quick 261012-09v: o que abre é o Guia de treinamento em Boas-vindas;
  // rever = Perfil → Ajuda → Guia de treinamento.
  useEffect(() => {
    if (tourShownRef.current || !data || !data.config) return;
    if (welcomeAuthOpen || welcomeOpen) return;      // espera o portão fechar
    // 2026-10-13 (quick 261013-cqk, orquestrador): o efeito do portão de login (boot
    // gate) roda DEPOIS deste no mesmo ciclo; sem esta guarda o guia abria com
    // welcomeAuthOpen ainda false e, no z 1100, cobria a tela de login (o TourModal
    // antigo, z 75, ficava escondido atrás dela). welcomeShownRef só fica true quando
    // o portão já foi decidido (aberto, ou sessão restaurada).
    if (!welcomeShownRef.current) return;
    tourShownRef.current = true;
    if (!data.config.tourSeen) setTourOpen(true);
  }, [data, welcomeAuthOpen, welcomeOpen]);
  // F6: apresenta o Boris UMA vez, na primeira vez que a pessoa chega na aba
  // inicial (Mercado/Watchlist) depois que o portão de abertura fecha — e só
  // se a camada de entendimento estiver ligada nesta conta (sem `didatica`
  // não há FAB para explicar). Mesmo portão de overlays que `ctx.overlayLivre`
  // usa (tour incluído: a intro espera o tour terminar, nunca some por cima
  // dele) para não abrir em cima de outra folha. Guardado por ref — decide
  // uma vez por boot e nunca reavalia (não reabre ao voltar pra Mercado).
  useEffect(() => {
    if (borisIntroShownRef.current || !data || !data.config) return;
    if (tourOpen || aboutOpen || welcomeOpen || welcomeAuthOpen || conceitoAberto || petOpen) return; // espera o portão fechar
    if (tab !== "mercado") return;             // só na aba inicial (Watchlist)
    if (!(didatica && didatica.ligada)) return; // só com a camada de entendimento ligada
    borisIntroShownRef.current = true;
    if (!data.config.borisIntroVisto) setBorisIntroOpen(true);
  }, [data, tourOpen, aboutOpen, welcomeOpen, welcomeAuthOpen, conceitoAberto, petOpen, tab, didatica]);
  // FASE 3.3a — ao abrir o app, resume as ações do agente server-side desde a
  // última visita (agentLog vs. agent.lastSeenAt) com notificação local.
  const agentSummaryDone = useRef(false);
  useEffect(() => {
    if (!data || agentSummaryDone.current) return;
    agentSummaryDone.current = true;
    try {
      const log = data.agentLog || [];
      const seen = (data.agent || {}).lastSeenAt || "";
      const news = seen ? log.filter((e) => (e.at || e.time || "") > seen) : log;
      const acts = news.filter((e) => e.kind === "buy");
      // 260824-i45 (item 5): SEM banner de sistema aqui. Este bloco roda no
      // BOOT, com o app em primeiro plano e a qualquer hora — era a segunda
      // fonte de "notificação fora do pregão", e para eventos que já
      // aconteceram horas antes. O recap NÃO se perde: `flash` continua
      // mostrando in-app, e no nativo `notify.send` já caía no mesmo
      // `_emitForeground` → handler registrado neste mesmo componente. Some o
      // banner redundante, fica a informação.
      // A guarda de pregão NÃO se aplica a este bloco de propósito: ele é um
      // RESUMO do que já passou, disparado pela própria pessoa ao abrir o app
      // — gatear por horário faria quem abre às 19h nunca saber que o agente
      // operou.
      if (acts.length > 0) {
        const msg = "O agente fez " + acts.length + " ação(ões) simulada(s) desde sua última visita — veja em Automatizar.";
        flash(msg);
      }
      // Fase 2 (MERC-02..04, T-02-36): ordem pendente auto-cancelada na
      // abertura (preço subiu e o caixa reservado não cobriu mais o custo,
      // pending_orders.py) é a ÚNICA forma de uma pendente sumir sem o
      // usuário ter pedido — sem este toast (e sem o push do plano 02-03)
      // só apareceria no Diário do Operador, tela de diagnóstico, não
      // caminho de usuário do Modo Estudo. Filtra pela TAG (não por
      // `kind === "warn"` solto — outros avisos do Operador também usam
      // `warn` e não devem virar toast aqui) e usa `e.text` INTEIRO: o texto
      // já vem pronto do motor determinístico, a UI não recompõe a frase
      // (guardrail: manchete vem sempre do motor, CLAUDE.md princípio 5).
      // Disparado POR ÚLTIMO (depois do resumo de ações acima): é o que
      // exige ação do usuário — revisar se quer recolocar a ordem.
      const canceladas = news.filter((e) => e.tag === "pendente-cancelada");
      for (const e of canceladas) {
        flash(e.text);   // 260824-i45 (item 5): sem banner de sistema — ver acima
      }
      if (log.length) store.putAgent({ lastSeenAt: new Date().toISOString() }).catch(() => {});
    } catch { /* resumo é best-effort */ }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data]);
  // FASE 2: ao abrir, se houver sessão salva, recupera o usuário (e o estado
  // já no escopo da conta). Totalmente guardado: qualquer falha => segue anônimo.
  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        if (!auth || typeof auth.me !== "function") return;
        const r = await auth.me();
        if (alive && r && r.user) {
          setAuthUser(r.user);
          setAnalyticsUser(r.user.id); // qa/47 (Fase 2)
          // qa/32: sessão restaurada com sucesso = identidade já confirmada
          // pelo servidor — exigir um toque extra em "Entrar" no portão de
          // abertura (WelcomeAuthScreen) é uma página intermediária sem
          // propósito. Fecha o portão sozinho (mesmo efeito de tocar
          // "Entrar" manualmente) e marca `welcomeShownRef` ANTES do outro
          // efeito (boot gate, abaixo) rodar — senão ele reabriria a tela ao
          // ver `welcomeShownRef.current` ainda falso.
          welcomeShownRef.current = true;
          setWelcomeAuthOpen(false);
          setData((d) => (d ? { ...d, config: { ...d.config, onboarded: true } } : d));
          try { await store.putConfig({ onboarded: true }); } catch { /* silencioso, mesma política de markOnboarded */ }
          // FASE 8B (N2 — fix "identidade se perde"): no iOS o APARELHO é a
          // fonte da verdade (local-first). O estado do SERVIDOR sobrescrevia
          // o doc local — appMode/termo/risco voltavam ao padrão a cada boot
          // ou login. Nativo: SEMPRE recarrega do deviceStore (o namespace já
          // foi trocado pelo _setDeviceScope); web: estado do servidor vale.
          if (isNative) await loadState();
          else if (r.state) setData(r.state);
        }
      } catch { /* sessão inválida/sem rede: app segue sem login */ }
    })();
    return () => { alive = false; };
  }, []);
  useEffect(() => {
    if (data) { refreshQuotes(); refreshWlQuota(); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data && Array.isArray(data.watchlist) ? data.watchlist.join(",") : ""]);

  // Envia AGORA o patch acumulado em cfgPending — o único lugar que decide
  // "hora de mandar pro store". Chamado pelo próprio debounce (após 600ms),
  // por saveConfig (que ANTES cancelava o timer alheio sem nunca enviar o
  // patch dele — via este flush, o patch pendente sai primeiro), pelo onBlur
  // do campo de orçamento, e pelo listener de app indo pra segundo plano
  // (cobre "reiniciar do zero logo depois de editar", que matava o setTimeout
  // pendente sem nunca escrever nada). Idempotente: nada pendente = no-op.
  const flushCfg = useCallback(async () => {
    if (cfgTimer.current) { clearTimeout(cfgTimer.current); cfgTimer.current = null; }
    const pending = cfgPending.current;
    cfgPending.current = null;
    if (!pending) return;
    try { const s = await store.putConfig(pending); setData(s); }
    catch (e) { flash("Config: " + (e.message || e)); }
  }, [flash]);
  // cycleRef já é o padrão deste componente pra "closure sempre atual sem
  // reiniciar o effect" — mesmo motivo aqui: o listener de background é
  // registrado uma vez (deps de loadState) e precisa do flushCfg mais recente.
  const flushCfgRef = useRef(null);
  flushCfgRef.current = flushCfg;

  const A = useMemo(() => ({
    flash,  // FASE 3: telas dão feedback padronizado (Operador IA usa)
    refreshQuotes,
    refreshWlQuota, // FASE 13 (13-03): retry manual do par uso/limite quando wlQuota === null
    go: (t) => { setCarteiraView("main"); setPerfilView("hub"); setTab(t); },
    // FASE 6 (fix 4): atalho direto para a CENTRAL de notificações (Config)
    openNotifCentral: () => { setCarteiraView("main"); setPerfilView("notificacoes"); setTab("perfil"); },
    openCatalog: () => { setCatalogSel(data ? [...data.watchlist] : []); setCatalogLimite(null); setCatalogOpen(true); },
    closeCatalog: () => setCatalogOpen(false),
    saveCatalog: async () => {
      setCatalogLimite(null);
      try { const s = await store.putWatchlist(catalogSel); setData(s); setCatalogOpen(false); flash("Watchlist salva."); }
      catch (e) {
        // 25-06: a recusa por limite fica INLINE no modal, junto do botão que
        // a pessoa acabou de tocar — o `flash` (2,6s) sumiria antes de ela
        // entender, e ainda fecharia o assunto longe do ponto da tentativa.
        // Erro técnico continua no toast: categorias diferentes.
        if (limiteDeWatchlist(e)) { setCatalogLimite(e); return; }
        flash("Erro: " + (e.message || e));
      }
    },
    analyze: async (t) => {
      // GANCHO FREEMIUM (hoje sempre permite): limite de análises/mês do gratuito.
      // FIX-C33 (Fase 5): contagem real do mês, lida do ledger do servidor
      // (store.analisesNoMes(), mesmo contrato nos dois stores). Falha-aberta
      // (0) em erro/null é aceitável aqui e NÃO é o hardcode que C-33
      // corrigiu: este é só o pré-check de UX; o gate AUTORITATIVO roda no
      // servidor (_gate_analise, Plano 05-02) na mesma requisição de análise
      // — bloquear a análise por causa de uma leitura de cota que não
      // respondeu seria pior do que deixar o servidor decidir.
      let usedThisMonth = 0;
      try {
        const n = await store.analisesNoMes();
        if (typeof n === "number") usedThisMonth = n;
      } catch { /* falha-aberta: gate do servidor continua ativo */ }
      const gate = canAnalyze(usedThisMonth);
      if (!gate.ok) { flash(gate.reason); setAnalysis((a) => ({ ...a, [t]: { loading: false, error: gate.reason } })); setExpanded((x) => ({ ...x, [t]: true })); return; }
      setExpanded((x) => ({ ...x, [t]: true }));
      setAnalysis((a) => ({ ...a, [t]: { ...(a[t] || {}), loading: true, error: null } }));
      try {
        // FASE 2 (2.4): se o usuário TEM a posição, a IA recebe o contexto dela
        // (preço médio, quantidade, resultado atual) — reanálise situada.
        const posCtx = (() => {
          const p = (data.positions || []).find((x) => x.t === t);
          if (!p) return undefined;
          const q = quotes[t] || {};
          const res = q.price != null ? (q.price - p.avg) * p.qty : null;
          return { qty: p.qty, avg: p.avg, stop: p.stop, alvo: p.alvo, resultadoAtual: res != null ? Math.round(res * 100) / 100 : null };
        })();
        // A impressão da análise atual NÃO é lida daqui de propósito: `A` é
        // memoizado e `analysis` não está nas suas dependências, então esta
        // leitura viria de um render antigo (é o "bug da venda silenciosa" que
        // `test_wiring_deps.mjs` guarda). Cada store busca a própria cópia: na
        // web o servidor consulta o `analyses` do escopo; no aparelho o
        // deviceStore lê o `doc.analyses[t]` dele.
        const r = await store.analyze(t, { model: analysisModel, position: posCtx });
        setAnalysis((a) => ({ ...a, [t]: { loading: false, text: r.text || r.analysis || "", markdown: r.markdown || r.text || r.analysis || "", kpis: r.kpis || null, detail: r.detail || null, proposal: r.proposal || null, model: r.model, modelLabel: r.modelLabel, technicalContext: r.technicalContext || null, candles: r.candles, candlesSentToLLM: r.candlesSentToLLM, snapshotId: r.snapshotId || null, snapshotAt: r.snapshotAt || null, promptFp: r.promptFp || null, fundamento: r.fundamento || null, confiancaFinal: r.confiancaFinal || null, rebaixadoPorFundamento: !!r.rebaixadoPorFundamento, at: r.at, quote: r.quote } }));
        // FASE 2 (2.5): telemetria didática — registra o que a IA disse (para
        // comparar depois com o que aconteceu). Best-effort, nunca bloqueia.
        try {
          const s2 = await store.pushAnalysisLog(t, { tipo: "análise", modelo: r.modelLabel || r.model || "", resumo: (r.kpis && r.kpis.recomendacao) || "", stop: r.proposal ? r.proposal.stop : null, alvo: r.proposal ? r.proposal.alvo : null, preco: (r.quote && r.quote.price) != null ? r.quote.price : ((quotes[t] || {}).price || null) });
          if (s2 && s2.analysisLog) setData(s2);
        } catch { /* log é best-effort */ }
      } catch (e) {
        setAnalysis((a) => ({ ...a, [t]: { loading: false, error: e.message || String(e) } }));
      }
    },
    toggleExpand: (t) => setExpanded((x) => ({ ...x, [t]: !x[t] })),
    // FASE 2 (2.4): meta = setup de entrada (do STU) registrado na compra
    openBuy: (t, qty, meta) => setBuyModal({ t, qty: qty || 100, meta: meta || null }),
    closeBuy: () => setBuyModal(null),
    // FASE 3 (Radar): "+ Watchlist" — move o achado para o funil sem sair da tela.
    // FASE 5 (fix): usa addWatchlistTicker (valida e REGISTRA em `custom` nos dois
    // stores). O caminho antigo (putWatchlist) filtrava contra o catálogo de 20
    // tickers e DESCARTAVA em silêncio qualquer ativo do Radar fora dele — a UI
    // dizia "adicionado ✓" mas o ativo nunca entrava. Guardado por
    // web/tests/test_radar_watchlist.mjs.
    addToWatchlist: async (t) => {
      try {
        if (!(data.watchlist || []).includes(t)) {
          const st = await store.addWatchlistTicker(t);
          setData(st);
          if (!((st.watchlist || []).includes(t))) throw new Error(t + " não entrou na watchlist. Tente pelo ✎ da Watchlist.");
        }
        flash(t + " adicionado à watchlist ✓");
      } catch (e) { flash("Watchlist: " + (e.message || e)); }
    },
    openSell: (t) => {
      const pos = (data.positions || []).find((p) => p.t === t);
      // Fase 14 (Plano 07): abre já limitado ao que está LIVRE — mesma fonte
      // única do SellModal (qtyLivre), nunca pos.qty.
      if (pos) setSellModal({ t, qty: qtyLivre(pos) });
    },
    closeSell: () => setSellModal(null),
    confirmSell: async () => {
      // Fase 23 (MOTION-02): o modal fica montado por mais ~120ms para o
      // valor pulsar; sem esta guarda, dois toques na janela virariam DUAS
      // ordens — antes o desmonte imediato impedia isso por acidente.
      const sm = sellModal; if (!sm || sm.confirmado) return;
      const pos = (data.positions || []).find((p) => p.t === sm.t);
      try {
        const total = !pos || sm.qty >= pos.qty;
        const st = await store.sell(sm.t, total ? undefined : sm.qty);
        // `setData` entra AQUI, não antes: com o estado já comitado, o
        // SellModal chega a desmontar (`if (!pos) return null`) numa venda
        // TOTAL — o pulso nunca pintaria.
        const finalizar = () => {
          setData(st); setSellModal(null);
          // Fase 2 (MERC-02/03, D-01): analítica não pode confundir ordem
          // PENDENTE (mercado fechado, nada executou) com venda concluída.
          track("trade_simulated", { side: "sell", ticker: sm.t, instrument: "equity", pendente: !!st.pendente }); // qa/47 (Fase 2)
          flash(st.pendente ? cp.toastOrdemPendente(sm.qty, sm.t) : cp.toastVenda(total ? "total" : sm.qty + " cotas", sm.t)); // FASE 8B (B1)
        };
        // Portões, nesta ordem: PENDENTE primeiro (ordem aceita e NÃO
        // executada nunca ganha sinal de sucesso, princípio 9 do CLAUDE.md),
        // REDUCE_MOTION depois (senão o CSS zera a animação e o setTimeout
        // ainda segura o modal 120ms com nada acontecendo).
        if (st.pendente || REDUCE_MOTION) { finalizar(); }
        else { setSellModal((s2) => (s2 ? { ...s2, confirmado: true } : s2)); setTimeout(finalizar, 120); }
      } catch (e) {
        // FIX-C02 (Plano 04-05): o servidor já gravou a rejeição no histórico
        // (status: "rejeitada") — sem este refresh, a tela só mostraria a
        // entrada no próximo boot. Refresh best-effort: o toast do erro abaixo
        // já informou o usuário, então uma falha aqui não pode quebrar o fluxo.
        try { setData(await store.getState()); } catch { /* refresh best-effort */ }
        flash("Venda: " + (e.message || e));
      }
    },
    // FASE 2 (2.3): scan do STU restrito aos ativos da watchlist — ordena os
    // cards por oportunidade e alimenta os alertas do Acompanhar. Silencioso:
    // a watchlist funciona sem ele (rate-limit do Yahoo não quebra a tela).
    refreshWlScan: async () => {
      const wl = (data && data.watchlist) || [];
      if (!wl.length) { setWlScan(null); return; }
      if (wlScanLoading) return;
      setWlScanLoading(true);
      try {
        const p = (data.config && data.config.candlePeriod) || undefined;
        const r = await store.scan(p, wl.join(","));
        setWlScan(r);
      } catch { /* silencioso — stale/erro não derruba a watchlist */ }
      finally { setWlScanLoading(false); }
    },
    // FASE 2 (2.2): destaque do dia — melhor score do scan do Radar que NÃO
    // está na watchlist; 1 chamada N1/dia autorizada (o cache do deep por
    // snapshotId garante que o mesmo candle não repaga a cota).
    loadDestaque: async () => {
      if (destaque.stage === "loading") return;
      setDestaque({ stage: "loading" });
      try {
        const p = (data.config && data.config.candlePeriod) || undefined;
        const scan = await store.scan(p);
        const inWl = new Set(data.watchlist || []);
        const best = (scan.results || []).find((r) => !inWl.has(r.ticker) && (r.confluencia || 0) > 0);
        if (!best) { setDestaque({ stage: "empty" }); return; }
        setDestaque({ stage: "ready", item: best });
        try {
          const deep = await store.scanDeep({ period: scan.period, tickers: best.ticker, topN: 1 });
          const d = (deep.results || [])[0];
          if (d) setDestaque({ stage: "ready", item: best, deep: d });
        } catch { /* leitura da IA é bônus; o card determinístico permanece */ }
      } catch (e) { setDestaque({ stage: "error", error: e.message || String(e) }); }
    },
    openTech: (t) => setTechFor(t),
    closeTech: () => setTechFor(null),
    confirmBuy: async (protecao, previa) => {
      // Fase 23 (MOTION-02): o modal fica montado por mais ~120ms para o
      // valor pulsar; sem esta guarda, dois toques na janela virariam DUAS
      // ordens — antes o desmonte imediato impedia isso por acidente.
      const bm = buyModal; if (!bm || bm.confirmado) return;
      // quick 261026-epr R7: `confirmado` só vira true DEPOIS do await (pulso do valor é de ordem
      // que executou); o envio em voo é travado por ref ANTES do await e liberado no catch/finalizar.
      if (buyEnvioRef.current) return;
      buyEnvioRef.current = true;
      try {
        // R1: `previa` ({stop, alvo} exibidos) só serve ao servidor para COMPARAR; nunca é gravada (T-50-13).
        const s = await store.buy(bm.t, bm.qty, bm.meta || undefined, protecao === "sem" || protecao === "motor" ? protecao : undefined, protecao === "motor" ? previa : undefined); // FASE 2 (2.4): setup de entrada; quick 261026-epr: escolha de proteção
        // `setData` entra AQUI, não antes: com o estado já comitado, o
        // BuyModal recalcula `ok` com o caixa debitado e o SellModal (gêmeo)
        // chega a desmontar (`if (!pos) return null`) — o pulso nunca
        // pintaria.
        const finalizar = () => {
          buyEnvioRef.current = false;
          setData(s); setBuyModal(null);
          // Fase 2 (MERC-02/03, D-01): analítica não pode confundir ordem
          // PENDENTE (mercado fechado, nada executou) com compra concluída.
          track("trade_simulated", { side: "buy", ticker: bm.t, instrument: "equity", pendente: !!s.pendente }); // qa/47 (Fase 2)
          if (s.pendente) {
            // Mercado fechado: a ordem fica pendente, SEM posição nova ainda —
            // stop/alvo protegem uma posição que só nasce quando a pendente
            // executar de verdade (scheduler, plano 02-03). Ofertar o N3 agora
            // seria propor proteção para algo que não existe.
            flash(cp.toastOrdemPendente(bm.qty, bm.t));
          } else {
            flash(cp.toastCompra(bm.qty, bm.t) + (s.marcosTexto ? " " + s.marcosTexto : "")); // FASE 8B (B1): voz do modo; Fase 50: + marcos do motor (ou o motivo de não ter)
            // FASE 2 (2.3): oferta IMEDIATA do N3 — modal com cenários; nada é
            // aplicado sem o toque do usuário (Fechar cancela sem efeito).
            // quick 261026-epr: com protecao "sem" o usuário já decidiu entrar sem
            // stop/alvo — não reabre o modal nem gasta IA; só o toast acima.
            // R7: com marcos do motor já gravados (o usuário viu e aceitou os números) também
            // não reabre o modal nem roda IA; "motor" sem marcos ou com marcos mantidos abre como antes.
            if (protecao !== "sem" && !s.marcos) {
              setStopAlvoFor(bm.t);
              A.runStopAlvoFor(bm.t);
            }
          }
        };
        // Portões, nesta ordem: PENDENTE primeiro (ordem aceita e NÃO
        // executada nunca ganha sinal de sucesso, princípio 9 do CLAUDE.md),
        // REDUCE_MOTION depois (senão o CSS zera a animação e o setTimeout
        // ainda segura o modal 120ms com nada acontecendo — "direto" quer
        // dizer sem espera também).
        if (s.pendente || REDUCE_MOTION) { finalizar(); }
        else { setBuyModal((b) => (b ? { ...b, confirmado: true } : b)); setTimeout(finalizar, 120); }
      }
      catch (e) {
        buyEnvioRef.current = false;
        // R1: 409 `previa_mudou` = pedido de reconfirmação, não ordem recusada. O modal fica
        // aberto com a prévia nova; nada foi comprado, sem refresh nem toast de erro.
        if (e && e.status === 409 && e.detail && e.detail.code === "previa_mudou") {
          setBuyModal((b) => (b ? { ...b, reprevia: { marcos: e.detail.marcos, mensagem: e.detail.mensagem, n: ((b.reprevia && b.reprevia.n) || 0) + 1 } } : b));
          return;
        }
        // FIX-C02 (Plano 04-05): mesmo refresh best-effort do confirmSell —
        // o servidor já gravou a rejeição, a tela precisa mostrá-la agora.
        try { setData(await store.getState()); } catch { /* refresh best-effort */ }
        flash("Compra: " + (e.message || e));
      }
    },
    sell: async (t) => {
      try {
        const s = await store.sell(t); setData(s);
        track("trade_simulated", { side: "sell", ticker: t, instrument: "equity" }); // qa/47 (Fase 2)
        flash(cp.toastVenda("total", t));
      }
      catch (e) { flash("Venda: " + (e.message || e)); }
    },
    // Fase 51 (D-16/D-17): dia de decisão em BRT, 1x por dia; origens só card|plano|stop.
    registrarDecisao: (origem) => {
      if (origem !== "card" && origem !== "plano" && origem !== "stop") return;
      const hoje = hojeBRT();
      const ja = ((data && data.config && data.config.diasDecisao) || []);
      if (ja.includes(hoje)) return;
      setData((d) => (d ? { ...d, config: { ...d.config, diasDecisao: [...new Set([...((d.config && d.config.diasDecisao) || []), hoje])].sort() } } : d));
      store.putConfig({ diasDecisao: [hoje] }).catch(() => { /* silencioso */ });
      track("decision_day", { modo: appMode, origem });
    },
    setStop: async (t, v) => { try { const s = await store.putPosition(t, { stop: v }); setData(s); A.registrarDecisao("stop"); } catch (e) { flash("Erro: " + (e.message || e)); } },
    setAlvo: async (t, v) => { try { const s = await store.putPosition(t, { alvo: v }); setData(s); A.registrarDecisao("stop"); } catch (e) { flash("Erro: " + (e.message || e)); } },
    // Fase 2 (MERC-04, D-03/T-02-29): cancela uma ordem pendente — adota o
    // ESTADO DEVOLVIDO pelo servidor (nunca um palpite local de "caixa
    // voltou"); erro (404/401/rede) vira flash, nunca finge sucesso.
    cancelPendingOrder: async (id) => {
      try {
        const s = await store.cancelPendingOrder(id);
        setData(s);
        flash(cp.toastOrdemPendenteCancelada);
      } catch (e) { flash("Cancelamento: " + (e.message || e)); }
    },
    // v2 (ADR-003/004): compra a seco de 1 contrato (100 cotas). O servidor
    // recusa (502) se a cotação estiver degradada — nunca preenche `avg` com
    // um preço que o próprio sistema não confia.
    buyOption: async (underlying, contract, expiration, meta) => {
      try {
        // Quick 261013-vai: pregão confirmado fechado -> mesma frase do 409 do servidor, pelo catch/flash existente.
        if (mercadoRef.current && !mercadoRef.current.erro && mercadoRef.current.aberto === false) throw new Error(opcaoBloqueadaTxt(appMode, mercadoRef.current.abertura));
        const s = await store.optionsBuy({ underlying, contractSymbol: contract.contractSymbol, expiration, qty: 100, meta: meta || undefined });
        setData(s);
        track("trade_simulated", { side: "buy", ticker: underlying, instrument: "option" }); // qa/47 (Fase 2)
        flash("Opção " + contract.contractSymbol + " comprada — 100 cotas a R$ " + price(s.priceUsed) + ".");
      } catch (e) { flash("Compra de opção: " + (e.message || e)); }
    },
    sellOption: async (contractId) => {
      try {
        // Quick 261013-vai: pregão confirmado fechado -> mesma frase do 409 do servidor, pelo catch/flash existente.
        if (mercadoRef.current && !mercadoRef.current.erro && mercadoRef.current.aberto === false) throw new Error(opcaoBloqueadaTxt(appMode, mercadoRef.current.abertura));
        const s = await store.optionsSell({ contractSymbol: contractId });
        setData(s);
        track("trade_simulated", { side: "sell", contract: contractId, instrument: "option" }); // qa/47 (Fase 2)
        flash("Opção " + contractId + " vendida.");
      } catch (e) { flash("Venda de opção: " + (e.message || e)); }
    },
    // Fase 14 (Plano 06): abertura/fechamento de operação lastreada (venda
    // coberta / put de proteção). O 403 de Modo Estudo e o 502 de cadeia
    // degradada já chegam prontos do servidor — o flash só repassa `e.message`,
    // nunca reescreve o motivo.
    abrirLastreada: async (body) => {
      try {
        // Quick 261013-vai: pregão confirmado fechado -> mesma frase do 409 do servidor, pelo catch/flash existente.
        if (mercadoRef.current && !mercadoRef.current.erro && mercadoRef.current.aberto === false) throw new Error(opcaoBloqueadaTxt(appMode, mercadoRef.current.abertura));
        const s = await store.optionsAbrirLastreada(body);
        setData(s);
        track("trade_simulated", { side: "abrir", ticker: body.underlying, instrument: "opcao_lastreada" });
        flash("Operação lastreada aberta — prêmio a R$ " + price(s.priceUsed) + ".");
      } catch (e) { flash("Abrir operação lastreada: " + (e.message || e)); }
    },
    // Fase 17 (Plano 05, FLOW-02/FLOW-03): abertura do collar (2 pernas) via
    // rota nova do Plano 17-03, mesmo formato do vizinho `abrirLastreada`
    // acima (403 de Modo Estudo e 409 de proposta divergente já chegam
    // prontos do servidor — o flash só repassa `e.message`).
    abrirCollar: async (body) => {
      try {
        // Quick 261013-vai: pregão confirmado fechado -> mesma frase do 409 do servidor, pelo catch/flash existente.
        if (mercadoRef.current && !mercadoRef.current.erro && mercadoRef.current.aberto === false) throw new Error(opcaoBloqueadaTxt(appMode, mercadoRef.current.abertura));
        const s = await store.optionsAbrirCollar(body);
        setData(s);
        track("trade_simulated", { side: "abrir", ticker: body.underlying, instrument: "opcao_collar" });
        flash("Collar aberto — " + body.underlying + ".");
      } catch (e) { flash("Montar collar: " + (e.message || e)); }
    },
    // Quick 260915-j5l: despacho por tipo do bloco de curadoria (Fase 31) —
    // reusa executarCandidato() (módulo puro) para traduzir o candidato no
    // corpo exato da rota certa. Divergência DELIBERADA dos irmãos acima
    // (abrirLastreada/abrirCollar): o erro NÃO vira `flash` — é relançado
    // (`throw`), porque aqui a mensagem do servidor pertence ao PAINEL
    // INLINE do card que o usuário clicou, não a um toast de 2,6s sobre um
    // card já expandido (isso duplicaria a mesma falha em duas superfícies).
    // Quem chama (CuradoriaEstruturas) grava `e.message` no próprio estado
    // do card.
    executarCandidatoCurado: async (cand, opts) => {
      // Quick 261013-vai: mesmo bloqueio, relançado ao painel do card (como o erro do servidor).
      if (mercadoRef.current && !mercadoRef.current.erro && mercadoRef.current.aberto === false) throw new Error(opcaoBloqueadaTxt(appMode, mercadoRef.current.abertura));
      const s = await executarCandidato(cand, { store, aceitaLiquidezDificil: opts && opts.aceitaLiquidezDificil });
      setData(s);
      // Quick 260923-ndy: `origem: "analisar"` (ExecutarProposta.jsx) usa o
      // mesmo despacho da curadoria — só o rótulo do track diferencia as
      // duas superfícies, nada mais muda.
      track("trade_simulated", { side: "abrir", ticker: cand.ticker, instrument: (opts && opts.origem === "analisar" ? "analisar_" : opts && opts.origem === "escada" ? "escada_" : "curadoria_") + cand.tipo });
      flash(opts && opts.origem === "escada" ? ((cp.opcoesEscada && cp.opcoesEscada.toast_executada) || cp.curadoriaExecutada) : cp.curadoriaExecutada);
      return s;
    },
    fecharLastreada: async (body) => {
      try {
        // Quick 261013-vai: pregão confirmado fechado -> mesma frase do 409 do servidor, pelo catch/flash existente.
        if (mercadoRef.current && !mercadoRef.current.erro && mercadoRef.current.aberto === false) throw new Error(opcaoBloqueadaTxt(appMode, mercadoRef.current.abertura));
        const s = await store.optionsFecharLastreada(body);
        setData(s);
        track("trade_simulated", { side: "fechar", contract: body.contractSymbol, instrument: "opcao_lastreada" });
        flash("Operação lastreada encerrada — R$ " + price(s.priceUsed) + ".");
      } catch (e) { flash("Fechar operação lastreada: " + (e.message || e)); }
    },
    applyProposal: async (t, stop, alvo) => {
      try {
        const s = await store.putPosition(t, { stop, alvo });
        setData(s);
        setAnalysis((a) => ({ ...a, [t]: { ...(a[t] || {}), applied: true } })); // fecha o popup de sugestão
        flash("Stop/alvo aplicados em " + t + ".");
      } catch (e) { flash("Erro: " + (e.message || e)); }
    },
    toggleAuto: async (v) => { try { const s = await store.putAgent({ autonomous: v }); setData(s); } catch (e) { flash("Erro: " + (e.message || e)); } },
    // FASE 3.2: patch genérico dos parâmetros do agente (otimista + persiste).
    // FASE 6 (fix 3): `serverEnabled` NUNCA é otimista — antes o setData
    // adiantava o toggle e o catch engolia o erro: a UI mostrava "ligado" sem
    // o servidor ter ligado (fantasma) e o setServer não via a falha. Flag de
    // servidor = só com resposta confirmada; erro SOBE para quem chamou.
    putAgent: async (patch) => {
      const liveFlag = !!(patch && ("serverEnabled" in patch));
      if (!liveFlag) setData((d) => ({ ...d, agent: { ...d.agent, ...patch, rules: { ...((d.agent || {}).rules || {}), ...(patch.rules || {}) } } }));
      try { const s = await store.putAgent(patch); setData(s); }
      catch (e) { if (liveFlag) throw e; flash("Erro: " + (e.message || e)); }
    },
    setAlloc: async (v) => { setData((d) => ({ ...d, agent: { ...d.agent, allocPct: v } })); try { await store.putAgent({ allocPct: v }); } catch (e) { flash("Erro: " + (e.message || e)); } },
    setAgentInterval: async (v) => { setData((d) => ({ ...d, agent: { ...d.agent, intervalMin: v } })); try { await store.putAgent({ intervalMin: v }); } catch (e) { flash("Erro: " + (e.message || e)); } },
    saveBudget: (v) => {
      // orçamento simulado: controlado + persistido com debounce. O patch vai
      // pra cfgPending (não só o timer) — é o que permite flushCfg() mandar
      // este valor de imediato se o app for pra segundo plano, se o campo
      // perder o foco, ou se outro campo de config for salvo antes dos 600ms.
      setData((d) => ({ ...d, config: { ...d.config, initialBudget: v } }));
      cfgPending.current = { ...(cfgPending.current || {}), initialBudget: v };
      if (cfgTimer.current) clearTimeout(cfgTimer.current);
      cfgTimer.current = setTimeout(() => { flushCfg(); }, 600);
    },
    // Bug confirmado (2026-08-09, residual do fix da Parte 1 da mesma
    // entrega): digitar um orçamento novo e tocar em "Recomeçar do zero"
    // sem esperar corria contra o MESMO debounce de 600ms — o reset lê
    // `initialBudget` de onde quer que ele esteja persistido AGORA (DB do
    // servidor via `store.reset_portfolio`, ou `doc.config` local no
    // aparelho offline), e nenhum dos dois sabia do valor recém-digitado
    // até o flush do config acontecer. saveConfig() já tinha esse cuidado
    // (flushCfg antes do próprio patch) — resetPortfolio não tinha nenhum,
    // e é justamente a ação que MAIS depende do orçamento estar em dia.
    resetPortfolio: async () => {
      try {
        await flushCfg();  // manda o orçamento pendente ANTES do reset ler o valor salvo
        const s = await store.resetPortfolio();
        setData(s);
        flash("Carteira reiniciada com o orçamento simulado.");
      }
      catch (e) { flash("Erro: " + (e.message || e)); }
    },
    setTheme: async (v) => {
      setData((d) => ({ ...d, config: { ...d.config, theme: v } }));
      try { localStorage.setItem("b3-theme", v); } catch { /* ignore */ }
      try { await store.putConfig({ theme: v }); } catch (e) { flash("Tema: " + (e.message || e)); }
    },
    saveName: (v) => {
      setData((d) => ({ ...d, config: { ...d.config, userName: v } }));
      cfgPending.current = { ...(cfgPending.current || {}), userName: v };
      if (cfgTimer.current) clearTimeout(cfgTimer.current);
      cfgTimer.current = setTimeout(() => { flushCfg(); }, 600);
    },
    // Manda AGORA o que estiver pendente (orçamento/nome/qualquer editConfig
    // em voo). onBlur do campo de orçamento chama isto — sair do campo não
    // pode depender só do relógio de 600ms.
    flushCfg,
    // FASE 2: edição/salvamento da coleção de prompts (mesmo padrão do skill).
    editPrompt: (key, text) => setData((d) => ({ ...d, llmPrompts: { ...(d.llmPrompts || {}), [key]: text } })),
    savePrompt: async (key) => {
      const text = ((data && data.llmPrompts) || {})[key] || "";
      try { const s = await store.putLlmPrompts({ [key]: text }); setData(s); flash("Prompt salvo."); }
      catch (e) { flash("Prompt: " + (e.message || e)); }
    },
    restorePrompt: async (key) => {
      const def = (defaultLlmPrompts() || {})[key] || "";
      setData((d) => ({ ...d, llmPrompts: { ...(d.llmPrompts || {}), [key]: def } }));
      try { const s = await store.putLlmPrompts({ [key]: def }); setData(s); flash("Prompt restaurado ao padrão."); }
      catch (e) { flash("Prompt: " + (e.message || e)); }
    },
    // FASE 3: análise INDIVIDUAL de stop/alvo de um ativo da carteira, via prompt
    // configurável + BYOK. Resultado fica em `stopAlvo[t]`, transitório (popup).
    closeStopAlvo: () => setStopAlvoFor(null),
    runStopAlvoFor: async (t) => {
      // FASE 8B (N4): o prompt do stop/alvo tem versão por MODO — a mesa usa
      // carteiraStopAlvoOperador; o professor, carteiraStopAlvo (fallback).
      const lp = (data && data.llmPrompts) || {};
      const prompt = ((appMode === "operador") ? (lp.carteiraStopAlvoOperador || lp.carteiraStopAlvo) : lp.carteiraStopAlvo) || ""; // FIX-C21: lê a fonte única
      setStopAlvo((s) => ({ ...s, [t]: { ...(s[t] || {}), loading: true, error: null } }));
      try {
        const r = await store.analyzeStopAlvo(t, { prompt });
        // Fase 50 (D-10): stop/alvo vêm do motor (r.proposal/r.marcos); a IA só
        // devolve explicação, riscos e quando revisar. r.cenarios não é mais lido.
        const prop = r.proposal || {};
        setStopAlvo((s) => ({ ...s, [t]: { loading: false, stop: prop.stop != null ? prop.stop : null, alvo: prop.alvo != null ? prop.alvo : null, marcos: r.marcos || null, explicacao: r.explicacao || "", riscos: r.riscos || [], quandoRevisar: r.quandoRevisar || "", operar: r.operar, at: r.at, snapshotId: r.snapshotId || null, snapshotAt: r.snapshotAt || null, modelos: r.modelosUtilizados || [] } }));
      } catch (e) {
        setStopAlvo((s) => ({ ...s, [t]: { ...(s[t] || {}), loading: false, error: e.message || String(e) } }));
      }
    },
    // Fase 50 (D-17): em recusa do motor o modal NÃO fecha — a mensagem (PT-BR, do
    // motor) vai para `onRecusa` e aparece dentro do modal.
    applyStopAlvoFor: async (t, stop, alvo, onRecusa) => {
      try {
        const s = await store.putPosition(t, { stop, alvo });
        setData(s);
        flash("Stop e alvo aplicados em " + t + ".");
        try {
          const s2 = await store.pushAnalysisLog(t, { tipo: "stop/alvo", stop, alvo, preco: (quotes[t] || {}).price || null });
          if (s2 && s2.analysisLog) setData(s2);
        } catch { /* best-effort */ }
      } catch (e) {
        const msg = (e && e.message) || String(e);
        if (typeof onRecusa === "function") onRecusa(msg); else flash("Erro ao aplicar: " + msg);
        return;
      }
      setStopAlvoFor(null);
    },
    // Fase 50 (D-14): liga/desliga a gestão automática (breakeven 1R + trailing 2×ATR).
    setGestaoAuto: async (t, v, onRecusa) => {
      try { const s = await store.putPosition(t, { gestaoAuto: !!v }); setData(s); if (typeof onRecusa === "function") onRecusa(null); }
      catch (e) { const msg = (e && e.message) || String(e); if (typeof onRecusa === "function") onRecusa(msg); else flash(msg); }
    },
    openAbout: () => setAboutOpen(true),
    closeAbout: () => setAboutOpen(false),
    // Camada de entendimento. `openConceito` leva os NÚMEROS do card junto —
    // a explicação é daquele ativo naquele instante, não de manual.
    // `trilha` guarda os conceitos por onde a pessoa passou nesta abertura —
    // é o que dá o "‹ voltar" da cadeia. Abrir pelo card sempre recomeça.
    // qa/47 (Fase 2): openConceito só é chamado pela via PROATIVA (gatilho em
    // TimingBadge) — nenhum outro call site no app usa esta função (abertura
    // manual passa por abrirSetor, abaixo). `viaProativa` marca a origem no
    // próprio estado pra closeConceito saber se foi um "coach tip" fechado ou
    // uma folha aberta manualmente — sem isso os dois se confundiriam.
    openConceito: (cid, dados) => {
      track("coach_tip_shown", { cid });
      setConceitoAberto({ cid, dados: dados || null, trilha: [], viaProativa: true });
    },
    // Abre o conceito primário do SETOR (registro do backend) e conta a
    // descoberta — `gesto` (toques no sublinhado) × `botao` (sr-only) mede se
    // a convenção do pontilhado está sendo encontrada. O nome do campo fica
    // `gesto` por estabilidade do merge monotônico nos dois stores.
    abrirSetor: (setorId, cid, dados, origem) => {
      setConceitoAberto({ cid, dados: dados || null, trilha: [], setor: setorId });
      setData((d) => {
        if (!d) return d;
        const g = { aberturas: 0, gesto: 0, botao: 0, ...((d.config && d.config.gestoUso) || {}) };
        const k = origem === "toque" ? "gesto" : "botao";
        g[k] = (g[k] || 0) + 1;
        // `.catch` na promessa (padrão do marcarConceitoVisto): falhar aqui só
        // perde um tique de medição — nunca a folha.
        store.putConfig({ gestoUso: g }).catch(() => { /* silencioso */ });
        return { ...d, config: { ...d.config, gestoUso: g } };
      });
    },
    // Plano 04-07 (FIX-C05): link comum "saiba mais" para um conceito, sem
    // marcar telemetria — nem `openConceito` (via PROATIVA do gatilho,
    // `track("coach_tip_shown")`, one-shot) nem `abrirSetor` (conta
    // `gestoUso`, a medição do sublinhado pontilhado) servem aqui; usar
    // qualquer uma contaminaria uma métrica que não é desta interação.
    abrirVerbete: (cid, dados) => setConceitoAberto({ cid, dados: dados || null, trilha: [] }),
    // Fase 38 (38-03): abre um verbete do GLOSSÁRIO (kb.py), não da explicação
    // ancorada (conceitos.py) — ação SEPARADA, não um 3º parâmetro em
    // abrirVerbete: test_concentracao_carteira.mjs trava a assinatura literal
    // `abrirVerbete: (cid, dados) =>` por indexOf, e o nome da ação carrega a
    // fonte em vez de uma flag posicional. Mesma disciplina de telemetria do
    // abrirVerbete acima: não chama track() nem toca gestoUso.
    abrirVerbeteKb: (vid) => setConceitoAberto({ cid: vid, dados: null, trilha: [], fonte: "kb" }),
    // navegar pela cadeia sai do setor: a tela passa a ser o conceito.
    trocarConceito: (cid) => setConceitoAberto((c) => (c ? { ...c, cid, setor: null, trilha: [...(c.trilha || []), c.cid] } : c)),
    voltarConceito: () => setConceitoAberto((c) => {
      const tr = (c && c.trilha) || [];
      if (!tr.length) return c;
      return { ...c, cid: tr[tr.length - 1], trilha: tr.slice(0, -1) };
    }),
    // qa/47 (Fase 2): só conta como "dismissed" se a folha foi aberta pela via
    // proativa (viaProativa). Simplificação deliberada — não distingue "fechou
    // sem nada" de "navegou a fundo e fechou depois" (exigiria uma 2ª flag de
    // interação); a taxonomia da fase 1 não pede essa granularidade.
    closeConceito: () => setConceitoAberto((c) => {
      if (c && c.viaProativa) track("coach_tip_dismissed", { cid: c.cid });
      return null;
    }),
    // Marca o conceito como visto: a via proativa dispara UMA vez; depois de
    // marcado, a explicação segue a um toque na mesma afordância.
    marcarConceitoVisto: (cid) => {
      setData((d) => {
        if (!d) return d;
        const atual = Array.isArray(d.config.conceitosVistos) ? d.config.conceitosVistos : [];
        if (atual.includes(cid)) return d;
        return { ...d, config: { ...d.config, conceitosVistos: [...atual, cid] } };
      });
      // `.catch` na PROMESSA, não `try/catch`: o try síncrono não pega um
      // reject (é o padrão herdado do closeTour, que tem o mesmo furo).
      // Falhar aqui só faz a folha reaparecer — melhor que quebrar o fluxo.
      store.putConfig({ conceitosVistos: [cid] }).catch(() => { /* silencioso */ });
    },
    reservarDonoProativo,
    // qa/38 (Help): 1º uso (hoje o Guia de treinamento, quick 261012-09v). Ao fechar,
    // marca tourSeen no doc local (não reaparece); best-effort no servidor.
    closeTour: () => {
      setTourOpen(false);
      setData((d) => (d ? { ...d, config: { ...d.config, tourSeen: true } } : d));
      // `.catch` na promessa: o try/catch síncrono que estava aqui não pegava
      // um reject — o tour reapareceria no próximo boot em silêncio.
      store.putConfig({ tourSeen: true }).catch(() => { /* silencioso */ });
    },
    setNotif: async (patch) => {
      const p = { ...patch };
      // momento certo: ao LIGAR o mestre, pede permissão do sistema
      if (patch.enabled === true) {
        const perm = await notify.requestPermission();
        if (perm !== "granted") {
          p.enabled = false;
          if (perm === "denied") flash("Permissão negada. Ative em Ajustes → Notificações → Boris+.");
          else flash(isNative ? "Plugin de notificações não registrado. Rode 'npm install' e recompile (cap sync)." : "Notificações não são suportadas neste navegador.");
        } else {
          notify.send("Notificações ativadas", "Você será avisado sobre stop, alvo e movimentos da carteira.");
        }
      }
      setData((d) => ({ ...d, config: { ...d.config, notif: { ...(d.config.notif || {}), ...p } } }));
      try { await store.putConfig({ notif: p }); } catch (e) { flash("Notif: " + (e.message || e)); }
    },
    cycle: async () => {
      setCycleBusy(true);
      const beforeN = (data.agent && data.agent.events ? data.agent.events.length : 0);
      try {
        const s = await store.cycle();
        setData(s); if (s.quotes) setQuotes((q) => ({ ...q, ...s.quotes })); flash((s.mercadoFechado || s.cicloEmAndamento) && s.mensagem ? s.mensagem : "Ciclo executado.");
        const n = s.config && s.config.notif;
        const evs = (s.agent && s.agent.events) || [];
        if (n && n.enabled && n.agente !== false && evs.length > beforeN) {
          const ev = evs[0];
          if (ev && /compr|vend/i.test((ev.kind || "") + " " + (ev.text || ""))) notify.notifyIfEnabled(n, "agente", "Agente operou na carteira", ev.text || "O agente executou uma operação.");
        }
      } catch (e) { flash("Ciclo: " + (e.message || e)); }
      finally { setCycleBusy(false); }
    },
    // Antes: cancelava o timer pendente de OUTRO campo (orçamento/nome) sem
    // nunca enviar o patch dele — tocar em candlePeriod/provider/model logo
    // depois de editar o orçamento apagava o orçamento em silêncio. Agora:
    // manda o que estiver pendente primeiro, depois o patch deste campo.
    saveConfig: async (patch) => {
      await flushCfg();
      try { const s = await store.putConfig(patch); setData(s); setTest({ status: null, msg: "" }); }
      catch (e) { flash("Config: " + (e.message || e)); }
    },
    editConfig: (patch) => {
      // atualiza o campo na hora (controlado) e persiste com debounce
      setData((d) => ({ ...d, config: { ...d.config, ...patch } }));
      cfgPending.current = { ...(cfgPending.current || {}), ...patch };
      if (cfgTimer.current) clearTimeout(cfgTimer.current);
      cfgTimer.current = setTimeout(() => { flushCfg(); }, 600);
    },
    saveKey: async () => {
      if (!keyDraft.trim()) return;
      try { const s = await store.putConfig({ apiKey: keyDraft.trim() }); setData(s); setKeyDraft(""); flash(isNative ? "Chave salva neste aparelho." : "Chave salva no servidor."); }
      catch (e) { flash("Chave: " + (e.message || e)); }
    },
    clearKey: async () => { try { const s = await store.putConfig({ clearKey: true }); setData(s); } catch (e) { flash("Erro: " + (e.message || e)); } },
    test: async () => {
      setTest({ status: "testing", msg: "" });
      try {
        const r = await store.testConfig();
        const detail = [
          r.message || "Sem mensagem",
          (r.provider || r.model || r.keySource) ? "Configuração: " + [r.provider ? "provedor=" + r.provider : "", r.model ? "modelo=" + r.model : "", r.keySource ? "chave=" + r.keySource : ""].filter(Boolean).join(", ") : "",
          r.action ? "Como corrigir: " + r.action : "",
          r.hint ? "Dica: " + r.hint : "",
        ].filter(Boolean).join("\n");
        setTest({ status: r.ok ? "ok" : "error", msg: detail });
      }
      catch (e) { setTest({ status: "error", msg: e.message || String(e) }); }
    },
    // FASE 8B (R2): edição/salvamento POR skill (estudo | operador)
    editSkill: (patch, alvo) => setData((d) => (alvo === "operador"
      ? { ...d, skillOperador: { ...(d.skillOperador || {}), ...patch } }
      : { ...d, skill: { ...d.skill, ...patch } })),
    saveSkill: async (alvo) => {
      const sk = alvo === "operador" ? (data.skillOperador || {}) : data.skill;
      try { const s = await store.putSkill({ name: sk.name, text: sk.text, modo: alvo === "operador" ? "operador" : undefined }); setData(s); flash("Skill salva."); }
      catch (e) { flash("Skill: " + (e.message || e)); }
    },
    restoreSkill: async (alvo) => {
      try { const s = await store.restoreSkill(alvo === "operador" ? "operador" : undefined); setData(s); flash("Instruções restauradas ao padrão."); }
      catch (e) { flash("Erro: " + (e.message || e)); }
    },
    saveProfile: async (patch) => {
      // otimista: reflete na hora e persiste (o perfil entra no prompt da IA)
      setData((d) => ({ ...d, profile: { ...d.profile, ...patch } }));
      try { const s = await store.putProfile(patch); setData(s); } catch (e) { flash("Perfil: " + (e.message || e)); }
    },
    addTicker: async (ticker) => {
      const dbg = (() => { try { return (typeof window !== "undefined" && window.B3_DEBUG) || (typeof localStorage !== "undefined" && localStorage.getItem("b3-debug")); } catch { return false; } })();
      // GANCHO FREEMIUM (hoje sempre permite): limite de ativos do tier gratuito.
      const gate = canAddTicker((data.watchlist || []).length);
      // 25-06: a recusa por limite deixa de virar linha vermelha com a frase
      // crua do gate e passa pelo banner compartilhado (T.warn, texto de
      // copy.js). `msg` fica VAZIA nesse caminho — duas mensagens para a
      // mesma recusa, uma delas em cor de prejuízo, é o que se está desfazendo.
      if (!gate.ok) { setAddState({ busy: false, msg: "", limite: erroDeLimiteWatchlist(gate) }); return false; }
      setAddState({ busy: true, msg: "", limite: null });
      try {
        const s = await store.addWatchlistTicker(ticker);
        setData(s); // (g) UI relê o estado retornado pelo store
        if (dbg) console.log("[b3:add:g-setData]", { watchlist: s.watchlist, added: s.added });
        if (s.added) {
          setCatalogSel((sel) => Array.from(new Set([...(sel || []), s.added.t])));
          refreshQuotes(); // (h) recarrega cotações para o novo ativo já aparecer com preço
        }
        setAddState({ busy: false, msg: "✓ " + (s.added ? s.added.t + " adicionado à watchlist" : "adicionado"), limite: null });
        return true;
      } catch (e) {
        if (dbg) console.log("[b3:add:erro]", e && e.message);
        // 25-06: 402 estruturado do servidor (web) ou recusa do gate local
        // (iOS) — as duas chegam com o mesmo `code` e vão para o banner.
        // Qualquer OUTRO erro (ticker inexistente, provedor fora do ar)
        // continua na linha de erro de sempre: são categorias diferentes.
        if (limiteDeWatchlist(e)) { setAddState({ busy: false, msg: "", limite: e }); return false; }
        setAddState({ busy: false, msg: "✗ " + (e.message || String(e)), limite: null });
        return false;
      }
    },
  // FASE 4 (1.1): TODO estado LIDO no corpo do A precisa estar nas deps —
  // sellModal ausente deixava confirmSell com closure de null (venda muda,
  // botão silenciosamente inerte). Guardado por web/tests/test_wiring_deps.mjs.
  }), [data, catalogSel, buyModal, sellModal, keyDraft, refreshQuotes, flash, analysisModel, wlScanLoading, destaque, quotes, refreshWlQuota, flushCfg]);

  // Mantém a referência do ciclo sempre atual (sem reiniciar o timer a cada render)
  cycleRef.current = A.cycle;
  // Modo autônomo: executa o ciclo automaticamente no intervalo configurado.
  const autoOn = !!(data && data.agent && data.agent.autonomous);
  const autoMin = data && data.agent ? data.agent.intervalMin || 15 : 15;
  useEffect(() => {
    if (!autoOn) return undefined;
    const mins = Math.max(1, autoMin);
    // Quick 261013-vai (2026-10-14), D3: só dispara com o pregão CONFIRMADO aberto (mesma
    // expressão da guarda das notificações); status nulo/erro/fechado não roda ciclo.
    const id = setInterval(() => {
      if (cycleRef.current && mercadoRef.current && !mercadoRef.current.erro && mercadoRef.current.aberto) cycleRef.current();
    }, mins * 60000);
    return () => clearInterval(id);
  }, [autoOn, autoMin]);

  // Pull-to-refresh: ao puxar a partir do topo, atualiza as cotações.
  refreshRef.current = A.refreshQuotes;
  useEffect(() => {
    const el = mainRef.current;
    if (!el) return undefined;
    const THRESH = 70, MAX = 110, ENGAGE = 14; // só engata após arrasto real
    const INTERACTIVE = "button,input,textarea,select,a,[role=switch],[role=button]";
    const st = { active: false, startY: 0, pulling: false };
    const onStart = (e) => {
      st.active = false; st.pulling = false;
      // não capturar gestos que começam num controle (senão o clique é cancelado no iOS)
      const tgt = e.target;
      if (tgt && tgt.closest && tgt.closest(INTERACTIVE)) return;
      if (el.scrollTop <= 0 && e.touches.length === 1) { st.active = true; st.startY = e.touches[0].clientY; }
    };
    const onMove = (e) => {
      if (!st.active) return;
      const dy = e.touches[0].clientY - st.startY;
      if (dy <= 0 || el.scrollTop > 0) { if (st.pulling) { st.pulling = false; setPullY(0); } return; }
      if (!st.pulling && dy < ENGAGE) return;          // ainda é um toque, não um arrasto
      st.pulling = true;
      setPullY(Math.min(MAX, (dy - ENGAGE) * 0.5));
      if (e.cancelable) e.preventDefault();             // só após confirmar o arrasto
    };
    const onEnd = () => { if (st.pulling && pullYRef.current >= THRESH && refreshRef.current) refreshRef.current(); st.active = false; st.pulling = false; setPullY(0); };
    el.addEventListener("touchstart", onStart, { passive: true });
    el.addEventListener("touchmove", onMove, { passive: false });
    el.addEventListener("touchend", onEnd, { passive: true });
    el.addEventListener("touchcancel", onEnd, { passive: true });
    return () => { el.removeEventListener("touchstart", onStart); el.removeEventListener("touchmove", onMove); el.removeEventListener("touchend", onEnd); el.removeEventListener("touchcancel", onEnd); };
  }, []);

  // Notificações locais: detecta movimentos relevantes da carteira.
  const notifRef = useRef({});
  useEffect(() => {
    const n = data && data.config && data.config.notif;
    if (!n || !n.enabled) return;
    // Guarda de pregão (quick task 260824-i45, item 5). `mercado` vem de
    // /api/market/status → pregao.in_market_hours(): a fonte CANÔNICA, com
    // feriado fixo e móvel. O front NÃO reimplementa esse calendário — grep
    // confirmou que não existe equivalente em web/src/ e não é para passar a
    // existir. Sem esta guarda, o laço dispara a cada mudança de `quotes`,
    // inclusive com cotação stale de madrugada.
    // `null` (1ª consulta em voo) e `{ erro: true }` (rede falhou) são estado
    // INDETERMINADO: não afirmamos que está aberto (princípio 4) e também não
    // perdemos o evento — o `return` acontece ANTES de tocar
    // `notifRef.current[p.t]`, então o `armado` fica intacto e o aviso sai na
    // primeira avaliação com o pregão confirmado aberto (princípio 9). Um
    // `continue` DENTRO do laço não serviria: a entrada de `notifRef` já
    // teria sido criada.
    const pregaoAberto = !!(mercado && !mercado.erro && mercado.aberto);
    if (!pregaoAberto) return;
    // 261210-sil: com o Operador no servidor executando aquele marco, o alerta
    // local fica em silêncio — o push do servidor (pós-execução) é a fonte da
    // verdade. Antes o Operador recebia "Execute a saída na corretora" e a
    // ordem simulada não saía (princípio 2). O `armado` continua sendo
    // atualizado, para não represar um aviso se o servidor for desligado.
    // Sem dep nova: `appMode` deriva de `data` e o efeito roda a cada `quotes`.
    const ctxSrv = { agent: data.agent, logado: !!(authUser && authUser.id), operador: appMode === "operador" };
    const calaStop = servidorExecutaMarco({ ...ctxSrv, tipo: "stop" });
    const calaAlvo = servidorExecutaMarco({ ...ctxSrv, tipo: "alvo" });
    for (const p of (data.positions || [])) {
      const q = quotes[p.t];
      if (!q || q.price == null) continue;
      const st = notifRef.current[p.t] || (notifRef.current[p.t] = { stopArmed: true, alvoArmed: true, varKey: "" });
      // FASE 8B (B4): título e corpo na VOZ do modo (professor × mesa)
      if (n.stop !== false && p.stop != null) {
        if (q.price <= p.stop && st.stopArmed) { if (!calaStop) notify.notifyIfEnabled(n, "stop", cp.notifStopTitulo(p.t), cp.notifStopCorpo(p.t, price(q.price), price(p.stop))); st.stopArmed = false; }
        else if (q.price > p.stop) st.stopArmed = true;
      }
      if (n.alvo !== false && p.alvo != null) {
        if (q.price >= p.alvo && st.alvoArmed) { if (!calaAlvo) notify.notifyIfEnabled(n, "alvo", cp.notifAlvoTitulo(p.t), cp.notifAlvoCorpo(p.t, price(q.price), price(p.alvo))); st.alvoArmed = false; }
        else if (q.price < p.alvo) st.alvoArmed = true;
      }
      if (n.variacao !== false && q.change != null && Math.abs(q.change) >= 5) {
        const key = new Date().toDateString() + (q.change >= 0 ? "+" : "-");
        if (st.varKey !== key) { notify.notifyIfEnabled(n, "variacao", cp.notifVarTitulo(p.t), cp.notifVarCorpo(p.t, pct(q.change), price(q.price))); st.varKey = key; }
      }
    }
    // `mercado` na dep array (260824-i45): é o que faz o efeito rodar de novo
    // quando o estado do pregão RESOLVE, entregando o aviso represado em vez
    // de engoli-lo.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [quotes, data, mercado]);

  // Tela de abertura: na 1a vez (flag do STORE) mostra login/criar conta; o
  // onboarding anônimo (orçamento/risco) só aparece se escolher "usar sem conta".
  // Debug opcional no device: no console do Safari, antes de recarregar, rode
  // `localStorage.setItem("b3-debug-welcome","1")` (ou `window.__B3_DEBUG_WELCOME=true`)
  // para logar a decisão (onboarded / já mostrado / vai mostrar).
  useEffect(() => {
    if (!data) return;
    // BLOCO 2: o welcome é o PORTÃO DE ENTRADA do app — aparece SEMPRE no boot
    // (uma vez por abertura), independente de config.onboarded e de sessão
    // ativa. Com sessão restaurada, a tela mostra "Conectado como X" + Entrar;
    // sem sessão, login/continuar sem conta. `onboarded` deixa de esconder o
    // welcome e passa a controlar APENAS se o onboarding anônimo (orçamento/
    // risco) roda ao escolher "usar sem conta".
    const onboarded = !!(data.config && data.config.onboarded);
    const willShow = !welcomeShownRef.current;
    let dbg = false;
    try { dbg = (typeof window !== "undefined") && (window.__B3_DEBUG_WELCOME || localStorage.getItem("b3-debug-welcome") === "1"); } catch { /* storage indisponível */ }
    if (dbg) { try { console.log("[welcome]", { bootGate: true, onboarded, hasSavedSession: hasSession(), alreadyShown: welcomeShownRef.current, willShow }); } catch { /* noop */ } }
    if (willShow) {
      welcomeShownRef.current = true;
      setWelcomeAuthOpen(true);
    }
  }, [data]);

  // Snapshot diário de patrimônio (Fase B1): grava 1x por sessão, após as
  // cotações chegarem (para não subestimar). upsert por dia no store.
  const snapRanRef = useRef(false);
  useEffect(() => {
    if (!data || snapRanRef.current) return;
    const positions = data.positions || [];
    const temCotacoes = positions.length === 0 || positions.some((p) => quotes[p.t] && quotes[p.t].price != null);
    if (positions.length > 0 && !temCotacoes) return; // espera as cotações
    snapRanRef.current = true;
    // 2026-10-13 (quick 261013-u7w): data do snapshot em BRT (antes, depois das 21:00 BRT gravava o dia seguinte).
    const ymd = hojeBRT();
    const m = portfolioMetrics(positions, quotes, data.cash, data.caixaReservado || 0, data.optionPositions);
    store.putSnapshot({ data: ymd, patrimonio: m.patr, caixa: m.cash, posicoesValor: m.posVal })
      .then((s) => s && setData(s))
      .catch(() => { /* offline-first: silencioso */ });
  }, [data, quotes]);
  // Fase 51: o streak deixa de contar aberturas; o dia entra por decisão (D-16),
  // com data em BRT (D-17). `config.streak` legado fica gravado, intocado.
  // Payload do card do fechamento: carrega com `data`, ao trocar de modo
  // e ao voltar ao primeiro plano (via `loadState`, que já roda na retomada).
  const [diaNaBolsa, setDiaNaBolsa] = useState({ estado: "carregando", payload: null });
  const carregarDiaNaBolsa = useCallback(async () => {
    try {
      const payload = await store.getDiaNaBolsa(appMode);
      setDiaNaBolsa({ estado: "ok", payload: payload || null });
    } catch {
      setDiaNaBolsa((d) => ({ estado: "erro", payload: d.payload })); // falha isolada: o resto da tela segue
    }
  }, [appMode]);
  carregarDiaNaBolsaRef.current = carregarDiaNaBolsa;
  const temDataRef = !!data;
  useEffect(() => { if (temDataRef) carregarDiaNaBolsa(); }, [temDataRef, carregarDiaNaBolsa]);
  useEffect(() => {
    if (typeof document === "undefined") return undefined;
    const onVis = () => { if (document.visibilityState === "visible" && temDataRef) carregarDiaNaBolsa(); };
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, [temDataRef, carregarDiaNaBolsa]);
  // Vistos (D-03): watchlist e carteira, 1x por montagem e por escopo (o ref
  // volta a false em _resetScopeState). Sem gate em storage local: o servidor
  // já deduplica por (ticker, setup, dataBase), e o guardião MOTION-01 trava a
  // contagem de storage local neste arquivo (orquestrador da Fase 51).
  const vistosDiaRef = useRef(false);
  useEffect(() => {
    if (!data || vistosDiaRef.current) return;
    vistosDiaRef.current = true;
    store.registrarVistos(data.watchlist || [], "watchlist").catch(() => {});
    store.registrarVistos((data.positions || []).map((p) => p.t), "carteira").catch(() => {});
  }, [data]);

  // FASE 8 (A3): fonte única do reset de estados derivados na TROCA de escopo
  // (login/logout/exclusão) — evita vazar análises/cotações entre contas.
  const _resetScopeState = () => {
    setAnalysis({}); setExpanded({}); setQuotes({}); setWlScan(null); setDestaque({ stage: "idle" });
    _proativoDono.t = null;   // conta nova recomeça elegível à via proativa
    notifRef.current = {};
    vistosDiaRef.current = false;   // Fase 51: a conta nova registra os próprios vistos
    // Fase 40 (ESTADO-01, D-04/SC#4): nenhum ticker/aba lembrado de uma
    // conta pode aparecer para outra (cenário C). setOpcoesMemoria(null)
    // limpa o valor lido pelo próximo mount; setEscopoOpcoes incrementa a
    // key de <OpcoesScreen> para remontar a tela SE ela já estiver montada
    // (cenário C2 — login/register/oauth não trocam `tab`, então a
    // instância atual sobreviveria ao reset sem esta linha). Os 5
    // call-sites (login/register/oauth/logout/deleteAccount) herdam de
    // graça, por já chamarem _resetScopeState().
    setOpcoesMemoria(null); setOpcoesAbrirTicker(null); setEscopoOpcoes((n) => n + 1);
  };

  // Sair da conta (ou excluí-la) volta para o PORTÃO DE LOGIN.
  //
  // Antes ia para `setWelcomeOpen(true)` — o modal de ONBOARDING (orçamento e
  // perfil de risco). Quem acabou de sair não está configurando nada; e desde
  // que o acesso sem conta foi removido, login é a única porta do app. O
  // onboarding continua existindo, no lugar dele: depois do próximo login,
  // quando a conta ainda não tiver passado por ele.
  const _voltarAoLogin = () => {
    setWelcomeOpen(false);        // fecha o onboarding, se estava aberto
    setAuthOpen(false);           // e o modal de conta da Config
    welcomeShownRef.current = true;  // o efeito de boot não reabre por cima
    setWelcomeAuthOpen(true);
  };

  // Onda B (2026-10-08) — voltar do sistema sobe UM nível. Decisão: os botões da UI
  // seguem mudando estado direto; a history do navegador só ESPELHA a profundidade
  // (navStack.js) e é reconciliada (pushState / history.go(-n)); `popstate` aplica
  // subirNivel(). Raiz de aba = comportamento nativo. Sem URL no pushState (T-1ar-02).
  // Override do orquestrador (B1): só o contador `b3nav` da history é lido, no mount,
  // para desfazer entradas órfãs após reload (navegação pura, zero dado financeiro).
  // Hooks ficam ANTES dos early returns do App.
  const estadoNav = {
    tab, carteiraView, perfilView,
    opcoes: tab === "opcoes" ? opcoesNav : null,
    conceito: conceitoAberto ? { trilha: (conceitoAberto.trilha || []).length } : null,
    // Onda J (2026-10-10, quick 261010-f50): camadas como LISTA (J-D1), card expandido (J-D5/J-D6),
    // StopAlvo e Auth incluídos (J-D7). Ordem real de z-index fica em navStack.ORDEM_CAMADAS.
    modais: [tab === "carteira" && carteiraView === "main" && posicaoNav && "posicao", catalogOpen && "catalog", buyModal && "buy", sellModal && "sell", stopAlvoFor && "stopAlvo", tab === "radar" && radarNav.deep && "radarDeep", aboutOpen && "about", tourOpen && "tour", authOpen && "auth", petOpen && "pet", borisIntroOpen && "borisIntro", techFor && "tech"].filter(Boolean),
    cardExpandido: tab === "mercado" ? Object.values(expanded).some(Boolean) : tab === "radar" ? !!radarNav.card : false,
  };
  const profNav = profundidade(estadoNav);
  const profTela = profundidadeDeTela(estadoNav); // J-D9: transição ignora modais/card/sheet
  const empurradasRef = useRef(0);
  const ignorarPopRef = useRef(0);
  const estadoNavRef = useRef(estadoNav);
  estadoNavRef.current = estadoNav;
  const aplicarSubidaRef = useRef(null);
  aplicarSubidaRef.current = (acao) => {
    if (acao === "conceitoVoltar") A.voltarConceito();
    else if (acao === "conceitoFechar") A.closeConceito();
    else if (acao === "carteiraMain") setCarteiraView("main");
    else if (acao === "perfilHub") setPerfilView("hub");
    else if (acao === "opcoesVoltar") { if (!opcoesVoltarRef.current) return false; opcoesVoltarRef.current(); }
    else if (acao === "fecharModal") {
      // Onda J: mesmos handlers dos botões. `ctx` (const abaixo) só é lido quando o gesto ocorre, após o render.
      const fecharCamada = {
        catalog: A.closeCatalog, buy: A.closeBuy, sell: A.closeSell, stopAlvo: A.closeStopAlvo,
        radarDeep: () => { if (radarFecharRef.current) radarFecharRef.current("deep"); },
        about: A.closeAbout, tour: A.closeTour,
        auth: () => setAuthOpen(false), pet: () => setPetOpen(false),
        borisIntro: () => ctx.marcarBorisIntroVisto(),
        tech: A.closeTech,
        posicao: () => { if (posicaoFecharRef.current) posicaoFecharRef.current(); },
      };
      const fn = fecharCamada[modalDoTopo(estadoNavRef.current)];
      if (!fn) return false;
      fn();
    } else if (acao === "recolherCard") {
      if (tab === "mercado") Object.keys(expanded).filter((t) => expanded[t]).forEach((t) => A.toggleExpand(t));
      else if (tab === "radar" && radarFecharRef.current) radarFecharRef.current("card");
      else return false;
    } else return false;
    return true;
  };
  useEffect(() => {
    if (typeof window === "undefined" || !window.history) return;
    const r = reconciliarPilha(empurradasRef.current, profNav);
    if (r.tipo === "push") {
      for (let i = 0; i < r.n; i++) window.history.pushState({ b3nav: empurradasRef.current + i + 1 }, "");
    } else if (r.tipo === "voltar") {
      ignorarPopRef.current += 1;
      window.history.go(-r.n);
    }
    empurradasRef.current = profNav;
  }, [profNav]);
  useEffect(() => {
    if (typeof window === "undefined" || !window.history) return undefined;
    // B1: reload deixa entradas b3nav órfãs; volta à entrada raiz sem aplicar subida.
    const orfas = entradasOrfas(window.history.state);
    if (orfas > 0) { ignorarPopRef.current += 1; window.history.go(-orfas); }
    const onPop = () => {
      if (ignorarPopRef.current > 0) { ignorarPopRef.current -= 1; return; }
      if (empurradasRef.current <= 0) return;
      empurradasRef.current -= 1;
      const acao = subirNivel(estadoNavRef.current);
      if (!(acao && aplicarSubidaRef.current && aplicarSubidaRef.current(acao))) empurradasRef.current = 0;
    };
    window.addEventListener("popstate", onPop);
    // Android: backButton do Capacitor cai no MESMO popstate; na raiz sai do app (nativo).
    let removerBack = null;
    if (isNative) {
      import("@capacitor/app").then(({ App: CapApp }) => {
        CapApp.addListener("backButton", () => {
          if (empurradasRef.current > 0) window.history.back(); else CapApp.exitApp();
        }).then((h) => { removerBack = () => h.remove(); });
      }).catch(() => { /* plugin ausente: segue o padrão do WebView */ });
    }
    return () => {
      window.removeEventListener("popstate", onPop);
      if (removerBack) removerBack();
    };
  }, []);
  // iOS: WKWebView do Capacitor não tem swipe-back e web/ios é gitignored -> swipe de borda próprio.
  useEffect(() => {
    if (!isNative || Capacitor.getPlatform() !== "ios") return undefined;
    let ini = null;
    const onStart = (e) => {
      ini = null;
      if (!e.touches || e.touches.length !== 1) return;
      const t = e.touches[0];
      // Onda G (2026-10-08): superconjunto — sliders (input range) e trilhos marcados não disparam o voltar.
      if (e.target && e.target.closest && e.target.closest("canvas, input[type=\"range\"], [data-sem-gesto-voltar]")) return;
      const ae = typeof document !== "undefined" ? document.activeElement : null;
      if (campoDeTextoFocado({ tag: e.target && e.target.tagName, type: e.target && e.target.type, editavel: !!(e.target && e.target.isContentEditable) }) || (ae && campoDeTextoFocado({ tag: ae.tagName, type: ae.type, editavel: !!ae.isContentEditable }))) return; // Onda J (J-D10): digitando, o swipe não volta
      ini = { x0: t.clientX, y0: t.clientY };
    };
    const onEnd = (e) => {
      const t = e.changedTouches && e.changedTouches[0];
      const i0 = ini; ini = null;
      if (!i0 || !t) return;
      if (ehGestoVoltarBorda({ ...i0, x1: t.clientX, y1: t.clientY }) && empurradasRef.current > 0) window.history.back();
    };
    const onCancel = () => { ini = null; };
    document.addEventListener("touchstart", onStart, { passive: true });
    document.addEventListener("touchend", onEnd, { passive: true });
    document.addEventListener("touchcancel", onCancel, { passive: true });
    return () => {
      document.removeEventListener("touchstart", onStart);
      document.removeEventListener("touchend", onEnd);
      document.removeEventListener("touchcancel", onCancel);
    };
  }, []);

  // Onda B (2026-10-08): memória de UI da sessão (Map em ref; sem disco) + scroll do
  // <main> por chave de tela. Hooks antes dos early returns.
  const uiMemoRef = useRef(new Map());
  const scrollPorChaveRef = useRef(new Map());
  const chaveScroll = chaveDeScroll(estadoNav);
  const chaveScrollRef = useRef(chaveScroll);
  useLayoutEffect(() => {
    chaveScrollRef.current = chaveScroll;
    const el = mainRef.current;
    if (el) el.scrollTop = scrollPorChaveRef.current.get(chaveScroll) || 0;
  }, [chaveScroll]);

  // Onda B (2026-10-08, decisão 3): classe de transição da tela, calculada em layout
  // effect sobre `chaveTela` (antes do paint). 1º mount e reduced-motion: sem classe.
  const chaveTela = chaveDeTela(estadoNav);
  const transTelaRef = useRef({ tab, prof: profTela });
  const [classeTela, setClasseTela] = useState(undefined);
  useLayoutEffect(() => {
    const ant = transTelaRef.current;
    transTelaRef.current = { tab, prof: profTela };
    setClasseTela(REDUCE_MOTION ? undefined : classeDaTransicao(transicaoDe(ant, { tab, prof: profTela })));
  }, [chaveTela]);

  const ctx = {
    uiMemo: uiMemoRef.current,
    // Onda B (2026-10-08): OpcoesScreen relata nível e registra seu "voltar".
    reportarNavOpcoes: (nivel, temTicker, sheet) => setOpcoesNav((p) => (p.nivel === nivel && p.temTicker === !!temTicker && (p.sheet || 0) === (sheet || 0)) ? p : { nivel, temTicker: !!temTicker, sheet: sheet || 0 }),
    // Onda J (J-D6): canal do Radar (card aberto / DeepModal), mesmo padrão das Opções.
    reportarNavRadar: (card, deep) => setRadarNav((p) => (p.card === !!card && p.deep === !!deep) ? p : { card: !!card, deep: !!deep }),
    registrarFecharRadar: (fn) => { radarFecharRef.current = typeof fn === "function" ? fn : null; },
    reportarNavPosicao: (aberta) => setPosicaoNav((v) => (v === !!aberta ? v : !!aberta)),
    registrarFecharPosicao: (fn) => { posicaoFecharRef.current = typeof fn === "function" ? fn : null; },
    registrarVoltarOpcoes: (fn) => { opcoesVoltarRef.current = typeof fn === "function" ? fn : null; },
    // qa/audit-2026-08-07 (item 5): fonte ÚNICA de "estamos em Modo Operador?"
    // Novo código lê `ctx.operador`, nunca redevira de data.config.appMode.
    // FIX-C21 (2026-08-23) fechou a migração: as 10 leituras independentes
    // que existiam foram todas trocadas por `ctx.operador` (fora de App()) ou
    // pela variável local `appMode` (dentro de App()) — a própria montagem
    // abaixo agora deriva de `appMode` em vez de recomputar. O guardião
    // `web/tests/test_fase5_appmode_fonte_unica.mjs` trava a CLASSE do erro
    // (uma leitura independente nova volta a quebrar o teste).
    // `data` pode ser null no boot (antes do 1º getState resolver) — `appMode`
    // (linha acima) já cobre esse guard, então a derivação abaixo é segura.
    operador: appMode === "operador",
    diaNaBolsa,
    recarregarDiaNaBolsa: carregarDiaNaBolsa,
    // Fase 2 (MERC-01, D-08): mesmo canal de sempre — WelcomeAuthScreen e o
    // resto da árvore leem `ctx.mercado`, nunca recalculam o status em outro
    // lugar. Ver o useEffect de boot do estado `mercado`, acima.
    mercado,
    // Fase 2 (02-06, T-02-30): botão "tentar de novo" do BuyModal/SellModal
    // quando `ctx.mercado.erro` — chama a MESMA função do efeito de boot via
    // ref, nunca uma segunda consulta.
    recarregarMercado: () => { const fn = consultarMercadoRef.current; if (fn) fn(); },
    data, quotes, analysis, expanded, analysisModel, setAnalysisModel, A, quotesAt, quotesLoading, test, keyDraft, setKeyDraft, cp, wlQuota,
    catalogSel, setCatalogSel, buyModal, setBuyModal, cycleBusy, addState, setAddState,
    catalogLimite,   // 25-06: recusa por limite do PUT em massa (CatalogModal)
    sellModal, setSellModal, wlScan, wlScanLoading, destaque,
    themePref, themeKey, aboutOpen,
    stopAlvo, stopAlvoFor,
    didatica, conceitoAberto,   // camada de entendimento
    kbCatalogo, recarregarKb: carregarKb,  // Fase 38 (38-03): glossário genérico da KB
    // A folha proativa ADIA enquanto houver outro overlay na tela: ela é
    // one-shot por conceito, para sempre, e abrir sob o portão de abertura ou
    // sob o tour queimaria a estreia sem ninguém ler.
    overlayLivre: !tourOpen && !aboutOpen && !welcomeOpen && !welcomeAuthOpen && !conceitoAberto && !petOpen && !borisIntroOpen && !posicaoNav,
    goMercado: () => setTab("mercado"),
    // aba-opcoes F2 (D-0.1, 2026-09-10): PONTO ÚNICO de entrada do Operador
    // IA, agora que ele saiu da barra inferior e virou sub-tela do Portfólio.
    // Hoje o único chamador é a linha no topo do Portfólio (a auditoria da
    // fase confirmou zero `go("agente")`/`setTab("agente")` no repo); ele
    // nasce como ponto único para um deep link ou push futuro ter um lugar
    // só para apontar, em vez de replicar os três setters.
    goAgente: () => { setPerfilView("hub"); setTab("carteira"); setCarteiraView("agente"); },
    // Fase 27 (27-02, D2 do 27-CONTEXT): caminho do estado vazio da aba
    // Opções. O destino é a CARTEIRA e não o Mercado por decisão explícita do
    // Alex — a aba opera sobre o que a pessoa TEM, e mandá-la para a watchlist
    // seria oferecer intenção onde o que falta é lastro. Mesmo padrão de três
    // setters do `goAgente` acima, pela mesma razão: ponto único de entrada,
    // em vez de replicar a navegação em cada chamador.
    goCarteira: () => { setPerfilView("hub"); setTab("carteira"); setCarteiraView("main"); },
    // Fase 45 (M7): destino do link "Ver no histórico de operações" do card de estrutura vencida.
    goHistoricoOperacoes: () => { setPerfilView("hub"); setTab("carteira"); setCarteiraView("historico"); },
    // Fase 45 (M7): troca de conta/escopo limpa o mapa de estruturas do card de Posições.
    escopoSeq: escopoOpcoes,
    // Fase 32 (32-02), D-03: PONTO ÚNICO de entrada na aba Opções a partir de
    // outra tela — mesma razão registrada em goAgente acima. `navigate` já
    // zera carteiraView/perfilView, então este destino chega sempre limpo.
    // Fase 39 (NAV-01): `aba` é opcional — sem argumento, comportamento
    // idêntico ao de hoje. Com string, grava em `opcoesAbaInicial` o pedido
    // one-shot que o OpcoesScreen (Plano 04) consome no mount; a validação
    // contra as 3 abas válidas é do próprio OpcoesScreen, que ignora valor
    // desconhecido.
    // Fase 45 (D-05): 2º argumento opcional `{ abrirTicker }` — one-shot que abre
    // Oportunidades com o painel do ticker já aberto (UI-SPEC §Navegação).
    goOpcoes: (aba, opts) => { if (typeof aba === "string") setOpcoesAbaInicial(aba); if (opts && typeof opts.abrirTicker === "string" && opts.abrirTicker) { setOpcoesMemoria({ ticker: opts.abrirTicker, aba: "oportunidades" }); setOpcoesAbrirTicker(opts.abrirTicker); } navigate("opcoes"); },
    opcoesAbaInicial,
    limparOpcoesAbaInicial: () => setOpcoesAbaInicial(null),
    opcoesAbrirTicker,
    limparOpcoesAbrirTicker: () => setOpcoesAbrirTicker(null),
    opcoesMemoria,
    // Fase 40 (ESTADO-01): OpcoesScreen chama isto a cada mudança de
    // ticker/abaOpcoes (useEffect([ticker, abaOpcoes]) sem cleanup) — grava
    // { ticker, aba } em memória no pai que nunca desmonta. Espelha a forma
    // de setOpcoesAbaInicial/limparOpcoesAbaInicial acima, mas é eco
    // contínuo (grava a cada mudança), não consumo único (D-03: os dois
    // slots ficam independentes).
    lembrarOpcoes: (m) => setOpcoesMemoria(m),
    // Fase 32 (32-02), Decisão A: fonte única do bloco cross-posição de
    // opções — CarteiraScreen e (Plano 32-03) OpcoesScreen leem o MESMO
    // objeto, nunca duas instâncias do hook.
    curadoria,
    // aba-opcoes F2: telas fora de App.jsx (web/src/opcoes/) não podem
    // importar daqui — seria ciclo. `PriceChart` e a paleta em HEX (var()
    // não resolve em canvas) chegam pelo ctx, e o `store` também: ele é
    // escolhido em runtime entre deviceStore e serverStore.
    PriceChart,
    palette: paletteFor(themeKey, appMode),
    store,
    // FASE 2 (2.1): ponte Descobrir → Avaliar. Garante o ativo na watchlist,
    // navega para Avaliar e dispara a análise N2 daquele ativo.
    // FASE 5 (fix): mesma correção do addToWatchlist — addWatchlistTicker aceita
    // ativos fora do catálogo (o putWatchlist os descartava em silêncio).
    openAvaliar: async (t) => {
      try {
        if (!(data.watchlist || []).includes(t)) {
          const s = await store.addWatchlistTicker(t);
          setData(s);
        }
        setCarteiraView("main"); setPerfilView("hub"); setTab("mercado");
        A.analyze(t);
      } catch (e) { flash("Erro: " + (e.message || e)); }
    },
    openWelcome: () => setWelcomeOpen(true),
    openWelcomeAuth: () => { welcomeShownRef.current = true; setWelcomeAuthOpen(true); },
    openStopAlvo: (t) => { setStopAlvoFor(t); A.runStopAlvoFor(t); }, // FASE 3: abre popup do ativo e analisa só ele
    markOnboarded: async () => {
      setData((d) => (d ? { ...d, config: { ...d.config, onboarded: true } } : d));
      try { await store.putConfig({ onboarded: true }); } catch { /* silencioso */ }
    },
    // F6: fecha a apresentação do Boris e grava `borisIntroVisto` — nunca
    // mais reaparece sozinha (mesmo espelho de `markOnboarded`).
    marcarBorisIntroVisto: async () => {
      setBorisIntroOpen(false);
      setData((d) => (d ? { ...d, config: { ...d.config, borisIntroVisto: true } } : d));
      try { await store.putConfig({ borisIntroVisto: true }); } catch { /* silencioso */ }
    },
    // FASE 2 — conta opcional. Handlers guardados; erros sobem para o AuthModal.
    // FASE 8 (A3): toda TROCA de escopo (entrar OU sair) limpa os estados
    // derivados em memória — sem isso, análises/cotações do escopo anterior
    // vazavam para o novo (o merge {...seed, ...cur} do loadState preservava
    // o antigo). Fonte única: _resetScopeState.
    authUser,
    openAuth: () => setAuthOpen(true),
    // FASE 8B (N2): no NATIVO o estado pós-login vem SEMPRE do deviceStore
    // (local-first; o namespace já trocou) — o estado do servidor sobrescrevia
    // o doc do aparelho e a identidade (appMode/termo/risco) "se perdia".
    login: async ({ email, password }) => {
      const r = await auth.login({ email, password });
      if (r && r.user) { setAuthUser(r.user); setAnalyticsUser(r.user.id); } // qa/47 (Fase 2)
      _resetScopeState();
      if (!isNative && r && r.state) setData(r.state); else await loadState();
      refreshQuotes();
      flash("Conectado.");
      return r;
    },
    register: async ({ email, password, name }) => {
      const r = await auth.register({ email, password, name });
      if (r && r.user) { setAuthUser(r.user); setAnalyticsUser(r.user.id); } // qa/47 (Fase 2)
      _resetScopeState();
      if (!isNative && r && r.state) setData(r.state); else await loadState();
      refreshQuotes();
      flash("Conta criada.");
      return r;
    },
    // FASE 2 — login social (Apple/Google). A UI está pronta; o token nativo é
    // obtido pelos plugins Capacitor quando configurados. O servidor já valida.
    oauth: async ({ provider, idToken, name, authorizationCode }) => {
      const r = await auth.oauth({ provider, idToken, name: name || undefined, authorizationCode: authorizationCode || undefined });
      if (r && r.user) { setAuthUser(r.user); setAnalyticsUser(r.user.id); } // qa/47 (Fase 2)
      _resetScopeState();
      if (!isNative && r && r.state) setData(r.state); else await loadState();
      refreshQuotes();
      flash("Conectado.");
      return r;
    },
    // FASE 8 (A3): sair da conta é um RESET completo, não só o token. Antes o
    // logout limpava token/escopo mas: (a) analysis/expanded/quotes/wlScan/
    // destaque seguiam NA MEMÓRIA com os dados da conta; (b) nada levava de
    // volta ao portão de entrada — o app "parecia" logado. Agora: limpa os
    // estados derivados, recarrega o escopo anônimo, atualiza cotações e
    // REABRE o welcome (saída visível e inequívoca).
    logout: async () => {
      await auth.logout();
      setAuthUser(null);
      setAnalyticsUser(null); // qa/47 (Fase 2)
      _resetScopeState();
      await loadState();
      refreshQuotes();
      setCarteiraView("main"); setPerfilView("hub"); setTab("evolucao");
      _voltarAoLogin();
      flash("Você saiu da conta.");
    },
    deleteAccount: async () => {
      await auth.deleteAccount();
      setAuthUser(null);
      setAnalyticsUser(null); // qa/47 (Fase 2)
      _resetScopeState();
      await loadState();
      refreshQuotes();
      setCarteiraView("main"); setPerfilView("hub"); setTab("evolucao");
      _voltarAoLogin();
      flash("Conta excluída.");
    },
  };

  // chips do topo
  const { patr, dia } = useMemo(() => {
    if (!data) return { patr: null, dia: 0 };
    const m = portfolioMetrics(data.positions, quotes, data.cash, data.caixaReservado || 0, data.optionPositions);
    return { patr: m.patr, dia: m.dayVal };
  }, [data, quotes]);

  const tickerItems = useMemo(() => {
    if (!data) return [];
    return (data.watchlist || []).map((t) => { const q = quotes[t] || {}; return { t, priceStr: price(q.price), chStr: pct(q.change), color: (q.change || 0) >= 0 ? T.positive : T.negative, arrow: (q.change || 0) >= 0 ? "▲" : "▼" }; });
  }, [data, quotes]);

  // F4 (Boris em todas as telas): qual aba o pet está explicando agora.
  // Histórico é sub-tela de Carteira (carteiraView), as demais mapeiam 1:1
  // com `tab`. As sub-telas do Perfil (config/ia/notificações/…) todas caem
  // em "perfil" — a tabela do plano não pede granularidade ali.
  // 2026-09-10 (aba-opcoes F2): "agente" entrou como TERCEIRA sub-tela da
  // Carteira, porque o Operador IA saiu da barra inferior. O pet continua
  // explicando a tela "agente" com o mesmo snapshot de antes.
  // Fase 41 (TELAS-01, 2026-09-25): a ternária virou telaDoAssistente(),
  // lida do registro único web/src/telas.js — as sub-telas de carteira
  // (agente/historico) são declaradas lá via subtelaDe/carteiraView, em vez
  // de repetidas aqui. Mesmo resultado para as mesmas combinações.
  const petTela = telaDoAssistente(tab, carteiraView);

  // O snapshot por tela é o MESMO view-model que a tela já usa para renderizar
  // (D6 do plano): nada de raspar tela, nada de conta nova. "mercado" segue
  // FORA daqui de propósito — o formato dele já existe e não muda (vem de
  // `r.itens`, dentro do próprio PetSheet, depois que /api/pet/resumo responde).
  // Fase 41 (TELAS-01, 2026-09-25, D-03): o switch abaixo NÃO foi editado —
  // dados de runtime não viram registro estático. Os `case "<id>":` deste
  // switch são amarrados às entradas `snapshot: "switch"` de
  // web/src/telas.js por web/tests/test_telas_registro.mjs (PARTE E,
  // 41-02) — case novo sem entrada no registro, ou entrada sem case,
  // reprova em teste. "mercado" é `snapshot: "petSheet"` no registro (a
  // única tela sem case aqui, de propósito, ver comentário acima).
  const petSnapshot = useMemo(() => {
    if (!data) return {};
    switch (petTela) {
      case "carteira": {
        const m = portfolioMetrics(data.positions, quotes, data.cash, data.caixaReservado || 0, data.optionPositions);
        return {
          posicoes: (data.positions || []).map((p) => ({ ticker: p.t, qty: p.qty, precoMedio: p.avg, stop: p.stop, alvo: p.alvo })),
          caixa: data.cash,
          resultadoAberto: m.openPnL,
          resultadoAbertoPct: m.openPct,
          patrimonio: m.patr,
        };
      }
      case "evolucao": {
        const m = portfolioMetrics(data.positions, quotes, data.cash, data.caixaReservado || 0, data.optionPositions);
        const diaPct = dayReturnPct(m.patr, m.dayVal);
        const hoje = hojeBRT();
        const ec = equityCurve(data.equitySnapshots, (data.config || {}).initialBudget, m.patr, hoje);
        return {
          patrimonio: m.patr,
          resultadoDia: m.dayVal,
          resultadoDiaPct: diaPct,
          retornoAcumuladoPct: ec.retAcum,  // null quando a base é indeterminada — nunca 0
          retornoAcumuladoOrigem: ec.baseOrigem,
          retornoAcumuladoDesde: ec.baseDesde,
          drawdownPct: ec.drawdown,
        };
      }
      case "radar": {
        // O Radar em si guarda o resultado da varredura em estado LOCAL da tela
        // (não em `ctx`) — reaproveitar exigiria içar esse estado. `wlScan` é o
        // scan da MESMA família (confluência + setup, `store.scan`) que já vive
        // em `ctx` e alimenta a Home; é o candidato mais próximo sem içar
        // estado. Decisão registrada aqui: candidatos ficam restritos à
        // watchlist, não ao universo completo do Radar.
        const results = (wlScan && wlScan.results) || [];
        return {
          candidatos: results.slice(0, 12).map((r) => ({ ticker: r.ticker, confluencia: r.confluencia, melhorSetup: r.melhorSetup, decisao: r.plano && r.plano.decisao })),
        };
      }
      case "agente": {
        const ag = data.agent || {};
        return {
          ativo: !!ag.serverEnabled,
          modo: ag.mode || (ag.autonomous ? "executar" : "sinalizar"),
          regras: ag.rules || {},
        };
      }
      case "historico": {
        const h = data.history || [];
        const fechadas = h.filter((x) => x && x.pnl != null);
        const pnlTotal = fechadas.reduce((s, x) => s + (Number(x.pnl) || 0), 0);
        return {
          operacoes: h.slice(-12).map((x) => ({ data: x.date, tipo: x.type, ticker: x.t, qty: x.qty, preco: x.price, pnl: x.pnl })),
          totalOperacoes: h.length,
          pnlTotalFechadas: pnlTotal,
        };
      }
      // Fase 26 / achado A1 (2026-09-12): a aba Opções entrou no `BottomNav`
      // na Fase 24 e ficou de fora DESTE switch e de `conceitos.PET_TELAS` —
      // o Boris caía no `default: return {}` e o backend respondia o resumo
      // de "mercado" (a Watchlist). Ficava mudo na aba mais nova, sem erro.
      //
      // O que NÃO vai aqui, e por quê: o ativo escolhido, a tese, o vencimento
      // e a cadeia são estado LOCAL de `OpcoesScreen.jsx`, que é isolado por
      // desenho (não importa nada de `App.jsx`, e o contrário seria ciclo).
      // Içar esse estado para o App é exatamente o item B2/C3 do
      // `26-CONTEXT.md`, deixado FORA desta rodada por decisão registrada.
      // Inventar os campos aqui (mandar `ticker: null` como se a tela não
      // tivesse ativo aberto) mentiria para o assistente — princípio 4. Então
      // o snapshot manda só o que o App realmente tem: o universo da aba (a
      // mesma watchlist que `OpcoesScreen` recebe via `ctx.data.watchlist`) e
      // as posições de opção da carteira simulada (ADR-003).
      case "opcoes": {
        const opts = data.optionPositions || [];
        return {
          universo: (data.watchlist || []).slice(0, 12),
          posicoesOpcoes: opts.slice(0, 12).map((p) => ({
            contrato: p.id, subjacente: p.underlying, tipo: p.optionType,
            strike: p.strike, vencimento: p.expiration, qty: p.qty,
            premioMedio: p.avg, lastro: !!p.lastro,
          })),
          totalPosicoesOpcoes: opts.length,
          // Nem null nem omissão: as duas seriam lidas como "a pessoa não
          // escolheu ativo nenhum". O MOTIVO ocupa o lugar do valor ausente —
          // o mesmo padrão de `RazaoGanhoPerda` em `OpcoesScreen.jsx`, onde
          // sem número vai o porquê. Ver comentário acima.
          selecaoDaTela: "não disponível: o ativo/tese/vencimento escolhidos vivem no estado local da aba Opções e não chegam a este snapshot",
        };
      }
      case "perfil": {
        const cfg = data.config || {};
        const prof = data.profile || {};
        return {
          modo: appMode, // FIX-C21: lê a fonte única
          orcamentoInicial: cfg.initialBudget,
          risco: prof.risco,
          horizonte: prof.horizonte,
          notificacoesAtivas: !!(cfg.notif && cfg.notif.enabled),
        };
      }
      default:
        return {};
    }
  }, [petTela, data, quotes, wlScan]);

  const shell = {
    // O shell REDECLARA o bloco de tema (.b3-theme-dark/-light), então precisa
    // redeclarar o modo junto. O override do modo é um seletor COMPOSTO
    // (.b3-mode-operador.b3-theme-dark) e as duas classes têm que estar no
    // MESMO elemento: com só "b3-theme-dark" aqui, a regra base do tema vencia
    // dentro do shell e todo var(--accent) da árvore voltava pro acento do
    // ESTUDO — o modo só sobrevivia no <html>, acima do app inteiro. Defeito
    // antigo que ficou invisível enquanto o acento do Estudo era o âmbar da
    // marca (parecia cor de marca); com o azul do Brand Book v2 ele apareceu na
    // hora, porque o Operador passou a se pintar de Estudo.
    className: "b3 b3-shell b3-theme-" + themeKey + (appMode === "operador" ? " b3-mode-operador" : ""),
    style: { boxSizing: "border-box", background: T.bgBase, color: T.textPrimary, fontFamily: SANS, display: "flex", flexDirection: "column", WebkitFontSmoothing: "antialiased", paddingTop: "env(safe-area-inset-top)", overflow: "hidden" },
  };
  const firstName = ((data && data.config && data.config.userName) || "").trim().split(/\s+/)[0] || "";

  if (loadErr) {
    return (
      <div {...shell}>
        <GlobalStyle />
        <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", padding: "24px" }}>
          <div style={{ ...card, padding: "22px", maxWidth: "420px", textAlign: "center" }}>
            <div style={{ fontSize: "16px", fontWeight: 700 }}>Não consegui falar com o servidor</div>
            <p style={{ color: T.textMuted, fontSize: "13px", lineHeight: 1.5, margin: "8px 0 14px" }}>Verifique se o backend está rodando (porta 8787). Detalhe: {loadErr}</p>
            <button onClick={loadState} style={{ padding: "10px 18px", borderRadius: "8px", border: `1px solid ${T.accent}`, background: T.accentTint, color: T.accent, fontWeight: 700, fontSize: "13px" }}>Tentar de novo</button>
          </div>
        </div>
      </div>
    );
  }

  if (!data) {
    return (
      <div {...shell}>
        <GlobalStyle />
        <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", gap: "10px", color: T.textMuted }}>
          <Spinner /> Carregando…
        </div>
      </div>
    );
  }

  return (
    <ThemeCtx.Provider value={{ key: themeKey, mode: appMode }}>
    <div {...shell}>
      <GlobalStyle />
      {/* qa/mock v2: FRISO de modo — barra fina no topo na cor do modo (sinal
          redundante de identidade, além do acento + linha de modo no Topbar). */}
      <div aria-hidden style={{ height: "3px", flex: "none", background: `linear-gradient(90deg, ${T.accent}, ${T.accentSoft})` }} />
      <Ticker items={tickerItems} live={Object.keys(quotes).length > 0} />
      <Topbar patr={patr} dia={dia} caixa={data.cash} name={firstName} modeChip={cp.chipModo} mercado={mercado} cp={cp} onProfile={() => { setPerfilView("hub"); setTab("perfil"); }} />

      <main ref={mainRef} style={{ position: "relative", flex: 1, minHeight: 0, overflowY: "auto", overflowX: "hidden", WebkitOverflowScrolling: "touch" }} onScroll={(e) => { scrollPorChaveRef.current.set(chaveScrollRef.current, e.currentTarget.scrollTop); }}>
        {pullY > 0 && (
          <div style={{ position: "absolute", top: "8px", left: "50%", transform: "translateX(-50%)", zIndex: 5, opacity: Math.min(1, pullY / 70), color: T.accent, fontSize: "12px", fontWeight: 700, display: "flex", alignItems: "center", gap: "7px", pointerEvents: "none" }}>
            <span className={pullY >= 70 ? "spin" : undefined} style={{ display: "inline-block" }}>↻</span>
            {pullY >= 70 ? "Solte para atualizar" : "Puxe para atualizar"}
          </div>
        )}
        <div style={{ maxWidth: CONTENT_MAX_WIDTH, margin: "0 auto", paddingTop: "24px", paddingRight: `max(${GUTTER_X}, env(safe-area-inset-right))`, paddingBottom: "34px", paddingLeft: `max(${GUTTER_X}, env(safe-area-inset-left))`, transform: pullY ? `translateY(${pullY}px)` : undefined, transition: pullY ? "none" : "transform .2s ease" }}>
          <div key={chaveTela} className={classeTela}>
          {tab === "evolucao" && <EvolucaoScreen ctx={ctx} />}
          {tab === "mercado" && <MercadoScreen ctx={ctx} />}
          {tab === "radar" && <RadarScreen ctx={ctx} />}
          {tab === "opcoes" && <OpcoesScreen key={escopoOpcoes} ctx={ctx} />}
          {tab === "carteira" && (carteiraView === "historico"
            ? (<><BackHeader title="Histórico de operações" onBack={() => setCarteiraView("main")} /><HistoricoScreen ctx={ctx} /></>)
            : carteiraView === "agente"
              ? (<><BackHeader title={cp.tituloOperadorIA || "Operador IA"} onBack={() => setCarteiraView("main")} /><AgenteScreen ctx={ctx} /></>)
            : (<><div style={{ marginBottom: `${SP[4]}px` }}><OperadorIACard ctx={ctx} /></div><CarteiraScreen ctx={ctx} /><div style={{ marginTop: "14px" }}><button onClick={() => setCarteiraView("historico")} style={{ width: "100%", minHeight: "48px", padding: "13px", borderRadius: "13px", border: `1px solid ${T.borderSubtle}`, background: T.bgPanel, color: T.textSecondary, fontWeight: 700, fontSize: "14px", display: "flex", alignItems: "center", justifyContent: "space-between" }}><span>Ver histórico de operações</span><span aria-hidden style={{ color: T.textFaint }}>›</span></button></div></>))}
          {tab === "perfil" && (perfilView === "guia"
            ? <GuiaTelas key={guiaAbertura ? "boris-" + guiaAbertura.n : "perfil"} abertura={guiaAbertura} onClose={() => setPerfilView("hub")} />
            : perfilView === "plano"
            ? (<><BackHeader title={cp.planoTituloTela} onBack={() => setPerfilView("hub")} /><PlanoScreen ctx={ctx} /></>)
            : perfilView === "config"
            ? (<><BackHeader title="Preferências" onBack={() => setPerfilView("hub")} /><ConfigScreen ctx={ctx} /></>)
            : perfilView === "ia"
              ? (<><BackHeader title="IA & Boris" onBack={() => setPerfilView("hub")} /><AiConfigScreen ctx={ctx} /></>)
              : perfilView === "notificacoes"
                ? (<><BackHeader title="Notificações" onBack={() => setPerfilView("hub")} /><NotificacoesScreen ctx={ctx} /></>)
                : perfilView === "eficiencia"
                  ? (<><BackHeader title="Eficiência da IA" onBack={() => setPerfilView("hub")} /><EficienciaIAScreen ctx={ctx} /></>)
                  : perfilView === "atividade"
                    ? (<><BackHeader title="Atividade da IA" onBack={() => setPerfilView("hub")} /><AtividadeIAScreen ctx={ctx} /></>)
                  : perfilView === "fonteDados"
                    ? (<><BackHeader title="Fonte de dados" onBack={() => setPerfilView("hub")} /><FonteDadosScreen ctx={ctx} /></>)
                  : perfilView === "logs"
                    ? (<><BackHeader title="Diagnóstico" onBack={() => setPerfilView("hub")} /><LogsDebugScreen ctx={ctx} /></>)
                    : perfilView === "glossario"
                      ? (<><BackHeader title="Glossário" onBack={() => setPerfilView("hub")} /><TelaGlossario ctx={ctx} /></>)
                    : <PerfilHub ctx={ctx} onOpen={setPerfilView} />)}
          </div>
        </div>
      </main>

      <BottomNav tab={tab} setTab={navigate} cp={cp} />

      {catalogOpen && <CatalogModal ctx={ctx} />}
      {buyModal && <BuyModal ctx={ctx} />}
      {sellModal && <SellModal ctx={ctx} />}
      {techFor && (
        <TechnicalModal
          ticker={techFor}
          name={(data.catalog.find((c) => c.t === techFor) || {}).n}
          quote={quotes[techFor]}
          position={data.positions.find((p) => p.t === techFor)}
          period={(data.config && data.config.candlePeriod) || "1y"}
          onClose={A.closeTech}
        />
      )}
      {aboutOpen && <AboutModal onClose={A.closeAbout} />}
      {/* quick 261012-09v: o 1º uso abre o Guia de treinamento em Boas-vindas, na camada "tour". */}
      {tourOpen && <GuiaTelas abertura={ABERTURA_PRIMEIRO_USO} onClose={A.closeTour} />}
      {/* O PET: em QUALQUER aba, em QUALQUER modo de trabalho (Fase 1 da
          auditoria de UX, 2026-08-08, reverteu a restrição a Operador — o
          vocabulário já variava por modo em assistente.py/_pet_resumo_*;
          faltava só deixar o FAB aparecer) — e NUNCA abre sozinho. O FAB
          some sob overlays para não competir com folha aberta.
          F10-20260809: `fabVisivel` é o 3º controle da tela de config do
          Boris — default LIGADO nos dois modos (preserva a Fase 1 de
          propósito; o interruptor é opção pra esconder, não reversão). */}
      {didatica && didatica.ligada && ctx.overlayLivre && data.config.fabVisivel !== false && (
        <PetFab onOpen={abrirPet} />
      )}
      {petOpen && <PetSheet didatica={didatica} tela={petTela} snapshot={petSnapshot} onMostrarTela={abrirGuiaDaTela} onClose={() => setPetOpen(false)} />}
      {/* F6: apresentação do Boris, 1x — "Conversar agora" abre a MESMA folha
          do pet que o FAB abriria (reaproveita petOpen, não duplica chat);
          "Depois" só fecha. Os dois marcam borisIntroVisto (nunca mais volta
          sozinha). */}
      {borisIntroOpen && (
        <BorisIntro
          onConversar={() => { ctx.marcarBorisIntroVisto(); abrirPet(); }}
          onDepois={() => ctx.marcarBorisIntroVisto()}
        />
      )}
      {conceitoAberto && (
        <ConceitoSheet cid={conceitoAberto.cid} dados={conceitoAberto.dados}
          setor={conceitoAberto.setor || null}
          didatica={didatica} onClose={A.closeConceito}
          // Troca o conceito MANTENDO os dados do card: a allowlist do backend
          // filtra o que serve a cada um, então o encadeamento segue ancorado
          // no mesmo ativo em vez de virar texto de manual.
          onTrocar={A.trocarConceito}
          voltar={(conceitoAberto.trilha || []).length ? A.voltarConceito : null}
          // Fase 38 (38-03): discriminador explícito de fonte — default
          // "conceito" preserva os 9 call-sites existentes byte a byte;
          // "kb" (só via A.abrirVerbeteKb) resolve do catálogo já em memória.
          fonte={conceitoAberto.fonte || "conceito"}
          kbCatalogo={kbCatalogo} />
      )}
      {authOpen && <AuthModal ctx={ctx} onClose={() => setAuthOpen(false)} />}
      {stopAlvoFor && <StopAlvoModal ctx={ctx} />}
      {welcomeAuthOpen && (
        <WelcomeAuthScreen
          ctx={ctx}
          onAuthed={() => {
            // O onboarding (orçamento/perfil de risco) rodava pelo caminho do
            // "usar sem conta". Com ele removido, quem entra logando PRECISA
            // passar por aqui — senão herda o orçamento padrão sem nunca ter
            // escolhido, e a base do retorno acumulado vira um número que a
            // pessoa não reconhece. Veterano (já onboarded) entra direto.
            setWelcomeAuthOpen(false);
            if (!(data.config && data.config.onboarded)) setWelcomeOpen(true);
            else ctx.markOnboarded();
          }}
        />
      )}
      {welcomeOpen && (
        <OnboardingModal
          name={firstName}
          budget={data.config && data.config.initialBudget}
          risco={data.profile && data.profile.risco}
          onComplete={({ name, budget, risco }) => {
            if (name) A.saveName(name);
            if (budget) A.saveBudget(budget);
            if (risco) A.saveProfile({ risco });
            track("onboarding_step_completed", { step: "config" }); // qa/47: único passo hoje (sem multi-step)
            setWelcomeOpen(false);
            ctx.markOnboarded();
          }}
        />
      )}

      {toast && (
        <div style={{ position: "fixed", left: "50%", bottom: "92px", transform: "translateX(-50%)", zIndex: 60, background: T.bgToast, border: `1px solid ${T.borderToast}`, color: "#fff", padding: "11px 17px", borderRadius: "10px", fontSize: "13px", fontWeight: 600, boxShadow: "0 10px 34px rgba(0,0,0,0.55)", maxWidth: "90vw", textAlign: "center" }}>
          {toast}
        </div>
      )}
    </div>
    </ThemeCtx.Provider>
  );
}

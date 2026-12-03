// FIX-C01 (REPORT-01, lado front) — guardião do rótulo de fonte da
// explicação (IA × determinístico) e do fallback quando não há dados.
//
// Contrato:
//  (a) AiNote tem as duas variantes de texto (ia / deterministico);
//  (b) AnalysisView escolhe a variante por an.fonte;
//  (c) a frase de evidência insuficiente do CLAUDE.md está presente verbatim;
//      2026-09-12 (Fase 26, achado A5) — GUARDIÃO CORRIGIDO, NÃO RELAXADO.
//      Até aqui ele travava "Não há dados suficientes para uma explicação
//      agora." dizendo-a "mandatória, CLAUDE.md". Ela não era: a norma
//      (CLAUDE.md, seção "Camada educacional") manda "Não há dados suficientes
//      para concluir.", e `docs/MANUAL-BORIS-PLUS.md` já documentava ESSA. O
//      app tinha duas frases para a mesma coisa, e o guardião fixava a errada
//      alegando ser cópia da certa. A asserção continua sendo de igualdade
//      verbatim e de ocorrência única — só passou a apontar para a frase real,
//      LIDA DO CLAUDE.md em vez de redigitada aqui (redigitar é justamente
//      como as duas divergiram);
//  (d) a linha "IA indisponível agora ..." está presente verbatim;
//  (e) o caminho determinístico usa <Markdown, não um contêiner de erro;
//  (f) persistence.js persiste `fonte` em doc.analyses.
// Roda sem build: `node web/tests/test_fonte_explicacao.mjs`.
import { readFileSync } from "fs";
import { fileURLToPath } from "url";
import { dirname, join } from "path";

const here = dirname(fileURLToPath(import.meta.url));
const app = readFileSync(join(here, "..", "src", "App.jsx"), "utf8");
const persistence = readFileSync(join(here, "..", "src", "persistence.js"), "utf8");
// Fase 38 (38-02, 2026-09-23): AiNote migrou para web/src/entendimento.jsx —
// bloco localizado aqui; AnalysisView (que consome AiNote) fica em App.jsx.
const ent = readFileSync(join(here, "..", "src", "entendimento.jsx"), "utf8");

let fails = 0;
const ok = (name, cond) => { console.log((cond ? "ok " : "FALHOU ") + name); if (!cond) fails++; };

// ------------------------------------------------------- localizar blocos
const iAiNote = ent.indexOf("const AiNote = ");
const iAiNoteEnd = ent.indexOf(");", iAiNote);
const aiNote = iAiNote >= 0 && iAiNoteEnd > iAiNote ? ent.slice(iAiNote, iAiNoteEnd) : "";
ok("AiNote localizado", aiNote.length > 0);

const iAnalysisView = app.indexOf("function AnalysisView(");
const iAnalysisViewEnd = app.indexOf("\nfunction hasAnalysis(", iAnalysisView);
const analysisView = iAnalysisView >= 0 && iAnalysisViewEnd > iAnalysisView ? app.slice(iAnalysisView, iAnalysisViewEnd) : "";
ok("AnalysisView localizado", analysisView.length > 0);

// --------------------------------------------------- (a) duas variantes --
ok("AiNote recebe prop source com default \"ia\"", /const AiNote = \(\{ at, source = "ia" \}\) =>/.test(aiNote));
ok("variante source=\"ia\" preserva o texto original byte a byte",
   aiNote.includes('"Conteúdo educacional de IA · não é recomendação" + (at ? " · " + at : "")'));
ok("variante source=\"deterministico\" com a copy exata do UI-SPEC",
   aiNote.includes('"Explicação automática do app (sem IA) · baseada no setup/indicador detectado" + (at ? " · " + at : "")'));

// grep global: string original não duplicou/alterou, nova aparece 1x
// Fase 38 (38-02, 2026-09-23): AiNote migrou para entendimento.jsx — a prova
// de não-duplicação agora exige 1x em ent E 0x em app (a extração não deixou
// cópia divergente para trás).
const totalIaTextEnt = (ent.match(/Conteúdo educacional de IA · não é recomendação/g) || []).length;
const totalIaTextApp = (app.match(/Conteúdo educacional de IA · não é recomendação/g) || []).length;
ok("\"Conteúdo educacional de IA · não é recomendação\" aparece 1x em entendimento.jsx e 0x em App.jsx", totalIaTextEnt === 1 && totalIaTextApp === 0);
const totalDetTextEnt = (ent.match(/Explicação automática do app \(sem IA\)/g) || []).length;
const totalDetTextApp = (app.match(/Explicação automática do app \(sem IA\)/g) || []).length;
ok("\"Explicação automática do app (sem IA)\" aparece 1x em entendimento.jsx e 0x em App.jsx", totalDetTextEnt === 1 && totalDetTextApp === 0);

// ------------------------------------------ (b) AnalysisView escolhe por an.fonte
ok("AnalysisView deriva source de an.fonte === \"deterministico\"",
   /const source = an\.fonte === "deterministico" \? "deterministico" : "ia";/.test(analysisView));
ok("AnalysisView passa source à AiNote", /<AiNote at=\{an\.at\} source=\{source\} \/>/.test(analysisView));

// a 2ª chamada de AiNote (fora de AnalysisView) continua sem passar source —
// mantém o texto de IA por causa do default.
// Fase 38 (38-02, 2026-09-23): a 2ª chamada (dentro de AssistenteBox) migrou
// para entendimento.jsx — todo o arquivo já está "fora de AnalysisView".
ok("a chamada de AiNote fora de AnalysisView não passa source (mantém default \"ia\")",
   /<AiNote \/>/.test(ent));

// ------------------------------------------------------- (c) sem dados ----
// A frase é LIDA DA NORMA, não redigitada aqui: duas cópias manuais foi
// exatamente o que produziu o achado A5. No CLAUDE.md ela vem quebrada em duas
// linhas pelo limite de coluna — o `\s+` normalizado é formatação do markdown,
// não diferença de texto.
const claudeMd = readFileSync(join(here, "..", "..", "CLAUDE.md"), "utf8");
const mNorma = claudeMd.match(/diz explicitamente:\s*\*\*"([^"]+)"\*\*/);
ok("a frase de evidência insuficiente foi encontrada no CLAUDE.md", !!mNorma);
const FRASE_SEM_DADOS = mNorma ? mNorma[1].replace(/\s+/g, " ").trim() : "(não encontrada)";
ok(`frase da norma ("${FRASE_SEM_DADOS}") presente verbatim na AnalysisView`,
   analysisView.includes(FRASE_SEM_DADOS));
// Atualizado em 2026-12-03 (frente B, "análise profunda não navega"): o estado
// vazio do DeepModal passou a usar a MESMA frase canônica, então são 2 usos —
// AnalysisView e DeepModal. O que o guardião protege (nenhuma variante
// divergente da norma) segue travado pela checagem da variante antiga abaixo.
ok("a frase da norma aparece 2x no arquivo inteiro (AnalysisView + DeepModal)",
   (app.split(FRASE_SEM_DADOS).length - 1) === 2);
// A variante antiga não pode voltar a coexistir com a canônica: duas frases
// para a mesma coisa é o defeito, não o texto de nenhuma delas.
ok("a variante antiga (\"…para uma explicação agora.\") não existe mais no app",
   !/Não há dados suficientes para uma explicação agora\./.test(app));
ok("semDados deriva de an.semDados OU corpo vazio no caminho determinístico (fail-safe, não hardcoded)",
   /const semDados = an\.semDados === true \|\| \(source === "deterministico" && !body\);/.test(analysisView));

// ------------------------------------------------- (d) IA indisponível ----
// Quick 261015 — REVERSÃO DELIBERADA do guardião anterior (linha 11px textFaint
// com frase fixa no App.jsx): a IA ficou ~2 semanas fora sem ninguém perceber.
// Agora é um aviso visível (role="status", 12px textMuted, caixa neutra — ainda
// NÃO T.negative) cuja frase vem do COPY por modo (Estudo = professor,
// Operador = mesa), nunca hardcoded na tela.
ok("IA indisponível: aviso <IaIndisponivelAviso> condicionado a an.iaIndisponivel, com o modo",
   /\{an\.iaIndisponivel && <IaIndisponivelAviso info=\{an\.iaIndisponivel\} operador=\{operador\} \/>\}/.test(analysisView));
ok("o aviso tem role=\"status\" e não usa T.negative",
   /function IaIndisponivelAviso[\s\S]*?role="status"/.test(app) && !/function IaIndisponivelAviso[^\n]*\n[^\n]*T\.negative/.test(app));
ok("a frase antiga hardcoded saiu do App.jsx", !app.includes("mostrando a explicação automática do app, sem IA"));
const copyJs = readFileSync(new URL("../src/copy.js", import.meta.url), "utf8");
ok("COPY.estudo e COPY.operador têm iaIndisponivel (frases neutras, sem culpar o usuário)",
   /iaIndisponivel: "A IA está indisponível agora; você vê só a análise determinística\."/.test(copyJs) &&
   /iaIndisponivel: "IA fora do ar agora; leitura só determinística\."/.test(copyJs));
ok("quota continua mostrando a mensagem do servidor (limite do plano não é queda de IA)",
   /info\.code === "quota" && info\.mensagem\) return info\.mensagem/.test(app));
ok("Radar: scanDeep sem resultado + iaIndisponivel mostra o aviso em vez de 'sem leitura'",
   (app.match(/r\.iaIndisponivel \? iaIndisponivelTxt\(r\.iaIndisponivel, operador\)/g) || []).length === 2);

// -------------------------------------------- (e) mesmo caminho de render
ok("o caminho determinístico (body preenchido) usa <Markdown, não um contêiner de erro/degradado",
   /semDados\s*\n\s*\? <div[^>]*>Não há dados suficientes[\s\S]*?\n\s*: \(body \? <Markdown text=\{body\} \/>/.test(analysisView));
ok("o ramo if (an.error) continua existindo (erro real de rede/cliente)",
   /if \(an\.error\) return <div style=\{\{ color: T\.negative/.test(analysisView));

// --------------------------------------------- (f) persistence.js persiste fonte
ok("deviceStore.analyze grava fonte/iaIndisponivel/verbetes/semDados em doc.analyses[t]",
   /doc\.analyses\[t\] = \{[^}]*fonte: r\.fonte \|\| "ia", iaIndisponivel: r\.iaIndisponivel \|\| null, verbetes: r\.verbetes \|\| \[\], semDados: !!r\.semDados \}/.test(persistence));
// ramo reaproveitada preserva via spread do objeto guardado anteriormente
ok("o ramo reaproveitada preserva os campos via spread de `guardada`",
   /doc\.analyses\[t\] = \{ \.\.\.guardada, at: r\.at, snapshotId:/.test(persistence));

if (fails) { console.error(`\n${fails} falha(s)`); process.exit(1); }
console.log("\ntodos os testes passaram");

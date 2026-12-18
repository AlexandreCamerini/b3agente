# Análises do Operador cortadas por max_tokens (2026-12-18)

Tratamento aplicado: detecção + sinalização (campo aditivo `truncada`, `avisoTruncada`, log warn
`cat=llm`). Limites NÃO alterados (paridade de prompts intacta).

Limites atuais (`_call_llm`): N2 `technical/analyze` 1800, legado `analyze` 1300, N1 deep 3200,
carteira 1300/900.

Recomendação (não aplicada): medir antes. Após o deploy, contar no obslog `llm:warn` com
"truncada por max_tokens" por rota; só subir o limite da rota com taxa relevante (>2-3%).
Se subir, N2 1800 -> 2400 (+33% de teto de saída).

Custo estimado (teto, só se TODA resposta usasse o limite novo; Haiku 4.5 ~US$5/Mtok de saída):
+600 tokens x US$5/1M = ~US$0,003 por análise N2. Na prática o aumento só é consumido pelas
respostas que hoje cortam, então o custo real é menor. Preços: conferir tabela vigente do
provedor antes de decidir.

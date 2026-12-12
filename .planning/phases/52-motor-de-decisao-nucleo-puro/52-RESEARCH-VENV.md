# 52-RESEARCH-VENV — venv lateral de dev (oráculos e cobertura)

Veredito do oráculo T7 (NautilusTrader): **VIAVEL**.

## 1. Venv
- Base: `/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12` (3.12.5, de `server/.venv/pyvenv.cfg`, `home=`). 3.12 serviu para todos os pacotes; nenhuma exceção.
- Criação: `python3.12 -m venv /private/tmp/claude-501/s/837007877811/scratchpad/venv-motor`
- Instalação: `venv-motor/bin/pip install -q pytest pytest-cov coverage exchange_calendars nautilus_trader` (hosts: pypi.org, files.pythonhosted.org). `server/requirements.txt` NÃO foi instalado (não necessário para o núcleo puro; instalar só se algum teste do backend for rodado nesta venv).
- A venv compartilhada `/Users/acamerini/dev/borisv2/server/.venv` não foi tocada.
- Efêmera: vive no scratchpad (pode ser limpa em reboot). Recriar com os comandos acima.

## 2. Versões e licenças
| Pacote | Versão | Licença |
|---|---|---|
| pytest | 9.2.0 | MIT |
| pytest-cov | 7.1.0 | MIT |
| coverage | 7.18.0 | Apache-2.0 |
| exchange_calendars | 4.13.4 | Apache-2.0 |
| nautilus_trader | 1.231.0 | LGPL-3.0-or-later |
| (transitivas) pandas / numpy / pyarrow | 3.1.2 / 2.5.5 / 26.0.1 | — |

LGPL do Nautilus: uso apenas como dependência de DEV/oráculo (não vendorizado, não importado por `server/app`), logo sem contágio ao código comercial. Manter fora de `requirements-prod.txt`.

## 3. Calendário B3 (exchange_calendars)
- `get_calendar_names(include_aliases=True)` (103 nomes) filtrado por BVMF/B3/XBSP/BOVESPA/BRAZ → somente `['BVMF']` (não há alias XBSP/B3). Classe `BVMFExchangeCalendar`, tz `America/Sao_Paulo`, abertura 10:00, fechamento 17:00 (18:00 desde 2019-11-04), sessões de 2006-12-12 a 2027-12-10.
- Dias úteis de 2026 que NÃO são sessão (14): 01/01, 16/02 e 17/02 (Carnaval), 03/04 (Sexta-feira Santa), 21/04, 01/05, 04/06 (Corpus Christi), 07/09, 12/10, 02/11, 20/11 (Consciência Negra), 24/12, 25/12, 31/12.
- 18/02/2026 (Quarta-feira de Cinzas): É sessão, com abertura especial 13:00 BRT (open 16:00 UTC), fechamento 18:00 BRT (21:00 UTC). Modelado via `special_opens` 13:00 (datas: 2024-02-14, 2025-03-05, 2026-02-18, 2027-02-10).
- 24/12 e 31/12: modelados como feriado (sem pregão) — coerente com B3. Não há `special_closes` (sem meio-pregão de fechamento antecipado).
- Ressalva: calendário estático; feriado ad hoc futuro (ex.: decreto) não aparece (`adhoc_holidays` ≥2025 vazio). O núcleo deve receber o calendário injetado, não depender dele em produção.

## 4. Oráculo T7 (Nautilus, STOP_MARKET venda)
- Script: `/private/tmp/claude-501/s/837007877811/scratchpad/oraculo/oraculo_stop.py` (args: caminho do fixture, modo `intrabar|gap`).
- Run: `cd .../scratchpad/oraculo && ../venv-motor/bin/python -W ignore oraculo_stop.py <repo>/server/tests/engine/fixtures/candles5m/RENT3.json gap`
- Montagem: fixture Yahoo v8 (1765 pontos; 1729 após descartar close nulo e volume 0) → `Bar` 5m; `Equity` fictício `RENT3.BVMF` em BRL (lote 100, tick 0,01); `BacktestEngine`, conta CASH, NETTING, `bar_execution=True`; estratégia compra 100 a mercado na 1ª barra e coloca SELL STOP_MARKET antes da barra-alvo.
- Resultados:
  - intrabar: stop 30.08, barra k abre 30.11 / mín 30.03 → fill SELL 100 @ 30.08 (preço do gatilho).
  - gap: stop 30.12, barra k abre 29.14 (gap abaixo do stop) → fill SELL 100 @ 29.14 (abertura, pior que o gatilho). Semântica correta para stop em gap.
  - Stop de venda acima do mercado no momento da submissão → `REJECTED` (validação do Nautilus); o script teve de posicionar o stop abaixo do último close.
- Caveats para usar como oráculo:
  1. `ts_event` das barras Yahoo é o INÍCIO da barra; Nautilus espera ts de fechamento. Ao comparar horários de fill, deslocar +5 min ou documentar a convenção (o fill saiu carimbado com o ts de início).
  2. Ordem intrabarra é suposição do simulador (O→H→L→C ou adaptativa); em barra com stop e alvo ambos atravessados o resultado depende dessa heurística — o oráculo só vale para casos sem ambiguidade intrabarra (usar T7 nos casos de stop isolado/gap).
  3. Nautilus não conhece calendário B3 nem leilões; sessões/feriados ficam por conta do `exchange_calendars` + fixture.
  4. Pandas4Warning (`Timestamp.utcnow`) do Nautilus 1.231 com pandas 3.1 — inócuo, suprimir com `-W ignore`.
  5. Pesos: ~dezenas de MB de wheels; só roda na venv lateral, nunca em CI de produção.

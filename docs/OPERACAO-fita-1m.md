# OPERAÇÃO — Fita de 1 minuto em sombra

Mede quantos toques de stop/alvo o robô perde por olhar um preço a cada passada.
Não vende, não avisa o usuário e não escreve na carteira. Código:
`server/app/fita_1m.py`.

## Ligar e desligar

| `B3_FITA_1M` | O que acontece |
|---|---|
| ausente ou `off` (padrão) | Nada roda: zero requisição, zero escrita. |
| `sombra` | Compara as barras de 1 minuto com o que o robô fez e grava no log. |
| qualquer outro valor, `on` incluído | Tratado como `off`, com um log de erro. |

Trocar a variável no Railway reinicia o processo: faça fora do pregão. O deploy
sozinho não liga nada.

## Medir a fonte antes de ligar

    cd server && .venv/bin/python -m app.fita_1m PETR4 VALE3

Mostra, por ticker, barras recebidas, minutos sem barra, maior buraco e atraso.
Não usa banco. Rode durante o pregão, da mesma rede que se quer avaliar.

## O que ler no log (categoria `fita`)

- `fita 1m passada`: uma por passada. `atrasoMaxS` perto de 900 é o normal da fonte.
- `fita 1m x robô`: uma por posição quando há toque ou venda. `classe` diz quem viu
  (`ambos`, `so_fita`, `so_robo`, `marco_diferente`) e `explicacao` diz por quê.
- `fita 1m cobertura do dia` e `fita 1m fechamento do dia`: entre 18:15 e 18:30 no
  horário de inverno dos EUA. O resumo dos 10 últimos pregões fica no kv `fita1mDias`.

| `explicacao` | Significado |
|---|---|
| `toque_entre_leituras` | O preço tocou o marco e voltou antes da leitura seguinte. |
| `sem_leitura_depois` | O toque foi no fim do dia e o robô não leu mais nada. |
| `cotacao_anterior_ao_marco` | O robô vendeu com um preço de antes de o marco ser armado. |
| `minuto_sem_barra` | O robô vendeu e falta barra nos minutos em volta. |
| `marco_nao_visto` | Marco armado e vendido entre duas passadas da fita. |
| `so_sinaliza`, `lastro`, `teto_diario`, `teto_operacao`, `alvo_dinamico`, `venda_manual` | Regra do produto ou do usuário. |
| `nao_explicada` | A única que conta contra a etapa 2. |

## Critério para a etapa 2

Dois pregões com `avaliadosMin` igual a `esperados` (475 no horário de inverno dos
EUA, 415 no de verão) e `naoExplicadas=0`. Executar pela fita é outro PR.

## Limitações

- Só contas com o Operador ligado no servidor: são as que o laço avalia.
- Só ações. Opções seguem como estão.
- `toque_entre_leituras` usa o preço em cache no fim da passada como a leitura do
  robô. É a mesma cotação na prática, mas não é o valor exato que o ciclo recebeu.

#!/usr/bin/env python3
"""Mede a latência de restart do Railway ao trocar B3_MOTOR_EXECUTOR (UAT 4, Fase 53).

Só LÊ: faz GET em /api/health. Nunca troca a env sozinho; quem troca é você (painel do
Railway) ou um comando seu passado em --cmd-troca. Sem dependência fora da stdlib.

O que mede, a partir do instante T0 da troca:
  - t_primeira_falha   : primeira resposta não-200 ou erro de conexão (início da janela fora do ar)
  - t_processo_novo    : processoIniciadoEm diferente do da base (o processo reiniciou)
  - t_modo_esperado    : motorModo == modo esperado já no processo novo
  - t_laco_vivo        : lacoVivo == true no processo novo (o laço do agente voltou)
  - indisponibilidade  : soma dos intervalos sem resposta 200 (amostras falhas + hiato entre elas)
Veredito "reinicia sozinha?": sim se processoIniciadoEm mudou; não se estourou o timeout sem mudar.

Uso:
  python3 scripts/medir_restart_railway.py --url https://boris.semente.dev --esperado sombra
      (modo interativo: guarda a base, pede Enter NO INSTANTE em que você aplica a troca)
  ... --troca-iso 2026-12-15T09:58:30Z       (você já trocou; informa o horário da troca)
  ... --cmd-troca 'railway variables --set B3_MOTOR_EXECUTOR=sombra'
      (o script dispara o SEU comando e conta T0 imediatamente antes; é mutação de produção,
       só use com ordem explícita)
  python3 scripts/medir_restart_railway.py --autoteste   (prova o próprio script contra um servidor falso local)

Códigos de saída: 0 medido; 1 timeout (sem processo novo / modo esperado); 2 pré-condição
(health inacessível, build sem processoIniciadoEm, argumento inválido); 3 anomalia (processo
reiniciou mas motorModo != esperado: a env nova não foi aplicada).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

MODOS = ("off", "sombra", "on")


def agora() -> float:
    return time.time()


def iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat(timespec="milliseconds")


def ler_health(url: str, timeout: float) -> dict:
    """Uma amostra. Nunca levanta: devolve ok=False com o erro."""
    t = agora()
    try:
        req = urllib.request.Request(url + "/api/health", headers={"User-Agent": "medir-restart/1"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            corpo = r.read().decode("utf-8", "replace")
            status = r.status
    except urllib.error.HTTPError as e:
        return {"t": t, "ok": False, "status": e.code, "erro": f"HTTP {e.code}", "dur": agora() - t}
    except Exception as e:  # noqa: BLE001 — conexão recusada, timeout, DNS, TLS
        return {"t": t, "ok": False, "status": None, "erro": type(e).__name__, "dur": agora() - t}
    try:
        d = json.loads(corpo)
    except ValueError:
        return {"t": t, "ok": False, "status": status, "erro": "corpo não é JSON", "dur": agora() - t}
    return {"t": t, "ok": status == 200 and d.get("ok") is True, "status": status, "erro": None,
            "dur": agora() - t, "build": d.get("build"),
            "processo": d.get("processoIniciadoEm"), "modo": d.get("motorModo"),
            "laco": d.get("lacoVivo"), "degradado": d.get("degradado")}


def medir(url: str, esperado: str, t0_fixo: float | None, cmd_troca: str | None, interativo: bool,
          timeout_s: float, intervalo: float, req_timeout: float, estabilidade_s: float,
          log=print) -> dict:
    base = ler_health(url, req_timeout)
    if not base["ok"]:
        raise SystemExit(f"health inacessível em {url}: {base.get('erro')}")
    if not base.get("processo"):
        raise SystemExit("health sem processoIniciadoEm: o build com o campo novo ainda não está no ar")
    log(f"base: processo={base['processo']} motorModo={base['modo']} build={base['build']} "
        f"lacoVivo={base['laco']}")
    if base["modo"] == esperado:
        log(f"AVISO: motorModo já é '{esperado}'. Se a troca for para o MESMO valor o Railway "
            f"pode não reiniciar; a medição vai esperar só processoIniciadoEm mudar.")

    if cmd_troca:
        t0 = agora()
        log(f"T0={iso(t0)} disparando: {cmd_troca}")
        r = subprocess.run(cmd_troca, shell=True)  # comando do próprio usuário, opt-in
        if r.returncode != 0:
            raise SystemExit(f"--cmd-troca saiu com código {r.returncode}; nada a medir")
    elif t0_fixo is not None:
        t0 = t0_fixo
    elif interativo:
        input("Aplique a troca da env no Railway e tecle Enter NO INSTANTE da troca... ")
        t0 = agora()
    else:
        raise SystemExit("sem T0: use --troca-iso, --cmd-troca ou o modo interativo")

    amostras: list[dict] = [base]
    ev = {"t0": t0, "t_primeira_falha": None, "t_processo_novo": None,
          "t_modo_esperado": None, "t_laco_vivo": None, "t_fim": None}
    ultimo_ok = base["t"]
    indisp = 0.0
    maior_hiato = 0.0
    processo_novo = None
    estavel_desde = None
    desfecho = None

    while True:
        decor = agora() - t0
        if decor > timeout_s:
            desfecho = "timeout"
            break
        a = ler_health(url, req_timeout)
        amostras.append(a)
        if a["ok"]:
            hiato = a["t"] - ultimo_ok
            if hiato > intervalo + req_timeout:  # houve janela sem resposta entre dois 200
                indisp += hiato
                maior_hiato = max(maior_hiato, hiato)
            ultimo_ok = a["t"]
            if a["processo"] and a["processo"] != base["processo"]:
                if ev["t_processo_novo"] is None:
                    ev["t_processo_novo"] = a["t"]
                    processo_novo = a["processo"]
                    log(f"[{a['t'] - t0:7.1f}s] processo novo: {a['processo']} (modo={a['modo']})")
                if a["modo"] == esperado and ev["t_modo_esperado"] is None:
                    ev["t_modo_esperado"] = a["t"]
                    log(f"[{a['t'] - t0:7.1f}s] motorModo={esperado} confirmado")
                if a["laco"] is True and ev["t_laco_vivo"] is None:
                    ev["t_laco_vivo"] = a["t"]
                    log(f"[{a['t'] - t0:7.1f}s] lacoVivo=true")
                # reinício em cascata (crash loop): outro processoIniciadoEm depois do primeiro novo
                if a["processo"] != processo_novo:
                    log(f"[{a['t'] - t0:7.1f}s] AVISO: processo mudou de novo ({processo_novo} -> "
                        f"{a['processo']}): reinício em cascata")
                    processo_novo = a["processo"]
                    estavel_desde = None
                if ev["t_modo_esperado"] is not None and ev["t_laco_vivo"] is not None:
                    estavel_desde = estavel_desde or a["t"]
                    if a["t"] - estavel_desde >= estabilidade_s:
                        desfecho = "ok"
                        break
                elif ev["t_modo_esperado"] is None and ev["t_processo_novo"] is not None:
                    # processo novo MAS modo errado: dê 30 s de folga e classifique como anomalia
                    if a["t"] - ev["t_processo_novo"] > 30:
                        desfecho = "anomalia_modo"
                        break
        else:
            if ev["t_primeira_falha"] is None:
                ev["t_primeira_falha"] = a["t"]
                log(f"[{a['t'] - t0:7.1f}s] fora do ar ({a['erro']})")
            estavel_desde = None
        time.sleep(intervalo)

    ev["t_fim"] = agora()
    # janela final aberta (terminou sem 200) também conta como indisponibilidade
    if not amostras[-1]["ok"]:
        indisp += ev["t_fim"] - ultimo_ok
    return {"url": url, "esperado": esperado, "desfecho": desfecho, "base": base["processo"],
            "base_modo": base["modo"], "processo_novo": processo_novo, "eventos": ev,
            "indisponibilidade_s": round(indisp, 1), "maior_hiato_s": round(maior_hiato, 1),
            "amostras": amostras}


def rel(ev: dict, chave: str) -> float | None:
    return None if ev[chave] is None else round(ev[chave] - ev["t0"], 1)


def relatorio(res: dict) -> tuple[str, int]:
    ev = res["eventos"]
    reiniciou = res["processo_novo"] is not None
    linhas = ["", "== Resultado =="]
    for nome, ch in (("primeira falha", "t_primeira_falha"), ("processo novo no ar", "t_processo_novo"),
                     (f"motorModo={res['esperado']}", "t_modo_esperado"), ("lacoVivo=true", "t_laco_vivo")):
        v = rel(ev, ch)
        linhas.append(f"  {nome:<26} {'—' if v is None else f'{v} s após a troca'}")
    linhas.append(f"  indisponibilidade somada   {res['indisponibilidade_s']} s (maior hiato {res['maior_hiato_s']} s)")
    data = dt.datetime.now(dt.timezone.utc).strftime("%F")
    if res["desfecho"] == "ok":
        lat = rel(ev, "t_modo_esperado")
        linha = (f"| {res['base_modo']} → {res['esperado']} | {data} | sim (processoIniciadoEm "
                 f"{res['base']} → {res['processo_novo']}) | {lat} s (laço vivo em {rel(ev, 't_laco_vivo')} s; "
                 f"fora do ar {res['indisponibilidade_s']} s) | |")
        linhas += ["", "Linha para a tabela do runbook (falta a assinatura do Alex):", linha]
        return "\n".join(linhas), 0
    if res["desfecho"] == "anomalia_modo":
        linhas += ["", f"ANOMALIA: o processo reiniciou mas motorModo != '{res['esperado']}'. "
                       "A env nova não foi aplicada (valor errado, serviço errado ou deploy sem a variável)."]
        return "\n".join(linhas), 3
    linhas += ["", "TIMEOUT: " + ("o processo reiniciou mas o modo/laço não chegou ao esperado."
                                  if reiniciou else
                                  "processoIniciadoEm não mudou: a troca da env NÃO reiniciou o serviço sozinha "
                                  "(restart manual necessário; registre isso no runbook).")]
    return "\n".join(linhas), 1


# ---------------------------------------------------------------- autoteste
class _Falso(BaseHTTPRequestHandler):
    estado: dict = {}

    def log_message(self, *a):  # silencia
        pass

    def do_GET(self):  # noqa: N802
        e = self.estado
        t = agora() - e["inicio"]
        if self.path != "/api/health":
            self.send_response(404); self.end_headers(); return
        if e["reinicio_em"] <= t < e["reinicio_em"] + e["fora_s"]:
            self.send_response(503); self.end_headers(); return
        novo = t >= e["reinicio_em"] + e["fora_s"]
        corpo = json.dumps({"ok": True, "build": "TESTE", "degradado": False,
                            "processoIniciadoEm": "B" if novo else "A",
                            "motorModo": e["modo_novo"] if novo else "off",
                            "lacoVivo": bool(novo and t >= e["reinicio_em"] + e["fora_s"] + e["laco_s"])}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
        self.wfile.write(corpo)


def autoteste() -> int:
    falhas = []

    def rodar(nome, modo_novo, reinicio_em, fora_s, laco_s, esperado, timeout_s):
        _Falso.estado = {"inicio": agora(), "reinicio_em": reinicio_em, "fora_s": fora_s,
                         "laco_s": laco_s, "modo_novo": modo_novo}
        srv = HTTPServer(("127.0.0.1", 0), _Falso)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_port}"
        try:
            res = medir(url, esperado, agora(), None, False, timeout_s, 0.2, 1.0, 0.6, log=lambda *_: None)
        finally:
            srv.shutdown()
        return res

    # 1) reinício normal: 1,0 s até cair, 1,0 s fora, laço vivo 0,8 s depois
    r = rodar("normal", "sombra", 1.0, 1.0, 0.8, "sombra", 20)
    lat = rel(r["eventos"], "t_modo_esperado")
    if not (r["desfecho"] == "ok" and lat is not None and 1.9 <= lat <= 3.0
            and 0.8 <= r["indisponibilidade_s"] <= 1.6):
        falhas.append(f"normal: desfecho={r['desfecho']} lat={lat} indisp={r['indisponibilidade_s']}")
    # 2) nunca reinicia: processo A para sempre
    r = rodar("sem_restart", "sombra", 9999, 1.0, 0.0, "sombra", 3)
    if r["desfecho"] != "timeout" or r["processo_novo"] is not None or relatorio(r)[1] != 1:
        falhas.append(f"sem_restart: desfecho={r['desfecho']}")
    # 3) reinicia mas com o modo errado (env não aplicada)
    r = rodar("modo_errado", "off", 0.5, 0.5, 0.0, "sombra", 60)
    if r["desfecho"] != "anomalia_modo" or relatorio(r)[1] != 3:
        falhas.append(f"modo_errado: desfecho={r['desfecho']}")
    # 4) pré-condição: servidor inexistente sai com 2
    try:
        medir("http://127.0.0.1:9", "sombra", agora(), None, False, 2, 0.2, 0.5, 0.5, log=lambda *_: None)
        falhas.append("inacessível: deveria sair com SystemExit")
    except SystemExit as e:
        if "inacessível" not in str(e):
            falhas.append(f"inacessível: mensagem inesperada {e}")
    if falhas:
        print("AUTOTESTE FALHOU:\n  " + "\n  ".join(falhas))
        return 1
    print("AUTOTESTE OK (restart normal, sem restart, modo errado, health inacessível)")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--url")
    p.add_argument("--esperado", choices=MODOS)
    p.add_argument("--troca-iso", help="horário UTC da troca já feita, ex. 2026-12-15T09:58:30Z")
    p.add_argument("--cmd-troca", help="comando seu que aplica a troca (mutação de produção; opt-in)")
    p.add_argument("--timeout", type=float, default=600, help="segundos após T0 (padrão 600)")
    p.add_argument("--intervalo", type=float, default=0.5, help="segundos entre amostras (padrão 0,5)")
    p.add_argument("--req-timeout", type=float, default=3.0, help="timeout por requisição (padrão 3)")
    p.add_argument("--estabilidade", type=float, default=10.0,
                   help="segundos com processo novo + modo + laço estáveis para dar por medido (padrão 10)")
    p.add_argument("--saida", help="grava o JSON completo (amostras e eventos) neste caminho")
    p.add_argument("--autoteste", action="store_true", help="valida o script contra um servidor falso local")
    a = p.parse_args()

    if a.autoteste:
        return autoteste()
    if not a.url or not a.esperado:
        p.error("--url e --esperado são obrigatórios (ou use --autoteste)")
    url = a.url.rstrip("/")
    if not (url.startswith("https://") or url.startswith("http://127.0.0.1") or url.startswith("http://localhost")):
        print("recuso URL sem https (fora localhost)", file=sys.stderr)
        return 2
    if a.troca_iso and a.cmd_troca:
        p.error("use --troca-iso OU --cmd-troca, não os dois")
    t0 = None
    if a.troca_iso:
        try:
            t0 = dt.datetime.fromisoformat(a.troca_iso.replace("Z", "+00:00")).timestamp()
        except ValueError:
            print(f"--troca-iso inválido: {a.troca_iso}", file=sys.stderr)
            return 2
    try:
        res = medir(url, a.esperado, t0, a.cmd_troca, sys.stdin.isatty(), a.timeout, a.intervalo,
                    a.req_timeout, a.estabilidade, log=print)
    except SystemExit as e:
        print(e, file=sys.stderr)
        return 2
    texto, codigo = relatorio(res)
    print(texto)
    if a.saida:
        res_ser = dict(res)
        res_ser["eventos"] = {k: iso(v) for k, v in res["eventos"].items()}
        for am in res_ser["amostras"]:
            am["t"] = iso(am["t"])
        with open(a.saida, "w", encoding="utf-8") as f:
            json.dump(res_ser, f, ensure_ascii=False, indent=1)
        print(f"JSON completo em {a.saida}")
    return codigo


if __name__ == "__main__":
    sys.exit(main())

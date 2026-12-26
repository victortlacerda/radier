# -*- coding: utf-8 -*-
"""Lê o Output do radier e grava CSV e gráficos: curva carga × recalque, mapa de recalque e momentos, resumo.

  - curva: ΣMstage × carga do radier e −Uz do nó [real];
  - placa no último passo da fase Carga: X, Y, Z, Uz, M11, M22, M12, Q13 e Q23 [real], lidos de todas as placas
    e separados por radier pela posição (dentro do contorno e na cota da base);
  - pressão efetiva na interface, só quando ela existe [não testado].
[real] = lido no PLAXIS 3D 24.02 na rodada do exemplo em 26/12/2026.
O recalque é o da fase Carga: o do peso próprio fica na fase Radier, porque os deslocamentos são zerados entre as duas.
M11 e M22 seguem os eixos locais da placa no PLAXIS, que podem não coincidir com x e y; o sinal é o do PLAXIS.
"""
from __future__ import annotations

import csv
import json
import math
import os

from estaca.plaxis3d.api import opcional, tentar, valor
from estaca.plaxis3d.extrair import Extrator, _n, _vals, mstage

from .contas import cantos_pilar, distancia_borda

GRANDEZAS = ("M11", "M22", "M12", "Q13", "Q23")


class ExtratorRadier(Extrator):
    # ------------------------------------------------------------------ curva
    def curva(self):
        g_o, log = self.g_o, self.log
        carga = {r["nome"]: r["carga_kN"] for r in self.info["radiers"]}
        passos = [(p, opcional(log, "SumMstage", lambda p=p: mstage(p))) for p in self.fase.Steps.value]
        linhas = []
        for k, pt in enumerate(self.info["nomes"].get("curva") or []):
            no = opcional(log, f"nó de curva {k}", lambda: g_o.Nodes[k], lambda: g_o.CurvePoints.Nodes.value[k])
            if no is None:
                continue
            for i, (p, ms) in enumerate(passos):
                uz = opcional(log, "Uz", lambda: float(valor(g_o.getcurveresults(no, p, g_o.ResultTypes.Soil.Uz))))
                if ms is None or uz is None:
                    continue
                linhas.append({"ponto": pt["alvo"], "radier": pt["radier"], "passo": i + 1, "SumMstage": ms,
                               "carga_kN": ms * carga[pt["radier"]], "recalque_mm": -uz * 1000.0})
        return linhas

    # ------------------------------------------------------------------ placa
    def _resultado(self, grupo, *nomes, onde="node"):
        g_o = self.g_o
        rt = getattr(g_o.ResultTypes, grupo)
        tipo = tentar(self.log, f"ResultTypes.{grupo} {nomes}", *[lambda n=n: getattr(rt, n) for n in nomes])
        passo = list(self.fase.Steps.value)[-1]
        return _vals(tentar(self.log, f"getresults {grupo}.{nomes[0]}",
                            lambda: g_o.getresults(self.fase, tipo, onde),
                            lambda: g_o.getresults(passo, tipo, onde)))

    def _por_radier(self, grupo, campos):
        """{radier: [{x, y, campo...}]}. Nó repetido em elementos vizinhos vira um só, com a média dos valores."""
        X, Y, Z = (self._resultado(grupo, k) for k in "XYZ")
        dados = {}
        for nome, opcoes in campos.items():
            v = opcional(self.log, f"{grupo}: {nome}", lambda: self._resultado(grupo, *opcoes))
            if v is not None and len(v) != len(X):
                self.log.append(f"[ignorado] {grupo}.{nome}: {len(v)} valores para {len(X)} nós")
                v = None
            dados[nome] = v
        out = {}
        for r in self.info["radiers"]:
            nos = {}
            for i in range(min(len(X), len(Y), len(Z))):
                if abs(Z[i] - r["z"]) < 1e-3 and distancia_borda(X[i], Y[i], r["contorno"]) > -1e-3:
                    nos.setdefault((round(X[i], 3), round(Y[i], 3)), []).append(i)
            out[r["nome"]] = [dict({"x": x, "y": y}, **{k: (sum(v[i] for i in ii) / len(ii) if v else None)
                                                        for k, v in dados.items()})
                              for (x, y), ii in sorted(nos.items())]
        return out

    def placas(self):
        rt = self.g_o.ResultTypes
        opcional(self.log, "tipos de resultado da placa", lambda: self.log.append("Plate: " + str(rt.Plate.echo())[:2000]))
        por = self._por_radier("Plate", dict({"Uz": ("Uz",)}, **{k: (k,) for k in GRANDEZAS}))
        for nos in por.values():
            for n in nos:
                uz = n.pop("Uz")
                n["recalque_mm"] = None if uz is None else -uz * 1000.0
        return por

    def contato(self):
        rt = self.g_o.ResultTypes
        opcional(self.log, "tipos de resultado da interface",
                 lambda: self.log.append("Interface: " + str(rt.Interface.echo())[:2000]))
        por = self._por_radier("Interface", {"s": ("InterfaceEffectiveNormalStress", "EffectiveNormalStress")})
        return {k: [{"x": n["x"], "y": n["y"], "pressao_kPa": -n["s"]} for n in nos if n["s"] is not None]
                for k, nos in por.items()}

    def contato_pontos(self):
        """Interface com folga (teste): tensão normal nos pontos de tensão dentro do contorno, com a área do elemento, para
        integrar a força sem misturar, na borda, os elementos de dentro e de fora."""
        ler = lambda *nomes: self._resultado("Interface", *nomes, onde="stresspoint")  # noqa: E731
        col = {k: ler(k) for k in "XYZ"}
        for k, nomes in (("s_ef", ("InterfaceEffectiveNormalStress",)), ("s_tot", ("InterfaceTotalNormalStress",)), ("area", ("Area",))):
            col[k] = opcional(self.log, f"pontos da interface: {k}", lambda: ler(*nomes))
        n = len(col["X"])
        return [dict({"radier": r["nome"]}, **{k: (v[i] if v and len(v) == n else None) for k, v in col.items()})
                for r in self.info["radiers"] if r["interface"] for i in range(n)
                if abs(col["Z"][i] - r["z"]) < 1e-3 and distancia_borda(col["X"][i], col["Y"][i], r["contorno"]) > 0]

    # ------------------------------------------------------------------ tudo
    def faltas_radier(self, curva, placas, contato, ms):
        """O que devia ter vindo do Output e não veio: qualquer item torna o resultado incompleto."""
        out, fases, rs = [], self.info.get("fases_calc"), self.info["radiers"]
        ult = {p["alvo"]: 0.0 for p in self.info["nomes"].get("curva") or []}
        for n in curva:
            ult[n["ponto"]] = max(ult.get(n["ponto"], 0.0), n["SumMstage"])
        if not any(ult.values()):
            out.append("a curva carga × recalque")
        else:
            # fase concluída vai até 100 %; se o cálculo parou, vale o ponto que chegou mais longe
            topo = 1.0 if fases and all(f["ok"] for f in fases) else max(ult.values())
            curtas = [f"{n} (até {100 * v:.0f} % da carga)" for n, v in ult.items() if v < topo - 1e-3]
            if curtas:
                out.append("a curva inteira de " + ", ".join(curtas[:6]) + ("…" if len(curtas) > 6 else ""))
        for r in rs:
            nos = placas.get(r["nome"]) or []
            sem = [t for k, t in (("recalque_mm", "recalque"),) + tuple((g, g) for g in GRANDEZAS) if not any(n[k] is not None for n in nos)]
            if sem:
                out.append(f"o mapa do radier {r['nome']}" + ("" if not nos else f" ({', '.join(sem)})"))
            if r["interface"] and not contato.get(r["nome"]):
                out.append(f"a pressão de contato do radier {r['nome']}")
        if ms is None:
            out.append("a parcela final da carga")
        return out

    def extrair(self, pasta):
        """Se o Output cair, abre de novo uma vez; se cair outra vez, grava o que já veio e preenche self.faltas."""
        self.output_ok, self.religou = True, False
        self._abrir()
        curva = self._ler_etapa("a curva", lambda: opcional(self.log, "curva", self.curva)) or []
        placas = self._ler_etapa("o mapa da placa", lambda: opcional(self.log, "placas", self.placas)) or {}
        contato = {}
        if any(r["interface"] for r in self.info["radiers"]):
            contato = self._ler_etapa("a pressão de contato", lambda: opcional(self.log, "contato", self.contato)) or {}
        pontos = []
        if any(r["interface"] and r.get("folga_interface") for r in self.info["radiers"]):
            pontos = self._ler_etapa("os pontos da interface", lambda: opcional(self.log, "pontos da interface", self.contato_pontos)) or []
        ms = self._ler_etapa("a parcela final da carga", lambda: opcional(
            self.log, "SumMstage final", lambda: mstage(list(self.fase.Steps.value)[-1])))
        self.faltas = self.faltas_radier(curva, placas, contato, ms)
        self.dados = {"curva": curva, "placas": placas, "contato": contato, "SumMstage_final": ms,
                      "resumo": [resumo_radier(r, placas.get(r["nome"]) or [], contato.get(r["nome"]) or [], ms)
                                 for r in self.info["radiers"]]}
        os.makedirs(pasta, exist_ok=True)
        arqs = gravar(pasta, self.info, self.dados)
        if pontos:
            arqs["contato_pontos"] = _csv(pasta, "radier_contato_pontos.csv", ["radier", "x_m", "y_m", "tensao_efetiva_kPa", "tensao_total_kPa", "area_elemento_m2"],
                                          [[p["radier"], _n(p["X"], 4), _n(p["Y"], 4), _n(p["s_ef"], 3), _n(p["s_tot"], 3), _n(p["area"], 5)] for p in pontos])
        with open(os.path.join(pasta, "extracao_log.json"), "w", encoding="utf-8") as fh:
            json.dump(self.log, fh, ensure_ascii=False, indent=1)
        return arqs


# ---------------------------------------------------------------------- contas sobre os resultados
def media_area(nos, campo, P, n=40):
    """Média na área do contorno: a malha é mais densa perto das cargas, então a média simples dos nós não serve."""
    xs, ys = [p[0] for p in P], [p[1] for p in P]
    vals = []
    for i in range(n):
        for j in range(n):
            x = min(xs) + (i + .5) * (max(xs) - min(xs)) / n
            y = min(ys) + (j + .5) * (max(ys) - min(ys)) / n
            if distancia_borda(x, y, P) > 0:
                vals.append(min(nos, key=lambda q: (q["x"] - x) ** 2 + (q["y"] - y) ** 2)[campo])
    return sum(vals) / len(vals) if vals else None


def resumo_radier(r, nos, contato, ms):
    """Uma linha por radier. A carga é a aplicada até o fim do cálculo (ΣMstage < 1 se ele parou antes)."""
    out = {"radier": r["nome"], "carga_kN": r["carga_kN"] * ms if ms is not None else None, "area_m2": r["area"]}
    w = [n for n in nos if n["recalque_mm"] is not None]
    if w:
        mx, mn = max(w, key=lambda n: n["recalque_mm"]), min(w, key=lambda n: n["recalque_mm"])
        med = media_area(w, "recalque_mm", r["contorno"])
        out.update(recalque_max_mm=mx["recalque_mm"], x_max=mx["x"], y_max=mx["y"], recalque_min_mm=mn["recalque_mm"],
                   recalque_medio_mm=med, diferencial_mm=mx["recalque_mm"] - mn["recalque_mm"])
        if med and med > 0 and out["carga_kN"] is not None:
            out["kv_kN_m3"] = out["carga_kN"] / r["area"] / (med / 1000.0)
        ps = [(p, min(w, key=lambda n: math.dist((n["x"], n["y"]), (p["x"], p["y"])))["recalque_mm"]) for p in r["pilares"]]
        out["pilares"] = [{"nome": p["nome"], "N_kN": p["N_kN"], "recalque_mm": v} for p, v in ps]
        for q, (p, _) in zip(out["pilares"], ps):
            if "a" in p:            # 9 nós = dois triângulos de 6 nós, a malha mínima
                q["nos_secao"] = sum(distancia_borda(n["x"], n["y"], cantos_pilar(p)) > -2e-3 for n in nos)
        pior = None
        for i in range(len(ps)):
            for j in range(i + 1, len(ps)):
                L = math.dist((ps[i][0]["x"], ps[i][0]["y"]), (ps[j][0]["x"], ps[j][0]["y"]))
                if L > 1e-3:
                    b = abs(ps[i][1] - ps[j][1]) / 1000.0 / L
                    if pior is None or b > pior[0]:
                        pior = (b, f"{ps[i][0]['nome']}-{ps[j][0]['nome']}")
        if pior:
            out["distorcao"], out["distorcao_entre"] = pior
    for k in GRANDEZAS:
        v = [n[k] for n in nos if n.get(k) is not None]
        if v:
            out[k + "_max"], out[k + "_min"] = max(v), min(v)
    if contato:
        v = [n["pressao_kPa"] for n in contato]
        out["contato_max_kPa"], out["contato_min_kPa"] = max(v), min(v)
    return out


# ---------------------------------------------------------------------- arquivos
def _csv(pasta, nome, cab, linhas):
    p = os.path.join(pasta, nome)
    with open(p, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(cab)
        w.writerows(linhas)
    return p


def gravar(pasta, info, d):
    arqs = {}
    if d["curva"]:
        arqs["curva"] = _csv(pasta, "radier_curva.csv", ["ponto", "passo", "SumMstage", "carga_kN", "recalque_mm"],
                             [[r["ponto"], r["passo"], _n(r["SumMstage"]), _n(r["carga_kN"], 1), _n(r["recalque_mm"], 3)]
                              for r in d["curva"]])
    if any(d["placas"].values()):
        arqs["placa"] = _csv(pasta, "radier_placa.csv", ["radier", "x_m", "y_m", "recalque_mm"]
                             + [k + ("_kNm_m" if k[0] == "M" else "_kN_m") for k in GRANDEZAS],
                             [[k, _n(n["x"], 3), _n(n["y"], 3), _n(n["recalque_mm"], 3)] + [_n(n[g], 2) for g in GRANDEZAS]
                              for k, nos in d["placas"].items() for n in nos])
    if any(d["contato"].values()):
        arqs["contato"] = _csv(pasta, "radier_contato.csv", ["radier", "x_m", "y_m", "pressao_efetiva_kPa"],
                               [[k, _n(n["x"], 3), _n(n["y"], 3), _n(n["pressao_kPa"], 2)]
                                for k, nos in d["contato"].items() for n in nos])
    cols = ["carga_kN", "area_m2", "recalque_max_mm", "x_max", "y_max", "recalque_min_mm", "recalque_medio_mm",
            "diferencial_mm", "kv_kN_m3", "distorcao"] + [k + s for k in GRANDEZAS for s in ("_max", "_min")] \
        + ["contato_max_kPa", "contato_min_kPa"]
    arqs["resumo"] = _csv(pasta, "radier_resumo.csv", ["radier"] + cols,
                          [[r["radier"]] + [_n(r.get(c), 6 if c == "distorcao" else 2) for c in cols] for r in d["resumo"]])
    arqs.update(graficos(pasta, info, d))
    return arqs


def graficos(pasta, info, d):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return {}
    arqs = {}
    for r in info["radiers"]:
        nos = [n for n in d["placas"].get(r["nome"]) or [] if n["recalque_mm"] is not None]
        if len(nos) < 4:
            continue
        P = r["contorno"] + r["contorno"][:1]
        fig, ax = plt.subplots(figsize=(7, 5.5))
        m = ax.scatter([n["x"] for n in nos], [n["y"] for n in nos], c=[n["recalque_mm"] for n in nos], cmap="Blues", s=30)
        ax.plot([p[0] for p in P], [p[1] for p in P], color="#14233b", lw=1.2)
        for p in r["pilares"]:
            ax.plot(p["x"], p["y"], "s", color="#b3261e", ms=5)
            ax.annotate(p["nome"], (p["x"], p["y"]), xytext=(5, 5), textcoords="offset points", fontsize=8)
        fig.colorbar(m, ax=ax, label="Recalque (mm)")
        ax.set_aspect("equal")
        ax.set_xlabel("x local (m)")
        ax.set_ylabel("y local (m)")
        ax.set_title(f"Recalque nos nós da placa: {r['nome']}")
        nome = "".join(c if c.isalnum() else "_" for c in r["nome"])
        p = os.path.join(pasta, f"radier_recalque_{nome}.png")
        fig.tight_layout()
        fig.savefig(p, dpi=150)
        plt.close(fig)
        arqs["mapa_" + r["nome"]] = p
    return arqs

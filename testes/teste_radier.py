# -*- coding: utf-8 -*-
"""Radier de ponta a ponta com PLAXIS FALSO: contas, comandos enviados, leitura, app local e tela (se houver Playwright)."""
import contextlib
import copy
import io
import json
import math
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "testes")]
import plaxis_falso  # noqa: E402
from radier3d import contas as C, modelo as M, servidor as R  # noqa: E402
from estaca.plaxis3d import servidor as S  # noqa: E402

falhas = []


def checar(cond, msg):
    print(("ok    " if cond else "FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def perto(a, b, tol=1e-6):
    return a is not None and abs(a - b) <= tol


BASE = json.load(open(RAIZ / "exemplos" / "radier_exemplo_plaxis3d.json", encoding="utf-8"))


def com(**k):
    d = copy.deepcopy(BASE)
    d["radiers"][0].update(k)
    return d


def recusa(d, trecho):
    try:
        caso, _ = C.de_contrato(d)
        C.derivados(caso)
    except ValueError as e:
        return trecho in str(e)
    return False


# ------------------------------------------------------------------ contas
caso, _ = C.de_contrato(BASE)
der = C.derivados(caso)
r = der["radiers"][0]
checar(perto(r["area"], 216) and perto(r["B"], 12), "área e largura B")
checar(perto(r["carga_kN"], 10 * 216 + 6400), "carga = distribuída × área + pilares")
checar(perto(r["peso_kN"], 25 * .8 * 216) and perto(r["gamma_placa"], 25 - 17) and perto(r["peso_aplicado_kN"], 8 * .8 * 216),
       "peso aplicado desconta o solo no lugar do concreto")
checar(perto(C.derivados(C.de_contrato(com(escavar=True))[0])["radiers"][0]["gamma_placa"], 25), "com escavação, peso cheio")
checar(perto(C.derivados(C.de_contrato(com(z=-.4))[0])["radiers"][0]["gamma_placa"], 25 - 17 * .5), "meio enterrado: desconta metade")
checar(perto(C.derivados(C.de_contrato(com(z=0))[0])["radiers"][0]["gamma_placa"], 25), "sobre o terreno, peso cheio")
checar(perto(sum(c["F"] for c in der["cargas"]), r["carga_kN"]), "as cargas criadas somam a carga do radier")
# domínio: o que a tela manda em "auto" não vale como escolha da pessoa
PAG = {"xmin": -50, "xmax": 50, "ymin": -50, "ymax": 50, "profundidade": 40}
dom = lambda escolha, **k: C.derivados(C.de_contrato(dict(com(**k), dominio_sugerido=PAG, **({} if escolha is None else {"app": {"dominio": escolha}})))[0])["dominio"]  # noqa: E731
meu = der["dominio"]
checar(dom({"margem": None, "profundidade": None}) == meu and meu["fonte"] == "automático" and meu["profundidade"] == 25, "tela em auto: domínio do programa")
checar(dom(None) == dict(PAG, fonte="informado") and dom({"margem": 50, "profundidade": 40}) == dict(PAG, fonte="informado"), "domínio escolhido, ou arquivo sem a parte da tela: respeitado")
x, y = dom({"margem": None, "profundidade": 40}), dom({"margem": 50, "profundidade": None})
checar((x["xmin"], x["profundidade"], y["xmin"], y["profundidade"]) == (-18, 40, -50, 25) and "profundidade informada" in x["fonte"] and "lateral informada" in y["fonte"], f"só um campo preenchido: o outro é automático {x} {y}")
girado = [[round(v, 4) for v in p] for p in C.vertices_retangulo(0, 0, 18, 12, 33)]
checar(dom({"margem": None, "profundidade": None}, contorno=girado, pilares=[])["profundidade"] == 25, "radier girado: a sobra de conta não soma 1 m")
d2 = copy.deepcopy(BASE)
d2["modelo_radier"]["fator_carga"] = 1.5
x = C.derivados(C.de_contrato(d2)[0])
checar(perto(x["radiers"][0]["carga_kN"], 1.5 * 8560) and perto(sum(c["F"] for c in x["cargas"]), 1.5 * 8560), "fator nas cargas")
g = C.vertices_retangulo(100, 50, 18, 12, 30)
checar(perto(C.area(g), 216) and perto(C.largura_minima(g), 12) and perto(C.centroide(g)[0], 100), "retângulo girado")
ele = [[0, 0], [10, 0], [10, 2], [2, 2], [2, 10], [0, 10]]
checar(C.distancia_borda(*C.centroide(ele), ele) < 0 < C.distancia_borda(*C.ponto_central(ele), ele), "contorno em L: centro cai dentro")
checar(C.area_assinada(C.ler_radiers([{"contorno": [[0, 0], [0, 5], [5, 5], [5, 0], [0, 0]], "q_kPa": 1}])[0]["contorno"]) > 0,
       "contorno horário e fechado é normalizado")
for d, t in ((com(contorno=[[0, 0], [5, 5], [5, 0], [0, 7]]), "cruza"), (com(contorno=[[0, 0], [1, 1]]), "3 vértices"), (com(z=1), "acima do terreno"),
             (com(pilares=[{"nome": "P", "x": 5, "y": 5, "N_kN": 1, "a": .4}]), "os dois lados"), (com(pilares=[{"nome": "P", "x": .1, "y": 5, "N_kN": 1, "a": .4, "b": .4}]), "sai do contorno"),
             (com(pilares=[{"nome": "P", "x": 5, "y": 5, "N_kN": 1, "a": .4, "b": 0}]), "b precisa"),
             (com(pilares=[{"nome": n, "x": x, "y": 5, "N_kN": 1, "a": .4, "b": .4} for n, x in (("P", 5), ("Q", 5.3))]), "sobrepõem"),
             (com(d=0), "d precisa"), (com(q_kPa=0, pilares=[]), "sem carga"), (com(ligacao_estacas="x"), "ligacao"), (com(d="a"), "não é número"),
             (com(pilares=[{"nome": "P", "x": 40, "y": 0, "N_kN": 1}]), "fora do contorno"), (dict(BASE, radiers=[]), "não tem radier"),
             (dict(BASE, radiers=BASE["radiers"] * 2), "repetido"), ({k: v for k, v in BASE.items() if k != "solo"}, "falta o solo"),
             (dict(BASE, radiers=BASE["radiers"] + [dict(BASE["radiers"][0], nome="R2")]), "sobrepõem"), (dict(BASE, modelo_radier={"refino": 2}), "refino")):
    checar(recusa(d, t), f"recusa: {t}")
checar(any("fora" in a for a in C.de_contrato(dict(BASE, estacas=[{"nome": "E1", "x": 1, "y": 1, "z_topo": -1, "comprimento": 5, "D": .4}]))[1]),
       "estacas no arquivo: avisa que ficaram de fora")

# ------------------------------------------------------------------ comandos e leitura
tmp = tempfile.TemporaryDirectory()
S.RESULTADOS, S.RAIZ = Path(tmp.name) / "resultados", Path(tmp.name)
S.RESULTADOS.mkdir()
F = plaxis_falso.ligar()


def roda(d, nome, **k):
    F.LOG.clear()
    caso, _ = C.de_contrato(d)
    caso["id"] = nome
    s, g = F.new_server()
    p = str(S.RESULTADOS / nome)
    res = R.executar(s, g, caso, C.derivados(caso), p, "x", True, lambda *a: None, **k)
    return res, list(F.LOG), json.load(open(p + "/modelo_info.json", encoding="utf-8"))


res, log, info = roda(BASE, "a")
cmds = [x[0] for x in log]
checar(res["ok"] and not res["erro"], f"exemplo: montou, calculou e leu ({res['erro']}; {res['avisos']})")
checar(info["nomes"]["fases"] == ["Radier", "Carga"] and "extrude" not in cmds and "neginterface" not in cmds, "fases sem escavação nem interface")
checar(cmds.count("surface") == 1 and cmds.count("plate") == 1 and cmds.count("pointload") == 6 and cmds.count("surfload") == 1, "uma placa, 6 pilares, 1 distribuída")
sets = {(x[1], x[2]): x[3] for x in log if x[0] == "set"}
checar(sets[("PlateMat_1", "d")] == .8 and perto(sets[("PlateMat_1", "gamma")], 8) and round(sets[("PlateMat_1", "E1")] / 1000) == 26838, "material da placa")
checar(sum(v for (o, k), v in sets.items() if k == "Fz") == -6400 and sets[("SurfaceLoad_1", "sigz")] == -10, "cargas para baixo")
checar(sets[("Polygon_1_1", "CoarsenessFactor")] == .5 and cmds.index("mesh") > cmds.index("gotomesh"), "refino da malha")
checar(info["nomes"]["refino"] == {"R1": [{"face": "Polygon_1_1", "antes": .5, "depois": .5}]} and ("Polygon_99_1", "CoarsenessFactor") not in sets, "refino conferido por leitura, só na face do radier")
checar(not any("não encontrada" in x for x in json.load(open(S.RESULTADOS / "a" / "extracao_log.json", encoding="utf-8"))) and res["SumMstage_final"] == 1, "fase Carga achada com o sufixo do PLAXIS real")
for q in (1, .25):
    _, log, info = roda(dict(BASE, modelo_radier=dict(BASE["modelo_radier"], refino=q)), f"refino{q}")
    checar(info["nomes"]["refino"]["R1"] == [{"face": "Polygon_1_1", "antes": .5, "depois": q}], f"refino {q} substitui o 0,5 do PLAXIS")
SEC = com(pilares=[dict(p, a=.6, b=.4) if i else dict(p, a=.4, b=.8, rot_graus=30) for i, p in enumerate(BASE["radiers"][0]["pilares"])])


def por_fase(info):
    return {o["objeto"]: o["depois"] for o in info["nomes"]["conferencia_cargas"]["objetos"]}


r2, log, info = roda(SEC, "secao")
cmds2 = [x[0] for x in log]
checar(r2["ok"] and cmds2.count("pointload") == 0 and cmds2.count("surface") == 7 and cmds2.count("surfload") == 7 and cmds2.count("plate") == 1, f"pilar com seção: 6 áreas carregadas e nenhuma carga pontual ({r2['erro']})")
v = por_fase(info)
checar(len(v) == 7 and v["SurfaceLoad_1_1"] == -10 and perto(v["SurfaceLoad_1_SurfaceLoad_2_1"], -10 - 900 / .32, 1e-6) and perto(v["SurfaceLoad_1_SurfaceLoad_3_1"], -10 - 1400 / .24, 1e-6), "cargas fundidas: cada pedaço leva distribuída + pilar")
checar(perto(info["nomes"]["conferencia_cargas"]["ativo_kN"], 8560, 1e-3), "soma das cargas ativas = carga do caso")
a1 = [x[1:] for x in log if x[0] == "surface"][1]
checar(perto(C.area([p[:2] for p in a1]), .32, 1e-9) and all(p[2] == -1 for p in a1) and perto(math.degrees(math.atan2(a1[1][1] - a1[0][1], a1[1][0] - a1[0][0])), 30, 1e-6), "seção girada, na cota da base")
checar(sum(x[0] == "activate" and "Load" in str(x[1]) for x in log) == 7, "ativa as 7 cargas")
checar(len(info["nomes"]["refino"]["R1"]) == 7 and not info["avisos"] and not [x for x in info["log_api"] if x.startswith("[ignorado]")], f"refino no radier e nas áreas dos pilares, sem aviso {info['avisos']}")
checar(perto(r2["resumo"][0]["carga_kN"], 8560) and len(r2["placas"]["R1"]) >= 169, "carga total igual e nós das áreas no mapa")
checar(any("malha sob os pilares" in a and "0,05" in a for a in C.derivados(C.de_contrato(dict(SEC, modelo_radier=dict(SEC["modelo_radier"], refino_pilares=.25)))[0])["avisos"]), "aviso da malha mínima sob os pilares, com o refino sugerido")
checar(perto(C.elemento_global(C.de_contrato(BASE)[0], C.derivados(C.de_contrato(BASE)[0])["dominio"]), 3.82263, 1e-4), "tamanho de elemento igual ao do log do PLAXIS real")
FINO = copy.deepcopy(SEC); FINO["modelo_radier"].update(refino=.25, refino_pilares=.05)
r3, _, info = roda(FINO, "refino_pilares")
ff = {f["face"]: f["depois"] for f in info["nomes"]["refino"]["R1"]}
checar(r3["ok"] and ff.pop("Polygon_1_1") == .25 and len(ff) == 6 and set(ff.values()) == {.05}, f"refino próprio só nas áreas dos pilares {ff}")
checar(not any("malha sob os pilares" in a for d in (FINO, SEC) for a in C.derivados(C.de_contrato(d)[0])["avisos"]), "com refino suficiente ou automático não avisa")
AUTO = copy.deepcopy(SEC); AUTO["radiers"][0]["pilares"][0].update(a=1.2, b=.9)
_, _, info = roda(AUTO, "refino_auto")
ff = {f["face"]: f["depois"] for f in info["nomes"]["refino"]["R1"]}
checar(perto(ff["Polygon_1_2"], .3 / 3.82263, 1e-3) and ff["Polygon_1_3"] == .035 and ff["Polygon_1_1"] == .5, f"refino automático: 1/3 do menor lado de cada pilar, até 0,035 {ff}")
for k in ("refino", "refino_pilares"):
    for q, passa in ((.02, False), (.0312, False), (.03125, True), (1, True), (2, False)):
        try:
            C.derivados(C.de_contrato(dict(SEC, modelo_radier=dict(SEC["modelo_radier"], **{k: q})))[0]); ok = True
        except C.ErroEntrada as e:
            ok = "0,03125" not in str(e)
        checar(ok == passa, f"{k} = {q}: {'aceita' if passa else 'recusa antes do PLAXIS'}")
r3, _, info = roda(json.load(open(RAIZ / "exemplos" / "radier_exemplo_pilar_040_malha_muito_fina_plaxis3d.json", encoding="utf-8")), "muito_fina")
ff = {f["face"]: f["depois"] for f in info["nomes"]["refino"]["R1"]}
checar(r3["ok"] and ff.pop("Polygon_1_1") == .5 and set(ff.values()) == {.03125} and not [a for a in r3["avisos"] if "refino" in a], "caso da malha muito fina: 0,03125 exato nos pilares, sem recusa")
grosso = C.de_contrato(dict(SEC, modelo_radier=dict(SEC["modelo_radier"], malha="very coarse")))[0]
checar(any("malha geral mais fina" in a for a in C.derivados(grosso)["avisos"]), "malha geral grossa demais para o automático: avisa")
checar(all(p["nos_secao"] >= 1 for p in r3["resumo"][0]["pilares"]) and "nos_secao" not in res["resumo"][0]["pilares"][0], "nós na seção de cada pilar")
mix = copy.deepcopy(SEC)
for p in mix["radiers"][0]["pilares"][:2]:
    del p["a"], p["b"]
mix["radiers"].append({"nome": "R2", "contorno": [[30, 0], [36, 0], [36, 6], [30, 6]], "z": -1, "d": .5, "q_kPa": 20, "pilares": [{"nome": "P1", "x": 33, "y": 3, "N_kN": 500, "a": .5, "b": .5}]})
mix["modelo_radier"]["fator_carga"] = 1.5
r3, _, info = roda(mix, "mistura")
checar(r3["ok"] and perto(info["nomes"]["conferencia_cargas"]["ativo_kN"], 1.5 * (8560 + 720 + 500), 1e-3) and any(k.startswith("PointLoad") for k in por_fase(info)), f"dois radiers, pilares com e sem seção, fator 1,5 ({r3['erro']})")
r3, _, info = roda(com(q_kPa=0, pilares=SEC["radiers"][0]["pilares"]), "soseccao")
checar(r3["ok"] and perto(info["nomes"]["conferencia_cargas"]["ativo_kN"], 6400, 1e-3), f"seção sem carga distribuída ({r3['erro']})")
for forma in ("forma", "value"):
    for d in (BASE, SEC):
        plaxis_falso.FALHAS.add(forma)
        r3, _, info = roda(d, "outra_" + forma)
        plaxis_falso.FALHAS.clear()
        checar(r3["ok"] and perto(info["nomes"]["conferencia_cargas"]["ativo_kN"], 8560, 1e-3), f"gravar e ler por fase por outra forma da API: {forma} ({r3['erro']})")
for falha in ("sigz", "some", "ponto"):
    plaxis_falso.FALHAS.add(falha)
    r3, log, _ = roda(BASE if falha == "ponto" else SEC, "falha_" + falha)
    plaxis_falso.FALHAS.clear()
    checar(not r3["ok"] and "não calculei" in (r3["erro"] or "") and "calculate" not in [x[0] for x in log] and not r3.get("curva"), f"carga que não entra ({falha}): para antes de calcular ({r3['erro']})")
w = res["resumo"][0]
checar(perto(w["recalque_max_mm"], 48, 1e-3) and perto(w["recalque_min_mm"], 30, 1e-3) and perto(w["recalque_medio_mm"], 39, .1) and perto(w["diferencial_mm"], 18, 1e-3), "recalques")
checar(perto(w["kv_kN_m3"], 8560 / 216 / (w["recalque_medio_mm"] / 1000), 1e-6) and perto(w["distorcao"], .001, 2e-4), "kv e distorção")
checar(perto(w["M11_max"], 100) and perto(w["M11_min"], -260), "momentos máximo e mínimo")
checar(len(res["placas"]["R1"]) == 169, "nós repetidos contam uma vez e outra cota fica de fora")
checar(perto(max(p["carga_kN"] for p in res["curva"]), 8560) and len({p["ponto"] for p in res["curva"]}) == 11, "curva em 11 pontos (centro, vértices e pilares)")
checar(all((S.RESULTADOS / "a" / a).is_file() for a in res["arquivos"]), "arquivos gravados")

res, log, info = roda(com(escavar=True, interface=True), "b")
des = [x[1] for x in log if x[0] == "deactivate"]
checar(res["ok"] and info["nomes"]["fases"] == ["Escavação", "Radier", "Carga"], f"escavação e interface: três fases ({res['erro']})")
checar(sorted(map(str, des)) == ["Soil_1_Soil_3_1", "Soil_3_Soil_3_1"], f"desativa só o solo escavado {des}")
checar([x[0] for x in log].count("delete") == 1 and any(x[0] == "activate" and "Interface" in str(x[1]) for x in log), "apaga a superfície auxiliar e ativa a interface")
checar(perto(res["resumo"][0]["contato_max_kPa"], 58), "pressão de contato")
todos = C.derivados(C.de_contrato(com(escavar=True, interface=True))[0])["avisos"] + res["avisos"]      # como o app grava
checar(sum("não use a pressão" in a.lower() for a in todos) == 1, "avisa uma vez que a pressão da interface não é a de contato")
checar(not any("não use a pressão" in a.lower() for a in C.derivados(C.de_contrato(BASE)[0])["avisos"] + roda(BASE, "sem_interface")[0]["avisos"]), "sem interface, sem esse aviso")

d = copy.deepcopy(BASE)
d["radiers"].append({"nome": "R2", "contorno": C.vertices_retangulo(30, 6, 6, 6, 0), "z": -2, "d": .5, "q_kPa": 50})
res, log, info = roda(d, "c")
checar(res["ok"] and [l["radier"] for l in res["resumo"]] == ["R1", "R2"] and perto(res["resumo"][1]["recalque_max_mm"], 63, 1e-3), "dois radiers, cada um com os seus nós")
checar(perto(max(p["carga_kN"] for p in res["curva"] if p["radier"] == "R2"), 1800), "curva de cada radier com a carga dele")

ini = F.Phase.__init__
F.Phase.__init__ = lambda self, nome: (ini(self, nome), self._p.__setitem__("LogInfo", F.Valor(101)))[0]
res, _, _ = roda(BASE, "d")
checar(not res["ok"] and "resumo" not in res, "falha antes da carga: não lê resultado")
F.Phase.__init__ = ini


class Extra(M.RadierPlaxis3D):          # como o radier estaqueado vai usar
    def fases_extra(self, anterior, caso, der):
        return self.nova_fase("Estacas", anterior)


caso, _ = C.de_contrato(com(escavar=True))
m = M.rodar(*F.new_server(), caso, C.derivados(caso), str(S.RESULTADOS / "e"), senha="x", eco=lambda *a: None, classe=Extra)
checar(m["ok"] and m["nomes"]["fases"] == ["Escavação", "Estacas", "Radier", "Carga"], f"fase extra entra antes do radier ({m.get('erro')})")

# ------------------------------------------------------------------ app local
os.environ.pop("PLAXIS_PASSWORD", None)
srv, porta, _ = S.criar(18790)
threading.Thread(target=srv.serve_forever, daemon=True).start()
U = f"http://127.0.0.1:{porta}"


def req(rota, corpo=None, chave=None):
    q = urllib.request.Request(U + rota, data=json.dumps(corpo).encode() if corpo is not None else None, headers={"X-Chave": chave} if chave else {})
    try:
        with urllib.request.urlopen(q, timeout=10) as x:
            t = x.read().decode("utf-8")
            return x.status, (json.loads(t) if "json" in x.headers["Content-Type"] else t)
    except urllib.error.HTTPError as e:
        return e.code, None


pagina = req("/")[1]
chave = pagina.split('__LOCAL__ = "')[1].split('"')[0]
checar('__MODELADOR__ = "radier"' in pagina and req("/api/ping")[1]["app"] == R.APP, "página do radier")
checar(req("/api/rodar", {"contrato": BASE, "senha": "x"})[0] == 403, "sem a chave da página: não roda")
checar("Radier R1" in req("/api/conferir", {"contrato": BASE}, chave)[1]["resumo"], "conferência")
de_exemplo = lambda avisos: [a for a in avisos if a.startswith("SOLO DE EXEMPLO")]  # noqa: E731
av = req("/api/conferir", {"contrato": BASE}, chave)[1]["avisos"]
checar(av[0].startswith("SOLO DE EXEMPLO (Argila") and len(de_exemplo(av)) == 1, f"conferência avisa do solo de exemplo, primeiro e uma vez {av}")
d = copy.deepcopy(BASE)
d["solo"]["camadas"][0]["nome"] = "Argila SP-01"
checar("Argila" not in de_exemplo(req("/api/conferir", {"contrato": d}, chave)[1]["avisos"])[0], "uma só camada de exemplo ainda avisa, e só ela é citada")
d["solo"]["camadas"][1]["nome"] = "Areia SP-01"
checar(not de_exemplo(req("/api/conferir", {"contrato": d}, chave)[1]["avisos"]), "solo da sondagem: sem esse aviso")
checar("senha" in req("/api/rodar", {"contrato": BASE}, chave)[1]["erro"], "sem senha: pede a senha")
idr = req("/api/rodar", {"contrato": BASE, "senha": "segredo123"}, chave)[1]["id"]
for _ in range(300):
    e = req("/api/estado", chave=chave)[1]
    if not e["rodando"]:
        break
    time.sleep(.1)
x = req("/api/caso?id=" + idr, chave=chave)[1]
checar(x["ok"] and x["tipo"] == "radier" and x["placas"]["R1"], f"rodou pelo app ({x['erro']})")
checar(len(de_exemplo(x["avisos"])) == 1, "resultado também avisa do solo de exemplo, uma vez")
textos = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in (S.RESULTADOS / idr).iterdir() if p.suffix in (".json", ".csv"))
checar("segredo123" not in textos + json.dumps(e), "senha não vai para arquivo nem log")

# ------------------------------------------------------------------ só fala com o PLAXIS 3D
import programa_radier  # noqa: E402
import subprocess  # noqa: E402
# casos para o PLAXIS real: aqui só se confere que montam, desativam solo quando há escavação e a carga fecha (o PLAXIS falso não calcula os pedaços)
for nome, escava, carga in (("escavacao", True, 8560), ("interface", False, 8560), ("contorno_L", False, 5660), ("contorno_L_escavacao_2_camadas", True, 5660)):
    x, _, info = roda(json.load(open(RAIZ / "exemplos" / f"radier_exemplo_{nome}_plaxis3d.json", encoding="utf-8")), "real_" + nome)
    n = info["nomes"]
    checar(x["ok"] and bool(n.get("escavados")) == escava and abs(x["resumo"][0]["carga_kN"] - carga) < 1e-6
           and bool(n["radiers"]["R1"]["interface"]) == (nome == "interface"), f"exemplo {nome}: {n.get('escavados')} {x['erro']}")
api, exemplo = plaxis_falso.api, str(RAIZ / "exemplos" / "radier_exemplo_plaxis3d.json")
for dono, trecho in (([plaxis_falso.IN2], "Plaxis2DXInput.exe"), (["?"], "não consegui identificar"), (None, "não consegui conferir")):
    api.donos_da_porta = lambda p, d=dono: d
    F.LOG.clear()
    ide = req("/api/rodar", {"contrato": BASE, "senha": "segredo123"}, chave)[1]["id"]
    for _ in range(300):
        e = req("/api/estado", chave=chave)[1]
        if not e["rodando"]:
            break
        time.sleep(.1)
    checar(trecho in (e["erro"] or "") and not F.LOG, f"app, porta com {dono}: recusa sem enviar nada ({e['erro']})")
    with contextlib.redirect_stdout(io.StringIO()) as txt:
        rc = programa_radier.main([exemplo, "--senha", "x"])
    checar(rc == 3 and trecho in txt.getvalue() and not F.LOG, f"terminal, porta com {dono}: recusa sem enviar nada")
api.donos_da_porta = lambda p: [plaxis_falso.IN3] if p == 10000 else [plaxis_falso.IN2]
x = roda(BASE, "porta2d")
checar({c[1] for c in F.LOG if c[0] == "new_server"} <= {10000}, "Output em porta do 2D: não conecta")
trava = api.exigir_plaxis3d
del api.exigir_plaxis3d
api.donos_da_porta = plaxis_falso.donos
F.LOG.clear()
with contextlib.redirect_stdout(io.StringIO()) as txt:
    rc = programa_radier.main([exemplo, "--senha", "x"])
checar(rc == 3 and "Atualize a pasta estaca" in txt.getvalue() and not F.LOG, "pasta estaca antiga, sem a trava: recusa")
api.exigir_plaxis3d = trava
perdida = api.ConexaoPerdida
del api.ConexaoPerdida
F.LOG.clear()
with contextlib.redirect_stdout(io.StringIO()) as txt:
    rc = programa_radier.main([exemplo, "--senha", "x"])
checar(rc == 3 and "Atualize a pasta estaca" in txt.getvalue() and not F.LOG, "pasta estaca sem o tratamento de queda: recusa")
api.ConexaoPerdida = perdida


# ------------------------------------------------------------------ o Output cai durante a leitura
class RedeCaiu(OSError):
    """Como requests.exceptions.ConnectionError: não é a do Python, só tem o mesmo nome."""


RedeCaiu.__name__ = "ConnectionError"
Sd, En = plaxis_falso.Saida, plaxis_falso.Entrada
originais = Sd.getcurveresults, Sd.getresults, En.view, Sd.addcurvepoint
cai = {}


def queda(f, tipo):
    def g(self, *a):
        cai["leituras"] += 1
        if cai["em"] == tipo:
            cai["n"] -= 1
            if cai["n"] < 0:
                raise RedeCaiu("WinError 10061")
        return f(self, *a)
    return g


def ver(self, fase):
    cai["aberturas"] += 1
    if cai["aberturas"] > 1 and cai["volta"]:
        cai["em"] = None
    return originais[2](self, fase)


Sd.getcurveresults, Sd.getresults, En.view = queda(originais[0], "curva"), queda(originais[1], "placa"), ver


def com_queda(em, n, volta, d=BASE):
    cai.update(em=em, n=n, volta=volta, leituras=0, aberturas=0)
    return roda(d, f"queda_{em}_{volta}")[0]


certo = com_queda(None, 0, True)
checar(certo["ok"] and certo["incompleto"] is False and not certo["erro"], f"sem queda: OK e completo ({certo['erro']})")
for em, n in (("curva", 30), ("placa", 5)):
    x = com_queda(em, n, True)
    checar(x["ok"] and cai["aberturas"] == 2 and x["curva"] == certo["curva"] and x["placas"] == certo["placas"], f"cai uma vez ({em}): abre de novo e lê tudo")
x = com_queda("curva", 30, False)
checar(not x["ok"] and x["incompleto"] and "a curva carga" in x["erro"] and "mapa do radier R1" in x["erro"] and "parou de responder" in x["erro"] and cai["leituras"] < 40, f"cai de vez na curva: incompleto, e para logo ({cai['leituras']} leituras)")
quebrado = com_queda("placa", 5, False)
checar(not quebrado["ok"] and quebrado["incompleto"] and quebrado["curva"] == certo["curva"] and "a curva" not in quebrado["erro"] and "mapa do radier R1" in quebrado["erro"], "cai no mapa: incompleto, com a curva já lida")
cai.update(em="placa", n=5, volta=False, leituras=0, aberturas=0)
with contextlib.redirect_stdout(io.StringIO()) as txt:
    rc = programa_radier.main([exemplo, "--senha", "x"])
checar(rc == 1 and "INCOMPLETO" in txt.getvalue() and "\nOK" not in txt.getvalue(), "terminal: INCOMPLETO e saída 1")
cai.update(em=None)
Sd.getresults = lambda self, alvo, tipo, loc: (_ for _ in ()).throw(RuntimeError("recusado")) if str(tipo).endswith("Q23") else originais[1](self, alvo, tipo, loc)
x = roda(BASE, "sem_q23")[0]
checar(x["incompleto"] and "mapa do radier R1 (Q23)" in x["erro"], f"uma grandeza recusada: diz qual ({x['erro']})")
Sd.getresults = originais[1]
Sd.getcurveresults = lambda self, no, p, t: (_ for _ in ()).throw(RuntimeError("recusado")) if no is self.Nodes[1] and float(p.Reached.SumMstage) > .5 else originais[0](self, no, p, t)
x = roda(BASE, "curva_cortada")[0]
checar(x["incompleto"] and "(até 50 % da carga)" in x["erro"], "curva cortada em um ponto: diz qual e até onde")
Sd.getcurveresults = originais[0]
Sd.addcurvepoint = lambda self, *a: (_ for _ in ()).throw(RedeCaiu("fechou"))
x = roda(BASE, "janela_fechou")[0]
checar(x["incompleto"] and x["placas"]["R1"] and any("janela de pontos" in a for a in x["avisos"]), "janela de pontos fechou: calcula e sai incompleto")
Sd.getcurveresults, Sd.getresults, En.view, Sd.addcurvepoint = originais
r = subprocess.run([sys.executable, str(RAIZ / "programa_radier.py"), exemplo, "--so-conferir"], capture_output=True, env=dict(os.environ, PYTHONIOENCODING="cp1252"))
checar(r.stdout.decode("utf-8").count("SOLO DE EXEMPLO") == 1, "terminal avisa do solo de exemplo")
checar(r.returncode == 0 and "γ" in r.stdout.decode("utf-8"), f"resumo com a saída em arquivo (cp1252) {r.stderr[-200:]}")

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("(Playwright não instalado: tela não testada)")
else:
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH", "/usr/bin/google-chrome"), args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1500, "height": 950})
        erros = []
        pg.on("pageerror", lambda x: erros.append(str(x)))
        pg.goto(U)
        # só radier na locação: nenhuma opção de sapata ou estaca à vista, e arquivo com elas abre com aviso
        def oferece():
            """Textos e opções visíveis que falam de sapata ou estaca, em todas as abas."""
            achados = []
            for i in range(pg.locator("#tabs button").count()):
                if pg.locator("#tabs button").nth(i).is_visible():
                    pg.locator("#tabs button").nth(i).click()
                    achados += [t for t in pg.inner_text("body").splitlines() if "sapata" in t.lower() or "estaca" in t.lower()]
            return achados
        checar(pg.locator("#p-rad").is_visible(), "abre na aba Radier")
        pg.click("#tabs button[data-t=solo]"); pg.click("#camEx")
        checar(not oferece(), f"tela sem sapatas nem estacas {oferece()}")
        checar(not pg.locator("#tablewrap").is_visible() and not pg.locator("#cam0_qs").count(), "sem tabela de elementos e sem q_s no solo")
        pg.evaluate("document.activeElement.blur()")
        for tecla in "se":
            pg.keyboard.press(tecla); pg.mouse.click(900, 400)
        checar(pg.evaluate("__app.S.elementos.length") == 0, "teclas S e E não criam nada")
        misto = json.loads(json.dumps(BASE))
        misto["sapatas"] = [{"nome": "S1", "x": 0, "y": 0, "L": 2, "W": 2, "d": .5, "cz": -1}]
        misto["estacas"] = [{"nome": f"E{i}", "x": i, "y": 0, "D": .4, "comprimento": 12, "z_topo": -1} for i in (1, 2)]
        pg.evaluate("c => __app.carregarContrato(c)", misto)
        c = pg.evaluate("__app.contrato()"); av = pg.evaluate("document.getElementById('warns').textContent")
        checar(not c["sapatas"] and not c["estacas"] and len(c["radiers"]) == 1, "arquivo misto: entra só o radier")
        checar("1 sapata" in av and "2 estaca" in av, f"arquivo misto: o aviso diz o que ficou de fora ({av})")
        pg.evaluate("localStorage.clear(); __app.S.radiers = []; __app.S.elementos = []"); pg.goto("about:blank"); pg.goto(U)
        pg.evaluate("localStorage.clear()"); pg.reload()
        # retângulo pela aba
        pg.click("#tabs button[data-t=rad]")
        pg.fill("#rrX", "109"); pg.fill("#rrY", "206"); pg.click("#rrGo")
        c = pg.evaluate("__app.contrato()")
        checar(c["radiers"][0]["contorno"] == [[0, 0], [18, 0], [18, 12], [0, 12]] and c["origem_global"] == {"x": 100, "y": 200}, "retângulo vira contorno local")
        checar(c["dominio_sugerido"]["xmin"] == -18 and c["dominio_sugerido"]["profundidade"] == 24, "domínio considera o radier")
        pg.fill("#rad0_pilares", "P1; 102,0; 202,0; 900\nP2\t116\t210\t1400"); pg.press("#rad0_pilares", "Tab")
        pg.fill("#rad0_pilares", "P1; 102,0; 202,0; 900; 0,4; 0,6; 30\nP2\t116\t210\t1400\t\t"); pg.press("#rad0_pilares", "Tab")
        q = pg.evaluate("__app.contrato().radiers[0].pilares")
        checar(q[0] == {"nome": "P1", "x": 2, "y": 2, "N_kN": 900, "a": .4, "b": .6, "rot_graus": 30} and "a" not in q[1], "seção do pilar na lista, opcional")
        w = " ".join(pg.evaluate("conferirRadiers()")); checar("sem seção (P2)" in w and "dimensionar" in w, "aviso do pico com carga pontual")
        pg.fill("#rad0_pilares", "P1; 102,0; 202,0; 900; 0,4"); pg.press("#rad0_pilares", "Tab")
        checar(len(pg.evaluate("__app.S.radiers[0].pilares")) == 2, "seção pela metade não entra")
        pg.fill("#rad0_pilares", "P1; 102,0; 202,0; 900; 0,4; 0,6\nP2; 102,3; 202,0; 9; 0,4; 0,4\nP3; 100,1; 205; 9; 0,4; 0,4"); pg.press("#rad0_pilares", "Tab")
        w = " ".join(pg.evaluate("conferirRadiers()")); checar("P1 e P2" in w and "sai do contorno: P3" in w and "sem seção" not in w, "seções sobrepostas e fora do contorno")
        pg.fill("#rad0_pilares", "P1; 102,0; 202,0; 900; 0,4; 0,6; 30\nP2\t116\t210\t1400"); pg.press("#rad0_pilares", "Tab")
        pg.fill("#rad0_z", "-1"); pg.press("#rad0_z", "Tab"); pg.fill("#rad0_q", "12,5"); pg.press("#rad0_q", "Tab")
        r0 = pg.evaluate("__app.contrato().radiers[0]")
        checar([q["N_kN"] for q in r0["pilares"]] == [900, 1400] and r0["pilares"][1]["x"] == 16 and r0["z"] == -1 and r0["q_kPa"] == 12.5, "pilares colados e vírgula decimal")
        pg.fill("#rad0_pts", "100; 200\nx"); pg.press("#rad0_pts", "Tab")
        checar(len(pg.evaluate("__app.contrato().radiers[0].contorno")) == 4, "vértice inválido não muda o radier")
        # contorno por clique
        pg.evaluate("document.activeElement.blur()")
        pg.keyboard.press("f"); pg.keyboard.press("r")
        bx = pg.locator("#cv").bounding_box()

        def clica(x, y):
            sx, sy = pg.evaluate(f"__app.toScr({x}, {y})")
            pg.mouse.click(bx["x"] + sx, bx["y"] + sy)
        for q in ((121, 200), (127, 200), (127, 206), (121, 206), (121, 200)):
            clica(*q)
        n = pg.evaluate("__app.S.radiers.map(r => r.pts)")
        checar(len(n) == 2 and len(n[1]) == 4 and all(math.dist(a, b) < .06 for a, b in zip(n[1], ((121, 200), (127, 200), (127, 206), (121, 206)))), "contorno por clique, fechado no primeiro ponto")
        pg.keyboard.press("p"); clica(124, 203); clica(90, 190)
        checar(pg.evaluate("__app.S.radiers[1].pilares.length") == 1 and pg.evaluate("__app.S.radiers[1].pilares[0].N") == 1000, "pilar por clique só dentro do radier")
        pg.keyboard.press("Control+z"); pg.keyboard.press("Control+z")
        checar(pg.evaluate("__app.S.radiers.length") == 1, "desfazer")
        # salvar e reabrir
        c = pg.evaluate("__app.contrato()"); c["radiers"][0]["ligacao_estacas"] = "rotulada"; c["modelo_radier"]["refino"] = .4
        pg.evaluate("c => __app.carregarContrato(c)", c); c2 = pg.evaluate("__app.contrato()")
        checar(c2["radiers"] == c["radiers"] and c2["modelo_radier"]["refino"] == .4, "abrir o JSON salvo devolve o mesmo radier")
        # DXF
        def ent(tipo, camada, corpo):
            return f"0\n{tipo}\n8\n{camada}\n{corpo}"

        def pol(camada, P):
            return ent("LWPOLYLINE", camada, f"90\n{len(P)}\n70\n1\n" + "".join(f"10\n{x}\n20\n{y}\n" for x, y in P))
        dxf = "0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n6\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n" + pol("RADIER", ele) \
            + pol("PILARES", [[.8, .8], [1.2, .8], [1.2, 1.2], [.8, 1.2]]) + ent("CIRCLE", "PILARES", "10\n1\n20\n8\n40\n0.2\n") \
            + ent("CIRCLE", "PILARES", "10\n8\n20\n8\n40\n0.2\n") + "0\nENDSEC\n0\nEOF\n"
        pg.click("#tabs button[data-t=dxf]")
        pg.set_input_files("#fileDxf", {"name": "r.dxf", "mimeType": "text/plain", "buffer": dxf.encode()})
        pg.wait_for_timeout(300); pg.click("#dxfDetect")
        q = pg.evaluate("__app.S.radiers.at(-1)")
        checar(len(q["pts"]) == 6 and [(round(p["x"], 3), round(p["y"], 3)) for p in q["pilares"]] == [(1, 1), (1, 8)], "DXF: contorno em L e só os pilares de dentro")
        checar(perto(q["pilares"][0]["a"], .4) and perto(q["pilares"][0]["b"], .4) and perto(q["pilares"][1]["a"], .354, 1e-3), "DXF: seção do retângulo e do círculo")
        # rodar o exemplo e ver o resultado
        pg.evaluate("c => __app.carregarContrato(c)", BASE)
        if os.environ.get("PRINT"):
            pg.click("#tabs button[data-t=rad]"); pg.keyboard.press("f"); pg.wait_for_timeout(200); pg.screenshot(path=os.environ["PRINT"] + "_planta.png")
        pg.click("#tabs button[data-t=exp]"); pg.fill("#plxSenha", "x"); pg.click("#plxRodar")
        pg.wait_for_selector("#plxConfirma:visible"); pg.click("#plxSim"); pg.wait_for_selector("#gMapa", timeout=20000)
        checar("48,0" in pg.inner_text("#res .rol") and pg.locator("#gCurva svg path").count() > 2, "resultado na tela")
        checar(pg.locator("#picoPontual").count() == 1 and pg.locator("#corteFace").count() == 0, "aviso do pico junto dos momentos")
        pg.hover("#gMapa svg"); checar("mm em x" in pg.inner_text("#gMapa .dica"), "dica do mapa")
        if os.environ.get("PRINT"):
            pg.screenshot(path=os.environ["PRINT"] + "_res.png", full_page=True)
        pg.select_option("#selCampo", "M11"); checar("kNm/m" in pg.inner_text("#gMapa .rampa"), "mapa de momento")
        pg.click('#res tr[data-p="R1: P5"]'); checar(pg.input_value("#selCurva") == "R1: P5", "clicar no pilar mostra a curva dele")
        if os.environ.get("PRINT"):
            pg.locator("#gMapa").screenshot(path=os.environ["PRINT"] + "_m11.png")
        pg.evaluate("c => __app.carregarContrato(c)", SEC); pg.click("#resFecha") if pg.locator("#resFecha").count() else None
        checar(C.ler_radiers(pg.evaluate("__app.contrato().radiers")) == C.ler_radiers(SEC["radiers"]), "seção vai e volta igual ao arquivo")
        if os.environ.get("PRINT"):
            pg.reload(); pg.evaluate("c => __app.carregarContrato(c)", SEC); pg.click("#tabs button[data-t=rad]"); pg.keyboard.press("f"); pg.wait_for_timeout(300); pg.screenshot(path=os.environ["PRINT"] + "_secao.png")
        pg.evaluate("r => mostrarRadier(r)", json.loads(json.dumps(S.limpo(r2), default=str)))
        checar(pg.locator("#corteFace").count() == 1 and pg.locator("#picoPontual").count() == 0, "com seção: aviso dos picos junto ao pilar")
        checar(pg.locator("#malhaMinima").count() == 0, "malha densa sob o pilar: sem aviso")
        minimo = copy.deepcopy(r2); minimo["resumo"][0]["pilares"][0]["nos_secao"] = 9
        pg.evaluate("r => mostrarRadier(r)", json.loads(json.dumps(S.limpo(minimo), default=str)))
        checar(pg.locator("#malhaMinima").count() == 1 and "Nós na seção" in pg.inner_text("#res"), "nós na seção e aviso de malha mínima")
        antigo = {k: v for k, v in quebrado.items() if k not in ("incompleto", "erro")} | {"ok": True}
        vistos = []
        for x in (quebrado, antigo, certo):
            pg.evaluate("r => mostrarRadier(r)", json.loads(json.dumps(S.limpo(x), default=str))); vistos.append(pg.locator("#incompleto").count())
        nada = pg.locator("#contatoIncerto").count()
        pg.evaluate("r => mostrarRadier(r)", json.loads(json.dumps(S.limpo(dict(certo, contato={"R1": [{"x": 1, "y": 1, "pressao_kPa": 50}, {"x": 2, "y": 1, "pressao_kPa": 51}, {"x": 1, "y": 2, "pressao_kPa": 52}]})), default=str)))
        checar(nada == 0 and pg.locator("#contatoIncerto").count() == 1, "tela: aviso da pressão de contato só com interface")
        checar(vistos == [1, 1, 0], f"tela: resultado incompleto, também o de versão antiga {vistos}")
        # domínio pela tela = domínio pelo arquivo, também em radier pequeno, girado e em L
        for nome, cont in (("18 x 12", BASE["radiers"][0]["contorno"]), ("2 x 3", [[0, 0], [3, 0], [3, 2], [0, 2]]), ("girado", girado), ("em L", [[0, 0], [18, 0], [18, 6], [8, 6], [8, 12], [0, 12]])):
            d = com(contorno=cont, pilares=[])
            pg.evaluate("c => __app.carregarContrato(c)", d); q = pg.evaluate("__app.contrato()")
            a, tela = C.derivados(C.de_contrato(d)[0])["dominio"], C.derivados(C.de_contrato(q)[0])["dominio"]
            ox = q["origem_global"]
            checar(a["profundidade"] == tela["profundidade"] and a["fonte"] == tela["fonte"] and all(abs(a[k] - tela[k] - ox[k[0]]) < 2e-3 for k in ("xmin", "xmax", "ymin", "ymax")), f"domínio pela tela igual ao do arquivo: {nome} {a} {tela}")
            if nome == "2 x 3":
                checar(q["dominio_sugerido"]["profundidade"] == a["profundidade"], "a tela mostra a mesma profundidade em radier pequeno")
        pg.evaluate("c => __app.carregarContrato(c)", FINO); m = pg.evaluate("__app.contrato().modelo_radier")
        pg.evaluate("c => __app.carregarContrato(c)", SEC); m2 = pg.evaluate("__app.contrato().modelo_radier")
        checar(m["refino_pilares"] == .05 and "refino_pilares" not in m2 and pg.input_value("#mod_refino_pil") == "", "refino dos pilares vai e volta, e é opcional")
        lidos = pg.evaluate("""() => ["0,02", "0,03125"].map(v => { const e = document.getElementById("mod_refino_pil"); e.value = v; e.dispatchEvent(new Event("change")); return __app.contrato().modelo_radier.refino_pilares ?? null; })""")
        checar(lidos == [None, .03125], f"tela recusa refino abaixo de 0,03125 {lidos}")
        checar(not erros, f"sem erros de JavaScript {erros}")
        b.close()
srv.shutdown()
tmp.cleanup()
print(f"\n{len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)

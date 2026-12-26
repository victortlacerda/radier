# -*- coding: utf-8 -*-
"""Monta e calcula o radier no PLAXIS 3D, sobre a classe comum de estaca.plaxis3d (projeto, solo, log e cálculo).

Origem de cada comando:
  [validado]    = já rodou no PLAXIS 3D 2024.2 pelos scripts de sapata/ (surface, plate, surfload, mesh, K0, fases);
  [tutorial]    = log oficial da Bentley, Tutorial 1 (Casos B e C): platemat com "Gamma" e "D3d", extrude do volume
                  escavado, delete da superfície auxiliar, deactivate de Soil_<camada>_Soil_<volume>, pointload + Fz;
  [não testado] = escrito pela documentação (interface com folga além da placa).

Fases: Initial (K0) -> [Escavação] -> [fases extras da subclasse] -> Radier -> Carga.
O radier estaqueado aproveita esta classe: sobrescreve estruturas_extra() e fases_extra() (ver README).
"""
from __future__ import annotations

import json
import math
import os
import re
import time

from estaca.plaxis3d.api import ConexaoPerdida, ErroPlaxis, achar, ativar, definir, lista, nome_de, opcional, tentar, valor
from estaca.plaxis3d.modelo import EstacasPlaxis3D

from .conexao import conectar
from .contas import alargado, elemento_pedido, refino_area

MAX_PONTOS = 40


def material_placa(m, r):
    """platemat elástica isotrópica de um radier de der["radiers"]. m = objeto da classe do modelo."""
    g, log, ident = m.g_i, m.log, f"Radier_{r['nome']}"
    pm = g.platemat()
    definir(log, pm, "Identification", ident, ("MaterialName",))
    definir(log, pm, "MaterialType", "Elastic", ("PlateType",))
    definir(log, pm, "Isotropic", True, ("isotropic",))
    definir(log, pm, "gamma", r["gamma_placa"], ("Gamma",))
    definir(log, pm, "d", r["d"], ("D3d", "D", "Thickness"))
    definir(log, pm, "E1", r["E_kN_m2"], ("E", "Eref"))
    definir(log, pm, "StructNu12", r["nu"], ("nu12", "nu", "Nu12"))
    return pm


def criar_radier(m, r):
    """Cria superfície, placa e, se pedida, a interface de um radier (modo Structures).
    Devolve {"superficie", "placa", "interface"} com os objetos do PLAXIS (interface = None se não houver)."""
    g, log = m.g_i, m.log
    pm = material_placa(m, r)
    sup = lista(tentar(log, f"surface {r['nome']}", lambda: g.surface(*[(x, y, r["z"]) for x, y in r["contorno"]])))
    sup = achar(sup, "Polygon") if len(sup) > 1 else sup[0]
    placa = lista(tentar(log, f"plate {r['nome']}", lambda: g.plate(sup)))[0]
    tentar(log, f"material da placa {r['nome']}",
           lambda: setattr(placa, "Material", pm),
           lambda: g.setmaterial(placa, pm))
    inter = None
    if r["interface"]:
        # contorno anti-horário: normal para cima, então o lado do solo (embaixo) é o negativo
        # sem folga, a borda da interface não tem par de nós e a força passa por ali direto da placa ao solo
        base = sup
        if r.get("folga_interface"):
            base = lista(tentar(log, f"superfície da interface {r['nome']}", lambda: g.surface(
                *[(x, y, r["z"]) for x, y in alargado(r["contorno"], r["folga_interface"])])))
            base = achar(base, "Polygon") if len(base) > 1 else base[0]
        inter = lista(tentar(log, f"interface sob {r['nome']}", lambda: g.neginterface(base)))[0]
    return {"superficie": sup, "placa": placa, "interface": inter}


def pontos_curva(r):
    """Pontos de curva de um radier: centro, vértices (até 8) e pilares."""
    out = [("centro", *r["centro"])]
    if len(r["contorno"]) <= 8:
        out += [(f"vértice {i + 1}", x, y) for i, (x, y) in enumerate(r["contorno"])]
    for p in r["pilares"]:
        if all(math.dist((p["x"], p["y"]), q[1:]) > 1e-3 for q in out):
            out.append((p["nome"], p["x"], p["y"]))
    return [{"alvo": f"{r['nome']}: {n}", "radier": r["nome"], "ponto": n, "x": x, "y": y, "z": r["z"]} for n, x, y in out]


class RadierPlaxis3D(EstacasPlaxis3D):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.nomes = {"radiers": {}, "cargas": [], "curva": []}
        self.obj = {}            # nome do radier -> objetos de criar_radier()
        self.fase = {}           # nome da fase -> objeto

    # ------------------------------------------------------------------ pontos de extensão (radier estaqueado)
    def estruturas_extra(self, caso, der):
        """Chamado no modo Structures, depois de criar os radiers e antes das cargas."""

    def fases_extra(self, anterior, caso, der):
        """Chamado depois da escavação e antes da fase Radier. Cria fases com nova_fase() e devolve a última."""
        return anterior

    # ------------------------------------------------------------------ etapas
    def nova_fase(self, nome, anterior):
        f = self.g_i.phase(anterior)
        f.Identification = nome
        self.fase[nome] = f
        self.fases.append((nome, f))
        return f

    def projeto_e_solo(self, caso, der):
        g, log, d = self.g_i, self.log, der["dominio"]
        self.etapa("Novo projeto")
        self.s_i.new()
        g.setproperties("Title", caso.get("titulo") or caso["id"], "UnitForce", "kN", "UnitLength", "m",
                        "UnitTime", "day", "WaterWeight", 10.0)
        g.SoilContour.initializerectangular(d["xmin"], d["ymin"], d["xmax"], d["ymax"])
        self.etapa(f"Borehole e {len(der['camadas'])} camada(s); NA em z = {caso['nivel_agua']}")
        bh = g.borehole(d["xmin"], d["ymin"])
        bh.Head = caso["nivel_agua"]
        for c in der["camadas"]:
            g.soillayer(c.get("espessura_modelo", c["espessura"]))
        for i, m in enumerate([self._solo(c) for c in der["camadas"]]):
            tentar(log, f"material da camada {i + 1}",
                   lambda i=i, m=m: setattr(g.Soillayers[i].Soil, "Material", m),
                   lambda i=i, m=m: g.setmaterial(g.Soillayers[i], m))

    def criar_escavacoes(self, der):
        """Volume entre o terreno e a base de cada radier com escavar = true. Guarda o Soil criado, para desativar."""
        g, log = self.g_i, self.log
        self.escavados = []
        for r in der["radiers"]:
            if not (r["escavar"] and r["z"] < 0):
                continue
            topo = lista(g.surface(*[(x, y, 0.0) for x, y in r["contorno"]]))[0]
            res = tentar(log, f"extrude da escavação {r['nome']}", lambda: g.extrude(topo, 0, 0, r["z"]))
            self.escavados.append((r["nome"], achar(res, "Soil")))
            tentar(log, "apagar a superfície auxiliar", lambda: g.delete(topo))

    def criar_radiers(self, der):
        self.etapa(f"{len(der['radiers'])} radier(s) como placa")
        for r in der["radiers"]:
            o = self.obj[r["nome"]] = criar_radier(self, r)
            self.nomes["radiers"][r["nome"]] = {k: nome_de(v) if v is not None else None for k, v in o.items()}

    def criar_cargas(self, der):
        g, log = self.g_i, self.log
        self.etapa(f"{len(der['cargas'])} carga(s)")
        self.cargas = []
        for c in der["cargas"]:
            if c["tipo"] == "distribuida":
                sup = self.obj[c["radier"]]["superficie"]
                carga = lista(tentar(log, f"surfload {c['alvo']}", lambda: g.surfload(sup)))[0]
                definir(log, carga, "sigz", -c["q"])
            elif c.get("cantos"):
                # superfície própria no plano da placa, só com a carga, como no app de sapatas
                area = lista(tentar(log, f"área do pilar {c['alvo']}", lambda: g.surface(*[(x, y, c["z"]) for x, y in c["cantos"]])))
                area = achar(area, "Polygon") if len(area) > 1 else area[0]
                carga = lista(tentar(log, f"surfload {c['alvo']}", lambda: g.surfload(area)))[0]
                definir(log, carga, "sigz", -c["q"])
                c = dict(c, area=nome_de(area))
            else:
                res = lista(tentar(log, f"pointload {c['alvo']}",
                                   lambda: g.pointload((c["x"], c["y"], c["z"])),
                                   lambda: g.pointload(c["x"], c["y"], c["z"])))
                carga = achar(res, "Load") if len(res) > 1 else res[0]
                definir(log, carga, "Fz", -c["F"])
            self.cargas.append(carga)
            self.nomes["cargas"].append(dict(c, objeto=nome_de(carga)))

    def _faces(self, nome):
        """Faces do modo Mesh que vieram da superfície `nome` (Polygon_1 -> Polygon_1_1, Polygon_1_2...).

        Visto no PLAXIS 3D 24.02: a coleção do modo Mesh é g.Surfaces, e g.Polygons não existe lá."""
        g = self.g_i

        def por_colecao():
            achados = [p for p in g.Surfaces if nome_de(p) == nome or nome_de(p).startswith(nome + "_")]
            if not achados:
                raise ErroPlaxis(f"{nome}: nada em Surfaces")
            return achados

        def pelo_nome():
            achados = []
            while True:
                try:
                    achados.append(getattr(g, f"{nome}_{len(achados) + 1}"))
                except Exception:  # noqa: BLE001 - acabaram as faces
                    break
            if not achados:
                raise ErroPlaxis(f"{nome}_1: não existe")
            return achados
        return tentar(self.log, f"faces de {nome} no modo Mesh", por_colecao, pelo_nome)

    def _pedacos(self, nome):
        """Pedaços da área de um pilar no modo Mesh. Ela divide o pedaço com o radier, e Polygon_2_1 pode não existir; quem
        sabe os pedaços é o grupo Polygon_2 (visto pelo app de sapatas no PLAXIS real). Sem nada, devolve lista vazia."""
        def folhas(obj, nivel=0):
            try:
                itens = list(obj) if nivel < 3 else []
            except TypeError:                       # objeto simples: não é grupo
                itens = []
            return [f for it in itens for f in folhas(it, nivel + 1)] or [obj]
        try:
            achados = folhas(getattr(self.g_i, nome))
            for p in achados:
                valor(p.CoarsenessFactor)
        except Exception as e:  # noqa: BLE001 - quem chama avisa
            self.log.append(f"pedaços de {nome}: {e}"[:300])
            return []
        self.log.append(f"pedaços de {nome}: {', '.join(nome_de(p) for p in achados)}")
        return achados

    def refinar(self, der, refino, refino_pilares=None):
        """CoarsenessFactor da superfície do radier e das áreas dos pilares (sem fator informado, automático), conferido por leitura (um setattr sem erro pode não valer).

        Sem isto o PLAXIS já usa 0,5 nas faces com estrutura ou carga; por isso o fator é gravado sempre, também o 1."""
        self.nomes["refino"] = {}
        opcional(self.log, "faces no modo Mesh", lambda: self.nomes.update(faces_mesh=[nome_de(p) for p in self.g_i.Surfaces]))
        for r in der["radiers"]:
            nome, sem = self.nomes["radiers"][r["nome"]]["superficie"], []
            areas = {c["alvo"]: (c["area"], refino_area(min(math.dist(c["cantos"][0], c["cantos"][1]), math.dist(c["cantos"][1], c["cantos"][2])),
                                                        elemento_pedido(der["fator_malha"], der["dominio"]), refino, refino_pilares)) for c in self.nomes["cargas"] if c["radier"] == r["nome"] and c.get("area")}

            def gravar(p, fator):
                antes = float(valor(p.CoarsenessFactor))
                definir(self.log, p, "CoarsenessFactor", fator)
                depois = float(valor(p.CoarsenessFactor))
                if abs(depois - fator) > 1e-6:
                    raise ErroPlaxis(f"{nome_de(p)}: o fator ficou em {depois}, e não em {fator}")
                return {"face": nome_de(p), "antes": antes, "depois": depois}

            def aplicar():
                faces, dos_pilares = [], {}
                alvos = {nome_de(p): p for p in self._faces(nome)}
                for pilar, (area, fator) in areas.items():
                    pedacos = self._pedacos(area)
                    if not pedacos:
                        sem.append(pilar)
                    alvos.update({nome_de(p): p for p in pedacos})
                    dos_pilares.update({nome_de(p): fator for p in pedacos})
                recusadas = []
                for n, p in alvos.items():
                    face = None
                    if n in dos_pilares:
                        face = opcional(self.log, f"refino dos pilares em {n}", lambda p=p, f=dos_pilares[n]: gravar(p, f))
                        if face is None:
                            recusadas.append(n)
                    faces.append(face or gravar(p, refino))
                if recusadas:
                    self.avisos.append(f"radier {r['nome']}: o PLAXIS não aceitou o refino dos pilares em "
                                       f"{len(recusadas)} área(s); ali vale o refino do radier ({refino:g}).")
                return faces
            faces = opcional(self.log, f"refino da malha em {r['nome']}", aplicar)
            self.nomes["refino"][r["nome"]] = faces
            if faces and sem:
                self.avisos.append(f"radier {r['nome']}: não achei no modo Mesh a área dos pilares {', '.join(sem[:8])}"
                                   f"{'…' if len(sem) > 8 else ''}; confira o refino da malha ali.")
            if not faces:
                self.avisos.append(f"radier {r['nome']}: o refino {refino:g} não foi aplicado; vale o padrão do PLAXIS "
                                   "(0,5 sob estruturas). Confira a malha sob o radier.")

    def malhar(self, der):
        g = self.g_i
        tentar(self.log, "mesh", lambda: g.mesh(der["fator_malha"]), lambda: g.mesh("Coarseness", der["fator_malha"]))

    def marcar_curvas(self, pontos):
        if self.senha is None or not pontos:
            return
        self.etapa(f"{len(pontos)} ponto(s) de curva")

        def marcar():
            _, g_o = conectar(self.g_i.selectmeshpoints(), self.senha, self.host, "Output")
            for p in pontos:
                g_o.addcurvepoint("node", p["x"], p["y"], p["z"])
            g_o.update()
            return True
        try:
            if opcional(self.log, "pontos de curva", marcar):
                self.nomes["curva"] = pontos
        except ConexaoPerdida:          # quem caiu foi a janela de pontos; se for o Input, a próxima etapa acusa
            self.avisos.append("a janela de pontos de curva do PLAXIS fechou: a curva carga × recalque não vai sair.")

    def desativar_escavado(self, fase):
        """No modo Staged construction o volume vira um pedaço por camada, com nome Soil_1_Soil_2_1 (Soil_2 = volume)."""
        g, log = self.g_i, self.log
        for radier, solo in self.escavados:
            alvo = re.compile(rf"(^|_){re.escape(nome_de(solo))}(_|$)")

            def por_nome():
                pedacos = [s for s in g.Soils if alvo.search(nome_de(s))]
                if not pedacos:
                    raise ErroPlaxis(f"{nome_de(solo)}: nenhum pedaço em Soils")
                for s in pedacos:
                    g.deactivate(s, fase)
                self.nomes.setdefault("escavados", {})[radier] = [nome_de(s) for s in pedacos]
                return pedacos
            tentar(log, f"desativar o solo escavado de {radier}", por_nome, lambda: g.deactivate(solo, fase))

    def ativar_radiers(self, fase):
        for nome, o in self.obj.items():
            ativar(self.log, self.g_i, o["placa"], fase, f"radier {nome}")
            if o["interface"] is not None:
                def ativar_interface(o=o):
                    n = nome_de(o["interface"])
                    achados = [i for c in ("Interfaces", "NegativeInterfaces") for i in getattr(self.g_i, c, []) if nome_de(i) == n or nome_de(i).startswith(n + "_")]
                    if not achados:
                        raise ErroPlaxis(f"{n}: nada em Interfaces nem NegativeInterfaces")
                    for i in achados:
                        self.g_i.activate(i, fase)
                    return True
                tentar(self.log, f"activate interface {nome}",
                       lambda o=o: self.g_i.activate(o["interface"], fase), ativar_interface)

    def conferir_cargas(self, der, fase):
        """Acerta os pedaços em que cargas se sobrepõem e soma o que está ativo na fase. Se não fechar, levanta ErroPlaxis
        antes do cálculo.

        Visto no PLAXIS 3D 24.02: onde a área do pilar cruza a carga distribuída, as duas viram um objeto só,
        SurfaceLoad_1_SurfaceLoad_2_1, com o sigz da primeira; o valor do pilar se perde. Aqui cada pedaço recebe, na fase, a
        soma das cargas que lhe dão o nome."""
        g, por = self.g_i, {c["objeto"]: c for c in self.nomes["cargas"]}
        self.etapa("Conferindo as cargas ativas")

        def ler(obj, prop):
            v = getattr(obj, prop)[fase]            # PlxProxyIPDouble: float(v) direto dá TypeError no PLAXIS real
            try:
                return float(valor(v))
            except (TypeError, ValueError):
                return float(str(v))

        def gravar(obj, prop, x):
            """Grava na fase por uma das formas da API; só vale a que a releitura confirma."""
            def confirmado(fn):
                fn()
                if abs(ler(obj, prop) - x) > 1e-6 * abs(x):
                    raise ErroPlaxis(f"a releitura deu {ler(obj, prop):g}, e devia dar {x:g}")
            tentar(self.log, f"{nome_de(obj)}.{prop} na fase Carga = {x:g}",
                   lambda: confirmado(lambda: getattr(obj, prop).__setitem__(fase, x)),
                   lambda: confirmado(lambda: getattr(obj, prop).set(fase, x)),
                   lambda: confirmado(lambda: g.set(getattr(obj, prop), fase, x)))

        def ativa(obj):
            v = str(obj.Active[fase]).strip().lower()
            if v not in ("true", "false", "1", "0"):
                raise ErroPlaxis(f"{nome_de(obj)}: não entendi Active = {v}")
            return v in ("true", "1")

        def pedacos(colecao, prefixo):
            """[(nome, objeto, cargas que lhe dão o nome)] dos pedaços ativos."""
            out = []
            for o in getattr(g, colecao):
                if ativa(o):
                    nome = nome_de(o)
                    donos = [f"{prefixo}_{k}" for k in dict.fromkeys(re.findall(rf"{prefixo}_(\d+)(?=_|$)", nome))]
                    if not donos or any(d not in por for d in donos):
                        raise ErroPlaxis(f"carga ativa que o programa não reconhece: {nome}")
                    out.append((nome, o, [por[d] for d in donos]))
            return out

        def conferir():
            sup = [c for c in por.values() if c["tipo"] == "distribuida" or c.get("cantos")]
            pontuais = [c for c in por.values() if c not in sup]
            ativos, regioes = [], {}
            for nome, o, donos in pedacos("SurfaceLoads", "SurfaceLoad") if sup else []:
                q, antes = -sum(c["q"] for c in donos), ler(o, "sigz")
                if len(donos) > 1:
                    gravar(o, "sigz", q)
                depois = ler(o, "sigz")
                if abs(depois - q) > 1e-6 * abs(q):
                    raise ErroPlaxis(f"{nome}: sigz = {depois:g} kPa na fase, e devia ser {q:g}")
                ativos.append({"objeto": nome, "antes": antes, "depois": depois})
                regioes[frozenset(c["objeto"] for c in donos)] = -depois
            # região de cada carga: a do pilar é a × b; a da distribuída é o contorno menos as áreas dos pilares
            areas = {}
            for r in der["radiers"]:
                dist = [c["objeto"] for c in sup if c["radier"] == r["nome"] and c["tipo"] == "distribuida"]
                resto = r["area"]
                for c in sup:
                    if c["radier"] == r["nome"] and c.get("cantos"):
                        a = c["F"] / c["q"]
                        areas[frozenset(dist + [c["objeto"]])], resto = a, resto - a
                if dist and resto > 1e-6 * r["area"]:
                    areas[frozenset(dist)] = resto
            if set(regioes) != set(areas):
                dif = ["+".join(sorted(k)) for k in set(regioes) ^ set(areas)]
                raise ErroPlaxis(f"as cargas de superfície ativas não são as esperadas: {', '.join(sorted(dif))[:300]}")
            soma, vistos = sum(q * areas[k] for k, q in regioes.items()), []
            for nome, o, donos in pedacos("PointLoads", "PointLoad") if pontuais else []:
                fz = ler(o, "Fz")
                soma, vistos = soma - fz, vistos + donos
                ativos.append({"objeto": nome, "antes": fz, "depois": fz})
            if len(vistos) != len(pontuais):
                raise ErroPlaxis(f"há {len(vistos)} carga(s) pontual(is) ativa(s), e deviam ser {len(pontuais)}")
            return ativos, soma

        total = sum(c["F"] for c in der["cargas"])
        try:
            ativos, soma = conferir()
        except Exception as e:  # noqa: BLE001 - sem conferir as cargas não se calcula
            raise ErroPlaxis(f"não calculei, porque a conferência das cargas falhou: {e}") from e
        self.nomes["conferencia_cargas"] = {"esperado_kN": total, "ativo_kN": soma, "objetos": ativos}
        if abs(soma - total) > 1e-3 * total:
            raise ErroPlaxis(f"não calculei: as cargas ativas no PLAXIS somam {soma:.0f} kN, e o caso tem {total:.0f} kN")
        self.log.append(f"cargas ativas: {soma:.1f} de {total:.1f} kN")

    # ------------------------------------------------------------------ montagem completa
    def construir(self, caso, der):
        g, log = self.g_i, self.log
        self.projeto_e_solo(caso, der)
        g.gotostructures()
        self.criar_escavacoes(der)
        self.criar_radiers(der)
        self.estruturas_extra(caso, der)
        self.criar_cargas(der)

        self.etapa(f"Malha: fator {der['fator_malha']}")
        g.gotomesh()
        self.refinar(der, caso["modelo"]["refino"], caso["modelo"].get("refino_pilares"))
        self.malhar(der)
        pontos = [p for r in der["radiers"] for p in pontos_curva(r)]
        # o centro de cada radier entra primeiro, para não ficar fora do limite
        self.marcar_curvas(sorted(pontos, key=lambda p: p["ponto"] != "centro")[:MAX_PONTOS])
        if len(pontos) > MAX_PONTOS:
            self.avisos.append(f"curva só nos primeiros {MAX_PONTOS} pontos; os demais saem no mapa do radier.")

        g.gotostages()
        tentar(log, "Initial = K0 procedure",
               lambda: setattr(g.InitialPhase, "DeformCalcType", "K0 procedure"),
               lambda: g.InitialPhase.setproperties("DeformCalcType", "K0 procedure"))
        self.fases, ant = [], g.InitialPhase
        if self.escavados:
            ant = self.nova_fase("Escavação", ant)
            self.desativar_escavado(ant)
        ant = self.fases_extra(ant, caso, der)
        ant = self.nova_fase("Radier", ant)
        self.ativar_radiers(ant)
        f = self.nova_fase("Carga", ant)
        f.Deform.ResetDisplacementsToZero = True
        for c in self.cargas:
            ativar(log, g, c, f, "carga")
        self.conferir_cargas(der, f)
        n = int(caso["modelo"]["passos"])
        opcional(log, "passos mínimos", lambda: f.Deform.setproperties("UseDefaultIterationParams", False))
        opcional(log, f"MaxLoadFractionPerStep = 1/{n}", lambda: f.Deform.setproperties("MaxLoadFractionPerStep", 1.0 / n))
        opcional(log, "MaxStepsStored", lambda: f.setproperties("MaxStepsStored", max(2 * n, 100)))
        self.nomes["fases"] = [i for i, _ in self.fases]
        self.etapa("Fases: Initial (K0) -> " + " -> ".join(self.nomes["fases"]))
        return self.fases


CHAVES_RADIER = ("nome", "contorno", "z", "d", "area", "B", "centro", "E_kN_m2", "nu", "gamma", "gamma_placa", "peso_kN",
                 "peso_aplicado_kN", "carga_kN", "q_kPa", "pilares", "interface", "folga_interface", "escavar", "ligacao_estacas")


def rodar(s_i, g_i, caso, der, pasta, senha=None, calcular=True, eco=print, classe=RadierPlaxis3D):
    """Monta (e calcula) um caso; grava <id>.p3d e modelo_info.json na pasta. Devolve o info."""
    os.makedirs(pasta, exist_ok=True)
    proj = os.path.abspath(os.path.join(pasta, caso["id"] + ".p3d"))
    m = classe(s_i, g_i, senha=senha, eco=eco)
    info = {"tipo": "radier", "id": caso["id"], "projeto": proj, "inicio": time.strftime("%Y-%m-%d %H:%M:%S"), "ok": False,
            "calculado": False}
    try:
        m.construir(caso, der)
        tentar(m.log, "salvar", lambda: g_i.save(proj), lambda: s_i.save(proj))
        info["ok"] = True
        if calcular:
            info["ok"] = False
            info["fases_calc"], info["t_calc_s"] = m.calcular()
            info["calculado"] = True
            tentar(m.log, "salvar com resultados", lambda: g_i.save(proj), lambda: s_i.save(proj))
            ruins = [r for r in info["fases_calc"] if not r["ok"]]
            info["ok"] = not ruins
            if ruins:
                info["erro"] = f"fase {ruins[0]['fase']} sem sucesso (LogInfo {ruins[0]['LogInfo']})"
    except Exception as e:  # noqa: BLE001
        info["ok"] = False
        info["erro"] = f"{type(e).__name__}: {e}"[:3000]
    info["nomes"], info["avisos"], info["cargas"], info["log_api"] = m.nomes, m.avisos, der["cargas"], m.log
    info["radiers"] = [{k: r[k] for k in CHAVES_RADIER} for r in der["radiers"]]
    with open(os.path.join(pasta, "modelo_info.json"), "w", encoding="utf-8") as fh:
        json.dump(info, fh, ensure_ascii=False, indent=1, default=str)
    return info

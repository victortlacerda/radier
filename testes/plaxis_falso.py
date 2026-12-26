# -*- coding: utf-8 -*-
"""Completa o plxscripting falso de estaca/ com o que o radier usa. Aceita as grafias esperadas e inventa os números do
Output: testa o fluxo e as contas, não o PLAXIS."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from radier3d import ESTACAS  # noqa: E402

sys.path.insert(0, str(ESTACAS / "testes_plaxis3d" / "fakes"))
import plxscripting.easy as F  # noqa: E402
from estaca.plaxis3d import api  # noqa: E402
from radier3d.contas import distancia_borda  # noqa: E402

BIN = "C:\\Program Files\\Bentley\\"
IN3, OUT3, IN2 = BIN + "Plaxis3D\\Plaxis3DInput.exe", BIN + "Plaxis3D\\Plaxis3DOutput.exe", BIN + "Plaxis2D\\Plaxis2DXInput.exe"


def donos(porta):
    """Processo que atende em cada porta, no lugar da consulta ao Windows."""
    return [IN3] if porta == 10000 else [OUT3]


api.donos_da_porta = donos


class SoValue:
    """Como o PlxProxyIPDouble real: tem .value e str(), mas float() direto dá TypeError."""
    def __init__(self, v):
        self._v = v

    @property
    def value(self):
        return "?" if "value" in FALHAS else self._v

    def __str__(self):
        return str(self._v)


class PorFase:
    """Propriedade com um valor por fase: lê e grava como no plxscripting, obj.sigz[fase]."""
    def __init__(self, padrao, ignora=False):
        self.padrao, self.v, self.ignora = padrao, {}, ignora

    def __getitem__(self, fase):
        return SoValue(self.v.get(str(fase), self.padrao))

    def __setitem__(self, fase, x):
        F.LOG.append(("set por fase", str(fase), x))
        if "forma" in FALHAS:
            raise TypeError("forma recusada")
        self.set(fase, x)

    def set(self, fase, x):
        if not self.ignora:
            self.v[str(fase)] = x


class Face(F.Obj):
    def __setattr__(self, k, v):
        if k == "CoarsenessFactor" and not 0.03125 <= v <= 8:
            raise RuntimeError("CoarsenessFactor must be between 0.03125 and 8")       # como no PLAXIS 3D 24.02
        super().__setattr__(k, v)


FALHAS = set()       # "sigz" = gravar na fase não tem efeito; "forma" = só aceita .set(); "value" = .value não dá número; "some" e "ponto" = a carga não aparece


def carga_na_fase(nome, prop, x):
    o = F.Obj(nome)
    o._p.update({prop: PorFase(x, "sigz" in FALHAS), "Active": PorFase(False)})
    return o


class Entrada(F.Input):
    def __init__(self):
        super().__init__()
        self.Interfaces = F.Colecao("Interfaces")
        self.volumes, self.poligonos, self.area_da_carga = [], [], []

    def surface(self, *pts):
        p = super().surface(*pts)
        self.poligonos.append((p, pts))
        return p

    def surfload(self, sup):
        c = super().surfload(sup)
        self.area_da_carga.append((c, next(pts for p, pts in self.poligonos if p is sup)))
        return c

    def extrude(self, sup, dx, dy, dz):
        self._cmd("extrude", sup, dx, dy, dz)
        solo = self._novo("Soil")
        self.volumes.append(solo)
        return [self._novo("Volume"), solo]

    def delete(self, obj):
        self._cmd("delete", obj)
        self.poligonos = [p for p in self.poligonos if p[0] is not obj]

    def neginterface(self, sup):
        self._cmd("neginterface", sup)
        i = self._novo("NegativeInterface")
        self.Interfaces.append(i)
        return i

    def gotomesh(self):
        super().gotomesh()
        # como no PLAXIS 3D 24.02: a coleção é Surfaces (Polygons não existe) e o fator já começa em 0,5 nas estruturas
        self.Surfaces = F.Colecao("Surfaces")
        maes = {}
        for p, pts in self.poligonos:
            # superfície dentro de outra no mesmo plano: o pedaço fica com o nome da primeira, e só o grupo Polygon_N o conhece
            mae = next((m for m, q in self.poligonos if m in maes and q[0][2] == pts[0][2]
                        and all(distancia_borda(x, y, [v[:2] for v in q]) > -1e-6 for x, y, _ in pts)), p)
            maes.setdefault(mae, []) if mae is p else None
            f = Face(f"{mae}_{len(maes[mae]) + 1}", CoarsenessFactor=F.Valor(0.5))
            maes[mae].append(f)
            self.Surfaces.append(f)
            self.objs[str(f)] = f
            self.objs[str(p)] = F.Colecao(str(p))
            self.objs[str(p)].append(f)
        self.Surfaces.append(F.Obj("Polygon_99_1", CoarsenessFactor=F.Valor(1.0)))

    def gotostages(self):
        super().gotostages()
        # o volume escavado vira um pedaço por camada; o resto do solo tem outro nome
        for v in self.volumes:
            self.Soils += [F.Obj(f"Soil_1_{v}_1"), F.Obj(f"Soil_3_{v}_1")]
        self.Soils += [F.Obj("Soil_1_1"), F.Obj("Soil_20_1")]
        # como no PLAXIS 3D 24.02: onde duas cargas se sobrepõem há um objeto só, com o nome das duas e o sigz da primeira
        cheias, grupos = [], {}
        self.SurfaceLoads, self.PointLoads, pontuais = F.Colecao("SurfaceLoads"), F.Colecao("PointLoads"), self.PointLoads
        for c, pts in self.area_da_carga:
            mae = next((m for m, q in cheias if q[0][2] == pts[0][2]
                        and all(distancia_borda(x, y, [v[:2] for v in q]) > -1e-6 for x, y, _ in pts)), None)
            if mae is None:
                cheias.append((c, pts))
            if mae is not None and "some" in FALHAS:
                grupos[str(c)] = F.Colecao(str(c))      # o activate passa, mas não há pedaço
                continue
            o = carga_na_fase(f"{c}_1" if mae is None else f"{mae}_{c}_1", "sigz", float((mae or c).sigz))
            self.SurfaceLoads.append(o)
            for k in {str(c), str(mae or c)}:
                grupos.setdefault(k, F.Colecao(k)).append(o)
        for i, c in enumerate(pontuais):
            if i == 0 and "ponto" in FALHAS:
                grupos[str(c)] = F.Colecao(str(c))
                continue
            o = carga_na_fase(f"{c}_1", "Fz", float(c.Fz))
            self.PointLoads.append(o)
            grupos.setdefault(str(c), F.Colecao(str(c))).append(o)
        self.objs.update(grupos)

    def activate(self, obj, fase):
        if "activate" in F.RECUSAR and not str(obj).endswith("_x"):
            raise RuntimeError("recusado")
        if "Load" in str(getattr(obj, "Name", obj)):
            if isinstance(obj, F.Obj) and "Active" not in obj._p:
                raise RuntimeError("objeto do modo Structures")      # no real só vale buscado de novo em g_i
            for o in obj if isinstance(obj, list) else [obj]:
                o.Active.set(fase, True)
        super().activate(obj, fase)

    def deactivate(self, obj, fase):
        self._cmd("deactivate", obj, fase)


def bacia(x, y):
    """Recalque inventado (m): 30 mm em (0, 0), crescendo 1 mm por metro em x."""
    return 0.030 + 0.001 * x


class Saida(F.Output):
    def __init__(self, entrada):
        super().__init__(entrada)
        # o real acrescenta o nome interno, e aqui há uma fase depois da Carga, para pegar busca que só usa a última
        self.Phases = [F.Phase(n) for n in ("Initial phase [InitialPhase]", "Radier [Phase_1]", "Carga [Phase_2]", "Outra [Phase_3]")]
        for i, f in enumerate(self.Phases):
            f._p["Steps"] = F.Valor([F.Obj(f"Step_{k}", Reached=F.Obj("Reached", SumMstage=F.Valor(k / 20 if i == 2 else 0.0)))
                                     for k in range(1, 21)])
        self.ResultTypes._p["Plate"] = F.Tipos("Plate", ["X", "Y", "Z", "Uz", "M11", "M22", "M12", "Q13", "Q23"])
        self.ResultTypes._p["Interface"] = F.Tipos("Interface", ["X", "Y", "Z", "InterfaceEffectiveNormalStress", "InterfaceTotalNormalStress", "Area"])

    def getresults(self, alvo, tipo, loc):
        grupo, nome = str(tipo).split(".")
        if grupo == "EmbeddedBeam":
            return super().getresults(alvo, tipo, loc)
        nos = []
        for _, pts in self.e.poligonos:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            n = 12
            nos += [(min(xs) + (max(xs) - min(xs)) * i / n, min(ys) + (max(ys) - min(ys)) * j / n, pts[0][2])
                    for i in range(n + 1) for j in range(n + 1)]
        nos += nos[:5]                                   # nós repetidos, como em elementos vizinhos
        nos.append((nos[0][0], nos[0][1], -99.0))        # outra placa, em outra cota
        f = {"X": lambda x, y, z: x, "Y": lambda x, y, z: y, "Z": lambda x, y, z: z, "Uz": lambda x, y, z: -bacia(x, y),
             "M11": lambda x, y, z: 100 - 20 * x, "M22": lambda x, y, z: 50 - 10 * y,
             "InterfaceEffectiveNormalStress": lambda x, y, z: -40 - x}
        return [f.get(nome, lambda x, y, z: 0.0)(*p) for p in nos]


def ligar():
    F.ENTRADA, F.Output = Entrada(), Saida
    F.LOG.clear()
    return F

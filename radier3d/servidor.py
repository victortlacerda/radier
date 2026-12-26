# -*- coding: utf-8 -*-
"""App local do radier: o mesmo servidor de estaca.plaxis3d (só 127.0.0.1, chave por abertura, senha só na memória), com as
contas, o modelo e a leitura de resultados do radier. Porta própria, para os dois apps poderem ficar abertos."""
from __future__ import annotations

import contextlib
import json
import os
import threading
import time
import traceback
import urllib.request
import webbrowser

from estaca.plaxis3d import api
from estaca.plaxis3d import servidor as S

from . import RAIZ, achar_paginas, contas
from .contas import AVISO_CONTATO          # direto: o radier estaqueado troca o `contas` deste módulo
from .conexao import conectar
from .extrair import ExtratorRadier
from .modelo import rodar

PORTA = 8790
APP = "radier-plaxis3d"
MODELADOR = "radier"     # a página mostra só o que este modelador calcula; o radier estaqueado troca este valor


def preparar(contrato):
    caso, av = contas.de_contrato(contrato)
    der = contas.derivados(caso)
    return caso, der, av + der["avisos"]


def executar(s_i, g_i, caso, der, pasta, senha, calcular, eco):
    """Monta, calcula e lê. Devolve o dicionário que a tela mostra. Também usado pelo programa de terminal."""
    res = {"tipo": "radier", "id": caso["id"], "calculado": calcular, "data": time.strftime("%d/%m/%Y %H:%M"),
           "radiers": [{k: r[k] for k in ("nome", "contorno", "pilares", "z", "d", "area", "interface")} for r in der["radiers"]]}
    info = rodar(s_i, g_i, caso, der, pasta, senha=senha, calcular=calcular, eco=eco)
    av = list(info["avisos"])
    res.update(projeto=info["projeto"], ok=info["ok"], erro=info.get("erro"), fases=info.get("fases_calc"))
    ignorados = [x for x in info["log_api"] if x.startswith("[ignorado]")]
    if ignorados:
        av.append(f"{len(ignorados)} comando(s) opcional(is) recusados pelo PLAXIS; detalhes em modelo_info.json.")
    fases = info.get("fases_calc") or []
    # se só a fase Carga falhou, há curva até o ponto em que parou; se falhou antes, não há o que ler
    if fases and all(f["ok"] for f in fases[:-1]):
        eco(">>> Lendo os resultados no Output")
        ex = ExtratorRadier(g_i, senha, info, eco=eco)
        try:
            res["arquivos"] = [os.path.basename(a) for a in ex.extrair(pasta).values()]
            res.update(ex.dados)
            falta = ex.aviso_incompleto()
            if falta:
                falta += ". Rode de novo; detalhes em extracao_log.json"
        except Exception as e:  # noqa: BLE001
            falta = f"o PLAXIS calculou, mas a leitura dos resultados falhou: {e}"
        res["incompleto"] = bool(falta)
        if falta:           # sem isto, um resultado pela metade sairia como OK
            res["ok"], res["erro"] = False, "; ".join(x for x in (res["erro"], falta) if x)
    if any((res.get("contato") or {}).values()):
        av.append(AVISO_CONTATO[0].upper() + AVISO_CONTATO[1:])
    res["avisos"] = av
    return res


def gravar_resultado(pasta, res):
    os.makedirs(pasta, exist_ok=True)
    with open(os.path.join(pasta, "resultado.json"), "w", encoding="utf-8") as fh:
        json.dump(S.limpo(res), fh, ensure_ascii=False, default=str)


class Trabalho(S.Trabalho):
    def _rodar(self, caso, der, avisos, porta, senha, calcular):
        pasta = S.RESULTADOS / caso["id"]
        res = {"tipo": "radier", "id": caso["id"], "ok": False, "calculado": calcular, "avisos": [], "erro": None}
        try:
            api.garantir_plxscripting(self.plaxis_python)
            try:
                s_i, g_i = conectar(porta, senha)
            except api.ErroPlaxis:
                raise
            except Exception as e:  # noqa: BLE001
                raise api.ErroPlaxis(f"não conectei ao PLAXIS 3D na porta {porta}. Confira se o Input está aberto com o "
                                     f"servidor de scripts ativo e se a senha é a do 3D ({type(e).__name__}).") from None
            self.senha = senha
            S.E.salvar(caso, str(pasta / "caso.json"))
            res = executar(s_i, g_i, caso, der, str(pasta), senha, calcular, self.dizer)
        except Exception as e:  # noqa: BLE001
            res["ok"], res["erro"] = False, str(e) or type(e).__name__
            if not isinstance(e, api.ErroPlaxis):
                self.dizer(traceback.format_exc()[-1500:])
        res["avisos"] = list(avisos) + res["avisos"]
        if pasta.exists():
            gravar_resultado(str(pasta), res)
        self.dizer("Concluído." if res["ok"] else f"Terminou com erro: {res['erro']}")
        with self.lock:
            self.erro, self.fim, self.rodando = res["erro"], time.time(), False
            self.etapa = "Concluído" if res["ok"] else "Erro"


def arquivo_senha():
    """windows/senha_plaxis3d.txt da pasta deste programa (S.RAIZ), se existir."""
    p = S.RAIZ / "windows" / "senha_plaxis3d.txt"
    return (p.read_text(encoding="utf-8").strip() or None) if p.is_file() else None


def criar_handler(trabalho, chave, porta):
    if S.PAGINA is None:
        raise SystemExit("Não achei locacao-fundacoes/index.html com a aba Radier nesta pasta nem ao lado dela.")
    base = _handler_comum(trabalho, chave, porta)

    class H(base):
        def do_GET(self):
            if self.path == "/api/ping" and self.headers.get("Host") in (f"127.0.0.1:{porta}", f"localhost:{porta}"):
                return self._json({"app": APP})
            return super().do_GET()

        def _enviar(self, dados, tipo, codigo=200):
            if tipo.startswith("text/html"):       # diz à página qual modelador está atrás dela
                dados = dados.replace(b"<head>", f'<head>\n<script>window.__MODELADOR__ = "{MODELADOR}";</script>'.encode(), 1)
            return super()._enviar(dados, tipo, codigo)

        def _comando(self, rota, d):
            if rota == "/api/conferir":
                caso, der, av = preparar(d.get("contrato") or {})
                return self._json({"resumo": contas.resumo(caso, der), "avisos": av})
            return super()._comando(rota, d)
    return H


# O servidor comum lê estes nomes do próprio módulo; neste processo eles passam a ser os do radier.
_handler_comum = S.criar_handler
S.RAIZ, S.RESULTADOS = RAIZ, RAIZ / "resultados"
S.PAGINA = next(iter(achar_paginas()), None)
S.preparar, S.Trabalho, S.criar_handler, S.arquivo_senha = preparar, Trabalho, criar_handler, arquivo_senha


def servir(porta=PORTA, abrir=True, plaxis_python=None):
    with contextlib.suppress(Exception):
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/ping", timeout=1) as r:
            if json.load(r).get("app") == APP:
                print("O app já está aberto em outra janela; abrindo o navegador nele.")
                if abrir:
                    webbrowser.open(f"http://127.0.0.1:{porta}/")
                return
    srv, porta, _ = S.criar(porta, plaxis_python)
    url = f"http://127.0.0.1:{porta}/"
    print(f"App de radier em {url}\nDeixe esta janela aberta enquanto usar o app. Para sair, feche a janela.")
    if abrir:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    with contextlib.suppress(KeyboardInterrupt):
        srv.serve_forever()

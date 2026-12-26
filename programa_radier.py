# -*- coding: utf-8 -*-
"""PLAXIS 3D - radier: monta, calcula e lê os resultados a partir de um arquivo, sem abrir o app.

    python programa_radier.py caso.json            JSON do app de locação ou caso.json de uma rodada anterior
Opções: --so-conferir (não abre o PLAXIS), --so-montar (não calcula), --porta 10000, --senha X (ou arquivo .txt),
        --plaxis-python <site-packages do Python do PLAXIS>
Resultados em resultados/<id>/. Cada rodada ganha uma pasta própria.
"""
import argparse
import os
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from radier3d import contas, saida_utf8, servidor  # noqa: E402
from radier3d.conexao import conectar  # noqa: E402
from estaca.plaxis3d import api, entrada as E, servidor as S  # noqa: E402


def senha_do_radier(arg):
    """Argumento, variável PLAXIS_PASSWORD, windows/senha_plaxis3d.txt desta pasta; depois a regra comum."""
    p = AQUI / "windows" / "senha_plaxis3d.txt"
    if not arg and not os.environ.get("PLAXIS_PASSWORD") and p.exists():
        return p.read_text(encoding="utf-8").strip()
    return api.ler_senha(arg)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("caso")
    ap.add_argument("--so-conferir", action="store_true")
    ap.add_argument("--so-montar", action="store_true")
    ap.add_argument("--porta", type=int, default=10000)
    ap.add_argument("--senha")
    ap.add_argument("--plaxis-python")
    a = ap.parse_args(argv)
    saida_utf8()
    try:
        caso, av = contas.ler(a.caso)
        der = contas.derivados(caso)
    except (OSError, ValueError) as e:            # inclui JSON inválido, ContratoInvalido e ErroEntrada
        print("ERRO nos dados: " + str(e))
        return 2
    for x in av:
        print("(aviso) " + x)
    print(contas.resumo(caso, der))
    if a.so_conferir:
        return 0
    try:
        api.garantir_plxscripting(a.plaxis_python)
        senha = senha_do_radier(a.senha)
        print(f"Conectando ao PLAXIS 3D Input (localhost:{a.porta})...")
        s_i, g_i = conectar(a.porta, senha)
    except Exception as e:  # noqa: BLE001
        print(f"\nNão conectei ao PLAXIS 3D: {e}")
        print("Confira: Input aberto, servidor de scripts ativo na porta, senha do 3D e o caminho do plxscripting.")
        return 3
    caso["id"] = S.pasta_livre(caso["id"])
    pasta = S.RESULTADOS / caso["id"]
    E.salvar(caso, str(pasta / "caso.json"))
    res = servidor.executar(s_i, g_i, caso, der, str(pasta), senha, not a.so_montar, print)
    servidor.gravar_resultado(str(pasta), dict(res, avisos=av + der["avisos"] + res["avisos"]))
    print("\n" + ("OK" if res["ok"] else ("INCOMPLETO" if res.get("incompleto") else "FALHOU") + f": {res['erro']}") + f"\nProjeto: {res['projeto']}")
    for x in res["avisos"]:
        print("(aviso) " + x)
    for r in res.get("resumo") or []:
        if "recalque_max_mm" in r:
            print(f"{r['radier']}: recalque máximo {E.br(r['recalque_max_mm'])} mm, médio {E.br(r['recalque_medio_mm'])} mm, "
                  f"diferencial {E.br(r['diferencial_mm'])} mm")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

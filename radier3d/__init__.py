# -*- coding: utf-8 -*-
"""Radier (placa sobre o solo, sem estacas) no PLAXIS 3D.

O código comum (solo, conexão, servidor local) é o pacote estacas3d, que não fica copiado aqui. Ele é procurado ao lado
desta pasta: ../estacas (no computador) ou ../plaxis3d-automacao/estacas (repositórios clonados lado a lado).
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
_LUGARES = (RAIZ.parent / "estacas", RAIZ.parent / "plaxis3d-automacao" / "estacas")
ESTACAS = next((p for p in _LUGARES if (p / "estacas3d" / "modelo.py").is_file()), None)

if ESTACAS is None:
    raise SystemExit("Falta o código comum estacas3d. Deixe esta pasta ao lado da pasta estacas ou do repositório "
                     "plaxis3d-automacao. Procurei em: " + "; ".join(map(str, _LUGARES)))
if str(ESTACAS) not in sys.path:
    sys.path.append(str(ESTACAS))


def achar_paginas():
    """index.html do app de locação que já tem a aba Radier, na ordem de procura."""
    lugares = (RAIZ, RAIZ.parent, RAIZ.parent / "plaxis3d-automacao", ESTACAS)
    paginas = [p / "locacao-fundacoes" / "index.html" for p in lugares]
    return tuple(p for p in paginas if p.is_file() and 'id="p-rad"' in p.read_text(encoding="utf-8"))

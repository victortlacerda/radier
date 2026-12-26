# -*- coding: utf-8 -*-
"""Radier (placa sobre o solo, sem estacas) no PLAXIS 3D.

O código comum (solo, conexão, servidor local) é o pacote estaca.plaxis3d, que não fica copiado aqui. Ele vem da pasta
estaca, ao lado desta: C:\\Users\\User\\estaca no computador, ou o repositório victortlacerda/estaca clonado ao lado.
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ESTACAS = RAIZ.parent / "estaca"

if not (ESTACAS / "estaca" / "plaxis3d" / "modelo.py").is_file():
    raise SystemExit(f"Falta o código comum estaca.plaxis3d. Deixe esta pasta ao lado da pasta estaca. Procurei em: {ESTACAS}")
if str(ESTACAS) not in sys.path:
    sys.path.append(str(ESTACAS))


def saida_utf8():
    """Com a saída em arquivo ou em outro programa, o Windows usa cp1252, que não tem γ nem φ."""
    for saida in (sys.stdout, sys.stderr):
        if saida is not None and hasattr(saida, "reconfigure") and not saida.isatty():
            saida.reconfigure(encoding="utf-8")


def achar_paginas():
    """index.html do app de locação que já tem a aba Radier, na ordem de procura."""
    lugares = (RAIZ, RAIZ.parent, RAIZ.parent / "plaxis3d-automacao")
    paginas = [p / "locacao-fundacoes" / "index.html" for p in lugares]
    return tuple(p for p in paginas if p.is_file() and 'id="p-rad"' in p.read_text(encoding="utf-8"))

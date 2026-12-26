# -*- coding: utf-8 -*-
"""Única porta de entrada para o servidor de scripts: só fala com o PLAXIS 3D.

O PLAXIS 2D usa a mesma porta padrão, e o new() do começo da rodada fecharia o projeto aberto nele. A conferência do
processo dono da porta é da api comum; com uma pasta estaca antiga, sem ela, o radier não conecta. O mesmo vale para uma pasta
estaca sem ConexaoPerdida (antes de 4b0cd58): sem ela, uma queda do Output na leitura passaria por resultado completo."""
from estaca.plaxis3d import api


def conectar(porta, senha, host="localhost", papel="Input"):
    if not hasattr(api, "exigir_plaxis3d"):
        raise api.ErroPlaxis("a pasta estaca ao lado desta é antiga e não confere se quem atende na porta é o PLAXIS 3D. "
                             "Atualize a pasta estaca. Nada foi enviado ao PLAXIS.")
    if not hasattr(api, "ConexaoPerdida"):
        raise api.ErroPlaxis("a pasta estaca ao lado desta é antiga e não percebe quando o PLAXIS para de responder na leitura. "
                             "Atualize a pasta estaca. Nada foi enviado ao PLAXIS.")
    return api.conectar(porta, senha, host, papel)

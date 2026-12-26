# -*- coding: utf-8 -*-
"""Única porta de entrada para o servidor de scripts: só fala com o PLAXIS 3D.

O PLAXIS 2D usa a mesma porta padrão, e o new() do começo da rodada fecharia o projeto aberto nele. A conferência do
processo dono da porta é da api comum; com uma pasta estaca antiga, sem ela, o radier não conecta."""
from estaca.plaxis3d import api


def conectar(porta, senha, host="localhost", papel="Input"):
    if not hasattr(api, "exigir_plaxis3d"):
        raise api.ErroPlaxis("a pasta estaca ao lado desta é antiga e não confere se quem atende na porta é o PLAXIS 3D. "
                             "Atualize a pasta estaca. Nada foi enviado ao PLAXIS.")
    return api.conectar(porta, senha, host, papel)

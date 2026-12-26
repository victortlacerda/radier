# Radier no PLAXIS 3D · em desenvolvimento

Monta, calcula e lê o resultado de **radiers sem estacas** no PLAXIS 3D 2024.2 por Python, a partir do app de locação.
**Rodou uma vez no PLAXIS real** (24.02.00.1144, 26/12/2026): o exemplo retangular montou, calculou e foi lido até o fim.
O refino e a escolha da fase foram corrigidos depois disso e só passaram em PLAXIS simulado.

## Pastas

O código comum (solo, conexão, servidor local) é o `estaca.plaxis3d`, e a página do app fica em `locacao-fundacoes/`. Nenhum dos
dois é copiado para cá; deixe as pastas lado a lado:

- no computador: `C:\Users\User\radier` ao lado de `C:\Users\User\estaca`;
- pelo GitHub: `radier` (ramo `feat/radier`) ao lado de `estaca` (ramo `feat/plaxis3d`) e de `plaxis3d-automacao` (ramo
  `feat/radier`), que tem a página.

A tela deste app só tem radier e pilares. Um arquivo com sapatas ou estacas abre sem elas, e as conferências dizem o que
ficou de fora; o arquivo original não muda. Estacas têm programa próprio na pasta `estaca`.

## Como usar

1. Dois cliques em **`APP_RADIER.bat`**. O app abre em `http://127.0.0.1:8790`; deixe a janela preta aberta.
2. Na aba **Radier**, crie o contorno: retângulo, clique dos vértices na planta (tecla R) ou DXF com a camada marcada
   como *Radiers*. Ponha os pilares colando do Excel (nome, x, y, N), por clique (tecla P) ou pela camada *Pilares*.
3. Preencha a aba **Solo**. Sem solo, o programa não calcula. O modelo constitutivo é escolhido por camada.
4. Na aba **PLAXIS 3D**, informe a senha do servidor de scripts e clique em **Rodar no PLAXIS 3D**. O projeto que estiver
   aberto no PLAXIS é fechado; o app pede confirmação antes.

O programa só se conecta se quem atende na porta for o PLAXIS 3D (confere o processo no Windows). O PLAXIS 2D usa a mesma
porta padrão, 10000: com os dois abertos, dê outra porta ao 3D em *Expert > Configure remote scripting server*.

Sem o app: arraste o JSON sobre `windows\CONFERIR_CASO_JSON.bat` (só o resumo) ou `windows\RODAR_CASO_JSON.bat`.

## O que o modelo faz

| Parte | Como | Origem |
|---|---|---|
| Solo, contorno, NA, K0 | classe comum de `estaca.plaxis3d` | [real] com 2 camadas em Mohr-Coulomb |
| Radier | uma placa elástica isotrópica por contorno, na cota da **base** (contato com o solo) | retângulo [real]; polígono qualquer [não testado] |
| Módulo | informado, ou Ecs da NBR 6118:2014, 8.2.8, pelo fck | cálculo |
| Peso próprio | γ·d. Na parte enterrada sem escavação, desconta o solo no lugar do concreto | cálculo |
| Cargas | distribuída na área toda (`surfload`) e pilares como carga pontual (`pointload`, Fz) | [real] |
| Escavação (opcional) | `extrude` do terreno até a base e `deactivate` do solo do volume | [tutorial] |
| Interface (opcional) | `neginterface` sob a placa | [não testado] |
| Malha | preset geral e `CoarsenessFactor` nas faces do radier, conferido por leitura (`nomes.refino` em `modelo_info.json`) | preset [real]; refino [não testado] |
| Fases | Initial (K0), Escavação (se houver), **Radier** (placa e peso), **Carga** (zera os deslocamentos) | [real], sem a escavação |
| Resultados | curva carga × recalque no centro, vértices e pilares; mapa de recalque, M11, M22, M12, Q13 e Q23 nos nós | [real] |

[tutorial] = PLAXIS 3D Tutorial 1, *Foundation in overconsolidated clay*, log de comandos do Caso C. [real] = rodou por
este programa no PLAXIS 3D 24.02.

Domínio automático: folga lateral de 1,5·B e fundo a 2·B abaixo da base (mínimo de 5 m), com B = menor largura do radier.
É da ordem do tutorial (18 × 18 m em 75 × 75 × 40 m). Confira a sensibilidade antes de usar em projeto.

## Resultados

Em `resultados\<caso>\`: o `.p3d`, `radier_curva.csv`, `radier_placa.csv`, `radier_contato.csv` (se houver interface),
`radier_resumo.csv`, um mapa de recalque em PNG por radier (se o matplotlib estiver instalado), `modelo_info.json` (cada
comando e a grafia que funcionou) e `extracao_log.json`.

- **Recalque:** só o da fase Carga; o do peso próprio fica na fase Radier.
- **k_v:** pressão média da carga ÷ recalque médio na área. É um resultado do modelo, não uma propriedade do solo.
- **Distorção:** maior recalque diferencial entre dois pilares ÷ distância entre eles.
- **Momentos:** eixos locais e sinal do PLAXIS. Sob carga pontual, o pico depende da malha.

## Refino da malha

O PLAXIS já usa fator 0,5 nas faces com estrutura ou carga, sem ninguém pedir: na rodada real o elemento foi de 1,91 m sob o
radier e 3,82 m no resto. O campo **Refino** substitui esse valor: 1 deixa a face igual ao resto, 0,5 repete o padrão do
PLAXIS e menos de 0,5 refina mais. Os pontos dos pilares continuam com o 0,5 do PLAXIS.

## Próximas rodadas reais

1. `exemplos/radier_exemplo_refino_025_plaxis3d.json`. Compare com o exemplo comum (recalque máximo 12,46 mm, 315 nós na
   placa): a malha tem de ficar mais fina. Com refino 0,5 a malha não deve mudar.
2. O exemplo com a escavação marcada. Confirma o `extrude` e o nome dos pedaços de solo desativados.
3. O exemplo com a interface marcada. Confirme no Output que ela ficou **embaixo** da placa.

## Limitações

Carga só vertical, sem momento nem força horizontal nos pilares; espessura constante por radier; escavação vertical sem
contenção e sem rebaixar a água; sem adensamento no tempo; sem verificação estrutural do concreto.

## Uso pelo radier estaqueado

`radier3d.modelo.RadierPlaxis3D` tem dois métodos para sobrescrever: `estruturas_extra(caso, der)`, no modo Structures, e
`fases_extra(anterior, caso, der)`, que roda antes da fase Radier. `rodar(..., classe=SuaClasse)` faz o resto.

## Testes (sem PLAXIS)

`windows\TESTES_SEM_PLAXIS.bat` ou `python testes/teste_radier.py`. A parte da tela só roda com o Playwright instalado.
Os campos do JSON estão em `locacao-fundacoes/CONTRATO.md`, no `plaxis3d-automacao`.

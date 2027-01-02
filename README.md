# Radier no PLAXIS 3D · em desenvolvimento

Monta, calcula e lê o resultado de **radiers sem estacas** no PLAXIS 3D 2024.2 por Python, a partir do app de locação.
**Rodou no PLAXIS real** (24.02.00.1144, 26/12/2026): o exemplo retangular, com refino 0,5 e 0,25, montou, calculou e foi
lido até o fim.

Pilares com seção também rodaram no PLAXIS real, nas versões be73dc0, 83d7ba8 e 2704999. A versão fc06a43 perdia a carga dos pilares quando havia
também distribuída (entraram 2.160 dos 8.560 kN, sem aviso). Resultados com `INVALIDO.txt` na pasta vêm dela.

## Pastas

O código comum (solo, conexão, servidor local) é o `estaca.plaxis3d`, e a página do app fica em `locacao-fundacoes/`. Nenhum dos
dois é copiado para cá; deixe as pastas lado a lado:

- no computador: `C:\Users\User\radier` ao lado de `C:\Users\User\estaca`;
- pelo GitHub: `radier` ao lado de `estaca` e de `plaxis3d-automacao`, que tem a página (os três no ramo `main`).

A tela deste app só tem radier e pilares. Um arquivo com sapatas ou estacas abre sem elas, e as conferências dizem o que
ficou de fora; o arquivo original não muda. Estacas têm programa próprio na pasta `estaca`.

## Como usar

1. Dois cliques em **`APP_RADIER.bat`**. O app abre em `http://127.0.0.1:8790`; deixe a janela preta aberta.
2. Na aba **Radier**, crie o contorno: retângulo, clique dos vértices na planta (tecla R) ou DXF com a camada marcada
   como *Radiers*. Ponha os pilares colando do Excel (nome, x, y, N e, de
   preferência, os lados a e b da seção), por clique (tecla P) ou pela camada *Pilares*.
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
| Radier | uma placa elástica isotrópica por contorno, na cota da **base** (contato com o solo) | retângulo e L [real] |
| Módulo | informado, ou Ecs da NBR 6118:2014, 8.2.8, pelo fck | cálculo |
| Peso próprio | γ·d. Na parte enterrada sem escavação, desconta o solo no lugar do concreto | cálculo |
| Carga distribuída | na área toda (`surfload`) | [real] |
| Pilar com seção a × b | superfície própria na cota da placa, com N ÷ (a·b) (`surfload`), como no app de sapatas | [real], junto com a distribuída |
| Conferência das cargas | antes de calcular, soma as cargas ativas na fase Carga e para se não fechar com o caso | [real] |
| Pilar sem seção | carga pontual (`pointload`, Fz); **os picos de momento e cortante não servem para dimensionar** | [real] |
| Escavação (opcional) | `extrude` do terreno até a base e `deactivate` do solo do volume | [real] |
| Interface (opcional) | `neginterface` sob a placa | [real]; **a pressão lida não serve como contato** (veja abaixo) |
| Malha | preset geral e `CoarsenessFactor` nas faces do radier, conferido por leitura (`nomes.refino` em `modelo_info.json`) | [real]; também nas áreas dos pilares |
| Fases | Initial (K0), Escavação (se houver), **Radier** (placa e peso), **Carga** (zera os deslocamentos) | [real] |
| Resultados | curva carga × recalque no centro, vértices e pilares; mapa de recalque, M11, M22, M12, Q13 e Q23 nos nós | [real] |

[tutorial] = PLAXIS 3D Tutorial 1, *Foundation in overconsolidated clay*, log de comandos do Caso C. [real] = rodou por
este programa no PLAXIS 3D 24.02.

Domínio automático: folga lateral de 1,5·B e fundo a 2·B abaixo da base (mínimo de 5 m), com B = menor largura do radier. Campo de
domínio em "auto" na tela é calculado aqui; só vale o que foi preenchido. [real] em 02/01/2027: `radier_exemplo_pequeno`, 13 × 12 × 6 m e 5,30 mm, igual na tela e na linha de comando.
É da ordem do tutorial (18 × 18 m em 75 × 75 × 40 m). Confira a sensibilidade antes de usar em projeto.

## Resultados

Em `resultados\<caso>\`: o `.p3d`, `radier_curva.csv`, `radier_placa.csv`, `radier_contato.csv` (se houver interface),
`radier_resumo.csv`, um mapa de recalque em PNG por radier (se o matplotlib estiver instalado), `modelo_info.json` (cada
comando e a grafia que funcionou) e `extracao_log.json`.

- **Recalque:** só o da fase Carga; o do peso próprio fica na fase Radier.
- **k_v:** pressão média da carga ÷ recalque médio na área. É um resultado do modelo, não uma propriedade do solo.
- **Distorção:** maior recalque diferencial entre dois pilares ÷ distância entre eles.
- **Momentos e cortantes:** eixos locais e sinal do PLAXIS. Máximo e mínimo vêm de todos os nós, inclusive sob os pilares.

Se o Output parar de responder durante a leitura, o programa o abre de novo uma vez. Se cair outra vez, ou se faltar curva, mapa ou
pressão de contato, o resultado sai como **INCOMPLETO** (saída 1 no terminal), com o que já foi lido. Antes saía "OK". Precisa da
pasta `estaca` com o commit 4b0cd58 ou mais novo; com uma antiga, o radier não conecta. [PLAXIS simulado]

Camada com "exemplo" no nome gera o aviso **SOLO DE EXEMPLO** na conferência, no terminal e no resultado. O programa só olha o nome:
trocar o nome sem trocar os parâmetros apaga o aviso. [real], pela tela, em 02/01/2027.

## Picos sob os pilares

No exemplo com carga pontual, no PLAXIS real, passar o refino de 0,5 para 0,25 mudou pouco o recalque e muito os picos:

| | refino 0,5 | refino 0,25 |
|---|---|---|
| nós na placa | 315 | 1249 |
| recalque máximo (mm) | 12,46 | 12,64 |
| M11 mínimo (kNm/m) | −428 | −543 |
| M22 mínimo (kNm/m) | −310 | −435 |
| Q13 máximo (kN/m) | 356 | 841 |
| Q23 máximo (kN/m) | 303 | 816 |

É o que a teoria de placas prevê para carga pontual: perto dela o momento cresce com o logaritmo da distância e o cortante
com o inverso. Com o elemento pela metade, o momento sob 1400 kN sobe P·(1+ν)/(4π)·ln 2 ≈ 93 kNm/m (o modelo deu 115 e 125),
e o cortante dobraria (o modelo deu 2,4 e 2,7 vezes). Refinar mais não resolve.

Com a seção informada, a carga se distribui em a × b. Cinco malhas no PLAXIS real, com pilares de 0,40 × 0,40 m (refino no
radier / refino sob os pilares; valores dos seis pilares juntos). A última usa malha geral *very fine* (fator 0,025); as outras, *medium*:

| | 0,5 / 0,5 | 0,25 / 0,25 | 0,25 / 0,05 | 0,25 / 0,035 | 0,5 / 0,03125 |
|---|---|---|---|---|---|
| nós na seção de cada pilar | 9 | 9 | 65 | 65 | 269 a 273 |
| nós até 0,3 m do eixo | 54 | 54 | 458 | 480 | 2211 |
| recalque máximo (mm) | 12,40 | 12,56 | 12,57 | 12,62 | 12,60 |
| M11 mínimo até 0,3 m (kNm/m) | −473 | −473 | −500 | −501 | −501 |
| M22 mínimo até 0,3 m (kNm/m) | −361 | −363 | −391 | −392 | −392 |
| maior cortante até 0,3 m (kN/m) | 770 | 755 | 944 | 941 | 959 |
| M11 mínimo de 0,3 a 0,5 m | −382 | −394 | −424 | −433 | −426 |
| M22 mínimo de 0,3 a 0,5 m | −263 | −278 | −318 | −315 | −318 |
| maior cortante de 0,3 a 0,5 m | 499 | 568 | 703 | 711 | 705 |

- **A malha grossa subestima.** Com 9 nós (dois triângulos), M11 e M22 sob o pilar saíram 6 e 8 % menores em módulo, e o cortante
  na face, 20 % menor, do que com 65 nós.
- **De 65 para cerca de 270 nós, quase nada muda**: 0,1 % nos momentos e 2 % no cortante, com o elemento de 0,11 para uns 0,05 m.
  Neste exemplo, 65 nós na seção, que é o que o refino automático pede, já bastam. A malha do solo afinou junto (*very fine*), então
  a comparação inclui os dois efeitos.
- **Vale para este exemplo**: radier sobre solo, pilares de 0,40 × 0,40 m longe da borda, solo fictício. Em outra geometria, e sempre
  que houver estacas, compare dois refinos dos pilares.
- O PLAXIS não aceita fator abaixo de 0,03125 (recusou 0,02). Para ir além, só afinando a malha geral; esta rodada levou 332 s.
- O recalque quase não depende disso.

O cortante na face é da ordem de N ÷ perímetro da seção (875 kN/m para 1400 kN). A placa não representa a espessura do concreto
junto ao pilar, então leia o esforço na seção de cálculo da norma, e não o máximo da tabela.

## Refino da malha

O PLAXIS já usa fator 0,5 nas faces com estrutura ou carga, sem ninguém pedir: na rodada real o elemento foi de 1,91 m sob o
radier e 3,82 m no resto. O campo **Refino** substitui esse valor: 1 deixa a face igual ao resto, 0,5 repete o padrão do
PLAXIS e menos de 0,5 refina mais. Vale também nas áreas dos pilares com seção; os pilares em um ponto continuam com o 0,5
do PLAXIS. Confirmado no PLAXIS real com 0,25: `Polygon_1_1` passou de 0,5 para 0,25.

**Refino sob os pilares** (`refino_pilares`) vale só nas áreas dos pilares com seção. Em branco, é automático: elemento de 1/3 do
menor lado de cada pilar, com fator mínimo de 0,035. O PLAXIS pede ali um elemento de fator × (fator da malha geral) × diagonal do
modelo; no exemplo, 3,82 m × fator. O resultado mostra os nós em cada seção e avisa quando são menos de 25, e a conferência avisa
quando o elemento pedido passa da metade do lado. Os dois refinos vão de 0,03125, o menor fator que o PLAXIS aceita, a 1. O automático rodou no PLAXIS
real e dá 0,035 nos exemplos, com 65 a 93 nós em cada seção.

## Cargas sobrepostas

Onde a área do pilar cruza a carga distribuída, o PLAXIS junta as duas em um objeto só, `SurfaceLoad_1_SurfaceLoad_2_1`, com o
valor da primeira (visto no PLAXIS real). Por isso o programa grava em cada pedaço, na fase Carga, a soma das duas:
`pedaço.sigz[fase] = −(distribuída + N ÷ (a·b))`, a forma documentada pela
[Bentley](https://communities.bentley.com/products/geotechnical1/w/wiki/45439/access-to-staged-construction-settings-using-python).

A atribuição direta funcionou no PLAXIS real, e a soma fechou em 8.560 kN. Em seguida o programa relê `Active` e o valor de todas as cargas, soma e compara com a carga do caso. Se não fechar, ou se não conseguir
ler, não calcula. A soma lê os valores no PLAXIS, mas usa as áreas do caso, e não as da malha. O registro fica em
`nomes.conferencia_cargas`, no `modelo_info.json`.

## Pressão de contato (interface)

**Não use a pressão lida na interface como pressão de contato.** O app avisa. No PLAXIS real ela não fecha com o equilíbrio:

| Caso | integral na interface (kN) | força que vai ao solo (kN) | falta |
|---|---|---|---|
| radier de 18 × 12 m, com solo em cima | 10.838 | 13.614 | 20 % |
| radier estaqueado de 8 × 8 m, com solo em cima | 1.572 | 2.104 | 25 % |
| radier estaqueado de 8 × 8 m, escavado | 724 | 1.212 | 40 % |

A força ao solo é carga + peso aplicado + solo sobre o radier (17 kPa) − estacas; não desconta o atrito lateral do solo de cima.
Nos casos com solo em cima, todos os nós da borda marcam 17,00 kPa, o valor inicial. O cortante da placa na borda, que devia ser zero,
soma 2.521, 614 e 605 kN, perto do que falta. O deslocamento relativo ali é zero nas duas fases: **a borda não trabalha como
interface**, e parte da força passa por ela direto da placa ao solo.

**Causa confirmada** no PLAXIS real, com a interface levada 1 m além do contorno, em modelo escavado (código no commit c24f3fb, retirado
depois). A conta só fecha com a força que chega aos nós da borda pelos elementos de fora:

| Caso com folga de 1 m | elementos sob o radier (kN) | nós da borda, pelos elementos de fora (kN) | soma (kN) | força que vai ao solo (kN) | diferença |
|---|---|---|---|---|---|
| radier de 18 × 12 m | 11.652 | 1.156 | 12.808 | 12.880 | −0,6 % |
| radier estaqueado de 8 × 8 m | 948 | 227 | 1.175 | 1.168 | +0,6 % |

A folga não entrou no programa: mesmo com ela, a soma sob o radier sai 10 a 19 % menor que o contato total, e recalque e divisão da carga
mudam pouco (13,18 contra 12,84 mm sem interface, no radier). O aviso continua. As somas são por elemento; pela média dos nós, a
falta parecia de 5,6 e 4 %.

Para o total no solo, use o equilíbrio. Recalque e esforços não dependem dessa leitura.

## Rodadas reais de 26/12/2026

Solo fictício; refino 0,25 no radier e automático nos pilares (0,035, aceito). Todas calcularam até o fim, com a leitura completa.

| Arquivo em `exemplos/` | Resultado |
|---|---|
| `radier_exemplo_escavacao_plaxis3d.json` | um pedaço de solo desativado; 8.560 kN; recalque máximo de 12,84 mm (12,62 sem escavar) |
| `radier_exemplo_interface_plaxis3d.json` | 8.560 kN; 12,79 mm; interface criada e ativada, mas a pressão não fecha (acima) |
| `radier_exemplo_contorno_L_plaxis3d.json` | 156 m², sem nós no vazio, pilar girado 30° no lugar; 5.660 kN; 10,66 mm |
| `radier_exemplo_contorno_L_escavacao_2_camadas_plaxis3d.json` | dois pedaços desativados; 5.660 kN; 10,48 mm |

Pela tela do app, em 02/01/2027, o caso da interface, montado a partir do de escavação, deu o mesmo que na linha de comando: 8.560 kN e
12,79 mm.

## Limitações

Carga só vertical, sem momento nem força horizontal nos pilares; espessura constante por radier; escavação vertical sem
contenção e sem rebaixar a água; sem adensamento no tempo; sem verificação estrutural do concreto.

## Uso pelo radier estaqueado

`radier3d.modelo.RadierPlaxis3D` tem dois métodos para sobrescrever: `estruturas_extra(caso, der)`, no modo Structures, e
`fases_extra(anterior, caso, der)`, que roda antes da fase Radier. `rodar(..., classe=SuaClasse)` faz o resto.

## Testes (sem PLAXIS)

`windows\TESTES_SEM_PLAXIS.bat` ou `python testes/teste_radier.py`. A parte da tela só roda com o Playwright instalado.
Os campos do JSON estão em `locacao-fundacoes/CONTRATO.md`, no `plaxis3d-automacao`.

# Radier no PLAXIS 3D · em desenvolvimento

Monta, calcula e lê o resultado de **radiers sem estacas** no PLAXIS 3D 2024.2 por Python, a partir do app de locação.
**Rodou no PLAXIS real** (24.02.00.1144, 26/12/2026): o exemplo retangular, com refino 0,5 e 0,25, montou, calculou e foi
lido até o fim.

Pilares com seção também rodaram no PLAXIS real, na versão be73dc0. A versão fc06a43 perdia a carga dos pilares quando havia
também distribuída (entraram 2.160 dos 8.560 kN, sem aviso). Resultados com `INVALIDO.txt` na pasta vêm dela.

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
| Radier | uma placa elástica isotrópica por contorno, na cota da **base** (contato com o solo) | retângulo [real]; polígono qualquer [não testado] |
| Módulo | informado, ou Ecs da NBR 6118:2014, 8.2.8, pelo fck | cálculo |
| Peso próprio | γ·d. Na parte enterrada sem escavação, desconta o solo no lugar do concreto | cálculo |
| Carga distribuída | na área toda (`surfload`) | [real] |
| Pilar com seção a × b | superfície própria na cota da placa, com N ÷ (a·b) (`surfload`), como no app de sapatas | [real], junto com a distribuída |
| Conferência das cargas | antes de calcular, soma as cargas ativas na fase Carga e para se não fechar com o caso | [real] |
| Pilar sem seção | carga pontual (`pointload`, Fz); **os picos de momento e cortante não servem para dimensionar** | [real] |
| Escavação (opcional) | `extrude` do terreno até a base e `deactivate` do solo do volume | [tutorial] |
| Interface (opcional) | `neginterface` sob a placa | [não testado] |
| Malha | preset geral e `CoarsenessFactor` nas faces do radier, conferido por leitura (`nomes.refino` em `modelo_info.json`) | [real]; também nas áreas dos pilares |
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
- **Momentos e cortantes:** eixos locais e sinal do PLAXIS. Máximo e mínimo vêm de todos os nós, inclusive sob os pilares.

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

Com a seção informada (0,40 × 0,40 m), a carga se distribui em a × b. No PLAXIS real:

| | refino 0,5 | refino 0,25 |
|---|---|---|
| nós na placa | 559 | 1389 |
| recalque máximo (mm) | 12,40 | 12,56 |
| M11 mínimo (kNm/m) | −473,1 | −472,9 |
| M22 mínimo (kNm/m) | −360,8 | −362,6 |
| Q13 mín. a máx. (kN/m) | −770 a 687 | −755 a 744 |
| Q23 mín. a máx. (kN/m) | −663 a 658 | −745 a 740 |

**Isto não prova convergência sob o pilar.** Nas duas rodadas cada seção ficou com os mesmos 9 nós, que são dois triângulos, a
malha mínima: o elemento pedido (1,91 e 0,96 m) era maior que o lado do pilar. O momento mínimo quase não mudou porque a malha
ali não mudou. O que mudou de malha foi em volta:

| distância ao eixo | nós (0,5 → 0,25) | M11 mínimo | M22 mínimo |
|---|---|---|---|
| até 0,3 m | 54 → 54 | sem teste | sem teste |
| 0,3 a 0,5 m | 5 → 46 | −382 → −394 | −263 → −278 |
| 0,5 a 1 m | 69 → 134 | −354 → −358 | −251 → −244 |

Falta rodar com refino próprio sob os pilares. O cortante na face variou até uns 12 % e da ordem de N ÷ perímetro da seção (875 kN/m para 1400 kN). A placa não representa a espessura do concreto junto ao pilar, então leia o esforço na
seção de cálculo da norma, e não o máximo da tabela.

## Refino da malha

O PLAXIS já usa fator 0,5 nas faces com estrutura ou carga, sem ninguém pedir: na rodada real o elemento foi de 1,91 m sob o
radier e 3,82 m no resto. O campo **Refino** substitui esse valor: 1 deixa a face igual ao resto, 0,5 repete o padrão do
PLAXIS e menos de 0,5 refina mais. Vale também nas áreas dos pilares com seção; os pilares em um ponto continuam com o 0,5
do PLAXIS. Confirmado no PLAXIS real com 0,25: `Polygon_1_1` passou de 0,5 para 0,25.

**Refino sob os pilares** (`refino_pilares`, opcional) vale só nas áreas dos pilares com seção. O PLAXIS pede ali um elemento de
fator × (fator da malha geral) × diagonal do modelo; no exemplo, 3,82 m × fator. Só aparecem mais nós quando isso fica bem
menor que o lado do pilar: com 0,40 m, 0,1 ainda pede 0,38 m e não deve bastar; 0,05 pede 0,19 m. A conferência calcula e
sugere um valor. O resultado mostra os nós em cada seção e avisa quando são 9 ou menos.

## Cargas sobrepostas

Onde a área do pilar cruza a carga distribuída, o PLAXIS junta as duas em um objeto só, `SurfaceLoad_1_SurfaceLoad_2_1`, com o
valor da primeira (visto no PLAXIS real). Por isso o programa grava em cada pedaço, na fase Carga, a soma das duas:
`pedaço.sigz[fase] = −(distribuída + N ÷ (a·b))`, a forma documentada pela
[Bentley](https://communities.bentley.com/products/geotechnical1/w/wiki/45439/access-to-staged-construction-settings-using-python).

A atribuição direta funcionou no PLAXIS real, e a soma fechou em 8.560 kN. Em seguida o programa relê `Active` e o valor de todas as cargas, soma e compara com a carga do caso. Se não fechar, ou se não conseguir
ler, não calcula. A soma lê os valores no PLAXIS, mas usa as áreas do caso, e não as da malha. O registro fica em
`nomes.conferencia_cargas`, no `modelo_info.json`.

## Próximas rodadas reais

1. `exemplos/radier_exemplo_pilar_040_refino_025_pilares_0050_plaxis3d.json` e depois `..._pilares_0035_plaxis3d.json`: refino
   0,25 no radier e 0,05 ou 0,035 só sob os pilares. Os nós até 0,3 m do eixo têm de passar dos 54, e aumentar do primeiro
   para o segundo. Só então compare M11, M22 e cortantes sob o pilar. [não testado]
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

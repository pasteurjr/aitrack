# Revisão de cruzamentos incertos nas cercas

**Data:** 11/12/2026. **Checkpoint:** `bca816a`.

## Resultado esperado

Reduzir os alertas de cerca causados por leituras de GPS deslocadas. Dar visibilidade às saídas breves que o detector por amostras consecutivas não confirma. Preservar o estado da cerca, a agenda, a histerese e a trilha de incidentes confirmados.

## Resultado obtido

- O Tracker e o Dirija Bem passaram a fornecer a velocidade disponível ao motor de cercas. Para amostras comparáveis da mesma fonte e geometria, em intervalos de até 30 s, o motor compara o deslocamento com a maior velocidade observada nas duas amostras, uma margem de **20 m** e a precisão declarada quando disponível. Uma leitura incompatível que indica passagem para o lado da violação abre uma evidência de revisão. A leitura fica fora da contagem de confirmação.
- Quando uma amostra plausível indicar violação e o ponto seguinte voltar rapidamente ao lado permitido, o motor guarda o cruzamento breve para revisão. A interface mostra o pedido de confirmação enquanto aguarda outra amostra. A indicação persistida distingue o cruzamento breve do deslocamento incompatível.
- A evidência é gravada no banco operacional com fonte, geometria, horário e posição. A API devolve a revisão mais recente por alvo enquanto ainda corresponde à geometria atual e não foi superada por uma transição confirmada. Revisões ficam separadas da fila de violações e das ações dos agentes.
- Uma fixação explicitamente inválida no Tracker fica fora do cálculo de cerca. A confirmação existente continua aplicável quando a fonte não fornece velocidade ou quando as amostras não permitem a comparação.

## Validação

Reexecutei os 37 cenários com o gabarito original. O Tracker enviou 63 posições por TCP Suntech. O Dirija Bem gravou 66 posições e o polling consumiu os registros. Os incidentes, as revisões e o estado da tela foram consultados via API autenticada sobre MariaDB isolado. [Matriz anterior](evidence/ensaio-r7-2026-12-11/deteccao.json) · [Nova matriz](evidence/ensaio-cerca-revisao-2026-12-11/deteccao.json)

| Resultado | Regra anterior | Regra atual |
|---|---:|---:|
| Saídas sustentadas confirmadas em círculo ou polígono | 4 | 4 |
| Incidentes indevidos de cerca por GPS deslocado | 2 | 0 |
| Saídas breves sem incidente automático confirmado | 2 | 2 |
| Dessas saídas breves, quantas ficaram visíveis para revisão | 0 | 2 |
| Evidências de deslocamento incompatível com velocidade | 0 | 4 |
| Todos os falsos positivos confirmados no conjunto de 37 | 3 de 14 | 1 de 14 |
| Todos os casos positivos sem incidente automático no conjunto de 37 | 11 de 23 | 11 de 23 |

O falso positivo restante veio do detector Tracker de velocidade com limiar fixo. As duas saídas breves continuam classificadas como falsos negativos na métrica de **incidentes confirmados**. As evidências para decisão humana são contadas separadamente. Os testes também verificaram repetição sem duplicar processamento, ausência de ação real e persistência da trilha de revisão após restauração.

O Chromium exibiu as revisões de GPS e de cruzamento breve em **Cercas ao vivo**, ao lado de uma violação confirmada distinta. Passaram **620 testes de backend**, **101 testes de frontend**, TypeScript e build Vite. As 12 integrações opt-in que exigem outro ambiente ficaram fora deste ensaio. [Captura do Chromium](evidence/ensaio-cerca-revisao-2026-12-11/evidencia-cerca-revisao.png)

## Limites e próxima correção

A margem foi escolhida para o ensaio. Um deslocamento acima do estimado pode ser um salto de GPS ou uma manobra com variação de velocidade entre amostras. O desvio persistente também pode parecer compatível com o movimento. A classificação em revisão preserva a evidência para que a operação avalie esses casos.

A **migration 069** foi aplicada apenas no MariaDB descartável. Ela deve ser aplicada no banco operacional antes de implantar a versão. O piloto com frota real segue sem liberação. O próximo trabalho técnico é atacar as lacunas de direção perigosa, começando pelas frenagens e acelerações do Tracker com duas amostras e pelos cenários de velocidade e curva do Dirija Bem. [Plano incremental](../PLANO_INCREMENTAL_OPERACAO_REAL.md) · [Decisão de liberação](DECISAO_FROTA_REAL_6_DE_6_2026-12-11.md)

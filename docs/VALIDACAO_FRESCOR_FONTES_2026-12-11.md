# Prontidão do Tracker e do Dirija Bem por última recepção

**Data:** 11/12/2026, BRT. **Checkpoint:** `cbeff30`.

## Resultado esperado

A API e a tela **Saúde e integrações** devem identificar a idade da última recepção confirmada. Se a fonte interromper o fluxo, a prontidão precisa refletir a indisponibilidade sem abrir incidentes de offline para todos os veículos. A retomada deve exigir uma recepção aceita pela ingestão.

## Resultado obtido

| Idade da última recepção | Estado da fonte | Prontidão das fontes |
|---|---|---|
| Abaixo de 60 s | Saudável, conforme o estado explícito da integração | HTTP 200 se as demais condições de prontidão estiverem atendidas |
| De 60 s até menos de 120 s | Degradada | HTTP 200 com aviso visível no cartão |
| A partir de 120 s | Indisponível | HTTP 503 |
| Sem recepção confirmada, ou horário futuro | Desconhecida | HTTP 503 |

A idade é calculada na consulta com o relógio da aplicação. Leituras anteriores mantêm a convenção dos dois ingestores, que persistem a hora local de recepção. A API detalhada inclui a data em UTC e os segundos desde o último recebimento. O cálculo respeita falhas explícitas já registradas, impede uma escrita antiga de recuar o horário da última recepção e mantém a forma da resposta pública de prontidão. Os limites de 60 e 120 segundos foram adotados para homologação, em linha com a janela de indisponibilidade padrão do teste de offline.

| Teste | Resultado observado |
|---|---|
| Tracker sem dados recentes | Com recepção atrasada em 181 s, a API retornou 503 mesmo com o último estado gravado como saudável. Dois veículos armados receberam quatro supressões em duas rodadas e zero incidentes de offline. Novos pacotes do simulador retornaram a API a 200. |
| Dirija Bem atrasado e recuperado | Sem recepção registrada retornou 503. Aos 75 s ficou degradado e pronto. Aos 181 s ficou indisponível. Uma escrita antiga preservou a última recepção atual. Três pontos históricos foram conciliados com a prontidão em 503. Três pontos recentes gravados pelo simulador e consumidos pelo polling devolveram HTTP 200. O segundo polling processou zero pontos. |
| Interface | Chromium autenticado como auditor mostrou Tracker indisponível e Dirija Bem degradado. O cartão exibiu a última recepção, o tempo sem dados e o motivo da indisponibilidade. Após atualizar os horários na base isolada do ensaio visual, os dois cartões apareceram saudáveis. |
| Regressão | **614 testes Python aprovados**, 12 opt-in fora do ensaio. **101 testes do frontend**, TypeScript e build Vite aprovados. O aviso de tamanho do bundle já existia. |

[Tracker antes e depois](evidence/ensaio-frescor-2026-12-11/tracker.json) · [Reconciliação Dirija Bem](evidence/ensaio-frescor-2026-12-11/dirijabem.json) · [Tela com atraso](evidence/ensaio-frescor-2026-12-11/saude-fontes-atrasadas.png) · [Tela após recuperação](evidence/ensaio-frescor-2026-12-11/saude-fontes-recuperadas.png)

## Limites do aceite

A prova usou MariaDB isolado e simuladores em loopback. Os valores são para homologação e devem ser conferidos contra a cadência das fontes no ambiente-alvo. A saúde por recepção do Tracker indica que o receptor recebeu telemetria. A idade da posição do rastreador é uma medida distinta. A mudança usa as tabelas existentes e foi verificada sem migration nova.

O exercício com dois operadores e um supervisor segue pendente. A frota real permanece sem liberação. O próximo trabalho técnico é revisar as divergências das cercas e dos detectores de direção, começando pelas saídas breves e pelo GPS deslocado em duas amostras consecutivas. [Decisão de liberação](DECISAO_FROTA_REAL_6_DE_6_2026-12-11.md) · [Roteiro R7](EXERCICIO_OPERACIONAL_R7.md)

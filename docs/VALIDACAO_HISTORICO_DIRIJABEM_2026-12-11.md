# Ocorrências de direção recebidas com atraso pelo Dirija Bem

**Data** 11/12/2026, horário de Brasília. **Checkpoint** `9b9301c`, publicado às 22h29. Quarta correção após a decisão de frota real, com as 74 tarefas originais concluídas.

## Resultado esperado

Recuperar a frenagem atrasada do ensaio R7 e preservar o horário da ocorrência, o da recepção e a evidência do cálculo. Mostrar o registro no histórico do App 2, manter os indicadores de atendimento baseados nos incidentes operacionais e impedir acionamentos para o registro histórico.

## Implementação

- O ingestor revisa variações de velocidade de pontos que chegam com mais de 5 minutos e até 24 horas de atraso. O limite inferior preserva a janela já usada pelos detectores operacionais. O teto de 24 horas limita esta revisão automática.
- Para frenagem e aceleração, a busca usa a amostra cronologicamente anterior na mesma viagem, em um intervalo de até 10 segundos. O vínculo do motorista com o veículo precisa ser válido no horário observado. A evidência identifica a posição de origem e guarda a variação de velocidade, a taxa medida, o horário observado e a recepção.
- A API mantém o registro encerrado, com o código reservado `late_telemetry`. O App 2 o mostra em **Incidentes → Estado → Histórico de telemetria atrasada**. O detalhe indica “Ocorrido em”, “Recebido em”, a evidência e as ações registradas. A fila de agentes, a fila de ações e os indicadores de atendimento excluem o registro.
- O sistema consulta os pontos dentro da janela de ingestão existente. A recuperação retroativa de recibos já baixados, curvas e excessos de velocidade atrasados, e a revisão de episódios sem um ponto anterior no momento da ingestão continuam fora desta entrega.

## Resultado obtido

Reexecutei os **37 casos e 129 posições** dos simuladores Tracker e Dirija Bem, gravados em MariaDB isolado. A frenagem de **66 para 31 km/h em 1 segundo** apareceu como ocorrência histórica. A fila operacional permaneceu com **20 incidentes**. [Matriz anterior](evidence/ensaio-direcao-2026-12-11/deteccao.json) · [Matriz atual](evidence/ensaio-historico-dirijabem-2026-12-11/deteccao.json)

| Resultado | Em tempo para atendimento | Incluindo o histórico |
|---|---:|---:|
| Casos esperados com registro | 20 de 23 | 21 de 23 |
| Falsos negativos | 3 de 23 | 2 de 23 |
| Falsos positivos observados | 0 de 14 | 0 de 14 |

As duas saídas breves de cerca seguem visíveis para revisão sem incidente confirmado. A frenagem atrasada continua sendo uma perda de oportunidade de atendimento ao vivo. Ela foi recuperada para análise posterior.

O segundo ensaio gravou três observações na ordem temporal 0 s, 2 s e 1 s e recuperou a frenagem de 66 para 31 km/h. Uma nova leitura do ponto manteve **um incidente e uma evidência**. Os controles com uma viagem de 25 horas atrás e outra mais de 30 segundos no futuro ficaram sem registro comportamental. A API autenticada isolou o registro por empresa, recusou reconhecer a ocorrência como atendimento e recusou criar uma notificação interna. O ensaio de frescor também manteve a indisponibilidade da fonte até chegar posição nova. [Evidência de ingestão e reprocessamento](evidence/ensaio-historico-dirijabem-2026-12-11/frenagem-historica.json) · [Captura do App 2](evidence/ensaio-historico-dirijabem-2026-12-11/frenagem-historica.png) · [Prova de frescor](evidence/ensaio-historico-dirijabem-2026-12-11/frescor-dirijabem.json)

O Chromium confirmou os dois horários no detalhe, ausência de SLA e zero ações automáticas. A validação do App 2 passou com **102 testes**, TypeScript e build. A suíte de backend passou com **627 testes**, com 12 integrações opt-in fora da execução isolada.

## Próximo trabalho

Medir as duas saídas breves de cerca em cenários rotulados adicionais, incluindo passagem legítima perto da borda e deslocamento curto com GPS confiável. O exercício humano R7 com dois operadores e um supervisor segue como a etapa aberta da rodada de seis avaliações. A frota real permanece sem liberação. [Plano incremental](../PLANO_INCREMENTAL_OPERACAO_REAL.md)

# Triagem das revisões de cerca por operadores e agentes

**Data** 13/12/2026, Brasília. **Checkpoint** 424bae8, publicado às 18h45. As 74 tarefas originais estão concluídas. Esta entrega prossegue com as correções medidas após a auditoria.

## Resultado esperado

Permitir confirmar ou descartar revisões com motivo, autoria e horário. Vincular a confirmação a um incidente uma única vez. Compartilhar a operação com agentes sujeitos ao provedor configurado, à autonomia e ao ambiente. Validar concorrência, repetição, escopo por empresa e interface.

## Resultado obtido

O painel **Cercas ao vivo → Revisões de cerca** lista pendências e histórico. O detalhe apresenta fonte, alvo, horário observado, recepção, coordenadas e distância para dentro ou fora da cerca. A confirmação humana exige motivo e cria um incidente vinculado. O descarte encerra a revisão. Autor e motivo ficam disponíveis para consulta.

Dois operadores concorrentes receberam **HTTP 200 e 409**. A repetição da decisão aceita retornou o mesmo incidente, com uma decisão na timeline e um evento na auditoria transversal. A revisão de outra empresa ficou inacessível. Usuários de leitura podem consultar o painel.

A decisão encerra o pedido de revisão exibido no mapa. O estado geométrico corrente segue determinado pelas posições recebidas. O incidente guarda a posição e a geometria da evidência.

A migration **070** guarda a regra aplicada às evidências novas e acrescenta estado, versão, motivo, autor, horário, incidente e execução do agente. Evidências antigas sem regra registrada exigem nova comprovação para confirmação. A migration foi aplicada ao banco operacional após backup da tabela. [Concorrência e simulação](evidence/triagem-cercas-2026-12-13/triagem-revisoes.json) · [Histórico na interface](evidence/triagem-cercas-2026-12-13/triagem-revisoes.png)

## Agentes

O painel oferece agentes ativos vinculados ao veículo ou motorista, à fonte e à empresa. A análise usa o provedor e o modelo da versão ativa, com a evidência persistida no contexto. A execução, a resposta estruturada e a autorização ficam no ledger existente.

A ação **Revisar evidência de cerca**, identificada por review_geofence, pode ser habilitada na configuração de autonomia. O worker consulta revisões elegíveis a cada 10 segundos, em lotes de até 20. A revisão e a configuração identificam a análise. Um lock evita chamadas simultâneas duplicadas. Análises interrompidas podem ser retomadas após timeout, com até três tentativas.

As políticas de observação, recomendação e aprovação mantêm a análise disponível para intervenção. Na simulação, ações autorizadas ficam registradas como simuladas. A aplicação autônoma exige ambiente de produção, política live com execução habilitada, risco dentro do limite, ação permitida, referência da revisão e configuração ativa vinculada ao alvo. Deslocamento incompatível exige revisão humana. A atualização compartilha a transação de conclusão do agente.

O provedor local **simulation-rules / rules-v1** classificou os sinais ambíguos como evidência insuficiente, mantendo revisão humana. Repetir a consulta reutilizou a mesma execução. O worker também analisou uma revisão Dirija Bem pelo vínculo do motorista ao veículo. [Análise na interface](evidence/triagem-cercas-2026-12-13/triagem-analise-agente.png)

A aplicação autônoma foi testada com **provedor controlado em processo e MariaDB descartável**. Política live no ambiente de simulação foi bloqueada. No ambiente autorizado do ensaio, o retry confirmou a revisão, vinculou o incidente e registrou o agente como autor. A repetição preservou os identificadores. A chamada a um LLM externo real continua pendente de homologação. [Prova da autorização](evidence/triagem-cercas-2026-12-13/triagem-agente-autorizacao.json)

## Validação

- **631 testes backend aprovados**, com 12 integrações opt-in fora da execução isolada.
- **104 testes do App 2 aprovados**, TypeScript e build concluídos.
- **Chromium autenticado** descartou uma evidência de ruído, consultou a análise do agente e mostrou o histórico da confirmação e o incidente.
- Os simuladores gravaram os conjuntos anteriores no banco de ensaio. Os 37 casos de detecção e os 40 casos adicionais de borda mantiveram suas matrizes antes das decisões.
- Zero contato externo durante a homologação.

As decisões humanas e do provedor controlado acrescentam evidência operacional. Os falsos negativos da detecção automática permanecem medidos antes dessas decisões. O desvio persistente de GPS continua como limitação aberta.

## Ambiente em uso e próxima etapa

A interface atualizada está na porta **3003**, e sua abertura foi solicitada no Chrome. Os processos dos dois simuladores seguem ativos. A gravação de backend.log continua desativada. Após o reinício final, o MySQL configurado passou a retornar timeout. O backend está aguardando conexão durante a inicialização e as portas 5009/9000 ficaram indisponíveis. A máquina 192.168.100.100 também ficou sem resposta HTTP na porta 8085. A operação contínua depende da recuperação dessa conectividade. A validação descrita acima foi concluída em banco isolado antes desse bloqueio.

A consulta ao banco em uso encontrou **zero configurações de agente ativas**. A próxima etapa é configurar e ativar um agente para os alvos simulados e homologar o modelo externo escolhido, medindo resposta, falhas, tempo e consumo. As credenciais existentes são preservadas. O exercício humano R7 e os limites de GPS seguem pendentes para liberação de frota real. [Plano incremental](../PLANO_INCREMENTAL_OPERACAO_REAL.md)

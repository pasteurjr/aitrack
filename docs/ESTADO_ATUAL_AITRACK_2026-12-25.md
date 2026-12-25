# AITrack + DataDrivr · Estado atual do sistema

**25 de dezembro de 2026 · Auditoria do código `7e3fb9a` e do ambiente local.**

## Decisão de uso

**Liberado para testes controlados com os simuladores. Frota real com agentes autônomos segue sem liberação.** O rastreamento das duas fontes, o cadastro de cercas e a operação de consulta dos incidentes existem e puderam ser demonstrados. As duas integrações de IA responderam a testes manuais reais. A automação em operação contínua, a entrega de avisos e a precisão dos detectores ainda não sustentam a substituição de um operador.

O plano de evolução tem **74 requisitos** com evidências de naturezas diferentes. A revisão encontrou **12 comprovados na máquina, 36 comprovados em teste isolado, 21 parciais, 3 reprovados no cenário avaliado, 1 aguardando aceite humano e 1 com decisão registrada**. As confirmações na máquina incluem evidências datadas de rodadas anteriores e valem para o critério especificado. A matriz também reclassifica as 37 entregas originais do Claude. [Matriz de requisitos](ESTADO_REQUISITOS_AITRACK_2026-12-25.md).

## Como o estado foi apurado

- Revisão das telas, rotas HTTP, processos do backend, workers e esquema das consultas. Na máquina, App 2 em `localhost:3003`, App 1 em `localhost:3001`, API em `localhost:5009` e recepção Tracker em `9000`.
- Em 25/12 às 11h51, verificação autenticada de 30 operações ou grupos de consultas na API, checagem dos dois simuladores e consulta ao plano de execução do MySQL. A consulta de sensores usou orçamento de 15 segundos. [Respostas resumidas](evidencias/estado-2026-12-25/consultas-autenticadas.json).
- Às 17h33, duas amostras consecutivas confirmaram avanço de posição nas duas fontes simuladas. Os timestamps brutos têm três horas de diferença entre as fontes e vêm sem offset no retorno observado. A aceitação de viagens e frescor precisa conferir a normalização para horário local. [Amostras comparadas](evidencias/estado-2026-12-25/frescor-duas-fontes.json).
- O percurso Playwright de 24/12 cobriu as telas do App 2 e deixou capturas de posições Tracker, rota simulada Dirija Bem, análises e replay. No mesmo código, a rodada anterior aprovou 654 testes de backend. [Roteiro e evidências de 24/12](ROTEIRO_VALIDACAO_AITRACK_2026-12-24.md).
- No Chrome em 25/12, as 11 abas do App 2 abriram. O seletor do Dirija Bem apresentou 11 opções e aceitou o alvo simulado. O seletor Tracker ficou sem opções no prazo de 15 s, apesar das posições retornadas em consultas diretas. O percurso de Tracker observado em 24/12 não se repetiu nesta coleta. [Registro do Chrome](evidencias/estado-2026-12-25/chrome-app2.json).
- A rodada de 25/12 passou com **653 testes de backend, 13 pulados, 119 de App 2 e 1 de App 1**, além dos dois builds. Dois testes complementares no Chromium também passaram: compatibilidade com teclado e fluxo dos simuladores até a API. O backend foi repetido com modo local explícito para isolar o teste do fallback e build com API relativa para o navegador de R7. O parser legado da raiz teve uma falha. [Resultados da repetição](evidencias/estado-2026-12-25/validacoes-repetidas.json).
- As contagens de registros abaixo correspondem ao acesso utilizado e ao momento da coleta. Uma resposta HTTP de leitura confirma a consulta. Operações de escrita, entrega externa e desempenho exigem medições próprias.

## Inventário funcional por superfície

| Área | Estado observado | Limite / pendência |
|---|---|---|
| Recepção Tracker e simulador de protocolos | Processo de simulação ativo. A consulta de posições devolveu 10 alvos, cerca de 5,7 s na amostra. O Chrome do App 2 já mostrou posição mudando para o alvo simulado. | Medir latência e estabilidade sob carga, além de homologar hardware e cobertura por protocolo. |
| Dirija Bem / DataDrivr | Segundo simulador ativo com gravação no banco Dirija Bem. Diretório com 11 entradas e posição simulada recente. A rota simulada no App 2 já foi capturada com origem identificada. | A conta pessoal consultada só tinha posição real de 21/12. O celular ligado, por si só, não prova envio ao banco. É preciso localizar a quebra entre o envio do aplicativo e o registro persistido para atualizar essa posição. |
| Frota unificada e mapa do App 2 | 22 registros visíveis. Consulta e seleção separam Tracker de Dirija Bem. Posição, hora e identificação de origem estão disponíveis. | O seletor Tracker ficou sem opções na repetição em Chrome. O mapa converte score ausente e score zero em 85 em dois trechos. |
| App 1 de rastreamento | Frontend raiz distinto do App 2. Compilação passou e o teste existente passou. Login, lista e mapa carregaram no Chrome. O alvo Tracker foi marcado como selecionado. [Registro do Chrome](evidencias/estado-2026-12-25/chrome-app1.json). | A consulta de posição foi abortada durante a janela de 18 s e o mapa ficou sem marcador. Reproduzir a falha e depois validar o percurso nas duas fontes. |
| Viagens realizadas | Banco Dirija Bem permite localizar viagens por conta e data. A consulta anterior de dezembro achou 37 viagens com GPS sem marcador de simulação e 7 marcadas como simuladas. Nenhuma em 23/12 no filtro verificado. Tracker fornece posições e trilha. | App 2 não tem um histórico unificado por alvo, período e origem com lista de viagens e percurso. Para Tracker falta uma definição verificável de começo e fim de viagem a partir da telemetria disponível. |
| Rotas planejadas e desvio | Contratos de rota e de eventos por execução existem. A consulta autenticada de rotas planejadas retornou zero registros no escopo. | Sem roteiro planejado ativo nessa amostra para validar atribuição, saída, retorno e abertura de incidente. |
| Score, comportamento e análise operacional | Endpoints de análises por período responderam, inclusive para as duas fontes comportamentais. Chrome exibiu o painel. | A distribuição do dashboard conta campos numéricos do resumo em vez de scores individuais. O score usado na calibração R4 perdeu 7 de 10 positivos. Os dois problemas exigem correção e critérios de aceite distintos. |
| Eventos de direção | Há motor de regras, catálogo e ingestão. Catálogo devolveu 4 tipos. Frenagem histórica foi reproduzida com evidência em 24/12. | Validar cada detector por fonte, cadência, unidade e dados ausentes. Pânico depende do protocolo. Distração depende de um sinal que a instalação atual não fornece. Manutenção ainda carece de um ensaio operacional. |
| Cercas eletrônicas | Quatro cercas retornaram na consulta e no estado ao vivo. Alpha anterior desenhou com mouse e persistiu círculos e polígonos. A estrutura operacional atende alvos das duas fontes. A fila consultada devolveu até 100 revisões. | Na amostra de borda ficaram 4 falsos positivos em 20 negativos e 16 falsos negativos em 20 positivos. Repetir entrada, saída, retorno, pontos sobre a borda, GPS instável e lacunas nas duas fontes. |
| Sensores e proteção patrimonial | No veículo 1 há cinco sensores cadastrados. Estado patrimonial respondeu com duas transições históricas. A consulta de episódios respondeu vazia para o alvo. Políticas por alvo e autorização de comandos têm testes. | Aba Sensores bloqueada na prática pelo timeout das últimas leituras. Armar e desarmar política tem teste isolado. Efeito físico, ACK e confirmação de suspeita em bancada continuam pendentes. |
| Monitores e configuração | Oito monitores, oito definições de agente e quatro versões de configuração visíveis no snapshot. Um monitor consultado tinha três alvos. O alpha exercitou rascunho e ativação. | Configurar um agente e vincular veículos é possível. Confirmar mudança de escopo e transições de configuração em execução contínua permanece pendente. |
| IA externa e independência do agente | Histórico mostrou cinco execuções, incluindo análises manuais reais bem-sucedidas via Anthropic e DeepSeek e execuções de regras locais. Ferramentas de leitura e trilha de execução existem. | Em modo misto o worker automático de incidentes fica fora do caminho de inicialização. Falta provar ciclo completo de evento, contexto, decisão, ação, confirmação e reavaliação sem intervenção. |
| Incidentes, fila, SLA e revisões | Fila e detalhe responderam com dados persistidos. A consulta informou 11.134 registros no escopo do filtro. Há oito motivos de falso positivo, oito de falso negativo e cinco de verdadeiro positivo. Concorrência testada isoladamente. | A contagem da fila não equivale a incidentes ativos. Dois operadores humanos e supervisor ainda precisam executar R7 e registrar o aceite com ações e autoria. |
| Avisos, mensagem e ligação | APIs operacionais e persistência de ações existem. A caixa de avisos respondeu vazia. Retentativa, expiração de reserva e idempotência têm componentes e testes. | Sem prova de entrega contínua ao dono, confirmação do destinatário, tratamento de falha, escalonamento ou acionamento telefônico. Worker de retentativa cobre uma parte do ciclo. |
| Replay, agenda e exportações | Tela Replay abre e os contratos testam execução individual e exportações CSV/JSON. Agenda registra a intenção. | Reexecutar uma sequência com gabarito e comparar resultados pelo navegador. O agendamento não tem worker iniciado no ambiente auditado. |
| Saúde e restauração | API viva, MySQL respondeu e as fontes de telemetria estavam saudáveis na coleta. Restauração das três bases comprovada em ambiente isolado, com leitura autenticada em 3,340 s na repetição de 25/12. | Prontidão devolveu 503. O histórico de restauração não inclui um exercício de perda e retorno da instalação operacional. |
| Sessão, escopo e papéis | Autenticação pela interface, endpoints restritos e cenários de escopo, aprovação e concorrência cobertos por testes. | Falta aceite dos operadores na instalação alvo, incluindo passagem de turno e revogação de acesso. A decisão sobre credenciais de teste está registrada separadamente. |

## Defeitos que explicam o estado atual

1. **Prontidão HTTP 503 com um bloqueio.** `action_worker` está em `unknown`. O processo iniciado em `run.py` faz retentativa e recuperação, e o serviço de saúde tem método de atualização sem chamada de produção localizada. O campo de integração do banco também aparecia como desconhecido, embora o teste de conexão da prontidão confirmasse o MySQL. A correção precisa publicar o estado do ciclo executado e medir a cadência, inclusive falha e retorno.
2. **Sensores sem resposta dentro de 15 s.** `sensor_db.py` busca a leitura por `created_at DESC, id DESC`. O índice examinado ordena por `observed_at`. Para o sensor de tensão do alvo testado, o `EXPLAIN` estimou 210.754 registros e apresentou `Using filesort`. A tela reúne a leitura, as políticas, o estado patrimonial e episódios em `Promise.all`, então essa falha impede a carga conjunta. Definir primeiro se recente significa hora observada ou hora de ingestão. [Plano de execução observado](evidencias/estado-2026-12-25/explicacao-sensores.json).
3. **Indicadores numéricos exibem valores sem respaldo.** `MapComponent.tsx` usa fallback 85 para valores ausentes ou zero. `BehavioralDashboard.tsx` usa os números do resumo para classificar faixas. A correção deve manter zero e representar ausência explicitamente, usando a população com score e o mesmo filtro do painel.
4. **A detecção tem resultados diferentes conforme o cenário.** No ensaio geral de 37 casos houve 21 verdadeiros positivos, 14 verdadeiros negativos, 2 falsos negativos e 0 falsos positivos. Um dos positivos era uma reprodução histórica. No ensaio específico de 40 casos de borda de cerca houve 4 verdadeiros positivos, 16 verdadeiros negativos, 16 falsos negativos e 4 falsos positivos. O ensaio R4 de score é separado e teve 70% de falsos negativos. Cada conjunto precisa manter suas próprias métricas.
5. **Autonomia ainda parcial.** Em `run.py`, o worker de incidentes é instanciado quando o modo é totalmente simulado. Nas condições do ambiente misto auditado, o resultado manual do provedor de linguagem fica registrado, enquanto o fluxo automático de incidentes e ação precisa ser demonstrado. A ausência de mensagens na caixa também deixa o resultado de entrega sem prova.

6. **A configuração local altera o ensaio de simulação dos agentes.** A suíte inicial deixou habilitada a opção de IA externa em simulação. O teste que exige fallback local interceptou a construção do provedor externo, a thread parou e três jobs não chegaram ao estado concluído dentro de 10 s. Nenhuma chamada saiu para o provedor neste caso. O teste precisa fixar a política de provedor para ser reproduzível neste ambiente.
7. **O formato Suntech de hora sem separadores falha no parser legado.** O teste da raiz fornece `120102` e o parser da raiz exige `12:01:02`. O simulador ativo e o teste do backend do App 2 usam o formato com separadores. A falha da raiz fica registrada como uma limitação de compatibilidade a verificar por versão de dispositivo.

## Como um monitor autônomo deve trabalhar

Um evento persistido identifica o alvo e a fonte. O monitor habilitado para aquele veículo reúne posições, frescor, cerca, sensores, histórico e ações anteriores que o escopo permite. A regra resolve padrões inequívocos e solicita análise ao modelo quando o contexto exige. A decisão registrada deve indicar evidências, grau de incerteza, próximo passo e prazo para reavaliar.

O executor confere a política antes de agir. Para saída de cerca com dados consistentes, pode abrir incidente e enviar aviso ao dono quando a política liberar. Uma resposta do dono pode encerrar o caso ou abrir escalonamento. Sem resposta, a execução pode repetir ou escalar conforme limite e prazo definidos. Para teste, use canal controlado com confirmação auditável. Para uso real, a política deve definir quais contatos e ações o agente pode iniciar sozinho, quais dependem de aprovação humana e o que fazer quando a fonte ou o provedor falhar. A prova exigida é um evento novo no simulador que percorra todo o circuito e deixe registros correlacionáveis da abertura à resolução.

## Revisão dos marcos R1–R8

| Marco | Decisão atual | Evidência e pendência |
|---|---|---|
| R1 | Evidência histórica | Verificações anteriores registradas. Revalidar os itens aplicáveis no candidato de implantação. |
| R2 | Adiado para o ambiente de teste por decisão do responsável | A preparação de credenciais da operação real continua separada. |
| R3 | Aprovado para simulação local | Regressão de autorização e escopo aprovada no ensaio original. Verificações da instalação publicada ficam pendentes. |
| R4 | Reprovado na classificação avaliada | 7/10 falsos negativos para o score. Bordas de cerca têm diagnóstico independente. |
| R5 | Parcial | Dois provedores verificados manualmente. Falta automação ponta a ponta no ambiente de operação. |
| R6 | Parcial | Teclado e contraste com verificação automatizada. Falta aceite de operador, incluindo tecnologia assistiva. |
| R7 | Aceite humano pendente | Ensaio com concorrência, idempotência e autoria persistida aprovado em ambiente isolado. A restauração isolada das três bases também foi demonstrada. Falta exercício com dois operadores e supervisor. |
| R8 | GO para teste controlado. NO-GO para frota real com autonomia | Depende da prontidão, da qualidade dos detectores, da execução confirmada e dos aceites anteriores. |

## Próximos passos em ordem

Dividir cada frente em blocos de até 30 minutos, com diagnóstico, alteração e validação registrada. O trabalho de cada frente pode exigir vários blocos.

| Ordem | Trabalho | Evidência de conclusão |
|---|---|---|
| 1 | Corrigir a consulta de sensores e separar os estados de carga da aba. | Comparar `EXPLAIN` antes/depois com volume representativo, medir resposta e abrir no Chrome o mesmo alvo que falhou. |
| 2 | Corrigir score do mapa e distribuição comportamental. | Conferir no Chrome o valor zero, ausência de score, limites de faixas e contagens comparadas aos registros da API. |
| 3 | Estabilizar o seletor Tracker no App 2 e a posição no App 1. | No Chrome, selecionar um alvo de cada fonte, confirmar marcador e atualização de trilha. Medir consultas sob o polling normal e testar a troca de veículo. |
| 4 | Entregar histórico de viagens por origem e período. | Selecionar um alvo de cada fonte, filtrar o mesmo intervalo, abrir uma rota e reconciliar começo, fim e número de pontos com o banco. Exercitar um dia sem viagens. |
| 5 | Isolar a política de provedor nos testes, tornar observáveis os workers e fechar o ciclo automático em ambiente de teste. | Evento persistido gera execução, decisão, ação controlada, confirmação e trilha. Desligar o executor, ver a prontidão degradar e recuperar após o retorno. |
| 6 | Calibrar score e cruzamento de cercas com gabarito. | Medir resultados por fonte, geometria e cenário. Registrar matriz de confusão da amostra na borda e fora dela, com critérios definidos antes de ajustar. |
| 7 | Homologar sensores físicos, rotas planejadas, recuperação e operação humana. | R7 com atores identificados e registros de autoria, exercício de bancada, restore alvo e revisão final de R8. |

## Referências

- [Plano incremental de 74 requisitos e etapas R1–R8](../PLANO_INCREMENTAL_OPERACAO_REAL.md)
- [Handoff original dos monitores](../HANDOFF_MONITORES_IA.md)
- [Auditoria de 24/12 com percurso visual](AUDITORIA_FUNCIONAL_AITRACK_2026-12-24.md)
- [Restauração isolada das três bases](evidencias/auditoria-2026-12-24/restauro-tres-bases.json)
- [Cenários de borda nas duas fontes](evidencias/auditoria-2026-12-24/bordas-cercas.json)
- [Integrações Anthropic e DeepSeek de 16/12](VALIDACAO_ANTHROPIC_DEEPSEEK_2026-12-16.pdf)

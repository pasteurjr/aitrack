# Auditoria do estado do AITrack + DataDrivr

**Data de referência:** 28/11/2026 · **Versão publicada auditada:** `c5f1601`  
**Repositório:** `pasteurjr/aitrack` · **Revisão:** produto, implementação, validação e prontidão

## 1. Decisão

| Uso pretendido | Decisão da auditoria | Justificativa |
|---|---|---|
| Continuar desenvolvimento e testes sintéticos controlados | **GO** | Builds e suítes passaram. Há ambiente descartável para verificar dados persistidos, telas e recuperação. |
| Declarar o fluxo integrado de simulação homologado para demonstração | **NO-GO** | O caminho de geração automática de incidentes falha no schema atualizado. A execução autônoma da IA não é iniciada pelo processo padrão. Falta provar o ciclo completo das duas fontes. |
| Piloto com frota real, dados de clientes reais ou uso operacional diário | **NO-GO** | Isolamento por empresa incompleto, ingestão com erro, desempenho da detecção ainda insuficiente para score isolado, integrações e exercício operacional pendentes. |
| Acionar proprietário, escalar por canal externo ou emitir comando físico automaticamente | **NO-GO** | Existem políticas, fila e adaptadores. Os canais foram validados em loopback, sem entrega real. Comando físico carece de transporte e aceite por modelo de equipamento. |

**Diagnóstico:** já existe um produto com duas interfaces, recebimento de telemetria, identidade unificada, cercas, incidentes, gestão de sensores, trilha dos agentes e controles de ações. A aplicação abre, porém ainda há rupturas entre receber os dados, persistir o incidente e iniciar uma análise automática. **74/74 é a contagem das tarefas registradas na rodada original.** Cada cenário operacional tem seu próprio resultado de aceite. A rodada posterior R1–R8 tem uma execução humana formal pendente, R7, e uma decisão R8 já emitida. A presente auditoria acrescenta pendências técnicas observadas depois dessa decisão.

## 2. Escopo e método

- Base de requisitos: [plano incremental](../PLANO_INCREMENTAL_OPERACAO_REAL.md), [handoff](../HANDOFF_MONITORES_IA.md), [especificação de agentes](../ESPECIFICACAO_AGENTES_MONITORAMENTO.md), [plano de requisitos](../PLANO_IMPLEMENTACAO_REQUISITOS.md), [plano patrimonial](../PLANO_MONITORAMENTO_PATRIMONIAL_INTEGRADO.md) e [arquitetura operacional](../ARQUITETURA_BANCO_OPERACIONAL_UNIFICADO.md). O Anexo A contabiliza as 74 linhas executivas. O Anexo B cruza a especificação inicial com as entregas posteriores.
- Código ativo: App 1 em `frontend/`, App 2 em `aitrackdatadrivr/frontend/`, API, socket, simuladores e workers em `aitrackdatadrivr/`. O backend na raiz é legado. A pasta irmã `progreact/aitrackdatadrivr` usa o mesmo remoto e está em uma árvore antiga e divergente. Confundir as pastas muda a base da avaliação.
- A prova MariaDB e o navegador usaram bancos descartáveis em socket privado. O App 2 foi aberto com login real no Flask, persistência SQL local e dados sintéticos de auditoria. O acesso ao banco compartilhado nesta auditoria se limitou a metadados e à contagem da pequena tabela de vínculos. A interface existente na porta 3000 foi preservada.
- O checkout ativo continha um diff anterior em `behavioral_engine.py` e seu teste, substituindo a referência indefinida `DB_CONFIG`. A suíte corrente incluiu o diff. O exercício de continuidade carregou o commit publicado via `git archive`. As conclusões sobre a correlação, o schema e a inicialização dos workers independem do diff. A auditoria entrega documentação e evidências.

## 3. Achados que mudam a decisão

| ID | Constatação | Evidência e efeito | Critério para fechar |
|---|---|---|---|
| A01 · Bloqueante | O correlacionador de comportamento e o de cerca gravam em `monitoramento.incidents` sem `tenant_id`. | Migration 064 tornou o campo obrigatório. O banco compartilhado confirmou essa exigência na tabela de incidentes. `tracker.eventos` não tem essa coluna. O MariaDB descartável devolveu 1364 tanto na correlação comportamental quanto na correlação de saída de cerca. Em `save_event_to_db`, evento e incidente usam a mesma transação, e a prova terminou com **zero eventos Tracker persistidos**. A posição tem sua própria transação e pode continuar aparecendo no mapa. | Definir a origem da empresa para cada fluxo, persistir o incidente com identidade comprovada e repetir Tracker e Dirija Bem. Cobrir ausência/ambiguidade do vínculo, idempotência e recuperação de evento de cerca já retido. |
| A02 · Bloqueante | A IA tem componentes testados, mas o disparo automático no runtime padrão não está ligado. | `run.py` inicia socket, Flask, replay, ingestão de cercas Dirija Bem, retomada de incidentes de cerca, offline, timeout de comandos e recuperação da fila de ações. A própria busca por consumidores não encontrou chamada de produção para enfileirar e consumir os jobs de análise. `AgentAnalysisWorker.process_one` é exercitado em testes. O loop dos monitores de regras também não é iniciado neste entrypoint. | Um incidente sintético novo deve alimentar um agente cadastrado e ativado, produzir uma única execução persistida e aparecer em Execuções IA sem chamada manual. Demonstrar timeout, fallback, recuperação e tomada de controle. |
| A03 · Bloqueante para mais de uma empresa | A sessão carrega a empresa, mas a cobertura do isolamento é parcial. | Há filtros em caminhos de incidentes, cercas e rotas. As leituras de frota legada/identidade e de monitores e as consultas revisadas de agentes e execuções carecem do filtro correspondente. A tabela `tenant_source_bindings` existe, estava vazia na conferência e não tem consumidor no Python ativo. `report_service.py` também grava `report_runs` sem a coluna obrigatória. | Provar a matriz de leitura, busca, exportação, mutação e workers com duas empresas sintéticas. Separar explicitamente propriedade de empresa, motorista, veículo e dispositivo. |
| A04 · Alta | O seletor Dirija Bem recebe dez usuários escritos em Python. | `dirijabem_api.py` retorna a constante `USERS`. A lista apareceu no App 2 mesmo com o schema Dirija Bem descartável sem cadastros. A posição Tracker na mesma tela veio do SQL local. A frota unificada usa outra rota. | Popular o seletor com identidades persistidas, proveniência e escopo corretos. Demonstrar que mudança no banco muda o seletor e que a ausência de usuários tem estado vazio. |
| A05 · Alta | O score perdeu casos positivos demais para comandar ação sozinho. | R4 mediu **7 falsos negativos em 10 positivos** e **0 falsos positivos em 7 negativos**, em 17 casos sintéticos. IC 95% da FNR 39,68%–89,22%. IC 95% da FPR 0%–35,43%. Tracker perdeu 3/4 e Dirija Bem 4/6. O ensaio avalia score isolado, com amostra pequena. | Avaliar detectores por fonte, classe e severidade, usando conjunto maior rotulado e revisão operacional. Medir separadamente detecção, triagem da IA e qualidade da ação proposta. |
| A06 · Alta | Vida do processo, prontidão e saúde da operação dão respostas diferentes. | No ensaio anterior com a configuração compartilhada, `live=200`, `ready=503` e 2 bloqueios. O exercício R7 isolado passou com estados sintéticos de componentes e migrations selecionadas até 066, sem a 064. O painel de saúde existe, mas a busca por consumidores de `update_component` encontrou apenas sua própria definição. | Medir prontidão com as duas fontes, assinalar workers reais e provar recuperação no mesmo schema usado no fluxo integrado. |
| A07 · Alta | Fila e comunicação têm prova de componentes. A operação do início ao fim segue pendente. | Existem notificação interna, aprovação, retry, fila de falhas, opt-out, cooldown e recibos locais. Worker padrão recupera leases e expira silêncio. Os documentos da etapa 6.10 registram que cada canal precisa de executor para consumir pendências. LLM, voz e mensagem hospedados não foram homologados. | Provar publicação única da ação simulada a partir de decisão aprovada. Depois ensaiar provedores e canais em sandbox, com recibo, limitação de tentativa, tratamento de retorno e revisão de casos críticos. |
| A08 · Governança | A documentação usa “concluída” para implementação, teste isolado, validação parcial e decisão. | A seção 6 do plano incremental ainda diz seis tarefas, o cabeçalho diz uma etapa formal, o registro final diferencia R7 humana e GO sintético. A matriz de telas, com data recente, ainda lista sensores, IA e canais como inexistentes, embora haja componentes e tela hoje. | Usar a matriz desta auditoria como avaliação do ponto atual e manter registro único de aceite por ambiente, com data, código, dados e resultado. |

Rastreabilidade dos achados: [migration 064](../aitrackdatadrivr/migrations/064_create_tenant_scope.sql), [correlacionador](../aitrackdatadrivr/server/incident_correlator.py), [motor comportamental](../aitrackdatadrivr/server/behavioral_engine.py), [inicializador](../aitrackdatadrivr/run.py), [worker da IA](../aitrackdatadrivr/server/agent_analysis_worker.py), [API Dirija Bem](../aitrackdatadrivr/server/dirijabem_api.py), [R4](VALIDACAO_R4_2026-11-26.md), [R5](VALIDACAO_R5_2026-11-26.md) e [saúde](../aitrackdatadrivr/server/health_service.py).

## 4. O que existe por área

| Área | Implementação encontrada | Validação e lacuna de aceite |
|---|---|---|
| Tracker e App 1 | Socket, parsers Maxtrack/Suntech/Queclink, posição, mapa, histórico e simulador de dez dispositivos. Existe gerador determinístico de cenários. | Posição de teste exibida no App 2 a partir de SQL, parseadores e simulador cobertos pela suíte. App 1 com teste e build aprovados. Fluxo novo Tracker → evento → incidente interrompido em A01. |
| Dirija Bem | Replay e simulador contínuo, viagens, integração incremental de posições para cerca e rota, identidade de motorista/origem. | Há evidência anterior de ingestão e replay específicos. Cobertura da direção perigosa ponta a ponta em monitores permanece aberta. A busca por chamadas normais de `correlate_episode` encontrou o motor Tracker. Casos de fusão com Dirija Bem aparecem nos testes do correlacionador. A lista fixa é A04. |
| Dados simulados | Dados gerados pelos simuladores podem estar persistidos em Tracker e Dirija Bem. Cadastro tem fontes, motoristas, placas e veículos. | Consulta anterior encontrou 10 identificadores do simulador Tracker e 11 códigos Dirija Bem nas 10 placas sintéticas analisadas, com 93.044 viagens. É uma contagem de identificadores/usuários nesse recorte. O total de 7.500 veículos e a quantidade de empresas simuladas seguem sem confirmação. |
| Cercas | Editor com mouse e alternativa por teclado/coordenadas, círculo, polígono, geometrias versionadas, rascunho/ativo/inativo/arquivo, atribuições por veículo/motorista/grupo, agenda, confirmação e permanência. Guarda central em `monitoramento`. | Testes anteriores de geometrias, transições e replay. Círculo e polígono desenhados com o mouse, cada POST retornou 201 e a consulta confirmou dois registros no banco operacional. A correlação automática com incidente tem a regressão A01. |
| Patrimônio e sensores | Catálogo de capacidades, ingestão de leitura, estado/idade/origem, política de detector, armado/desarmado, bateria, alimentação e offline contextual. Contrato de comando com confirmação, autorização e timeout. | Casos unitários e simulações de GPS, ignição, alimentação e silêncio registrados. Ativar uma política habilita avaliação de software. Ativação física depende de função comprovada do hardware. Falta homologar fusão de sinais de roubo, dispositivos e taxas de erro. Uma saída de cerca é evidência de violação da regra configurada. |
| Incidentes | Lista, detalhe, timeline, filtros de origem e severidade, reconhecimento, assumir, comentário, classificação de erro e registro de falso negativo, máquina de estados com versão e chaves idempotentes. | Lista com registro sintético persistido renderizou no navegador. Provas anteriores de transação e concorrência. Formação automática e revisão cruzada no schema atual ainda bloqueadas. |
| Agentes de IA | Monitores e agentes têm cadastro, alvo e configuração versionada. Adaptadores Anthropic/OpenAI, ferramentas de leitura, contexto, schema de decisão, evidências, confiança, fila, ledger, simulação, política e tomada de controle. | R5 validou contratos e fallback com SDKs de teste. O avaliador dourado cobriu 12 casos × 3 repetições de um baseline determinístico. A escolha de modelo, seu desempenho real e o disparo após incidente estão em aberto. |
| Ações e canais | Notificação interna, templates, contatos, políticas de horário/tentativas, aprovação humana, timeline, mensagem e voz em sandbox, análise da resposta, reprocessamento e opt-out. | Aprovação local de máquina de estados e adapters. Nenhuma entrega externa validada. Falta integrar o ciclo da decisão à execução, e provar a resposta e o escalonamento. |
| Rotas e análises | API de rota e corredor versionados, atribuição e vigência, desvio/parada, replay, comparação temporal, exposição, relatórios por fonte, SLA e exportação. | Testes de componente e endpoints. Integração de geração de relatório com escopo UI-8.3 precisa de revisão. Agendamento tem registro e estado bloqueado, sem prova de consumo automático e entrega. O replay solicita ID de execução na interface visitada. |
| Operação e governança | Login, sessão, CSRF, RBAC, trilha de auditoria, saúde, métricas, alertas técnicos, contingência e recuperação. | Login real e navegação autenticada aprovados em ambiente descartável. Escopo por empresa, saúde automática, acessibilidade por leitor de tela, carga no ambiente alvo, recuperação humana e aprovações do piloto pendentes. |

### Como a IA entraria na operação

O detector registra uma observação com origem, hora e contexto. A camada de incidentes abre ou atualiza o caso. A fila coloca o caso diante de um agente autorizado. O modelo recebe posições recentes, regra da cerca, status das fontes, histórico do veículo e evidências permitidas. Ele devolve classificação, confiança, justificativa e proposta, como continuar observando, notificar o operador, pedir confirmação ao responsável ou escalar. A política do sistema decide se a proposta pode virar ação. A execução guarda tentativa, recibo, resposta, falha e transferência para humano.

A sequência acima descreve o comportamento exigido. O código e os testes cobrem partes dela. O próximo aceite técnico exige observá-la em um único cenário, da telemetria até um recibo local, com configuração e decisão visíveis no App 2.

## 5. Validação executada e evidência anterior

| Verificação | Resultado desta auditoria | Alcance |
|---|---|---|
| Backend ativo, suíte completa de testes coletados | **577 passaram, 12 ignorados**, um aviso de reescrita do pytest | MySQL bloqueado na suíte geral, rede Python limitada a loopback. Os 12 casos opt-in de integração não contam como aprovados. O teste local de restauração anterior integra essa contagem. |
| App 1 | **1 teste e build TypeScript/Vite aprovados** | A navegação do App 1 com frota e mapa autenticados permanece sem repetição visual nesta auditoria. |
| App 2 | **98 testes em 22 arquivos e build aprovados** | Aviso de chunk principal de aproximadamente 574 kB. |
| App 2 com Chromium / Playwright | **11 abas visitadas após login**, zero exceções JavaScript de página registradas | API real isolada e dados persistidos de teste. Tiles externos bloqueados no ensaio. Criação de círculo e polígono pelo mouse resultou em dois HTTP 201 e dois registros. A execução visual comprova tela, contrato e interações selecionadas. |
| MariaDB com schema atualizado | **Falha de correlação reproduzida** | Migrações operacionais 010–067 aplicadas em instância descartável, com base mínima Tracker e credencial exclusiva do socket privado. |
| R7 técnico repetido | **Aprovado no commit publicado** | Duas instâncias privadas. Backup de 91.481 bytes, linhas/triggers iguais, zero perda no recorte e zero duplicatas no replay. Dois leases resolvidos e zero na repetição. Ready após restart 0,699 s, restore 1,146 s e rollback 0,525 s. Schema reduzido e estados de saúde preparados pelo próprio ensaio. |
| Cenários de detecção do score | **R4 reprovado para gatilho isolado** | Relatório anterior com amostra e intervalos. Sem alegação de taxa representativa em frota real. |
| LLM, mensagem e voz | **Contrato e sandbox local validados anteriormente** | R5 registrou 83 testes, sem chamada a API externa. Prova sintética da qualidade do modelo e aceite de serviço hospedado continuam em aberto. |
| Auditoria de dependências e exposição | **Evidência anterior de R1–R3** | R1 eliminou achados então reportados nos frontends. A auditoria atual executou builds e testes, sem novo scan externo. A revisão de segurança é defensiva e documental. |

### Percurso autenticado no App 2

| Tela | O que apareceu ou foi exercitado |
|---|---|
| Dashboard | Seletor Tracker com veículo sintético do banco, seletor Dirija Bem fixo, KPIs e mapa com gerenciamento de cerca. |
| Timeline | Filtros por origem, tipo, severidade e período, com estado vazio coerente com a ausência de eventos duráveis. |
| Análises | Filtros por fontes e intervalo, comparativo anterior e estado vazio. |
| Monitores AI | Carregou lista operacional vazia no fixture. Configuração de monitor e análise autônoma ficam para prova com alvos provisionados. |
| Agentes | Configuração versionada, campo de provedor/modelo, ferramentas, simulação e limites. |
| Execuções IA | Ledger com filtros, sem execução no banco iniciado para o ensaio visual. |
| Notificações | Caixa persistida com estado vazio no recorte visual. |
| Incidentes | Fila com incidente sintético persistido e classificação de falso negativo exposta. |
| Eventos | Catálogo e estatísticas consultados da API. O fixture levou o catálogo comportamental básico do Tracker. |
| Replay | Tela de reprodução exibida. A prova da viagem completa exige uma execução preenchida para reproduzir. |
| Saúde | Painel carregou estado degradado com fontes desconhecidas no banco isolado. |

## 6. R1–R8, estado reconciliado

| Etapa | Evidência/decisão | Ainda falta |
|---|---|---|
| 1/8 · R1 | Frontends migrados do CRA para Vite, dependências auditadas e build/testes aprovados. | Repetir medição no pacote efetivamente publicado antes de piloto. |
| 2/8 · R2 | Credenciais dispensadas pelo proprietário nesta rodada de testes. | O tratamento histórico fica para o escopo de eventual implantação. |
| 3/8 · R3 | Regressão e análise estática no escopo local de simulação. | Aceite do ambiente publicado e seu TLS são requisitos da implantação. |
| 4/8 · R4 | Medição concluída, com reprovação do score como gatilho único. | Cobertura representativa e decisão operacional por classe e severidade. |
| 5/8 · R5 | Agentes e ações aprovados nos testes locais de componente. | Orquestração em runtime e homologação do modelo e canais externos em sandbox. |
| 6/8 · R6 | Testes automatizados de foco, contraste e login. A auditoria atual percorreu as abas autenticadas. | Operador com leitor de tela, percurso por teclado e aceite dos fluxos críticos. |
| 7/8 · R7 | Recuperação técnica isolada aprovada e repetida. **Etapa humana em aberto.** | Dois operadores e um supervisor executam o roteiro com evidências. A operação aprova o tempo máximo para recuperar (RTO) e a perda de dados tolerada (RPO). Proposta existente: 15 minutos e zero registros confirmados. |
| 8/8 · R8 | **Decisão emitida:** GO sintético. NO-GO para piloto com dados, frota ou destinatários reais. | Reabrir a decisão para operação real quando os critérios de aceite tiverem evidência e responsáveis. |

Referências: [decisão atual](GO_TESTES_CONTROLADOS_2026-11-28.md), [revisão R8](VALIDACAO_R8_2026-11-27.md), [roteiro R7](EXERCICIO_OPERACIONAL_R7.md) e [validação técnica R7](VALIDACAO_R7_PREFLIGHT_2026-11-26.md).

## 7. Ordem de execução após a auditoria

Cada item pode começar com uma fatia de 10 a 30 minutos, com checkpoint antes da implementação e atualização do registro incremental após o aceite. As homologações podem exigir mais de uma fatia e dependem das pessoas responsáveis.

| Ordem | Trabalho | Primeira fatia e prova de aceite |
|---|---|---|
| 1 | Corrigir persistência de incidentes e preservar telemetria | Reproduzir em teste MariaDB com 064, definir a resolução confiável de propriedade por fonte/identidade e cobrir comportamento e cerca. Provar evento durável, incidente único, replay sem duplicação e tratamento explícito de vínculo ausente. |
| 2 | Fechar o ciclo dos dois simuladores e retirar cadastro fixo | Preparar veículo Tracker e motorista Dirija Bem em banco isolado. Provar posições, viagem, saída de cerca e evento de direção perigosa com IDs, origem, API e tela. Exercitar incidentes retidos e monitorar prontidão. |
| 3 | Ligar o agente ao incidente e provar a ação local | Configurar agente de teste e ativar o consumidor supervisionado. Provar incidente → job → decisão → ação permitida → recibo local, e casos de timeout, duplicata, revisão, escalonamento interno e tomada de controle. |
| 4 | Fechar as lacunas do ambiente de homologação | Priorizar matriz de propriedade em veículos, monitores, agentes, relatórios, exportação e fila. Validar funções com duas empresas sintéticas, credenciais de teste, navegação e acessibilidade. |
| 5 | Exercitar R7 com a equipe e medir a detecção | Registrar os oito cenários com dois operadores e supervisor. Aprovar metas de recuperação. Reavaliar falsos positivos e negativos de detectores e desempenho do modelo escolhido. |
| 6 | Reavaliar a decisão R8 para frota real | Homologar provedores e canais, atestar segurança/privacidade e desempenho no ambiente alvo, aprovar grupo, suporte, responsáveis e critérios de parada. |

**Primeira correção de engenharia recomendada:** A01, seguida de uma prova ponta a ponta de ambas as fontes. **Próxima etapa formal do plano:** R7, quando houver ambiente preparado e as três pessoas para executar o exercício. O estado de piloto real permanece NO-GO.

## Anexo A. Matriz das 74 tarefas

**Demonstrado** indica prova direta desta auditoria ou regressão específica relevante. **Componente** indica implementação com evidência de teste localizada. **Parcial** indica desvio de escopo ou prova complementar pendente. **Reprovado** indica critério operacional que falhou. **Decisão** indica deliberação registrada. Os estados são da auditoria. A coluna de evidência aponta para registros históricos, que descrevem a implementação e seus testes na data de cada entrega. A classificação resultou em 11 itens demonstrados, 41 com prova de componente, 18 parciais, 3 reprovados e 1 decisão. Essas contagens descrevem as evidências disponíveis para cada tarefa.

### Cercas

| Tarefa | Requisito | Estado e lacuna | Evidência |
|---|---|---|---|
| 1/74 · 3.10 | Integrar episódios de cerca aos incidentes. | **Reprovado.** A criação do incidente falha no schema atualizado. Reter e reprocessar episódios só após corrigir propriedade. | [Registro](../PLANO_INCREMENTAL_OPERACAO_REAL.md#L57) |
| 2/74 · 3.11 | Criar replay de teste de cruzamento. | **Parcial.** Replay determinístico cobriu três cenários em prova anterior. Repetir com 064 e verificar incidente real. | [Registro](../PLANO_INCREMENTAL_OPERACAO_REAL.md#L58) |
| 3/74 · 3.12 | Mostrar cercas e estado no mapa ao vivo. | **Parcial.** Camada e API abriram. Repetir com atribuição ativa e transição alimentada por cada fonte. | [Registro](../PLANO_INCREMENTAL_OPERACAO_REAL.md#L59) |

### Verdade e segurança da interface

| Tarefa | Requisito | Estado e lacuna | Evidência |
|---|---|---|---|
| 4/74 · 0.1 | Criar indicador global de ambiente. | **Demonstrado.** Badge de ambiente usa o runtime. Validar proveniência por registro no fluxo misto. | [Registro](../PLANO_INCREMENTAL_OPERACAO_REAL.md#L65) |
| 5/74 · 0.2 | Eliminar seções alimentadas por mock. | **Parcial.** Fixtures visuais centrais removidas. API de usuários Dirija Bem ainda devolve uma lista fixa. | [Registro](../PLANO_INCREMENTAL_OPERACAO_REAL.md#L66) |
| 6/74 · 0.3 | Remover fallback silencioso no detalhe do monitor. | **Demonstrado.** Contrato de falha explícita e retry coberto em testes. A prova autenticada carregou lista vazia. | [Registro](../docs/VALIDACAO_UI_0_3_2026-11-17.md) |
| 7/74 · 0.4 | Criar estado comum de erro, vazio e carregamento. | **Demonstrado.** Estados vazios renderizaram; carregamento/erro e dado anterior têm cobertura de componentes. | [Registro](../docs/VALIDACAO_UI_0_4_2026-11-17.md) |
| 8/74 · 0.5 | Centralizar base URL e cliente HTTP. | **Demonstrado.** Cliente e base centralizados. Builds passaram. Configuração de implantação pertence ao pacote alvo. | [Registro](../docs/VALIDACAO_UI_0_5_2026-11-17.md) |
| 9/74 · 0.6 | Impedir URL hardcoded em componentes novos. | **Demonstrado.** Fronteira estática nos componentes e URL de tiles em configuração. | [Registro](../docs/VALIDACAO_UI_0_6_2026-11-17.md) |
| 10/74 · 0.7 | Documentar matriz tela → endpoint → fonte → modo. | **Parcial.** Matriz existe. Atualizar sensores, agentes, canais e respectivas lacunas de runtime. | [Registro](../MATRIZ_INTERFACE_ENDPOINTS_FONTES.md) |
| 11/74 · 0.8 | Separar Tracker e Dirija Bem mantendo visão unificada. | **Parcial.** Visão e origem disponíveis. Falta provar os registros de ambas as fontes no ensaio atual. | [Registro](../docs/VALIDACAO_UI_0_8_2026-11-17.md) |

### Sensores e patrimônio

| Tarefa | Requisito | Estado e lacuna | Evidência |
|---|---|---|---|
| 12/74 · 4.1 | Catalogar capacidades por protocolo/dispositivo. | **Componente.** Catálogo versionado separa capacidade confirmada, indisponível e desconhecida. Validar modelos em bancada. | [Registro](../docs/VALIDACAO_UI_4_1_2026-11-17.md) |
| 13/74 · 4.2 | Criar modelo de sensor e leitura. | **Componente.** Ingestão grava leituras normalizadas por capacidade comprovada. Testar carga e deduplicação no alvo. | [Registro](../docs/VALIDACAO_UI_4_2_2026-11-17.md) |
| 14/74 · 4.3 | Criar modelo de política de detector. | **Componente.** Versão, escopo, atividade e auditoria em SQL. Revalidar herança e efeito no detector integrado. | [Registro](../docs/VALIDACAO_UI_4_3_2026-11-17.md) |
| 15/74 · 4.4 | Criar aba Sensores do veículo. | **Componente.** Aba Mapa/Sensores e API v1 presentes. Aceite com veículo e leituras persistidas no browser segue aberto. | [Registro](../docs/VALIDACAO_UI_4_4_2026-11-17.md) |
| 16/74 · 4.5 | Exibir valor, saúde, origem e última leitura. | **Componente.** Valor, unidade, idade, origem, qualidade e horários. Aceitar relógios e lacunas por dispositivo. | [Registro](../docs/VALIDACAO_UI_4_5_2026-11-17.md) |
| 17/74 · 4.6 | Ativar política, não hardware inexistente. | **Componente.** Ativar política controla detecção. Hardware exige capacidade e integração confirmadas. | [Registro](../docs/VALIDACAO_UI_4_6_2026-11-17.md) |
| 18/74 · 4.7 | Criar estados armado/desarmado. | **Componente.** Estado patrimonial e histórico versionados. Falta ensaio com configuração real de operação. | [Registro](../docs/VALIDACAO_UI_4_7_2026-11-17.md) |
| 19/74 · 4.8 | Detectar alimentação removida e bateria baixa. | **Componente.** Histerese para energia/bateria com política e veículo armado. Integrar ao cenário de incidente. | [Registro](../docs/VALIDACAO_UI_4_8_2026-11-17.md) |
| 20/74 · 4.9 | Detectar offline contextualizado. | **Componente.** Worker supervisionado e contexto de integração/ignição/manutenção. Provar comportamento em indisponibilidade realista. | [Registro](../docs/VALIDACAO_UI_4_9_2026-11-17.md) |
| 21/74 · 4.10 | Definir contrato de comando e confirmação. | **Componente.** Estados e ACK/NACK simulados. Transporte físico por protocolo continua pendente. | [Registro](../docs/VALIDACAO_UI_4_10_2026-11-17.md) |
| 22/74 · 4.11 | Reforçar autorização para comandos críticos. | **Componente.** Papel, frase, motivo e aprovação de segundo operador. Homologar com hardware e escopo de acesso. | [Registro](../docs/VALIDACAO_UI_4_11_2026-11-17.md) |
| 23/74 · 4.12 | Criar simulador de sinais suportados. | **Componente.** Cenários de sinais por protocolo. Reexecutar dentro da trilha integrada. | [Registro](../docs/VALIDACAO_UI_4_12_2026-11-17.md) |

### Agentes de IA

| Tarefa | Requisito | Estado e lacuna | Evidência |
|---|---|---|---|
| 24/74 · 5.1 | Versionar configuração do agente. | **Componente.** Configuração tem versão e auditoria. Revalidar isolamento por empresa. | [Registro](../docs/VALIDACAO_UI_5_1_2026-11-18.md) |
| 25/74 · 5.2 | Persistir execuções e decisões. | **Componente.** Execuções e decisões têm ledger. Falta geração automática no runtime padrão. | [Registro](../docs/VALIDACAO_UI_5_2_2026-11-18.md) |
| 26/74 · 5.3 | Definir decisão estruturada da IA. | **Componente.** Schema e validação rejeitam saída inválida. Falta homologar qualidade semântica do modelo. | [Registro](../docs/VALIDACAO_UI_5_3_2026-11-18.md) |
| 27/74 · 5.4 | Implementar provedor de IA por interface. | **Componente.** Anthropic/OpenAI exercitados com SDK de teste. Modelo e fornecedor ainda precisam de aceite. Os SDKs seguem comentados no manifesto base. | [Registro](../docs/VALIDACAO_UI_5_4_2026-11-18.md) |
| 28/74 · 5.5 | Implementar timeout, fallback e circuit breaker. | **Componente.** Timeout, fallback e circuit breaker têm testes. Medir degradação no worker contínuo. | [Registro](../docs/VALIDACAO_UI_5_5_2026-11-18.md) |
| 29/74 · 5.6 | Criar ferramentas somente leitura. | **Componente.** Ferramentas retornam contexto de leitura. Rever escopo de empresa e origem. | [Registro](../docs/VALIDACAO_UI_5_6_2026-11-18.md) |
| 30/74 · 5.7 | Criar política de ferramentas por agente. | **Componente.** Políticas de ferramenta versionadas. Provar os limites na orquestração real. | [Registro](../docs/VALIDACAO_UI_5_7_2026-11-18.md) |
| 31/74 · 5.8 | Criar níveis de autonomia. | **Componente.** Níveis e precedência de risco validados localmente. Ações críticas dependem de revisão. | [Registro](../docs/VALIDACAO_UI_5_8_2026-11-18.md) |
| 32/74 · 5.9 | Criar worker de análise de incidente. | **Parcial.** Fila e process_one existem. Inicialização e disparo automático após incidente estão abertos. | [Registro](../docs/VALIDACAO_UI_5_9_2026-11-19.md) |
| 33/74 · 5.10 | Persistir evidências, decisão e confiança. | **Componente.** Evidências, decisão, confiança e hash no ledger. Provar trilha íntegra para incidente novo. | [Registro](../docs/VALIDACAO_UI_5_10_2026-11-19.md) |
| 34/74 · 5.11 | Criar tela de configuração do agente. | **Demonstrado.** Tela de configuração abriu com API. Persistência e ativação de agente foram cobertas em testes anteriores. | [Registro](../docs/VALIDACAO_UI_5_11_2026-11-19.md) |
| 35/74 · 5.12 | Criar tela de execuções e decisões. | **Demonstrado.** Tela de execuções e filtros abriu. Neste ensaio, nenhum run foi produzido pelo sistema. | [Registro](../docs/VALIDACAO_UI_5_12_2026-11-19.md) |
| 36/74 · 5.13 | Implementar pausar e assumir manualmente. | **Componente.** Pausa e tomada de controle têm contrato. Provar disputa e autoria no exercício humano. | [Registro](../docs/VALIDACAO_UI_5_13_2026-11-19.md) |
| 37/74 · 5.14 | Criar modo simulação sem ações externas. | **Componente.** Recibo simulado em SQL. Falta atravessar todo o ciclo no runtime padrão. | [Registro](../docs/VALIDACAO_UI_5_14_2026-11-19.md) |
| 38/74 · 5.15 | Avaliar com casos esperados. | **Parcial.** 12 casos do baseline determinístico aprovados. Falta ensaio com modelo externo e revisão humana. | [Registro](../docs/VALIDACAO_UI_5_15_2026-11-19.md) |

### Ações e comunicação

| Tarefa | Requisito | Estado e lacuna | Evidência |
|---|---|---|---|
| 39/74 · 6.1 | Criar migration da fila de ações. | **Componente.** Estrutura de fila e trilha com referências, estado e idempotência. | [Registro](../docs/VALIDACAO_UI_6_1_2026-11-19.md) |
| 40/74 · 6.2 | Implementar máquina de estados e idempotência. | **Componente.** Transições e retries testados. Falta comprovar efeito único do executor ponta a ponta. | [Registro](../docs/VALIDACAO_UI_6_2_2026-11-19.md) |
| 41/74 · 6.3 | Criar notificação interna. | **Demonstrado.** Caixa interna carregou sem itens. Criação persistida usa prova anterior de componente. | [Registro](../docs/VALIDACAO_UI_6_3_2026-11-19.md) |
| 42/74 · 6.4 | Integrar mensagem em sandbox. | **Parcial.** Sandbox HTTP em loopback e recibo. Falta serviço sandbox independente. | [Registro](../docs/VALIDACAO_UI_6_4_2026-11-19.md) |
| 43/74 · 6.5 | Persistir entrega, leitura e resposta. | **Componente.** Eventos de provedor normalizados. Testar entrega, leitura e resposta no fornecedor aprovado. | [Registro](../docs/VALIDACAO_UI_6_5_2026-11-19.md) |
| 44/74 · 6.6 | Criar templates versionados. | **Componente.** Templates e versões presentes. Validar conteúdo aprovado e variáveis em cenário operacional. | [Registro](../docs/VALIDACAO_UI_6_6_2026-11-19.md) |
| 45/74 · 6.7 | Criar contatos e escalonamento. | **Componente.** Contatos, consentimento e ordem de escalonamento modelados. Validar com operação. | [Registro](../docs/VALIDACAO_UI_6_7_2026-11-19.md) |
| 46/74 · 6.8 | Criar solicitação/aprovação humana. | **Componente.** Aprovação explícita, expiração e versão. Testar aplicação com operador e supervisor. | [Registro](../docs/VALIDACAO_UI_6_8_2026-11-19.md) |
| 47/74 · 6.9 | Criar timeline de ações no incidente. | **Componente.** Timeline de ação projetada no detalhe. Falta traçar um ciclo completo com recibo e resposta. | [Registro](../docs/VALIDACAO_UI_6_9_2026-11-19.md) |
| 48/74 · 6.10 | Implementar retentativas e fila de falhas. | **Demonstrado.** R7 técnico resolveu retry e dead-letter uma vez. Consumo por canal continua em aberto. | [Registro](../docs/VALIDACAO_UI_6_10_2026-11-19.md) |
| 49/74 · 6.11 | Integrar voz em sandbox. | **Parcial.** Roteiro e recibo em sandbox local, sem telefonia real. | [Registro](../docs/VALIDACAO_UI_6_11_2026-11-19.md) |
| 50/74 · 6.12 | Transcrever e classificar resposta. | **Parcial.** Orquestração de transcrição/classificação com clientes de teste. Qualidade e provedor pendentes. | [Registro](../docs/VALIDACAO_UI_6_12_2026-11-19.md) |
| 51/74 · 6.13 | Limitar tentativa, horário e custo. | **Componente.** Política impede contatos fora dos limites testados. Medir custo com canal/provider homologado. | [Registro](../docs/VALIDACAO_UI_6_13_2026-11-19.md) |
| 52/74 · 6.14 | Testar opt-out, falha e ausência de resposta. | **Componente.** Recusa, falha e silêncio cobertos em testes. Exercitar em ambiente sandbox de destino. | [Registro](../docs/VALIDACAO_UI_6_14_2026-11-24.md) |

### Rotas, análises e gestão

| Tarefa | Requisito | Estado e lacuna | Evidência |
|---|---|---|---|
| 53/74 · 7.1 | Criar CRUD de rotas e corredor. | **Componente.** CRUD e corredor versionados. Revalidar ciclo com fonte/dados sintéticos atuais. | [Registro](../docs/VALIDACAO_UI_7_1_2026-11-24.md) |
| 54/74 · 7.2 | Criar atribuição e janela de execução. | **Componente.** Atribuição com vigência congela rota. Validar janela e fuso no ensaio de viagem. | [Registro](../docs/VALIDACAO_UI_7_2_2026-11-24.md) |
| 55/74 · 7.3 | Detectar desvio e parada não planejada. | **Componente.** Regras de desvio/parada existem. Repetir com as duas fontes e correlação após 064. | [Registro](../docs/VALIDACAO_UI_7_3_2026-11-25.md) |
| 56/74 · 7.4 | Criar replay de viagem. | **Parcial.** Tela abriu e solicita execução; validação de reprodução de viagem ficou no histórico. | [Registro](../docs/VALIDACAO_UI_7_4_2026-11-25.md) |
| 57/74 · 7.5 | Adicionar período e comparação às análises. | **Demonstrado.** Filtro e comparação renderizaram e responderam pela API no recorte vazio. | [Registro](../docs/VALIDACAO_UI_7_5_2026-11-25.md) |
| 58/74 · 7.6 | Normalizar comportamento por distância/tempo. | **Componente.** Exposição versionada e ausência explícita. Calibrar com velocidade, duração e lacunas reais. | [Registro](../docs/VALIDACAO_UI_7_6_2026-11-25.md) |
| 59/74 · 7.7 | Criar relatórios por Tracker e Dirija Bem. | **Parcial.** Relatórios por fonte e persistência projetados. Reconciliar tenant obrigatório no caminho de gravação. | [Registro](../docs/VALIDACAO_UI_7_7_2026-11-25.md) |
| 60/74 · 7.8 | Criar indicadores de SLA e automação. | **Componente.** Mediana/p95 e contadores por status. Validar com incidente e ações representativos. | [Registro](../docs/VALIDACAO_UI_7_8_2026-11-25.md) |
| 61/74 · 7.9 | Criar exportação e agendamento. | **Parcial.** Exportação CSV/JSON implementada e agenda persistida. Execução automática e entrega permanecem pendentes. | [Registro](../docs/VALIDACAO_UI_7_9_2026-11-25.md) |
| 62/74 · 7.10 | Validar score com amostra conhecida. | **Reprovado.** Score isolado com FNR 70% em R4. Usar evidências independentes na decisão. | [Registro](../docs/VALIDACAO_UI_7_10_2026-11-25.md) |

### Operação e governança

| Tarefa | Requisito | Estado e lacuna | Evidência |
|---|---|---|---|
| 63/74 · 8.1 | Implementar autenticação. | **Demonstrado.** Login real, sessão e navegação no App 2 isolado. Recuperação por canal e deploy seguro por validar. | [Registro](../docs/VALIDACAO_UI_8_1_2026-11-25.md) |
| 64/74 · 8.2 | Implementar papéis e permissões. | **Componente.** Catálogo RBAC e regras. Completar testes por papel e cobertura de todos os recursos. | [Registro](../docs/VALIDACAO_UI_8_2_2026-11-25.md) |
| 65/74 · 8.3 | Implementar isolamento por empresa. | **Reprovado.** Escopo parcial. Persistência e consultas revisadas têm incompatibilidades com 064. | [Registro](../docs/VALIDACAO_UI_8_3_2026-11-25.md) |
| 66/74 · 8.4 | Criar auditoria consultável. | **Componente.** Auditoria consultável e imutável. Cobrir caminhos legados, workers e relatórios. | [Registro](../docs/VALIDACAO_UI_8_4_2026-11-25.md) |
| 67/74 · 8.5 | Criar painel de integrações e saúde. | **Parcial.** Tela de saúde e endpoints separados. Prontidão integrada bloqueada. | [Registro](../docs/VALIDACAO_UI_8_5_2026-11-25.md) |
| 68/74 · 8.6 | Adicionar métricas, logs e alertas técnicos. | **Componente.** Logs estruturados, métricas e alertas. Validar sinais dos workers e notificações operacionais. | [Registro](../docs/VALIDACAO_UI_8_6_2026-11-25.md) |
| 69/74 · 8.7 | Executar teste de carga e recuperação. | **Parcial.** Harness e R7 isolado aprovados. Falta carga realista dos dois simuladores e do alvo. | [Registro](../docs/VALIDACAO_UI_8_7_2026-11-25.md) |
| 70/74 · 8.8 | Auditar segurança e privacidade. | **Parcial.** Auditoria de segurança registrada. Histórico e implantação real seguem abertos. | [Registro](../docs/VALIDACAO_UI_8_8_2026-11-25.md) |
| 71/74 · 8.9 | Executar teste de acessibilidade. | **Parcial.** Acessibilidade automatizada e navegação autenticada básica. Falta usuário com tecnologia assistiva. | [Registro](../docs/VALIDACAO_UI_8_9_2026-11-25.md) |
| 72/74 · 8.10 | Executar teste operacional com playbooks. | **Parcial.** Roteiro e preflight aprovados. Dois operadores e supervisor ainda precisam executá-lo. | [Registro](../docs/PLAYBOOKS_OPERACIONAIS.md) · [Registro](../docs/VALIDACAO_UI_8_10_2026-11-25.md) |
| 73/74 · 8.11 | Publicar runbook e contingência. | **Componente.** Runbook disponível e validado sintaticamente. Aceite no ambiente alvo pertence à R7. | [Registro](../docs/RUNBOOK_OPERACAO_CONTINGENCIA.md) · [Registro](../docs/VALIDACAO_UI_8_11_2026-11-25.md) |
| 74/74 · 8.12 | Decidir liberação de produção por grupo piloto. | **Decisão.** GO sintético e NO-GO real. Reavaliar depois das pendências técnicas e humanas. | [Registro](../docs/DECISAO_PILOTO_CONTROLADO_2026-11-25.md) |

## Anexo B. Handoff e requisitos anteriores às 74 tarefas

O handoff tem **37 itens T0.1–T4.7** distribuídos em cinco fases. As 74 entradas posteriores são tarefas de evolução, ligadas a requisitos e critérios de aceitação. A matriz abaixo resolve entregas que foram substituídas por outra arquitetura ou cujo aceite ficou em aberto.

| Handoff | Entrega atual | Lacuna ou desvio |
|---|---|---|
| T0.1 | Runner e migrations existentes. | Validar instalação em ambiente limpo com manifesto consolidado. Os SDKs de IA permanecem comentados em `requirements-monitors.txt`. |
| T0.2–T0.3 | Configuração central por ambiente e imports relativos no código ativo revisado. | Revisão de docs e histórico fica no escopo de implantação. A referência `DB_CONFIG` no motor publicado tem correção anterior apenas local. |
| T0.4–T0.6 | Janela de score, limites de histórico, episódios por tempo/histerese e testes. | Medição de qualidade R4 reprovou score isolado. Repetir sob carga e dados rotulados representativos. |
| T0.7–T0.8 | Persistência de evento/score, restauração, catálogo e estatísticas. | Escrita comportamental ainda síncrona nesse caminho. Transação atual reverte no erro da correlação. Medir volumes, atraso e latência dos endpoints no alvo. |
| T0.9–T0.11 | Simulador contínuo com perfis e cenários, motor coberto pela suíte. | Falta ensaio atual de 2 h com os dois simuladores, RSS abaixo de 400 MB e zero descarte, conforme aceite original. |
| T1.1–T1.2 | Store operacional de monitores, alvos, análises/alertas e função de análise por regras. Incidentes substituem os alertas da interface antiga. | Confirmar migração, população de alvos das duas fontes e periodicidade em execução. |
| T1.3–T1.6 | Código de loop, APIs de monitor e evidências de integração histórica. | Loop ausente no `run.py`. Endpoint de disparo/estado do motor previsto no handoff não aparece nas rotas atuais. Revalidar cooldown dos alertas e comportamento em runtime. |
| T2.1–T2.3 | Arquitetura de provedor e configuração versionada substitui o `llm_client` específico inicialmente proposto. | Pacote, chave de sandbox e versão do modelo precisam de decisão operacional. Escolha de um modelo mencionada no handoff não comprova configuração ativa. |
| T2.4–T2.6 | Worker de incidente, contexto, decisão estruturada, ledger, API e tela substituem retorno acoplado à análise antiga. | Ligar produção de job e consumidor supervisionado. Validar modelo externo, custo, fallback e interface da trilha em um único cenário. |
| T3.1–T3.2 | Contratos e fila operacional de incidentes, com estado, filtros e ações. | Repetir detalhe e mutações na interface com papéis e massa representativa. |
| T3.3–T3.4 | Dashboard e detalhe de monitor buscam endpoints, com alvos e eventos. Configuração de agente vive na aba Agentes. | Aceitar fluxo de configuração → análise automática → evidência na UI. Validar gestão e cobertura por alvo/fonte. |
| T3.5–T3.7 | Catálogo da API, remoção dos mocks visuais principais, navegação e builds. | Lista fixa Dirija Bem permanece. App 1 ainda precisa de roteiro visual autenticado com mapa, lista e fonte Dirija Bem. |
| T4.1–T4.2 | Ignição e energia normalizadas conforme o protocolo. Há família comportamental, detectores patrimoniais e catálogo operacional. | Pânico depende de protocolo/modelo confirmados. Distração exige sensor. Colisão, fadiga, agressividade combinada e manutenção preventiva carecem de evidência de aceite completo. |
| T4.3 | Cerca central circular/poligonal, versionamento, atribuição, motor e mapa. | Corrigir criação automática de incidente no schema atualizado e validar cruzamento por ambas as fontes. |
| T4.4 | Rota/corredor e desvio/parada implementados. | Provar sequência normal, desvio, recuperação e ausência de duplicata em viagem integral. |
| T4.5 | Há contexto de manutenção na regra de offline. | Não foi localizada evidência do detector de manutenção por quilometragem/tempo funcionando de ponta a ponta. |
| T4.6 | Fonte, identidades e vínculo de motorista Dirija Bem, ingestão de posições e contratos de correlação. | Trazer eventos de direção perigosa do Dirija Bem à timeline, incidente e agente com prova de origem, sem limitar a seleção a lista fixa. |
| T4.7 | Simuladores existem, com perfis e cenários de rastreador, e histórico de viagens sintéticas. | Montar repetição determinística integrada de comportamento, cerca, fonte offline e triagem, com contagens persistidas e relatório de erro. |

O plano patrimonial pede combinar sinais para suspeita de furto. Auditoria reconhece proteção por cerca, energia, movimento contextual, estado armado e offline na base. Os cenários de saída autorizada, reboque, indisponibilidade da fonte e furto suspeito precisam chegar à triagem sem tratar sinal individual como confirmação de crime. Os objetivos de agendar contato, seguir resposta, usar voz e escalar estão representados no modelo de dados e testes de componentes. Sua homologação exige execução de ponta a ponta e critérios operacionais de autorização.

## Anexo C. Evidências de tela

Playwright com sessão autenticada, API Flask e persistência MariaDB descartável. Os ativos visuais mostram estado do exercício. As capturas de agentes e saúde registram telas carregadas. O teste do editor confirmou duas gravações. [Resultados HTTP, abas e erros coletados](evidence/auditoria-estado-2026-11-28/playwright.json).

### Cercas eletrônicas

![Editor de cerca eletrônica após a criação de dois registros](evidence/auditoria-estado-2026-11-28/cercas.png)

### Configuração de agentes

![Tela de configuração dos agentes em simulação](evidence/auditoria-estado-2026-11-28/agentes.png)

### Painel de saúde

![Tela de saúde no ensaio descartável com integrações desconhecidas](evidence/auditoria-estado-2026-11-28/saude.png)

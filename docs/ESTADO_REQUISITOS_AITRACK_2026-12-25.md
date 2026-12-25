# Estado dos 74 requisitos de evolução

Revisão de 25/12/2026, código `7e3fb9a`. O estado se refere à evidência indicada em cada item. Uma confirmação de leitura, por exemplo, cobre a leitura; a confirmação de uma ação nova exige a prova dessa ação. A contagem descreve a cobertura da evidência por critério, sem converter testes ou tarefas em percentual de produto pronto.

12 comprovado na máquina · 36 comprovado em teste isolado · 21 parcial · 3 falhou no cenário indicado · 1 aceite humano pendente · 1 decisão registrada.

| Item | Requisito | Estado | Evidência e pendência | Registro original |
|---|---|---|---|---|
| 1/74 · 3.10 | Integrar episódios de cerca aos incidentes. | Comprovado em teste isolado | R7 isolado integra os episódios a incidentes. Medir bordas separadamente. | [Registro](../PLANO_INCREMENTAL_OPERACAO_REAL.md#L57) |
| 2/74 · 3.11 | Criar replay de teste de cruzamento. | Comprovado em teste isolado | Gabarito de entrada, saída e retorno nas duas fontes exercitado no R7 isolado. | [Registro](../PLANO_INCREMENTAL_OPERACAO_REAL.md#L58) |
| 3/74 · 3.12 | Mostrar cercas e estado no mapa ao vivo. | Comprovado na máquina | Quatro cercas consultadas com estado no painel. A taxa de detecção é outro critério. | [Registro](../PLANO_INCREMENTAL_OPERACAO_REAL.md#L59) |
| 4/74 · 0.1 | Criar indicador global de ambiente. | Comprovado na máquina | Runtime retornou mixed e o badge aparece no navegador. | [Registro](../PLANO_INCREMENTAL_OPERACAO_REAL.md#L65) |
| 5/74 · 0.2 | Eliminar seções alimentadas por mock. | Parcial | Listas centrais vêm do banco, inclusive 11 motoristas. Mapa ainda atribui score 85 sem leitura e Dashboard calcula distribuição com campos errados. | [Registro](../PLANO_INCREMENTAL_OPERACAO_REAL.md#L66) |
| 6/74 · 0.3 | Remover fallback silencioso no detalhe do monitor. | Comprovado em teste isolado | Tratamento explícito de falha e retry do detalhe tem cobertura de componente. | [Registro](VALIDACAO_UI_0_3_2026-11-17.md) |
| 7/74 · 0.4 | Criar estado comum de erro, vazio e carregamento. | Comprovado em teste isolado | Estados comuns de erro/vazio/carregamento cobertos na suíte. Caixa de avisos abriu vazia. | [Registro](VALIDACAO_UI_0_4_2026-11-17.md) |
| 8/74 · 0.5 | Centralizar base URL e cliente HTTP. | Comprovado em teste isolado | Cliente central e builds verificados. Valores do alvo de produção ficam por homologar. | [Registro](VALIDACAO_UI_0_5_2026-11-17.md) |
| 9/74 · 0.6 | Impedir URL hardcoded em componentes novos. | Comprovado em teste isolado | Fronteira da URL centralizada com teste estático. Tiles têm configuração própria. | [Registro](VALIDACAO_UI_0_6_2026-11-17.md) |
| 10/74 · 0.7 | Documentar matriz tela → endpoint → fonte → modo. | Parcial | Matriz de telas e endpoints existe. Este balanço reconcilia as principais rotas e lacunas. | [Registro](../MATRIZ_INTERFACE_ENDPOINTS_FONTES.md) |
| 11/74 · 0.8 | Separar Tracker e Dirija Bem mantendo visão unificada. | Parcial | A frota unificada devolveu 22 e as fontes usam consultas distintas. O seletor Tracker ficou vazio na repetição de 25/12 no Chrome. | [Registro](VALIDACAO_UI_0_8_2026-11-17.md) |
| 12/74 · 4.1 | Catalogar capacidades por protocolo/dispositivo. | Comprovado em teste isolado | Perfis versionados e capacidades por protocolo têm testes. Confirmar cada modelo físico. | [Registro](VALIDACAO_UI_4_1_2026-11-17.md) |
| 13/74 · 4.2 | Criar modelo de sensor e leitura. | Parcial | Cinco sensores do veículo 1 cadastrados. A consulta das leituras mais recentes excedeu 15 s. | [Registro](VALIDACAO_UI_4_2_2026-11-17.md) |
| 14/74 · 4.3 | Criar modelo de política de detector. | Comprovado em teste isolado | Políticas versionadas e velocidade por alvo testadas em MariaDB isolado. | [Registro](VALIDACAO_UI_4_3_2026-11-17.md) |
| 15/74 · 4.4 | Criar aba Sensores do veículo. | Falhou no cenário indicado | A leitura de sensores excedeu 15 s. Como o painel usa a mesma API, o fluxo nesse alvo fica bloqueado. | [Registro](VALIDACAO_UI_4_4_2026-11-17.md) |
| 16/74 · 4.5 | Exibir valor, saúde, origem e última leitura. | Falhou no cenário indicado | Sem resposta dentro de 15 s para comprovar as leituras deste alvo. Campo idade/qualidade existe. | [Registro](VALIDACAO_UI_4_5_2026-11-17.md) |
| 17/74 · 4.6 | Ativar política, não hardware inexistente. | Comprovado em teste isolado | Ativação altera regras operacionais, conforme testes. A mudança física depende de hardware. | [Registro](VALIDACAO_UI_4_6_2026-11-17.md) |
| 18/74 · 4.7 | Criar estados armado/desarmado. | Comprovado na máquina | Consulta de estado patrimonial HTTP 200 com duas transições históricas. Nova transição só exercitada isoladamente. | [Registro](VALIDACAO_UI_4_7_2026-11-17.md) |
| 19/74 · 4.8 | Detectar alimentação removida e bateria baixa. | Comprovado em teste isolado | Detecção de energia e histerese cobertas na suíte. Ensaio com dispositivo físico pendente. | [Registro](VALIDACAO_UI_4_8_2026-11-17.md) |
| 20/74 · 4.9 | Detectar offline contextualizado. | Comprovado em teste isolado | Queda da fonte testada sem disparar offline indevido para dois veículos. | [Registro](VALIDACAO_UI_4_9_2026-11-17.md) |
| 21/74 · 4.10 | Definir contrato de comando e confirmação. | Parcial | Contrato e ACK/NACK simulados. Listagem exige credencial de comando distinta da sessão operacional. Transporte físico pendente. | [Registro](VALIDACAO_UI_4_10_2026-11-17.md) |
| 22/74 · 4.11 | Reforçar autorização para comandos críticos. | Comprovado em teste isolado | Autorização, papel, aprovação e transições cobertos isoladamente. Confirmar em bancada. | [Registro](VALIDACAO_UI_4_11_2026-11-17.md) |
| 23/74 · 4.12 | Criar simulador de sinais suportados. | Comprovado em teste isolado | Geradores/parsers e cenário de sensores têm regressão. Matriz física por dispositivo pendente. | [Registro](VALIDACAO_UI_4_12_2026-11-17.md) |
| 24/74 · 5.1 | Versionar configuração do agente. | Comprovado na máquina | Quatro configurações carregadas. Rascunho e ativação do ALPHA têm evidência do Chrome de 16/12. | [Registro](VALIDACAO_UI_5_1_2026-11-18.md) |
| 25/74 · 5.2 | Persistir execuções e decisões. | Comprovado na máquina | Cinco execuções retornaram. As 11 e 13 foram decisões de chamadas externas manuais. | [Registro](VALIDACAO_UI_5_2_2026-11-18.md) |
| 26/74 · 5.3 | Definir decisão estruturada da IA. | Comprovado na máquina | Duas decisões reais validadas e persistidas. Precisão semântica fica coberta pelo item 38. | [Registro](VALIDACAO_UI_5_3_2026-11-18.md) |
| 27/74 · 5.4 | Implementar provedor de IA por interface. | Comprovado na máquina | Anthropic Sonnet 5.5 e DeepSeek Flash confirmados em chamada manual anterior. | [Registro](VALIDACAO_UI_5_4_2026-11-18.md) |
| 28/74 · 5.5 | Implementar timeout, fallback e circuit breaker. | Comprovado em teste isolado | Timeout, fallback e disjuntor testados. Medir em sessão longa. | [Registro](VALIDACAO_UI_5_5_2026-11-18.md) |
| 29/74 · 5.6 | Criar ferramentas somente leitura. | Comprovado em teste isolado | Consultas de cadastro, posição, histórico e cerca cobertas por teste. Verificar contexto real do worker. | [Registro](VALIDACAO_UI_5_6_2026-11-18.md) |
| 30/74 · 5.7 | Criar política de ferramentas por agente. | Comprovado em teste isolado | Políticas versionadas e escopo testados. Confirmar uso pelo agente externo disparado por evento. | [Registro](VALIDACAO_UI_5_7_2026-11-18.md) |
| 31/74 · 5.8 | Criar níveis de autonomia. | Comprovado em teste isolado | Autonomia, revisão humana e severidade persistida têm regressão. A operação trabalha com ações simuladas. | [Registro](VALIDACAO_UI_5_8_2026-11-18.md) |
| 32/74 · 5.9 | Criar worker de análise de incidente. | Parcial | Disparo automático comprovado no ensaio isolado. O worker de incidente não inicia no modo misto atual. | [Registro](VALIDACAO_UI_5_9_2026-11-19.md) |
| 33/74 · 5.10 | Persistir evidências, decisão e confiança. | Comprovado na máquina | Decisões 11 e 13 têm prova de persistência e exibição de contexto e tokens. | [Registro](VALIDACAO_UI_5_10_2026-11-19.md) |
| 34/74 · 5.11 | Criar tela de configuração do agente. | Comprovado na máquina | Configuração ativa e rascunho foram exercitados no Chrome em 16/12. A tela seleciona agente previamente cadastrado. | [Registro](VALIDACAO_UI_5_11_2026-11-19.md) |
| 35/74 · 5.12 | Criar tela de execuções e decisões. | Comprovado na máquina | Tela e API exibem execuções persistidas, incluindo os dois modelos externos. | [Registro](VALIDACAO_UI_5_12_2026-11-19.md) |
| 36/74 · 5.13 | Implementar pausar e assumir manualmente. | Comprovado em teste isolado | Pausa e controle humano foram testados com concorrência isolada. | [Registro](VALIDACAO_UI_5_13_2026-11-19.md) |
| 37/74 · 5.14 | Criar modo simulação sem ações externas. | Comprovado em teste isolado | Recibo e autorização persistidos no teste de simulação. Canal externo fora desse ensaio. | [Registro](VALIDACAO_UI_5_14_2026-11-19.md) |
| 38/74 · 5.15 | Avaliar com casos esperados. | Parcial | Há gabarito determinístico e duas chamadas sobre o mesmo incidente sintético. Falta avaliação comparativa de qualidade. | [Registro](VALIDACAO_UI_5_15_2026-11-19.md) |
| 39/74 · 6.1 | Criar migration da fila de ações. | Comprovado em teste isolado | Tabela da fila, estados e restrições verificadas nas integrações. | [Registro](VALIDACAO_UI_6_1_2026-11-19.md) |
| 40/74 · 6.2 | Implementar máquina de estados e idempotência. | Comprovado em teste isolado | Transições e repetição têm regressões. Efeito único no serviço de destino pendente. | [Registro](VALIDACAO_UI_6_2_2026-11-19.md) |
| 41/74 · 6.3 | Criar notificação interna. | Parcial | API HTTP 200 com zero itens na conta consultada. Criação e leitura exercitadas no banco isolado. | [Registro](VALIDACAO_UI_6_3_2026-11-19.md) |
| 42/74 · 6.4 | Integrar mensagem em sandbox. | Parcial | Sandbox HTTP local testado. Falta comprovar entrega em canal de teste independente. | [Registro](VALIDACAO_UI_6_4_2026-11-19.md) |
| 43/74 · 6.5 | Persistir entrega, leitura e resposta. | Parcial | Eventos de entrega, leitura e resposta normalizados e testados. Correspondência no fornecedor pendente. | [Registro](VALIDACAO_UI_6_5_2026-11-19.md) |
| 44/74 · 6.6 | Criar templates versionados. | Comprovado em teste isolado | Templates e versões disponíveis em serviço. Conteúdo e uso operacional pendentes. | [Registro](VALIDACAO_UI_6_6_2026-11-19.md) |
| 45/74 · 6.7 | Criar contatos e escalonamento. | Comprovado em teste isolado | Contatos e ordem de escalonamento modelados. Aceite de consentimento e operação pendente. | [Registro](VALIDACAO_UI_6_7_2026-11-19.md) |
| 46/74 · 6.8 | Criar solicitação/aprovação humana. | Comprovado em teste isolado | Concessão, expiração e versão da aprovação exercitadas isoladamente. | [Registro](VALIDACAO_UI_6_8_2026-11-19.md) |
| 47/74 · 6.9 | Criar timeline de ações no incidente. | Parcial | Detalhe do incidente acessível e timeline de ações implementada. Encadear proposta, aprovação, execução e resposta. | [Registro](VALIDACAO_UI_6_9_2026-11-19.md) |
| 48/74 · 6.10 | Implementar retentativas e fila de falhas. | Comprovado em teste isolado | Retry e fila de falhas testados no R7 isolado. Comprovar consumo e observação contínua. | [Registro](VALIDACAO_UI_6_10_2026-11-19.md) |
| 49/74 · 6.11 | Integrar voz em sandbox. | Parcial | Roteiro e recibo de voz testados em sandbox local. Telefonia de teste ainda sem comprovação. | [Registro](VALIDACAO_UI_6_11_2026-11-19.md) |
| 50/74 · 6.12 | Transcrever e classificar resposta. | Parcial | Transcrição e classificação exercitadas com clientes controlados. Validar fornecedor, áudio e qualidade. | [Registro](VALIDACAO_UI_6_12_2026-11-19.md) |
| 51/74 · 6.13 | Limitar tentativa, horário e custo. | Comprovado em teste isolado | Limites de tentativas, custo e janelas cobertos pelos testes. Medir pelos canais de destino. | [Registro](VALIDACAO_UI_6_13_2026-11-19.md) |
| 52/74 · 6.14 | Testar opt-out, falha e ausência de resposta. | Comprovado em teste isolado | Casos de recusa, falha e silêncio cobertos em testes isolados. Repetir no sandbox do fornecedor. | [Registro](VALIDACAO_UI_6_14_2026-11-24.md) |
| 53/74 · 7.1 | Criar CRUD de rotas e corredor. | Comprovado em teste isolado | API de rotas HTTP 200 com lista vazia na empresa. CRUD com geometria cadastral testado isoladamente. | [Registro](VALIDACAO_UI_7_1_2026-11-24.md) |
| 54/74 · 7.2 | Criar atribuição e janela de execução. | Comprovado em teste isolado | Atribuição e janela têm contrato e casos isolados. Completar percurso com alvo no ambiente da máquina. | [Registro](VALIDACAO_UI_7_2_2026-11-24.md) |
| 55/74 · 7.3 | Detectar desvio e parada não planejada. | Comprovado em teste isolado | Desvio e parada não planejada têm testes e persistência. Validar viagem completa operacional. | [Registro](VALIDACAO_UI_7_3_2026-11-25.md) |
| 56/74 · 7.4 | Criar replay de viagem. | Parcial | Reprodução por ID implementada. Busca de viagens por alvo e data é lacuna adicional. Lista de rotas planejadas atual está vazia. | [Registro](VALIDACAO_UI_7_4_2026-11-25.md) |
| 57/74 · 7.5 | Adicionar período e comparação às análises. | Comprovado na máquina | Filtro de 23–24/12 retornou 200 no Chrome e por API. Comparação e fuso disponíveis. | [Registro](VALIDACAO_UI_7_5_2026-11-25.md) |
| 58/74 · 7.6 | Normalizar comportamento por distância/tempo. | Comprovado em teste isolado | Normalização e ausência de exposição explícita cobertas. Validar distância e duração com amostra conhecida. | [Registro](VALIDACAO_UI_7_6_2026-11-25.md) |
| 59/74 · 7.7 | Criar relatórios por Tracker e Dirija Bem. | Comprovado em teste isolado | Relatórios por origem e persistência passaram na homologação isolada. Geração atual com dados representativos pendente. | [Registro](VALIDACAO_UI_7_7_2026-11-25.md) |
| 60/74 · 7.8 | Criar indicadores de SLA e automação. | Parcial | API de SLA e métricas HTTP 200. Aceite dos indicadores com casos, ações e períodos conhecidos pendente. | [Registro](VALIDACAO_UI_7_8_2026-11-25.md) |
| 61/74 · 7.9 | Criar exportação e agendamento. | Parcial | CSV/JSON e agenda testados localmente. Execução da agenda e entrega periódica sem prova. | [Registro](VALIDACAO_UI_7_9_2026-11-25.md) |
| 62/74 · 7.10 | Validar score com amostra conhecida. | Falhou no cenário indicado | Score isolado perdeu 7 de 10 casos positivos no baseline R4. Manter bloqueado como gatilho exclusivo. | [Registro](VALIDACAO_UI_7_10_2026-11-25.md) |
| 63/74 · 8.1 | Implementar autenticação. | Comprovado na máquina | Login e sessão confirmados na máquina. Recuperação por canal é verificação separada. | [Registro](VALIDACAO_UI_8_1_2026-11-25.md) |
| 64/74 · 8.2 | Implementar papéis e permissões. | Comprovado em teste isolado | Vários papéis e permissões verificados em duas empresas isoladas. Aceite dos operadores pendente. | [Registro](VALIDACAO_UI_8_2_2026-11-25.md) |
| 65/74 · 8.3 | Implementar isolamento por empresa. | Comprovado em teste isolado | A homologação isolada posterior cobre duas empresas, seis papéis e recursos centrais. A reprovação antiga não descreve esse ensaio. | [Registro](VALIDACAO_UI_8_3_2026-11-25.md) |
| 66/74 · 8.4 | Criar auditoria consultável. | Comprovado em teste isolado | Auditoria consultável e persistida, com testes. Cobertura operacional de todos os workers pendente. | [Registro](VALIDACAO_UI_8_4_2026-11-25.md) |
| 67/74 · 8.5 | Criar painel de integrações e saúde. | Parcial | Painel e API funcionam. Prontidão 503 por action_worker desconhecido, apesar do banco e fontes acessíveis. | [Registro](VALIDACAO_UI_8_5_2026-11-25.md) |
| 68/74 · 8.6 | Adicionar métricas, logs e alertas técnicos. | Parcial | Rotas e estruturas conhecem estados e métricas. O código ativo não chama update_component fora de sua própria definição. | [Registro](VALIDACAO_UI_8_6_2026-11-25.md) |
| 69/74 · 8.7 | Executar teste de carga e recuperação. | Parcial | Três bases restauradas e login validado em teste isolado (3,927 s). Falta carga sustentada e meta do ambiente alvo. | [Registro](VALIDACAO_UI_8_7_2026-11-25.md) |
| 70/74 · 8.8 | Auditar segurança e privacidade. | Parcial | Há gates de implantação documentados e dispensas para teste. Não há aceite final de implantação. | [Registro](VALIDACAO_UI_8_8_2026-11-25.md) |
| 71/74 · 8.9 | Executar teste de acessibilidade. | Parcial | Chrome e teclado verificados em ensaio isolado. Aceite humano com tecnologia assistiva permanece. | [Registro](VALIDACAO_UI_8_9_2026-11-25.md) |
| 72/74 · 8.10 | Executar teste operacional com playbooks. | Aceite humano pendente | Faltam dois operadores, um supervisor e aprovação das metas de recuperação. O ensaio técnico está registrado. | [Registro](PLAYBOOKS_OPERACIONAIS.md) · [Registro](VALIDACAO_UI_8_10_2026-11-25.md) |
| 73/74 · 8.11 | Publicar runbook e contingência. | Comprovado em teste isolado | Runbook existe e foi exercitado no ensaio técnico. Confirmação pelos responsáveis segue junto de R7. | [Registro](RUNBOOK_OPERACAO_CONTINGENCIA.md) · [Registro](VALIDACAO_UI_8_11_2026-11-25.md) |
| 74/74 · 8.12 | Decidir liberação de produção por grupo piloto. | Decisão registrada | Decisão registrada: testes controlados liberados. Piloto de frota real segue sem liberação. | [Registro](DECISAO_PILOTO_CONTROLADO_2026-11-25.md) |

## As 37 entregas originais do handoff

A evolução posterior alterou componentes e nomes de migrations. Cada linha atribui estado ao resultado pretendido no handoff e aponta o limite da validação disponível. Essas entregas se sobrepõem aos 74 requisitos incrementais.

| Item | Entrega | Estado | Evidência e pendência |
|---|---|---|---|
| T0.1 | Ambiente isolado, dependências e runner de migrations | Parcial | Ambiente sobe, com testes e migrations operacionais registrados. Confirmar instalação limpa do alvo. |
| T0.2 | Configuração de banco centralizada | Comprovado em teste isolado | Configuração central e uso das bases pela API. Readiness confirma conexão MySQL na máquina. |
| T0.3 | Corrigir imports quebrados em `monitor_api.py` | Comprovado na máquina | Módulo carregado no runtime e listagem de oito monitores autenticada. |
| T0.4 | Estado em memória: limite e thread safety | Comprovado em teste isolado | Limites, cooldown e concorrência têm regressão. Medir estabilidade sob carga sustentada. |
| T0.5 | Detecção de eventos por taxa real | Parcial | Detecção por telemetria e gabarito disponíveis. Resultados variam por detector, cadência e fonte. |
| T0.6 | Score por janela deslizante | Parcial | Score persistido e janela implementados. Calibração R4 e visualização ainda precisam de correção. |
| T0.7 | Persistência de eventos eficiente e assíncrona | Comprovado em teste isolado | Persistência atômica de eventos e scores e restauração no startup registradas. Medir volume e latência. |
| T0.8 | Consultas de eventos rápidas e "eventos hoje" real | Parcial | Timeline e filtros responderam. Latência das consultas operacionais por período ainda precisa de medição representativa. |
| T0.9 | Simulador realista | Comprovado na máquina | Os dois simuladores persistiram telemetria e apareceram no App 2. Aferir perfil e cobertura do cenário. |
| T0.10 | Testes unitários do motor comportamental | Comprovado em teste isolado | Regressões do motor no backend. Validação operacional continua separada. |
| T0.11 | Calibração e validação da Fase 0 (sem commit de código, só registro) | Falhou no cenário indicado | R4 perdeu 7 de 10 casos positivos. Recalibrar e retestar com gabarito preservado. |
| T1.1 | Migration de configuração e limpeza do seed de alertas | Comprovado em teste isolado | Migração de configuração e limpeza dos quatro alertas sintéticos registradas na UI-3.0E2; consultar evidência histórica. |
| T1.2 | `analyze_monitor` lendo do banco | Parcial | Dados persistidos de monitores, alvos e execuções consultados. Provar análise automática de evento novo no modo misto. |
| T1.3 | Loop do motor dentro do backend | Parcial | Há workers e loops de ingestão, mas a inicialização do worker de incidentes depende do modo. |
| T1.4 | Regras de alerta sem duplicatas | Comprovado em teste isolado | Deduplicação de alertas e episódios, correlação e retentativa cobertas. Falta janela operacional com ação entregue. |
| T1.5 | Endpoints de operação do motor | Comprovado na máquina | Consultas autenticadas de monitores, alvos e execuções responderam. Operações de alteração têm evidências anteriores próprias. |
| T1.6 | Testes e validação da Fase 1 | Parcial | Testes de integração e dados persistidos existem. Medir evento novo até incidente e ação confirmada. |
| T2.1 | Configuração | Comprovado na máquina | Anthropic e DeepSeek configurados e exercitados manualmente em 16/12. Política automática fica por validar. |
| T2.2 | Migration `008_monitor_llm.sql` | Comprovado em teste isolado | Persistência da análise e execução implementada pelo esquema atual dos agentes. O nome da migration original veio de um desenho anterior. |
| T2.3 | `server/llm_client.py` | Comprovado na máquina | Integração vigente permite chamadas manuais aos dois provedores e registra resultados e falhas. |
| T2.4 | Integração no motor | Parcial | Análise manual e regras locais funcionam. Worker misto automático não foi demonstrado. |
| T2.5 | API expondo os dados da IA | Comprovado na máquina | API e Chrome exibiram registros das execuções reais de 16/12. |
| T2.6 | Testes e validação da Fase 2 | Parcial | Dois testes manuais reais e cobertura isolada de erro. Falta validar fallback e ação no ciclo automático. |
| T3.1 | Tipos reais em `src/types/` | Comprovado em teste isolado | Tipos, cliente HTTP e build do App 2 cobertos. |
| T3.2 | Aba Alertas real | Comprovado na máquina | Fila de incidentes persistidos consultada e exercitada no Chrome. Confirmação de ação externa é outro fluxo. |
| T3.3 | Aba Monitores AI completa | Comprovado na máquina | Monitores e configurações carregados. Alpha anterior exercitou edição e ativação. |
| T3.4 | Painel de detalhe do monitor real | Comprovado na máquina | Detalhes, alvos e execução manual apareceram no Chrome. Exercício automático ainda pendente. |
| T3.5 | Catálogo de eventos real | Comprovado na máquina | API de catálogo respondeu com quatro tipos, com evolução gradual dos detectores. |
| T3.6 | Remover mocks e código morto | Parcial | Dados centrais vêm do banco. Fallback 85 e classificação incorreta por dados agregados permanecem no App 2. |
| T3.7 | Validação visual e de regressão | Parcial | Percurso visual e suites anteriores passaram. Sensores, indicadores e histórico de viagens exigem nova validação. |
| T4.1 | Dados de ignição e bateria até o motor | Parcial | Cadastro e política de ignição e tensão presentes. A leitura de sensores estourou 15 s e a bancada não foi validada. |
| T4.2 | Detectores novos | Parcial | Energia, offline e eventos de direção cobertos isoladamente. Botão de pânico sem protocolo confirmado, distração sem sensor. |
| T4.3 | Geocercas | Parcial | Círculo e polígono persistidos no alpha. Aprovação do detector de borda depende de nova calibração. |
| T4.4 | Desvio de rota | Parcial | Contrato, replay e testes por execução existem. Consulta não achou rota planejada no escopo para validação ao vivo. |
| T4.5 | Manutenção | Parcial | Falta evidência de política de manutenção por alvo, evento, decisão e ação operacional. |
| T4.6 | Motoristas do app Dirijabem nos monitores | Parcial | Diretório Dirija Bem e vínculo operacional disponíveis. Provar evento novo dessa origem até decisão e confirmação da ação. |
| T4.7 | Simulador com cenários e testes | Parcial | Simuladores vivos e cenários isolados disponíveis. Falta ensaio fechado, mensurado, das duas fontes até aviso confirmado. |

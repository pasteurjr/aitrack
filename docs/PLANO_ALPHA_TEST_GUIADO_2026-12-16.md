# Alpha test guiado no Chrome — AITrack + DataDrivr

Planejado em 16/12/2026, America/Sao_Paulo. Código de referência: `7f38b17`.
Repositório: `/home/pasteurjr/progreact/aitrack`. Aplicação ativa: `aitrackdatadrivr/` dentro desse repositório.

## 1. O que vamos fazer juntos

O Codex abre o Google Chrome visível nesta máquina, controla os cliques pelo Playwright, entra com a conta existente e demonstra cada fluxo com dados persistidos. Antes de cada bloco, explica o que vai provocar e o que devemos observar. Depois executa, aponta o resultado na tela e registra a evidência. O usuário acompanha e pode interromper para examinar qualquer detalhe.

Este documento é o roteiro de execução. **Os 15 blocos abaixo estão planejados; nenhum está declarado aprovado nesta rodada.** As validações anteriores são antecedentes e não substituem a demonstração ao vivo.

Cada bloco cabe em até 25 minutos. A rodada completa deve ocupar aproximadamente três horas, além de eventual recuperação do ambiente. Podemos apresentar o ciclo principal primeiro e seguir com os recursos complementares. A contagem será sempre **bloco X de 15**, separada das antigas 74 tarefas de implementação.

O resultado central que vamos buscar é uma cadeia verificável:

**Simulador → posição no banco → veículo no mapa → cruzamento ou direção perigosa → incidente → agente → decisão → ação registrada → aviso → atendimento → histórico.**

## 2. Situação encontrada antes da execução

| Verificação de 16/12, aproximadamente 00h45 BRT | Resultado observado | Consequência para o alpha test |
|---|---|---|
| Código e Git | `main`, commit `7f38b17`, diretório de trabalho limpo | Base identificada para o roteiro |
| Interface 3003 | HTTP 200 | O frontend está acessível |
| API 5009, prontidão | HTTP 503, `database=false` | Recuperar a conexão com o banco antes dos fluxos que dependem de persistência |
| Portas 5009 e 9000 | Processos escutando | Porta aberta não comprova recepção de posições nem funcionamento do banco |
| Chrome e Playwright | Chrome instalado, Playwright disponível, `DISPLAY=:0` | Controle visível tem os pré-requisitos locais; confirmar a janela no bloco 2 |
| Espaço em disco | Cerca de 2 GB livres | Controlar duração e tamanho das capturas e gravações |
| Última validação publicada | 634 testes backend e 108 frontend aprovados em 15/12 | Evidência anterior, que deve ser complementada pelos fluxos desta sessão |

### Atenção especial aos agentes

O código atual inicia a análise automática de incidentes apenas quando o ambiente é integralmente de simulação. O disparo em `server/agent_dispatch.py` exige esse modo. Em `run.py`, o worker automático também depende dele.

Esse worker usa `simulation_provider`: regras locais para `simulation-rules` e fallback para outros provedores. Portanto, configurar Anthropic ou OpenAI na tela **não demonstra uma chamada externa nesse fluxo automático**. Os adaptadores externos existem, mas sua execução efetiva e sua integração ao fluxo apresentado precisam ser comprovadas.

O roteiro exige duas conclusões distintas: automação operacional funcionando e análise por modelo externo funcionando. O segundo item só passa com evidência de chamada real, provedor, modelo, execução e resposta persistida. Se o caminho atual não permitir isso, o item fica bloqueado com a alteração necessária descrita. Regras locais e fallback serão identificados na demonstração.

## 3. Dados e preparação da demonstração

Usaremos nomes com prefixo `ALPHA-20261216` para localizar os objetos criados nesta sessão.

| Objeto | Preparação e finalidade |
|---|---|
| Veículo Tracker | Selecionar um alvo simulado da empresa da sessão e registrar seus identificadores Tracker e operacional |
| Motorista Dirija Bem de simulação | Usar cadastro exclusivo cujo nome começa por `SIMULADO`; registrar CODUSU, viagem e vínculo com veículo operacional |
| Cadastro pessoal | Consultar apenas a telemetria recebida do celular, com horário e frescor visíveis |
| Cerca circular | `ALPHA-20261216-CIRCULO`, envolvendo o trajeto inicial do alvo |
| Cerca poligonal | `ALPHA-20261216-POLIGONO`, desenhada com o mouse |
| Monitor e agente | Selecionar definições persistidas, conferir empresa e alvos e criar uma versão de configuração identificada com a sessão |
| Cenários | Permanência dentro, saída sustentada, entrada proibida, retorno, oscilação junto à borda e frenagem/aceleração/excesso de velocidade |

Os simuladores gravam posições nos bancos de origem. O banco `monitoramento` guarda cercas, vínculos, incidentes, configurações, decisões e ações. A demonstração usa os dados retornados pela API. Campos sem leitura ou sem implementação ficam identificados como tal.

O cadastro pessoal fica reservado ao celular. O simulador contínuo exige `--user-ids` explícitos de cadastros SIMULADO. Preparar os cadastros reservados pelo fluxo de provisionamento do simulador e confirmar o schema antes de qualquer inserção. A criação de cadastros no Dirija Bem deve respeitar a exceção dos simuladores descrita em `AGENTS.md`.

O mapa pessoal agora exclui viagens SIM-Dn, REPLAY e SYNTHETIC. Por isso, a exibição de uma viagem simulada Dirija Bem precisa de um caminho de simulação explícito. Se a interface atual não oferecer esse caminho, registrar a lacuna e demonstrar a persistência e a análise pelos painéis disponíveis. Não modificar a origem do ponto para fazê-lo parecer enviado pelo celular.

## 4. Roteiro de execução — 15 blocos

### Bloco 1 de 15 — Recuperar e conferir o ambiente · até 15 min

1. Registrar commit, horário, processos e portas. Fazer checkpoint e push antes de alterações técnicas necessárias à execução.
2. Conferir conexão do MySQL e saúde das fontes. Identificar se a falha vem de rede, conexão ou atraso de recepção.
3. Recuperar somente os processos deste projeto que precisarem de reinício. Manter saída contínua em `/dev/null`.
4. Definir a sessão de demonstração com fontes simuladas e confirmar o modo efetivo mostrado pela API e pela interface. Um ambiente misto não satisfaz o requisito do worker automático atual.
5. Se for necessário ambiente local separado, aproveitar o harness existente de MariaDB isolado, API e frontend, registrando URL e processos. O TCP atual usa porta 9000 fixa; resolver a coexistência antes de iniciar uma segunda instância. A eventual adaptação vira uma correção registrada.

**Mostrar:** tela Saúde, disponibilidade do banco, horário da última recepção e modo de operação.

**Esperado:** API acessível, dados persistentes disponíveis e ambiente apto ao cenário. Falha de conexão bloqueia os fluxos dependentes.

**Evidência:** captura da saúde, respostas resumidas e identificação dos processos da sessão.

### Bloco 2 de 15 — Abrir, entrar e conferir navegação · até 5 min

1. Abrir Google Chrome com janela visível, maximizada e viewport acompanhando a janela.
2. Entrar com a conta existente. Preencher a senha de forma privada, fora de arquivos e capturas.
3. Mostrar os menus Replay, Notificações, Execuções IA, Agentes, Dashboard, Timeline, Análises, Monitores AI, Incidentes, Eventos e Saúde, conforme as permissões da conta.
4. Redimensionar a janela e voltar a maximizar. Conferir borda esquerda, menus, mapa e rolagem.

**Esperado:** usuário autenticado, menus acessíveis e layout utilizável.

**Evidência:** captura após login e registro das dimensões da janela, com credenciais fora da gravação.

### Bloco 3 de 15 — Preparar os dois simuladores e identificar alvos · até 15 min

1. Mostrar os alvos disponíveis e registrar empresa, veículo, motorista e fonte.
2. Iniciar ou verificar o simulador Tracker, enviando pacotes à porta TCP deste ambiente.
3. Preparar motorista SIMULADO e iniciar o simulador Dirija Bem com IDs explícitos.
4. Confirmar duas posições sucessivas por fonte, com IDs e horários crescentes, gravadas nos bancos correspondentes.
5. Registrar o vínculo operacional que permite associar incidentes e agentes a cada alvo.

**Esperado:** os dois geradores alimentam o ambiente com dados sintéticos persistidos e identificáveis.

**Evidência:** processo, identificadores, dois pontos por fonte e retorno da API. Se houver só uma fonte recebendo, aprovar apenas essa parte.

### Bloco 4 de 15 — Rastreamento Tracker · até 8 min

1. Abrir Dashboard e selecionar o alvo Tracker.
2. Mostrar identidade, posição, horário, velocidade e trilha disponíveis.
3. Observar pelo menos duas atualizações no mapa e comparar com os pontos persistidos.
4. Trocar o veículo e retornar. Conferir seleção, centralização e ausência de mistura de trilhas.

**Esperado:** o veículo mostrado corresponde ao alvo selecionado e acompanha as posições recebidas.

**Evidência:** capturas antes/depois, IDs dos pontos e pequeno trecho de vídeo com movimento.

### Bloco 5 de 15 — Dirija Bem e origem da posição · até 8 min

1. Selecionar o cadastro pessoal e mostrar a hora efetiva do último ponto do celular.
2. Se houver ponto recente, observar a posição e o avanço da rota. Se estiver atrasado, mostrar a mensagem e registrar a dependência do envio pelo celular.
3. Mostrar a viagem do motorista SIMULADO por um caminho explícito de simulação, quando disponível, e comparar seus identificadores com o cadastro pessoal.
4. Trocar rapidamente as seleções para conferir que uma resposta antiga não desloca o novo alvo.

**Esperado:** cada posição tem origem e horário corretos. O acompanhamento pessoal ao vivo só passa se chegarem pontos atuais do celular. A rota simulada na interface tem avaliação própria.

**Evidência:** fonte, viagem, ponto, horário, captura e eventual lacuna de navegação.

### Bloco 6 de 15 — Sensores e monitoramento patrimonial · até 10 min

1. Abrir Sensores do veículo selecionado.
2. Mostrar capacidades recebidas, fonte, protocolo, unidade, valor, qualidade e horário. Explicar leitura ausente ou atrasada.
3. Ativar uma política disponível para o alvo de teste e conferir a versão após recarregar.
4. Armar e desarmar o monitoramento patrimonial com motivo, conferindo autoria e persistência.
5. Quando o protocolo e o simulador suportarem movimento com monitoramento armado, provocar o cenário e verificar o evento correspondente.

**Esperado:** estados e políticas persistem e correspondem ao alvo. Ativar uma política significa alterar a interpretação operacional; acionamento físico exige comando e confirmação próprios.

**Evidência:** capturas antes/depois, versão e evento. Identificar capacidades de roubo, ignição, bateria ou pânico que o alvo não fornecer. Um evento suspeito não comprova roubo.

### Bloco 7 de 15 — Criar cerca circular ao vivo · até 10 min

1. No mapa, abrir **Criar cerca**, escolher Círculo e desenhar com o mouse.
2. Informar nome, área permitida ou proibida, estado e parâmetros apresentados.
3. Salvar, reabrir e conferir centro, raio e versão.
4. Atribuir o veículo Tracker. Mostrar que ativação e atribuição são necessárias ao monitoramento.

**Esperado:** geometria e atribuição persistidas no banco operacional, reproduzidas após recarregar.

**Evidência:** desenho, salvamento, ID da cerca, versão e alvo atribuído.

### Bloco 8 de 15 — Polígono, edição e abrangência · até 10 min

1. Escolher Polígono, clicar pelo menos quatro vértices, usar Desfazer ponto e Concluir polígono.
2. Salvar como `ALPHA-20261216-POLIGONO`, reabrir e conferir contorno.
3. Editar a geometria e verificar a versão preservada.
4. Atribuir motorista Dirija Bem e, se disponível, criar grupo de teste com alvos das duas fontes.
5. Mostrar validade, horários e janela que atravessa meia-noite. Alterar uma atribuição e conferir persistência.
6. Demonstrar cancelamento de desenho e tentativa de polígono inválido, observando a validação disponível.

**Esperado:** criação prática pelo mouse, edição consistente, escopo correto e geometria inválida recusada.

**Evidência:** vértices, versões, atribuições e mensagem de validação.

### Bloco 9 de 15 — Provocar violações e conferir erros de detecção · até 15 min

1. Manter alvo dentro da área permitida e conferir ausência de violação.
2. Gerar saída sustentada pelo simulador, mantendo o trajeto esperado registrado antes do envio.
3. Abrir Cercas e mostrar estado, horário e incidente. Repetir pontos e conferir que não nasce uma segunda ocorrência indevida.
4. Gerar retorno e entrada em área proibida. Repetir o ciclo principal na outra fonte e geometria.
5. Executar uma oscilação junto à borda e uma saída breve. Abrir Revisões de cerca e conferir a evidência gerada.
6. Confrontar a trajetória conhecida com os incidentes: ocorrência indevida é falso positivo; ocorrência esperada ausente é falso negativo. Registrar ambos, inclusive se impedirem a aprovação.
7. Confirmar ou descartar uma revisão com justificativa e verificar persistência.

**Esperado:** casos sustentados detectados, repetições controladas e incertezas visíveis para revisão. Os defeitos conhecidos de GPS persistente na borda precisam de medição nesta sessão.

**Evidência:** gabarito do trajeto, pontos enviados, cerca/versão, incidente/revisão e resultado por caso.

### Bloco 10 de 15 — Mostrar quem monitora cada veículo · até 8 min

1. Abrir Monitores AI e mostrar os monitores ativos, alvos e fontes.
2. Entrar no monitor de teste, abrir o alvo e conferir eventos e análises disponíveis.
3. Comparar a lista com os vínculos persistidos usados pelo disparo de agentes.
4. Se faltar monitor, alvo ou definição de agente, registrar e preparar pelo mecanismo de gestão existente. Criação por API ou provisionamento será apresentada como preparação técnica; ausência de botão fica registrada como lacuna da interface.

**Esperado:** é possível explicar qual monitor atende qual alvo e qual agente pode ser acionado.

**Evidência:** identificação do monitor, alvo, empresa e agente. Um cartão existente sozinho não comprova execução.

### Bloco 11 de 15 — Configurar e ativar agente · até 10 min

1. Abrir Agentes e selecionar uma definição persistida.
2. Criar versão com objetivo, instruções, provedor, modelo, limites e motivo da mudança.
3. Mostrar os níveis Observar, Recomendar, Solicitar aprovação e Elegível para executar.
4. Para o cenário, definir ações permitidas, risco máximo e limite de ações. Salvar versão draft e ativar.
5. Reabrir e conferir versão ativa. Mostrar quais dados e ferramentas de consulta o agente pode usar.

**Esperado:** configuração versionada, persistida e vinculada à definição e ao monitor corretos.

**Evidência:** ID da definição, versão ativa, provedor/modelo, autonomia e permissões. A tela configura; a análise será provada no bloco seguinte.

### Bloco 12 de 15 — Agente trabalhando e prova do modelo externo · até 25 min

1. Provocar um novo incidente elegível, pela telemetria do simulador.
2. Abrir Execuções IA e acompanhar a execução vinculada ao incidente.
3. Abrir os detalhes e mostrar contexto utilizado, decisão, justificativa, ações propostas, estado e recibo disponível.
4. Conferir a sequência de IDs incidente → job → execução → decisão → ação/recibo.
5. Repetir o estímulo e conferir duplicação. Executar caso que exige aprovação e mostrar o limite de autonomia e a passagem ao humano.
6. Demonstrar análise de revisão de cerca pelo botão Analisar com agente quando houver agente elegível.
7. Verificar o caminho de chamada externa disponível. Com configuração existente e caminho executável, realizar uma análise real e mostrar provedor, modelo efetivo, identificador de requisição quando fornecido, resposta persistida, horário e uso de tokens quando disponível.
8. Inspecionar fallback. Uma execução por regras ou fallback será registrada como tal. Se a chamada externa ou seu acionamento automático estiverem sem integração, registrar o bloqueio e o ponto de código necessário para corrigi-lo.

**Esperado:** comprovação do trabalho automático implementado e conclusão separada sobre o modelo externo. O agente deve fundamentar sua decisão nos dados e respeitar as ações autorizadas.

**Evidência:** captura da execução e decisão, IDs e identificação efetiva do provedor. O resultado pode ser parcial: ciclo por regras aprovado e LLM externo bloqueado.

### Bloco 13 de 15 — Avisos e atendimento do incidente · até 15 min

1. Abrir Notificações e localizar o aviso gerado pelo caso, quando houver entrega interna.
2. Abrir o incidente a partir do aviso. Conferir marcação de leitura, prioridade, alvo, fonte, evidências, prazo e responsável.
3. Reconhecer, assumir, comentar e resolver com classificação e justificativa.
4. Demonstrar falso positivo e registro de falso negativo em casos de teste identificados.
5. Se houver duas contas operacionais disponíveis, abrir duas sessões independentes e tentar alterar a mesma versão. Conferir um sucesso e um conflito tratado.
6. Mostrar recibo de ação simulada separadamente de entrega real. Telefone, WhatsApp, SMS ou e-mail só entram como entrega comprovada com canal, destinatário de teste e confirmação efetivos.

**Esperado:** histórico persistido do atendimento, aviso rastreável e classificação coerente. A sessão com uma pessoa não substitui o exercício formal com dois operadores e supervisor.

**Evidência:** aviso, incidente, versões, histórico, classificação e resultado de eventual concorrência.

### Bloco 14 de 15 — Timeline, eventos, análises, relatórios, replay e saúde · até 25 min

1. Timeline: filtrar por alvo/tipo, abrir um evento e conferir seu ponto no mapa.
2. Eventos: mostrar o catálogo e os estados implementado, dependente de sensor ou planejado que estiverem disponíveis. Conferir estatística e fonte.
3. Análises: selecionar período e fontes, atualizar, comparar resultados e gerar os relatórios disponíveis.
4. Baixar CSV e JSON, abrir os arquivos e conferir período, alvo e valores. Registrar agenda semanal e mostrar seu estado real; cadastro da agenda não comprova envio semanal.
5. Replay: usar uma execução persistida compatível com o contrato da tela, mostrar rota planejada/realizada, reproduzir, pausar, reiniciar, alterar velocidade e navegar na linha do tempo. Se faltar execução compatível, registrar bloqueio de preparação.
6. Saúde: conferir fontes, fila, banco, canais e horários. Provocar atraso em um único alvo simulado, quando suportado, e observar degradação e recuperação.
7. Mostrar os limites dos dados: score, contagem diária, histórico e telemetria antiga. Verificar se o rótulo descreve o que realmente foi calculado.

**Esperado:** cobertura dos demais menus e consistência entre evento, relatório, replay e saúde. A interrupção de um único veículo deve ser distinguida de indisponibilidade da fonte inteira.

**Evidência:** captura por tela, arquivos baixados e horários de degradação/recuperação.

### Bloco 15 de 15 — Persistência, encerramento e decisão do alpha · até 10 min

1. Recarregar as telas e reencontrar cercas, versões de agente, incidentes, comentários e avisos.
2. Conferir os objetos criados e restaurar alterações temporárias de política e estado dos alvos de teste. Preservar evidências e histórico.
3. Mostrar o placar dos 15 blocos e de cada subitem: aprovado, parcial, reprovado ou bloqueado, com a razão.
4. Listar defeitos observados, impacto, reprodução e próxima correção. Separar falha de funcionamento, limitação de interface e dependência externa.
5. Atualizar o relatório incremental, gerar PDF e publicar os documentos e eventuais correções validadas no Git.

**Esperado:** resposta objetiva sobre o que conseguimos operar nesta sessão e o que falta para o próximo teste.

**Evidência:** relatório final e inventário dos artefatos, com o commit de encerramento.

## 5. Como a orientação será feita na tela

Antes de cada bloco, o Codex informa: “Bloco X de 15. Agora vou executar [ação]. Esperamos observar [resultado]”. Mantém a tela principal visível, usa cliques e movimentos do mouse pelo Playwright e abre o detalhe para mostrar o que aconteceu.

Após cada ação relevante, aponta os campos que comprovam o resultado: alvo, origem, data, versão, estado e identificador. A espera usa o estado da interface e da API. Captura de tela isolada não basta para provar gravação; a confirmação inclui recarga ou consulta do mesmo objeto.

Se o fluxo falhar, conserva a tela da falha, registra a reprodução e continua nos blocos independentes. Correções necessárias serão feitas em tarefa própria com checkpoint, testes adequados e nova demonstração do caso. O tempo previsto do bloco não autoriza marcar uma função como aprovada sem executar.

## 6. Evidências e registro incremental

Pasta desta rodada: `docs/evidencias/alpha-2026-12-16/`.
Relatório único de execução: `docs/RESULTADO_ALPHA_TEST_GUIADO_2026-12-16.md`, com PDF atualizado ao concluir cada bloco.

Na execução, salvar:

- Capturas `B01-...png` até `B15-...png`, com foco no elemento demonstrado.
- Vídeos curtos dos trechos de movimento, desenho e reação automática, se a gravação não comprometer o espaço disponível. Inicializar gravação após autenticação, sem capturar senha.
- Resumo JSON dos identificadores, horários e respostas relevantes, omitindo cookies, tokens e credenciais.
- CSV e JSON realmente baixados nos testes de relatório.
- Gabarito de cada cenário, para medir falsos positivos e falsos negativos.

Modelo obrigatório de registro de cada bloco:

| Campo | O que registrar |
|---|---|
| Identificação | Bloco X/15, início/fim e commit |
| Preparação | Alvo, fonte, monitor, agente e objetos criados |
| Ação executada | Cliques, estímulo enviado e parâmetros relevantes |
| Resultado esperado | Critério definido antes da ação |
| Resultado obtido | O que ocorreu, horários e IDs persistidos |
| Evidência | Captura/vídeo/arquivo e confirmação após recarga |
| Decisão | Aprovado, parcial, reprovado ou bloqueado por subitem |
| Próximo passo | Correção ou dependência concreta e forma de repetir |

## 7. Critério de encerramento

O alpha funcional exige observar ao menos um ciclo completo por fonte, criação e persistência das duas geometrias, atribuição correta, ocorrência e revisão verificáveis, atendimento persistido e execução do agente identificada pelo provedor efetivamente usado.

A validação de IA externa exige chamada real comprovada. A validação de contato com o proprietário exige confirmação do canal e da entrega em destinatário de teste. Esses itens permanecem separados do funcionamento da notificação interna e do recibo simulado.

Ao encerrar, o relatório dirá quais fluxos passaram, quais falharam e quais não puderam ser executados. A aprovação desta demonstração controlada não substitui a homologação de uma operação com frota real.

## 8. Primeiro passo quando iniciarmos

**Bloco 1 de 15: recuperar a conexão com o banco, confirmar o modo de operação e preparar os alvos exclusivos de simulação.** Depois, abrir o Chrome visível, entrar e iniciar a demonstração guiada.

Referências: `AGENTS.md`, `HANDOFF_MONITORES_IA.md`, `PLANO_INCREMENTAL_OPERACAO_REAL.md`, `docs/VALIDACAO_ORIGEM_DIRIJABEM_2026-12-15.md` e componentes ativos do frontend. O código e a situação observada prevalecem sobre a auditoria histórica de setembro ao descrever o estado atual.

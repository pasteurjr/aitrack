# Auditoria funcional — AITrack + DataDrivr

24/12/2026, horário de Brasília. Base de retomada `bad8cae`. Aplicação App 2 em `http://localhost:3003`, API 5009 e recepção Tracker TCP 9000.

O App 2 autentica, lista a frota, recebe posições das duas fontes, exibe a rota simulada Dirija Bem com origem explícita e abre os painéis de operação. O filtro de período funciona nas análises agregadas. A busca de **viagens por veículo ou motorista entre duas datas** ainda falta. O Replay existente abre uma execução de rota pelo identificador. Tratar essa diferença como lacuna do produto, pois muda o que o operador consegue fazer.

As APIs de Anthropic e DeepSeek já responderam a análises manuais verificadas em 16/12. As execuções concluídas 11 e 13 continuam visíveis no Chrome. O teste automático com ações simuladas pertence ao ensaio isolado. Na máquina, o ambiente permanece misto, de modo que o worker automático de incidentes não inicia. A prova de aviso real, mensagem ou ligação e o exercício humano R7 continuam pendentes.

## Ambiente e validação

A máquina estava sem os quatro processos do App 2. O backend, o frontend, o simulador Tracker e o simulador Dirija Bem foram iniciados. O simulador Dirija Bem usa somente o cadastro exclusivo 644. O banco respondeu e foram confirmados dois pontos consecutivos em cada fonte. Tracker gravou 7344049 e 7344059. Dirija Bem gravou 73248950 e 73248951 na viagem 951719. Saúde exibiu ambas as fontes saudáveis naquele recorte, com estado geral degradado e integrações restantes desconhecidas.

Havia duas versões concorrentes do coletor Dirija Bem no Git. Foi preservada a versão publicada, com releitura limitada e tentativas persistidas, junto da correção local que reduz contenção do Tracker. A linha de commits local foi preservada na branch `backup/auditoria-antes-integracao-59fdbac`. A integração passou por 32 testes focados e foi publicada antes da correção de interface.

## Percurso por função

| Função | Evidência desta rodada | Limite ou próxima validação |
|---|---|---|
| Acesso e navegação | Login real e 11 abas abertas em Chromium via Playwright | Recuperação de senha por canal exige ensaio próprio |
| Dashboard Tracker | SIM-1000 selecionado. Última posição HTTP 200 e histórico HTTP 200 com 100 pontos | A rota do mapa representa a trilha de acompanhamento. Falta listar viagens fechadas por data e unidade. Consulta de posição ainda tem ordenação cara |
| Dashboard Dirija Bem | Cadastro 644 listado. Rota de simulação HTTP 200 com 232 pontos na segunda consulta. Marcador, trilha e rótulo de simulação verificados no Chrome | Cadastro simulado sem rota de celular, como esperado. O teste atual não comprova GPS recente do telefone do proprietário |
| Histórico de viagens | Aba Replay exige identificador da execução. API Tracker retorna posições limitadas. API Dirija Bem retorna a última viagem por origem | Implementar seletor de alvo e intervalo em uma tela de viagens. Usar viagens persistidas no Dirija Bem e definir critérios de agrupamento e fronteiras no Tracker |
| Replay | Abertura e formulário verificados. O backend oferece contrato de execução, rota planejada, posições e episódios | Exercitar reprodução com ID de ensaio nesta sessão futura. Ela não substitui a tela de viagens por período |
| Timeline | Tela abriu com filtros por fonte e tipo | Confirmar evento escolhido, posição e vínculo na demonstração dirigida |
| Eventos | Catálogo e contagem operacional abriram com quatro eventos no recorte observado | Diferenciar detector ativo, ausência de telemetria e itens planejados pela cobertura do protocolo |
| Análises | Filtro de datas 23/12 00h00 a 24/12 23h59 respondeu HTTP 200. Interface mostra fuso e comparação | Separar análise agregada de viagens por veículo. Qualidade de score ainda depende de calibração. Exportação e agenda requerem validação específica |
| Sensores e estado patrimonial | Integração unitária de leitura de sensores passou após a conciliação do Tracker | Roteiro de inspeção na aba Sensores e mutações controladas ainda a executar. Suspeita exige combinação de sinais e triagem |
| Cercas, atribuição e revisão | Camada de cercas abriu no mapa. Alpha anterior desenhou e persistiu círculo e polígono. R7 isolado repete trajetória e mede divergências | Repetir cruzamento nas duas fontes nesta máquina e medir falsos positivos e negativos. Erro de GPS persistente perto da borda segue como risco conhecido |
| Incidentes | Fila autenticada abriu com registros persistidos. R7 exercita correlação, concorrência e autoria em ambiente isolado | Percurso humano com dois operadores e supervisor permanece em aberto |
| Monitores AI | Lista abriu com sete monitores ativos | Monitores e seus alvos dão o escopo. A existência do cartão não comprova processamento de ocorrência |
| Agentes | Configuração abriu com alvos, versão ativa e autonomia. Rascunho e ativação foram comprovados em 16/12 | A tela hoje configura versões de agentes já cadastrados. A validação completa exige disparo pelo alvo correspondente |
| Execuções IA | Execuções externas 11 e 13 e revisões locais anteriores exibidas. Teste isolado cobre fila, decisão, controle humano e recibo | O teste manual de LLM não comprova disparo automático. Deadlock observado em dezembro ainda precisa de reprodução e correção específica |
| Avisos internos e canais | Caixa abriu sem entregas nesta conta. Recibos simulados constam da integração isolada | Provar evento → aviso interno → leitura no caso atual. WhatsApp, e-mail, SMS e ligação carecem de aceite do canal destinado ao teste |
| Saúde | Tracker e Dirija Bem saudáveis no instante da captura. Estado geral degradado | Investigar os itens desconhecidos e medir frescor durante operação prolongada |
| App 1 | Identificado como frontend separado, compatibilidade das APIs preservada | O percurso no Chrome desta rodada cobre o App 2. Falta repetir o App 1 autenticado |

## Correções feitas

1. A consulta de última posição Tracker no mapa permite só uma solicitação em andamento por seleção. Respostas tardias deixam de atualizar uma seleção encerrada. A trilha tem limite de 5.000 pontos. A regressão reproduz consulta que demora mais de dois ciclos.
2. O mapa recebeu uma troca explícita para rota simulada do Dirija Bem. O botão identifica a origem durante o acompanhamento. A seleção de outro motorista volta à origem celular. Posição e trilha conferem a origem retornada pela API. O teste cobre a troca e o retorno à fonte padrão.
3. O teste de frenagem atrasada voltou a exercitar a recuperação de um recibo ausente pelo mesmo `ReplayState` usado no worker. A primeira rodada falhou porque o teste chamava o polling avulso. O cenário continua exigindo recuperação de um ponto e ausência de incidente duplicado.

O EXPLAIN da última posição do SIM-1000 usou `fk_veiculo` com ordenação e cerca de 1,2 milhão de linhas estimadas. Evitar solicitações empilhadas reduz a pressão do painel. Ainda é necessário medir e aplicar uma solução de índice ou consulta que preserve a ordem pelo horário observado, incluindo amostras atrasadas. A auditoria não aplicou índice em tabela compartilhada.

## Testes e evidências

**654 testes backend aprovados, 12 opt-in ignorados. 119 testes frontend aprovados, TypeScript e build concluídos.** Chromium e MariaDB isolado foram usados nos ensaios de simuladores, restauração, escopo por empresa e agentes. As credenciais de LLM ficaram vazias nessa suíte; as chamadas externas referenciadas são os registros de 16/12.

No gabarito geral de 37 casos, o detector obteve 21 acertos positivos, 0 falsos positivos, 2 falsos negativos e 14 acertos negativos. No gabarito específico de bordas com 40 casos, foram 4 acertos positivos, 4 falsos positivos, 16 falsos negativos e 16 acertos negativos. O sistema abriu 20 revisões de cerca. São medições de cenários sintéticos; não extrapolar essas taxas para a frota real.

A recuperação de frenagem histórica preservou um único registro de evidência após reprocessamento. A restauração isolada das três bases confirmou paridade das tabelas selecionadas e login autenticado. O exercício técnico de concorrência gravou apenas um reconhecimento. Nenhuma entrega externa foi realizada nos ensaios.

[Evidência de detecção](evidencias/auditoria-2026-12-24/deteccao.json) · [Medição de bordas](evidencias/auditoria-2026-12-24/bordas-cercas.json) · [Percurso no Chrome](evidencias/auditoria-2026-12-24/playwright.json)

- [Mapa Tracker](evidencias/auditoria-2026-12-24/tracker-alvo.png)
- [Rota simulada Dirija Bem](evidencias/auditoria-2026-12-24/dirijabem-rota-simulada.png)
- [Análises por período](evidencias/auditoria-2026-12-24/analises-periodo.png)
- [Replay por identificador](evidencias/auditoria-2026-12-24/tela-Replay.png)

A matriz mantém os 74 itens de evolução, os 37 itens originais e as evidências anteriores. Para cada função demonstrada nesta rodada, a tabela do relatório indica se há confirmação visual, teste isolado ou pendência. Muitos critérios, especialmente canais reais, acessos operacionais e gates de implantação, ainda dependem de revalidação individual. A auditoria funcional não libera piloto real.

- [Matriz de requisitos](MATRIZ_REQUISITOS_AITRACK_2026-12-24.md)
- [Roteiro ao vivo](ROTEIRO_VALIDACAO_AITRACK_2026-12-24.md)

# Alpha test guiado — registro incremental

Rodada iniciada em 16/12/2026, cerca de 15h10 BRT. Checkpoint `9be29da`. Base de código `7f38b17`, plano `316589d`.

## Ambiente e método

Chrome instalado nesta máquina, janela visível e maximizada, controlada por Playwright. Aplicação http://localhost:3003 e API 5009. Conta existente autenticada. Telemetria dos simuladores persistida nos bancos configurados. Execução em andamento; resultados abaixo não substituem os itens ainda pendentes.

## Registro por bloco

| Bloco | Descrição e esperado | Obtido | Estado e evidência |
|---|---|---|---|
| 1/15 | Recuperar conexão e confirmar recepção por fonte | Conexão direta MySQL respondeu; backend reiniciado com saída em /dev/null. Tracker voltou a registrar recepção; Dirija Bem ainda aparecia sem recepção confirmada na tela Saúde. Ambiente misto. | Parcial. B01-saude-ambiente.png. Modo misto impede o worker automático de incidentes atual. |
| 2/15 | Entrar e navegar no Chrome visível | Login na conta existente concluído; menus e dashboard exibidos na janela maximizada. | Acesso aprovado. B02-dashboard-acesso.png. Redimensionamento ainda não repetido nesta rodada. |
| 3/15 | Dois simuladores com cadastros exclusivos | Tracker existente permanece ativo. Criado SIMULADO ALPHA-20261216 DIRIJABEM, CODUSU 644, motorista operacional 21, veículo 82, placa operacional ALP0016. Simulador contínuo iniciado com esse ID explícito. Viagem 951606, placa SIM-D1. Pontos 73166947/73166948 gravados às 15h14m07s/08s. | Gravação Dirija Bem comprovada. B03-cadastro-simulador.json. Recepção pelo ingestor e consulta visual da viagem simulada ainda pendentes. |
| 4/15 | Selecionar Tracker e acompanhar trilha | SIM-1000 selecionado e identidade Veículo simulado rastreador GPS 1 resolvida. Mapa e camada de cercas exibidos. | Parcial, movimento e dois pontos ainda precisam de comprovação específica. B04-tracker-selecionado.png. |
| 5/15 | Dirija Bem pessoal e simulado separados | Ainda pendente nesta rodada. | Pendente. |
| 6/15 | Sensores e estado patrimonial | Ainda pendente. | Pendente. |
| 7/15 | Desenhar e persistir círculo e atribuição | Desenhado com mouse e salvo ALPHA-20261216-CIRCULO, ID 190, UUID 77fa6ef3-1f26-42ba-91ef-b67ba816046d, raio 1225,03 m. Reaberto com geometria v1. Atribuição 189, veículo operacional 1, SIM1000, confirmada pela API e pela interface. | Criação e atribuição aprovadas. B07-circulo-desenhado.png, B07-circulo-atribuido.png e B07-circulo-persistido.json. |
| 8/15 | Desenhar e persistir polígono | Quatro vértices desenhados com mouse, polígono concluído e salvo. UUID 3246a5d7-231f-479a-bc49-caa6645f10a7. Atribuição ao motorista operacional 21 solicitada pela tela. | Criação e atribuição confirmadas. B08-poligono-desenhado.png, B08-poligono-atribuido.png e B08-poligono-persistido.json. |
| 9/15 | Provocar violações e medir detecção | Trajetória TCP enviada ao alvo de teste 83. Consulta não encontrou pontos persistidos; consultas Tracker lentas e conexões acumuladas observadas. | Bloqueado. B09-gabarito-trajeto.json. |
| 10/15 | Conferir monitor e seus alvos | Monitor 27 criado e vinculado aos alvos Tracker 1 e 83 e motorista 21. A nova configuração apresenta os três alvos obtidos da API. | Escopo confirmado; percurso do painel de monitores ainda pendente. |
| 11/15 | Configurar e ativar agente | Agente ALPHA criado, versão 1 ativa, três consultas e autonomia persistidas. Após revisão de usabilidade, versão 2 salva como rascunho e confirmada na API. | Configuração comprovada. B11 e AGENTES-UX-versoes-confirmadas.json. |
| 12/15 | Execução do agente e modelo externo | Após fornecimento das chaves, Anthropic Sonnet 5.5 e DeepSeek V4.1 Flash concluíram análises manuais do incidente sintético 9744, execuções 11 e 13. Respostas, tokens e provedores efetivos exibidos no Chrome. | Parcial. Chamada externa e gravação comprovadas; disparo automático do trajeto controlado ainda pendente. LLM-reais.json e capturas LLM. |
| 13–15/15 | Avisos, relatórios e encerramento | Pendentes; demonstração pausada para correção de usabilidade. | Pendente. |

## Achados em investigação

- O dashboard mostrou score médio 100 e contagens de distribuição incompatíveis com os dez scores exibidos. Reproduzir e conferir unidades do cálculo antes de concluir o diagnóstico.
- Definições de cinco agentes legados existem no banco, mas a consulta inicial não encontrou nenhuma versão de configuração. A existência do cartão não comprova um agente executando.
- A API normal de posição pessoal exclui viagens SIM-Dn, REPLAY e SYNTHETIC. Verificar a experiência específica para consultar o novo motorista simulado.
- O banco remoto reconectou após reinício. Instabilidades de rede e tempos de resposta precisam ser distinguidos de falhas do fluxo funcional.

## Evidências

Arquivos em `docs/evidencias/alpha-2026-12-16/`. Os JSONs preservam os identificadores sem credenciais, cookies ou tokens.

## Interrupção e correção de usabilidade

O usuário interrompeu a demonstração para pedir melhoria da configuração de agentes e explicação do escopo. A tela foi redesenhada e validada; resultado em `VALIDACAO_UX_AGENTES_2026-12-16.md`. O agente ALPHA está vinculado ao monitor 27 e aos alvos Tracker 1 e 83 e motorista 21. Versão 1 ativa e versão 2 rascunho, com três consultas e autonomia persistidas, confirmadas pela API.

O envio TCP controlado não comprovou persistência dos pontos na consulta executada. Havia diversas consultas `positions/latest` sobre Tracker com ordenação por DATAHORA e duração acima de sete minutos, além de conexões de recepção acumuladas. O cenário de violação e reação do agente não está aprovado. Investigar a consulta e a recepção antes de repetir.

Criação das duas geometrias e suas atribuições confirmadas pela API. Nenhum modelo externo foi validado nesta rodada; chaves Anthropic/OpenAI ausentes no ambiente consultado. A demonstração segue pausada para a revisão solicitada pelo usuário.

## Atualização após fornecimento das chaves

Anthropic e DeepSeek configurados com validação real concluída por acionamento manual, conforme `VALIDACAO_ANTHROPIC_DEEPSEEK_2026-12-16.md`. Esse resultado substitui a limitação anterior de chaves ausentes. O modo misto do ambiente, o fluxo de recepção e a revisão da concorrência do ledger continuam pendentes.

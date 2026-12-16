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
| 8/15 | Desenhar e persistir polígono | Quatro vértices desenhados com mouse, polígono concluído e salvo. UUID 3246a5d7-231f-479a-bc49-caa6645f10a7. Atribuição ao motorista operacional 21 solicitada pela tela. | Criação comprovada; confirmar atribuição e persistência. B08-poligono-desenhado.png e B08-poligono-atribuido.png. |
| 9–15/15 | Violações, monitores, agentes, avisos, relatórios e encerramento | Pendentes. | Pendente. |

## Achados em investigação

- O dashboard mostrou score médio 100 e contagens de distribuição incompatíveis com os dez scores exibidos. Reproduzir e conferir unidades do cálculo antes de concluir o diagnóstico.
- Definições de cinco agentes legados existem no banco, mas a consulta inicial não encontrou nenhuma versão de configuração. A existência do cartão não comprova um agente executando.
- A API normal de posição pessoal exclui viagens SIM-Dn, REPLAY e SYNTHETIC. Verificar a experiência específica para consultar o novo motorista simulado.
- O banco remoto reconectou após reinício. Instabilidades de rede e tempos de resposta precisam ser distinguidos de falhas do fluxo funcional.

## Evidências

Arquivos em `docs/evidencias/alpha-2026-12-16/`. Os JSONs preservam os identificadores sem credenciais, cookies ou tokens.

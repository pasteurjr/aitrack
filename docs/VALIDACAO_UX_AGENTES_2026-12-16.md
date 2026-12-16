# Configuração de agentes — clareza e usabilidade

Data: 16/12/2026. Checkpoint anterior: `85286ea`. Correção solicitada durante o alpha test guiado.

## Problema

O formulário exibia códigos como `position.latest` e `geofence.list_for_vehicle`, campos sem organização visual e ações em inglês. O operador não conseguia entender o conjunto acompanhado nem distinguir configuração, capacidade de consulta e execução efetiva.

## Resultado entregue

A tela foi organizada em cinco seções: missão e conjunto monitorado, informações para consulta, autonomia e resposta, forma de análise e revisão para salvar. Campos têm largura consistente, espaçamento, rótulos, descrições e foco visível. As seções e cartões se adaptam à largura disponível.

A seleção do agente consulta o monitor e seus alvos na API. A lista apresenta veículos e motoristas das duas fontes. Uma falha de consulta é mostrada explicitamente e permite repetir. Respostas de uma seleção anterior são descartadas. O botão Ver monitor e alvos abre o monitor selecionado na navegação principal.

As consultas agora se chamam Cadastro do veículo, Última posição recebida, Histórico de posições e Cercas do veículo. Cada uma explica os dados fornecidos. Os códigos do contrato permanecem nos payloads da API.

Ações e níveis de autonomia foram traduzidos. O operador consegue distinguir observação, recomendação, aprovação humana e ações elegíveis dentro de limites. O número máximo de ações fica junto da autonomia. A tela identifica que esta configuração trabalha em simulação e explica a dependência dos canais para mensagens e ligações.

A configuração ativa aparece com missão, provedor, modelo e autonomia. Usar versão ativa como base preenche um novo formulário e preserva a versão em uso. O resumo lateral descreve a nova versão; o histórico apresenta apenas versões do agente selecionado.

## O agente acompanha apenas cercas?

O escopo pertence ao monitor: um agente pode acompanhar vários veículos e motoristas. Os detectores geram ocorrências a partir da telemetria disponível, incluindo comportamento de direção e cerca. As consultas autorizadas fornecem contexto para a análise; elas não ampliam o acesso ao restante da frota.

A configuração da demonstração está vinculada ao monitor 27 e tem três alvos: ALP0017 / ALPHA-TRK-16, SIM1000 / SIM-1000 e o motorista SIMULADO ALPHA-20261216 DIRIJABEM. São dois veículos Tracker e um motorista Dirija Bem. A tela obtém essa lista da API.

O provedor ativo da demonstração é `simulation-rules / rules-v1`: triagem por regras predefinidas, sem chamada a modelo de linguagem. O ambiente consultado não tinha chaves de OpenAI ou Anthropic configuradas. Alterar o texto de instruções não transforma as regras locais em um modelo externo. A validação da integração externa permanece pendente.

## Validação

- **114 testes frontend aprovados em 25 arquivos**, incluindo nove testes específicos da configuração.
- TypeScript e build Vite aprovados. O aviso de bundle acima de 500 kB permanece.
- Testes cobrem consulta e apresentação dos alvos, nomes compreensíveis, payload com códigos originais, separação entre salvar e ativar, regras locais, ações de simulação, erro e repetição da consulta, resposta antiga de outro monitor, agente sem vínculo e uso da configuração ativa como base.
- Playwright no Chrome visível confirmou os três alvos reais e o preenchimento pela versão ativa.
- A gravação conectada concluiu a **versão 2 como rascunho**, com três políticas de consulta e política de autonomia persistidas. A API confirmou **versão 1 ativa e versão 2 draft**. Houve instabilidade de gravação durante a sessão; o estado final foi consultado separadamente na API.
- Larguras de 390, 768, 1280 e 1854 px verificadas sem transbordamento horizontal do documento ou do painel. Em 390 px, o painel teve largura e conteúdo de 375 px; em 1854 px, ambos 1839 px.
- Capturas desktop e móvel inspecionadas visualmente. Rótulos acessíveis de seleção e campos longos estabilizados para navegação e automação.

## Evidências

Pasta `docs/evidencias/alpha-2026-12-16/`.

![Tela em desktop](evidencias/alpha-2026-12-16/AGENTES-UX-1854.png)

![Consultas com descrições](evidencias/alpha-2026-12-16/AGENTES-UX-consultas-e-acoes.png)

Resultados estruturados: `AGENTES-UX-larguras.json` e `AGENTES-UX-versoes-confirmadas.json`. Captura móvel em `AGENTES-UX-390.png`. Logs temporários da validação em `/tmp/aitrack-agentes-ux-suite-validada.log`, `/tmp/aitrack-agentes-ux-tsc-validado.log` e `/tmp/aitrack-agentes-ux-build-validado.log`.

## Limites e continuidade do alpha

Esta correção melhora a configuração e a compreensão do escopo. A demonstração original permanece pausada por solicitação do usuário. O cenário controlado de recepção de posições ainda precisa ser repetido após investigar as consultas Tracker lentas e o acúmulo de conexões. A ausência de chamada a LLM externo e a entrega de canais continuam itens separados de validação.

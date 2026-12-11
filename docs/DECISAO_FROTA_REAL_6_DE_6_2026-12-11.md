# Decisão de prontidão para frota real

**11 de dezembro de 2026 · Etapa 6 de 6 · Checkpoint `956e339`**

**Revisão avaliada:** `013582c`. A etapa encerra a avaliação de liberação. A operação com clientes e veículos reais fica **sem liberação (NO-GO)**. Testes controlados com simuladores e dados sintéticos continuam liberados.

## Por que a frota real ainda não foi liberada

Em 37 cenários rotulados de Tracker e Dirija Bem, a fila deixou passar **11 de 23 ocorrências esperadas** e alertou em **3 de 14 situações sem ocorrência**. Houve uma saída breve de cerca perdida em cada fonte. No ensaio de indisponibilidade, a API continuou indicando `ready` com o Tracker há 181 segundos sem dados recentes. Os resultados vêm de uma amostra sintética desenhada para testar condições específicas e servem para localizar falhas. [Matriz de detecção e evidências de origem](VALIDACAO_R7_5_DE_6_2026-12-11.md)

O produto já demonstrou rastreamento das duas fontes, fila de incidentes, cercas circulares e poligonais, perfis por empresa e triagem automática com recibo simulado. A última restauração isolada recuperou Tracker, Dirija Bem e o banco operacional no mesmo backup. As duas fontes e seus incidentes voltaram a ser consultáveis em **2,537 segundos**, medidos no ensaio local. A sessão anterior e um novo login funcionaram. [Agentes e recibos simulados](VALIDACAO_AGENTES_3_DE_6_2026-12-10.md) · [Restauração autenticada](evidence/ensaio-r7-2026-12-11/restauro-tres-bases.json)

## Condições para uma nova decisão

| Condição | Evidência revisada | O que falta comprovar |
|---|---|---|
| Detecção e qualidade do alerta | Círculos e polígonos detectaram saídas sustentadas. Saídas breves, GPS deslocado e direção perigosa geraram divergências. O score isolado já falhou como gatilho. | Engenharia e operação revisam os 14 erros com o gabarito, aprovam critérios por tipo e gravidade, corrigem os casos críticos e medem novamente em amostra representativa dos dois sistemas. [R7 e matriz](VALIDACAO_R7_5_DE_6_2026-12-11.md) · [Score R4](VALIDACAO_R4_2026-11-26.md) |
| Saúde das fontes | O detector evitou alertas de offline em massa durante a interrupção simulada. A prontidão continuou positiva com Tracker desatualizado. | Diferenciar fonte atrasada ou indisponível de veículo offline, confirmar a indicação na interface e demonstrar recuperação e reconciliação em cada fonte. [Evidência Tracker](evidence/ensaio-r7-2026-12-11/origem-tracker.json) |
| Continuidade e operação humana | Backup e restauração das três bases, acesso autenticado, concorrência e recuperação de fila passaram em ambiente descartável. | Dois operadores e um supervisor executam o R7, registram suas decisões e aprovam o tempo máximo de recuperação e a perda admissível de dados. A equipe confirma o procedimento no ambiente-alvo. [Roteiro R7](EXERCICIO_OPERACIONAL_R7.md) |
| Isolamento, acessibilidade e implantação | API e navegador passaram com duas empresas, seis papéis e migration 068 no ambiente isolado. Teclado cobriu a fila e o editor de cercas. | Conferir os vínculos de cada empresa, aplicar e verificar a migration no ambiente de implantação, homologar os fluxos críticos com leitor de tela e validar a segurança e o TLS do ambiente publicado. [Homologação 4/6](VALIDACAO_HOMOLOGACAO_4_DE_6_2026-12-11.md) · [Aceite humano R6](VALIDACAO_R6_2026-11-26.md) |
| Modelo, autonomia e canais | As regras locais geraram decisão e recibo. O fluxo registrou revisão humana em casos críticos, pausa, tomada de controle e fallback. Os adaptadores passaram em loopback. | Homologar o modelo selecionado e os canais de mensagem e voz no sandbox dos fornecedores. Registrar quem pode autorizar contato, como validar o destinatário, quais ações exigem revisão como cancelar ações pendentes e como evitar envios repetidos. [Agentes](VALIDACAO_AGENTES_3_DE_6_2026-12-10.md) · [Barreiras e canais R5](VALIDACAO_R5_2026-11-26.md) |
| Configuração, dependências e credenciais | A consulta desta rodada retornou zero avisos conhecidos nos dois lockfiles dos frontends e nas 11 dependências Python resolvidas. As credenciais existentes foram preservadas conforme o escopo de teste. | Conferir o artefato efetivamente publicado, repetir os controles no ambiente de implantação e registrar o tratamento da exposição histórica antes da liberação real. [Resumo das dependências](evidence/DECISAO_6_DE_6_DEPENDENCIAS_2026-12-11.json) · [Registro R2](VALIDACAO_R2_2026-11-26.md) |
| Responsáveis e escopo do piloto | Há playbooks, roteiro de exercício e procedimentos de contingência registrados. | Produto, operação e segurança aprovam empresas e veículos participantes, janela, suporte, consentimento para uso dos dados/canais, indicadores, critérios de parada e responsável pela reversão. [Decisão anterior](DECISAO_PILOTO_CONTROLADO_2026-11-25.md) |

## Verificação técnica desta revisão

- Regressão da revisão avaliada com **604 testes de backend aprovados** e 12 integrações opt-in fora do ensaio. O App 2 passou em 100 testes e no build TypeScript/Vite. [R7 e reprodução](VALIDACAO_R7_5_DE_6_2026-12-11.md)
- `npm audit --json` consultou o registro npm para os dois lockfiles. `pip-audit -r requirements-monitors.txt -f json` consultou as dependências resolvidas a partir do manifesto. Esses resultados cobrem avisos de dependências conhecidos pelas fontes consultadas. [Documentação npm](https://docs.npmjs.com/cli/v11/commands/npm-audit/) · [Documentação pip-audit](https://github.com/pypa/pip-audit) · [Resultado da rodada](evidence/DECISAO_6_DE_6_DEPENDENCIAS_2026-12-11.json)

**Saldo do plano:** a etapa 6/6 está concluída com decisão NO-GO para frota real. A única etapa ainda aberta desta rodada é a **5/6**, pelo exercício e aceite da equipe no R7. Fechar o exercício é parte do aceite. Os demais critérios acima também precisam de evidência antes de uma nova decisão de liberação.

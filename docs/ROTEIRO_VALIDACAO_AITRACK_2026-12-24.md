# Roteiro de demonstração ao vivo — AITrack + DataDrivr

Preparado em 24/12/2026. Usar o Chrome maximizado com a aplicação em `http://localhost:3003`. Mostrar uma função por vez e manter o alvo selecionado visível. Apresentar o que é observado na tela naquele momento. Repetir a preparação se as datas ou os registros tiverem mudado.

| Ordem | Ação no Chrome | O que apontar | Condição para avançar |
|---|---|---|---|
| 1 | Entrar e abrir Saúde | Nome e horário da última recepção de Tracker e Dirija Bem | Os dois horários avançam durante a sessão |
| 2 | Dashboard → Tracker → SIM-1000 | Identidade do alvo, ponto recente, velocidade e trilha | Observar duas posições novas e conferir a fonte |
| 3 | Dashboard → Dirija Bem → SIMULADO ALPHA → Ver rota simulada | Rótulo de simulação, marcador e caminho do cadastro 644 | A rota aparece e acompanha os registros do simulador |
| 4 | Voltar ao celular e selecionar o cadastro autorizado | Origem e horário. Se o aparelho estiver sem envio recente, mostrar a mensagem de atraso | Validar leitura recente somente quando houver um ponto novo do celular |
| 5 | Abrir Replay | Campo de execução de rota. Usar um identificador preparado e confirmado no ensaio, se disponível | Para demonstrar viagens entre duas datas, é preciso entregar a busca por alvo e período primeiro |
| 6 | Análises → De e Até → Tracker ou Dirija Bem → Atualizar | Comparação com período anterior, eventos e exposição, com período e fuso visíveis | Confirmar HTTP 200 e o recorte selecionado. Usar CSV/JSON após comprovar o relatório gerado |
| 7 | Timeline e Eventos | Filtrar tipo e fonte, abrir evento no mapa e apontar tipos efetivamente detectados | A ocorrência deve ter origem, alvo e hora correspondentes ao filtro |
| 8 | Selecionar Tracker → Sensores | Ignição, tensão, GPS e outros sinais que a fonte realmente enviou | Alterar política ou estado patrimonial somente em alvo de ensaio |
| 9 | Dashboard → Criar cerca | Desenhar círculo e polígono com o mouse. Salvar, atribuir alvo e reabrir | Conferir geometria, versão e vínculo; executar trajetória controlada para medir saída e retorno |
| 10 | Incidentes → abrir ocorrência | Identidade, evidências, severidade, SLA, trilha de atendimento e ações | Em incidente de ensaio, reconhecer, assumir, comentar e resolver. Conferir persistência |
| 11 | Monitores AI → abrir monitor ALPHA. Agentes → selecionar configuração | Alvos Tracker/Dirija Bem, missão, versão ativa, consultas autorizadas e autonomia | Explicar quais ocorrências disparam o agente e quais dependem de revisão |
| 12 | Execuções IA → filtrar os agentes Anthropic e DeepSeek | Execuções 11 e 13, modelo efetivo, tokens, evidências e recomendação | Para provar resposta automática, gerar incidente novo em ambiente integral de simulação e rastrear incidente → fila → decisão → recibo |
| 13 | Notificações → abrir aviso do ensaio, se existir | Identificador do incidente e estado de leitura | Mostrar recibo de simulação e entrega interna apenas quando cada registro estiver confirmado |

Falas sugeridas para as primeiras telas:

> “Este é o SIM-1000. O ponto vem do Tracker. Repare no horário antes de acompanhar o trecho desenhado no mapa.”

> “Agora selecionei o cadastro exclusivo de simulação do Dirija Bem. O botão informa a origem da rota. Ao voltar para o celular, a consulta muda para os pontos recebidos dessa origem.”

> “Análises permite comparar eventos entre duas datas. Replay abre uma execução de rota pelo identificador. Na versão auditada, a busca das viagens de um único veículo por datas ainda precisa ser implementada.”

> “Neste incidente, os dois modelos registraram recomendações sobre a mesma evidência. Estes registros foram acionados manualmente. O teste automático precisa de uma nova ocorrência com a fila em execução.”

Na demonstração, guardar uma captura antes e depois das mudanças e anotar o ID da fonte, da viagem ou do incidente. Quando um pré-requisito falhar, registrar a mensagem da tela e seguir para uma função independente.

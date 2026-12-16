# Anthropic e DeepSeek — integração e validação real

Data: 16/12/2026. Checkpoint anterior: `dd338b2`. Modelos e chaves fornecidos pelo proprietário.

## Resultado

As duas chaves foram aceitas nas consultas autenticadas de modelos. Os modelos solicitados foram confirmados como disponíveis: `claude-sonnet-5-5` e `deepseek-flash`. O segundo é o identificador publicado pela DeepSeek para V4.1 Flash. As chaves foram configuradas no arquivo privado `aitrackdatadrivr/config/.env`, ignorado pelo Git. Este relatório contém somente metadados e evidências das análises.

Foram criadas duas definições ALPHA, cada uma com monitor próprio e os mesmos três alvos sintéticos do monitor 27: veículos Tracker 1 e 83 e motorista Dirija Bem 21. As configurações usam autonomia de recomendação e ações em simulação. O agente ALPHA local anterior e sua configuração permanecem identificados separadamente.

As análises foram acionadas **manualmente** sobre o incidente **9744**, já persistido, do veículo SIM-1000. É uma ocorrência anterior de curva acentuada em telemetria sintética. A validação não gerou um novo evento nem comprovou o ciclo automático do trajeto TCP que havia sido bloqueado no alpha.

| Provedor | Modelo que respondeu | Execução | Tokens entrada / saída | Duração registrada | Resultado |
|---|---|---|---|---|---|
| anthropic | `claude-sonnet-5-5` | 11 | 1647 / 929 | 10688 ms | succeeded |
| deepseek | `deepseek-flash` | 13 | 1212 / 515 | 6334 ms | succeeded |

Os dois resultados atenderam ao contrato JSON da decisão, foram gravados com evidências e autorização e exibidos em Execuções IA no Chrome. O identificador da chamada, o provedor e o modelo efetivos aparecem separados da configuração solicitada. Não foi usado fallback nessas duas execuções concluídas.

Ambos classificaram o caso como atenção e recomendaram acompanhamento e revisão humana. O texto produzido e a confiança declarada pelo modelo ainda exigem avaliação humana; a validade do JSON não mede a precisão da análise.

## Implementação

- Novo adaptador DeepSeek pela API Chat Completions compatível com OpenAI, endpoint oficial, resposta JSON, limite de saída, timeout e raciocínio inicial desativado.
- DeepSeek adicionado ao catálogo de provedores aceitos na ativação e à tela Agentes. A seleção preenche `deepseek-flash`. Anthropic preenche `claude-sonnet-5-5`.
- Sonnet 5.5 usa os parâmetros aceitos pela API atual, omitindo temperatura e definindo `between_tools` com esforço baixo para esta triagem curta. Outros modelos Anthropic mantêm o caminho anterior.
- Opt-in privado `AITRACK_EXTERNAL_AI_IN_SIMULATION=1` habilita LLM real no worker de simulação. O comportamento padrão permanece com regras/fallback. Esse opt-in não libera canais externos nem substitui as regras de disparo por modo de operação.
- Provedor efetivo, modelo e identificador da chamada ficam registrados na saída da execução. Respostas vazias, incompletas ou fora do contrato são recusadas.
- SDKs Anthropic e DeepSeek foram configurados sem retry automático do próprio SDK; o worker preserva sua política de fila e resiliência. A validação manual limitou a saída a 1.500 tokens por chamada.

## Correção descoberta nas chamadas reais

A primeira resposta do Anthropic atingiu a gravação e encontrou erro de data. Evidências JSON podem conter horário ISO com offset ou `Z`, enquanto o campo MariaDB é DATETIME. A persistência agora converte horários com fuso para UTC sem offset. O JSON original e seu hash permanecem preservados; horários sem fuso mantêm a hora informada.

Um teste com MariaDB isolado confirmou gravação de `2026-12-16T15:00:00-03:00` como `2026-12-16 18:00:00`, mantendo o texto original na decisão. As chamadas reais foram então persistidas com sucesso.

Na tentativa inicial concorrente, a criação de uma execução DeepSeek sofreu deadlock antes da chamada ao provedor. A validação foi sequenciada, preservando os resultados bem-sucedidos. Essa concorrência do ledger precisa de revisão específica; este resultado não declara esse bloqueio resolvido. Uma resposta foi armazenada temporariamente para evitar nova cobrança caso apenas a persistência precisasse ser repetida. Tentativas falhas permanecem identificadas no histórico.

## Testes e ambiente

**647 testes backend aprovados, 12 opt-in ignorados**, incluindo regressão com MariaDB isolado para horários de evidência. **117 testes frontend aprovados em 25 arquivos**, TypeScript e build Vite concluídos. O aviso de bundle acima de 500 kB permanece. O mock de provedor do teste do worker foi atualizado para o contrato que inclui provedor e modelo efetivos; a asserção confere a persistência desses campos.

Logs temporários: `/tmp/aitrack-provedores-suite-final.log`, `/tmp/aitrack-provedores-ui-final.log` e `/tmp/aitrack-provedores-build-final.log`. Capturas de ambos os modelos foram conferidas no Chrome autenticado; a sessão expirada foi renovada com a conta existente antes da consulta.

Os testes automatizados usam chaves vazias e bancos locais isolados. As chamadas pagas foram executadas em etapa explícita de validação, fora da suíte. SDKs já instalados: Anthropic 0.57.1 e OpenAI 1.95.1; não foi necessário instalar ou atualizar pacotes no Python global.

## Preços consultados e escopo do custo

Valores consultados em 16/12/2026, em dólares por um milhão de tokens.

| Modelo escolhido | Entrada sem cache | Saída |
|---|---|---|
| Sonnet 5.5 | US$ 2 | US$ 10 |
| DeepSeek V4.1 Flash | US$ 0,15 fora de pico / US$ 0,30 no pico | US$ 0,60 fora de pico / US$ 1,20 no pico |

Para os tokens das duas execuções concluídas, a estimativa sem cache é US$ 0,012584 para Anthropic e US$ 0,0004908 a US$ 0,0009816 para DeepSeek. Isso não representa a cobrança total da sessão: houve uma chamada anterior seguida de falha de persistência. O valor da conta do provedor prevalece. O campo de custo do ledger permanece não informado; a estimativa deste relatório é separada.

Fontes oficiais: [Sonnet 5.5 e preços](https://platform.claude.com/docs/en/models/sonnet-5-5/overview), [parâmetros do Sonnet 5.5](https://platform.claude.com/docs/en/models/sonnet-5-5/whats-new-sonnet-5-5), [modelos e preços DeepSeek](https://api-docs.deepseek.com/quick_start/pricing/), [JSON DeepSeek](https://api-docs.deepseek.com/guides/json_mode/) e [modo de raciocínio](https://api-docs.deepseek.com/guides/thinking_mode/).

## Evidências

Dados resumidos e decisões em `docs/evidencias/alpha-2026-12-16/LLM-reais.json`. A tentativa intermediária está preservada em `LLM-tentativa-intermediaria.json`.

![Anthropic no Chrome](evidencias/alpha-2026-12-16/LLM-Anthropic-decisao-real.png)

![DeepSeek no Chrome](evidencias/alpha-2026-12-16/LLM-DeepSeek-decisao-real.png)

## Continuidade

A integração dos dois provedores e as duas análises manuais estão comprovadas. O ambiente principal continua misto. Seu worker automático de incidentes depende de modo integral de simulação; o opt-in de LLM não muda essa condição. A retomada do alpha exige recuperar o fluxo de posições Tracker, repetir o trajeto controlado e validar disparo automático, sem tratar esta chamada manual como prova desse ciclo. Mensagens e ligações reais permanecem fora desta validação.

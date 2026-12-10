# A01 — Persistência de incidentes com identidade da empresa

**Data:** 10/12/2026 · **Checkpoint anterior:** `03739f7` · **Etapa técnica 1 de 6 após a auditoria**

## Resultado esperado

Gravar o incidente de comportamento com a empresa cadastrada para a identidade externa. Para cerca, usar a empresa da cerca versionada e confirmar que a atribuição e a geometria pertencem a ela. Preservar o evento Tracker se não houver vínculo de empresa ou se a identidade não puder ser resolvida de forma única. Repetir a mesma evidência sem duplicar a timeline. Recuperar uma falha de correlação de cerca sem duplicar o incidente.

## Resultado obtido

- O comportamento consulta vínculo ativo em `monitoramento.tenant_source_bindings` e empresa ativa. Chaves do cadastro: `tracker / device_id` e `dirijabem / user_id`. Sem correspondência a gravação do evento/score Tracker continua e o log indica o motivo da ausência de incidente. Identidades ambíguas têm motivo próprio. O sistema não escolhe uma empresa padrão.
- A correlação de cerca obtém a empresa do cadastro persistido e valida a relação entre cerca, atribuição e versão geométrica. Uma atribuição já arquivada pode continuar servindo como evidência de um evento histórico.
- As duas correlações preservam a chave histórica e só anexam evidência a incidente encontrado no mesmo escopo de empresa. Quando a chave já pertence a outra empresa, a operação não associa o incidente à nova evidência.
- A suíte backend concluiu com **584 aprovados e 12 ignorados**. O aviso do pytest sobre reescrita de módulo não afetou o resultado. Os 12 testes ignorados são opt-in do banco compartilhado. O teste de concorrência opt-in foi ajustado para usar uma atribuição e versão existentes, em vez de identificadores fictícios.

## Prova no MariaDB descartável

O teste usa socket privado, tabelas mínimas do Tracker e migrations de operação até 065, incluindo a **064 real**. O ambiente contém duas empresas e dados sintéticos. A suíte geral foi executada com rede externa bloqueada e conexões MySQL permitidas somente no socket descartável.

| Cenário | Esperado | Observado |
|---|---|---|
| Tracker com cadastro e Tracker sem vínculo | Ambos preservam evento e score. Só o primeiro abre incidente. | 2 eventos, 2 scores, 1 incidente de comportamento. |
| Reaplicar a mesma evidência e fundir evento Dirija Bem | A repetição não soma evidência. A nova fonte válida faz a fusão. | Mesmo incidente da empresa 42, origem `fused` e 2 entradas de timeline. |
| Tentar usar a mesma chave após alteração do vínculo para outra empresa | Evidência continua separada. | Retorno `incident_tenant_mismatch`, timeline continua com 2 entradas. |
| Saída de cerca Tracker com falha de correlação injetada | Evento persiste e fica disponível para retry. | Dois workers concorrentes: um recuperou a ocorrência e o outro recuperou zero. Repetição posterior: zero. |
| Retorno Tracker e nova saída de cerca Dirija Bem | Recuperação enriquece o incidente anterior. Nova saída gera outro incidente da empresa da cerca. | 3 eventos de cerca correlacionados, em 2 incidentes, ambos da empresa 42. Reenvio da mesma posição Dirija Bem gerou zero evento. |

Reprodução local a partir de `aitrackdatadrivr/`, com os binários MariaDB disponíveis:

```bash
python3 -m pytest -q tests/integration/test_incident_tenant_isolated_mysql.py
```

## Limites e próxima etapa

A prova cobre o caminho de persistência comportamental e a entrada do motor de cercas pelas duas fontes. O episódio de comportamento Dirija Bem foi entregue diretamente ao correlacionador no teste. A captação automática desses episódios pelo runtime padrão será verificada na etapa **2 de 6**, com os dois simuladores. A prova de associação da cerca usa a atribuição registrada. O isolamento de quem pode cadastrar atribuições, listar frota, configurar agentes e exportar ainda pertence à etapa 4.

O código usa os vínculos que estiverem cadastrados no ambiente. Vínculos para o ensaio integrado devem ser preparados exclusivamente para as identidades sintéticas do ensaio. Eventos comportamentais gravados sem vínculo permanecem no histórico e não são cotejados automaticamente após novo cadastro. Eventos de cerca que já atingiram o teto de tentativas exigem revisão e reprocessamento dirigido. A validação não aplicou migrations, recadastro ou reprocessamento no banco compartilhado.

A etapa **1 de 6** fica aprovada no escopo isolado. R7 humana continua pendente e a decisão R8 segue GO para testes controlados e NO-GO para operação real.

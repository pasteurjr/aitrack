# Etapa 3 de 6 — Incidente, análise e recibo simulado

**Data:** 10/12/2026 · **Checkpoint pré-etapa:** `853701b`

## Resultado esperado

A abertura automática de um incidente deve enfileirar análise para o agente ativo que monitora aquele alvo. O worker deve registrar a decisão, as evidências, a avaliação de autonomia e, quando autorizado, o recibo de uma ação simulada. Repetição do evento, expiração da reserva de processamento e intervenção humana devem preservar essa trilha.

## O que foi entregue

- O disparo usa o cadastro da empresa, monitor, fonte e alvo ativo. Veículo tem correspondência direta. Motorista do Dirija Bem exige identidade resolvida e vínculo com o veículo na data do incidente.
- O job é gravado na transação de abertura do incidente. A chave por agente e incidente impede disparo duplicado. O inicializador normal supervisiona o worker em ambiente reconhecido como simulação.
- A tela de agentes oferece **Regras locais (simulação)**. Esse provedor interpreta a severidade e referencia o incidente persistido. Configurações Anthropic/OpenAI recebem fallback para revisão humana nesse modo.
- Se o operador assumir a ocorrência, ou se o incidente ou configuração perder elegibilidade durante a análise, o worker cancela o registro de decisão e de ação. Se a severidade aumentar, a autorização usa a severidade persistida atual.
- Decisão, recibo e conclusão do job são gravados na mesma transação. Uma reserva vencida cancela a tentativa interrompida e permite retomar no limite da fila.
- **Execuções IA** exibe recibos, fallback e revisão. A leitura da API exige permissão de agentes e respeita a empresa da sessão.

## Validação

| Cenário | Resultado observado |
|---|---|
| Evento moderado Tracker reaplicado | Um job para o agente da empresa correta, uma decisão e um recibo `notify_operator`. O agente de outra empresa com o mesmo alvo não recebeu job. |
| Saída crítica de cerca | Um job e uma decisão com `approval_required`. Zero recibos simulados nesse incidente. |
| Incidente Dirija Bem com agente configurado para OpenAI | O alvo motorista recebeu o job. Fallback registrou revisão obrigatória e zero recibos. A prova bloqueou uma eventual chamada à fábrica do SDK externo. |
| Pausa e retomada | O evento permaneceu pendente sem consumir tentativa. Após retomar, foi concluído uma vez. |
| Operador assume durante a decisão | Execução ficou `cancelled`. Zero decisões e recibos associados ao incidente. |
| Worker interrompido antes de concluir | Tentativa antiga ficou cancelada com `LEASE_EXPIRED`. Segunda tentativa concluiu com um recibo, a repetição não teve trabalho. |
| Ambiente diferente de simulação | A abertura de outro incidente não criou novo job automático. |
| Canais de ação | A fila de envio `action_queue` ficou vazia na prova do ciclo. Os recibos existem apenas na trilha de simulação. |

**Regressão:** 595 testes de backend passaram e 12 integrações opt-in ficaram de fora. O App 2 passou em 100 testes e no build TypeScript/Vite. O bundle principal manteve o aviso de tamanho.

[Captura do recibo na tela Execuções IA](evidence/ensaio-3-6-2026-12-10/recibo-simulado.png). O navegador entrou com a sessão de ensaio e carregou a decisão e o recibo da API real.

## Reprodução e escopo

A prova monta a camada operacional em MariaDB descartável por socket local. Cobra o mesmo loop de análise iniciado por `run.py`, com scripts de ingestão já exercitados na etapa 2. No ciclo principal, foram três jobs, três execuções e um recibo. O segundo cenário tratou pausa, tomada de controle e retomada de reserva vencida.

```bash
cd aitrackdatadrivr
AITRACK_RUN_DB_INTEGRATION=0 python3 -m pytest -q tests/integration/test_agent_simulation_isolated_mysql.py
```

Para conferir a tela pelo Chromium, compile o frontend com `VITE_API_BASE_URL=/api` e aponte `AITRACK_AGENT_DRILL_FRONTEND_DIST` para o build. `AITRACK_AGENT_DRILL_SCREENSHOT` indica onde salvar a captura.

A simulação usa regras locais, com valores de confiança e risco do cenário técnico. O desempenho de um modelo externo e a qualidade da triagem ainda precisam de homologação. Os dados e canais reais continuam fora do aceite. O escopo de empresa das demais APIs e permissões é a próxima etapa.

**Próxima etapa 4 de 6** — completar o ambiente de homologação, com matriz de acesso entre empresas, papéis e cobertura dos fluxos autenticados.

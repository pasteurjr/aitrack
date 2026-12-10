# Etapa 2 de 6 — Tracker e Dirija Bem ponta a ponta

**Data:** 10/12/2026 · **Checkpoint pré-etapa:** `ed29211`

## Resultado esperado

Usar os dois simuladores com registros persistidos. Verificar posições, viagem, rota, direção perigosa e saída de cerca com a origem correta na fila de incidentes. O seletor do Dirija Bem deve mostrar motoristas vinculados à empresa da sessão e refletir mudanças do banco. A seleção deve permitir acompanhar uma viagem em andamento sem criar ou retomar replay.

## Resultado obtido

| Caminho | Evidência |
|---|---|
| Tracker | Gerador Suntech enviou quatro pacotes por TCP ao handler da aplicação. Quatro posições foram gravadas. O cenário gerou um evento de excesso de velocidade e um incidente de saída de cerca. O App 2 consultou a última posição ao selecionar o veículo. |
| Dirija Bem | O simulador contínuo gravou uma viagem sintética e quatro pontos, com velocidades de 60, 25, 25 e 45 km/h. O ingestor consumiu os quatro pontos e gerou um incidente de frenagem, um de aceleração e um de saída de cerca. A segunda leitura consumiu zero pontos. |
| Cadastro | A API entregou os usuários Dirija Bem vinculados a cada empresa. A alteração do nome no MySQL apareceu na resposta e no seletor autenticado. A segunda empresa enxergou seu próprio motorista e zero incidentes da primeira. |
| Navegador | Chromium/Playwright entrou no App 2 com login funcional, selecionou o Tracker, abriu a viagem Dirija Bem e verificou quatro pontos e a rota verde no mapa. A seleção não fez POST de replay. A fila mostrou incidentes de comportamento das duas origens. |
| Banco operacional | Cinco incidentes e cinco evidências correspondentes na timeline. Dois eventos de cerca. As duas fontes registraram processamento de telemetria no painel de saúde. |

[Resultado estruturado](evidence/ensaio-2-6-2026-12-10/resultado.json) · [Rota Dirija Bem](evidence/ensaio-2-6-2026-12-10/rota-dirijabem.png) · [Fila de incidentes](evidence/ensaio-2-6-2026-12-10/incidentes-duas-fontes.png)

## Correções feitas durante a prova

- O primeiro polling do Dirija Bem usava o alias SQL reservado `offset`. O MariaDB agora recebe `latest_id`.
- Os parsers Tracker devolvem a hora do pacote como texto ISO. O salvamento converte para data antes de chamar o motor comportamental. Enviar depressa pacotes espaçados por dois segundos no relógio da fonte deixou de gerar a aceleração espúria que apareceu na primeira execução.
- O Dirija Bem avalia dois pontos consecutivos da mesma viagem, com diferença de pelo menos 10 km/h, intervalo de 1 a 10 segundos e limites físicos compartilhados com o motor Tracker. Só amostras recentes entram nesta detecção. A identidade da evidência vem de `LOCDADCOD`. Os campos legados de acelerômetro e variação angular aguardam calibração.
- O seletor consulta apenas o código e nome de motoristas com cadastro operacional ativo e vínculo, sem embutir nomes. A operação de replay continua explícita para quem tem permissão administrativa. Consultar a viagem ativa segue como leitura.
- Cercas e evidências dos dois bancos convergem em `monitoramento`. Cada origem conserva seu identificador no incidente.

**Regressão:** 593 testes de backend passaram, com 12 integrações opt-in ignoradas. O App 2 passou em 98 testes e no build TypeScript/Vite. O build manteve o aviso de tamanho do bundle.

## Reprodução

O teste cria os esquemas em MariaDB descartável, com acesso por socket privado. Ele usa o código de escrita do simulador contínuo com cenário determinístico e o gerador de pacotes Tracker com handler TCP real em loopback. As respostas de aplicação são reais. O login, os registros, as cercas e as contas são sintéticos. Nenhuma migration ou dado foi aplicado ao banco compartilhado.

A partir de `aitrackdatadrivr/`:

```bash
python3 -m pytest -q tests/integration/test_simulator_flow_isolated_mysql.py
```

Para incluir Chromium, gere o frontend com `VITE_API_BASE_URL=/api` e aponte `AITRACK_DRILL_FRONTEND_DIST` para o build. Com `AITRACK_DRILL_EVIDENCE` o teste salva capturas e o JSON. Os tiles externos foram bloqueados. O mapa mostra o traçado e as cercas sobre fundo neutro.

## Limites

A comparação de velocidade é um detector inicial. A prova não mede sensibilidade, falsos positivos ou agrupamento de acelerações prolongadas em frota real. O contador comportamental do Dashboard continua específico do Tracker. A frenagem e a aceleração Dirija Bem aparecem na fila persistida de incidentes. O exercício usa um veículo Tracker e um motorista Dirija Bem com vínculo de teste. Ambientes sem vínculos ativos mostram o seletor vazio. A revisão dos endpoints legados de leitura por empresa pertence à etapa 4.

**Próxima etapa 3 de 6** — ligar a análise automática de incidentes aos agentes e comprovar a proposta, decisão e recibo de uma ação em simulação.

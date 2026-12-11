# Etapa 5 de 6 — Ensaio R7 e qualidade da detecção

**Data:** 11/12/2026, BRT. **Checkpoint anterior à etapa:** `127e617`.

## Resultado esperado

Enviar telemetria rotulada do Tracker e do Dirija Bem aos serviços normais de ingestão, conferir cada ocorrência na fila autenticada e medir falsos positivos e falsos negativos por fonte e classe. Validar também o tratamento de uma falha de integração, a concorrência entre operadores e o encerramento de um chamado sem perder a classificação. O aceite formal exige exercício com dois operadores e um supervisor, além de metas de recuperação aprovadas.

## O que foi executado

- **Tracker:** 63 posições via pacotes Suntech em socket TCP local. **Dirija Bem:** 66 posições gravadas pelo `VirtualDriver` e consumidas pelo polling da aplicação. Os dados passaram pelos bancos de origem e pelo banco operacional em MariaDB descartável.
- O gabarito definiu o movimento real do veículo, as leituras recebidas, a fronteira de cada cerca e o limite indicado na via. O resultado foi obtido pela lista autenticada de incidentes persistidos. A segunda leitura do Dirija Bem consumiu zero posições e preservou os IDs e a quantidade de evidências dos incidentes.
- Foram ensaiados perda de frescor da origem Tracker, concorrência entre duas sessões de operador e classificação por uma sessão de supervisor. O Chromium executou o encerramento de um falso negativo e conferiu a classificação depois de atualizar o incidente.
- Os playbooks executáveis passaram nos oito cenários. O validador do runbook retornou zero achados. O exercício automatizado de recuperação usou duas instâncias MariaDB isoladas e arquivos de release já versionados.

## Resultado dos detectores

A unidade é um cenário e sua classe-alvo. FPR é a proporção de situações negativas que geraram ocorrência. FNR é a proporção de ocorrências esperadas que ficaram fora da fila. **Foram 37 cenários, 129 posições e 15 incidentes automáticos.** Os cenários foram escolhidos para testar condições específicas e casos de borda. Os percentuais descrevem essa amostra sintética.

| Fonte | Verdadeiros positivos | Falsos positivos | Falsos negativos | Verdadeiros negativos | FPR | FNR |
|---|---:|---:|---:|---:|---:|---:|
| Tracker | 6 | 2 | 5 | 5 | 2/7 (28,6%) | 5/11 (45,5%) |
| Dirija Bem | 6 | 1 | 6 | 6 | 1/7 (14,3%) | 6/12 (50,0%) |
| Total | 12 | 3 | 11 | 11 | 3/14 (21,4%) | 11/23 (47,8%) |

No conjunto, os intervalos de Wilson de 95% foram 7,6%–47,6% para FPR e 29,2%–67,0% para FNR. O JSON guarda os intervalos por fonte e classe. Esta medição cobre os detectores que alimentam a fila. A avaliação R4 do score isolado continua registrada separadamente. [Avaliação R4](VALIDACAO_R4_2026-11-26.md)

| Classe | Tracker FPR / FNR | Dirija Bem FPR / FNR | Diferença observada |
|---|---|---|---|
| Cerca | 1/2 · 1/3 | 1/2 · 1/3 | Círculo e polígono detectaram as saídas sustentadas nas duas fontes. Um ponto fora foi filtrado. Dois pontos de GPS deslocados abriram alerta indevido. Uma saída real que durou só uma amostra ficou fora da fila. |
| Frenagem brusca | 0/1 · 1/2 | 0/1 · 1/3 | Tracker não reconheceu a frenagem com duas amostras. Dirija Bem reconheceu a mesma frenagem em tempo de ingestão, e o caso entregue oito minutos depois ficou fora da fila. |
| Aceleração brusca | 0/1 · 1/2 | 0/1 · 0/2 | Tracker não reconheceu a aceleração com duas amostras. Dirija Bem reconheceu os dois cenários positivos do ensaio. |
| Curva brusca | 0/1 · 1/2 | 0/1 · 2/2 | Tracker exigiu cinco amostras. O polling Dirija Bem atual gera episódios de aceleração e frenagem. As duas curvas de risco do ensaio ficaram sem incidente. |
| Excesso de velocidade | 1/2 · 1/2 | 0/2 · 2/2 | Com limiar fixo de 80 km/h, Tracker alertou a 86 km/h em uma via rotulada como 100 km/h e deixou passar 48 km/h em uma via rotulada como 30 km/h. Os limites das vias são parte do gabarito. Os dois casos Dirija Bem excederam o limite rotulado sem incidente. |

O conjunto inclui um caso crítico perdido por fonte, referente à saída breve de cerca. Cada caso conserva o gabarito, as amostras e os IDs dos incidentes observados. [Matriz completa de detecção](evidence/ensaio-r7-2026-12-11/deteccao.json)

## Resultado operacional

| Cenário | Resultado observado |
|---|---|
| Dois operadores na mesma versão | Duas sessões enviaram reconhecimento simultâneo. Uma recebeu HTTP 200 e a outra 409. Houve uma única alteração persistida. A sessão rejeitada recarregou a versão atual e a repetição da vencedora devolveu o resultado existente. |
| Classificar e encerrar | Operador recebeu 403 ao tentar classificar. Supervisor registrou um falso positivo e um falso negativo. Antes da correção, resolver o falso negativo trocava seu resultado para verdadeiro positivo. Depois da correção, o encerramento manteve a classificação, o motivo original, seu autor e horário. A tentativa de classificar esse registro manual como falso positivo recebeu 422. |
| Atraso do Dirija Bem | O polling registrou recibos para as 66 posições. A frenagem enviada oito minutos depois apareceu entre as posições persistidas e ficou fora da fila de incidentes. A reconciliação do lote preservou todos os recibos. |
| Silêncio do Tracker | Com último sucesso de origem atrasado em 181 s, dois veículos armados receberam quatro supressões em duas rodadas. Zero episódios de offline veicular. Após novos pacotes, ambos voltaram ao estado normal. A API de prontidão continuou `ready` com o status da integração ainda marcado como saudável. |
| Recuperação | Com as revisões `f09b2cf` e `63e3fe3` e o conjunto de tabelas do harness, o serviço chegou a pronto em 0,477 s no reinício, 1,108 s no restore e 0,499 s no rollback. O backup de 91.481 bytes preservou linhas e triggers verificados. Duas reservas vencidas foram tratadas, uma para nova tentativa e outra para a fila de falhas. Repetir a recuperação processou zero reservas. |
| Canais | Zero entregas externas, chamadas telefônicas ou comandos físicos no ensaio. |

[Ações e concorrência](evidence/ensaio-r7-2026-12-11/operacao.json) · [Encerramento no Chromium](evidence/ensaio-r7-2026-12-11/encerramento-falso-negativo.png) · [Silêncio do Tracker](evidence/ensaio-r7-2026-12-11/origem-tracker.json) · [Recuperação](evidence/ensaio-r7-2026-12-11/recuperacao.json) · [Playbooks](evidence/ensaio-r7-2026-12-11/playbooks.json)

### Restauração das três bases com acesso autenticado

O ensaio complementar incluiu Tracker, Dirija Bem e `monitoramento` no mesmo backup isolado, com migrations operacionais até a 068. A restauração em outra instância preservou os dados comparados de posições, viagens, recibos, incidentes, timeline, fila e triggers. Na API em processo separado, três posições de cada fonte e seus dois incidentes voltaram a ser consultáveis. A sessão anterior ao backup e o novo login funcionaram. Consulta sem sessão recebeu HTTP 401. Esse cronômetro conta até a leitura autenticada da fila e das duas fontes. [Resultado da restauração completa](evidence/ensaio-r7-2026-12-11/restauro-tres-bases.json)

### Regressão e reprodução

**Backend:** 604 aprovados e 12 integrações opt-in fora do ensaio. **App 2:** 100 testes, TypeScript e build Vite aprovados. O build manteve o aviso de tamanho do pacote principal. O ensaio usou login real, sessões sintéticas e requisições de navegador limitadas a loopback.

```bash
cd aitrackdatadrivr
aitrack_r7_dist=$(mktemp -d)
(cd frontend && VITE_API_BASE_URL=/api npm run build -- --outDir "$aitrack_r7_dist")
AITRACK_RUN_DB_INTEGRATION=0 AITRACK_R7_FRONTEND_DIST="$aitrack_r7_dist" \
  AITRACK_R7_EVIDENCE=/tmp/aitrack-r7-evidence \
  python3 -m pytest -q tests/integration/test_r7_operational_rehearsal.py
python3 scripts/run_local_recovery_drill.py --current f09b2cf --previous 63e3fe3
```

## Decisão e pendências

**Ensaio técnico executado. Etapa 5/6 segue aberta para aceite humano.** Os tempos de recuperação pertencem ao harness local. O exercício com dois operadores e um supervisor deve medir a operação no ambiente de homologação e registrar a aprovação de RTO e RPO. Os 11 falsos negativos e os 3 falsos positivos já têm gabarito para revisão nessa sessão.

A correção preserva a classificação dos chamados encerrados a partir desta versão. Ocorrências históricas eventualmente reclassificadas exigem conferência pela timeline. A prontidão de integração pelo frescor e as lacunas de detecção do quadro acima seguem como achados para novo aceite.

**Falta fechar o exercício com a equipe.** A etapa 6/6 já avaliou a liberação e manteve a frota real sem autorização. Os testes controlados seguem autorizados. [Roteiro da operação](EXERCICIO_OPERACIONAL_R7.md) · [Decisão 6/6](DECISAO_FROTA_REAL_6_DE_6_2026-12-11.md)

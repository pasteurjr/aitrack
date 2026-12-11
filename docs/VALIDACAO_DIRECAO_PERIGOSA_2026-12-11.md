# Detectores de direção perigosa no Tracker e no Dirija Bem

**Data:** 11/12/2026, BRT. **Checkpoint:** `eea3d03`.

## Resultado esperado

Capturar frenagens, acelerações e curvas com menos amostras no Tracker. Aplicar o limite operacional cadastrado às duas integrações e verificar a detecção de curvas do Dirija Bem nas condições em que a unidade recebida é conhecida. Medir a mudança com os mesmos casos rotulados já usados no R7.

## O que mudou

- **Tracker.** O detector avalia aceleração ou frenagem com duas amostras, quando o intervalo está entre 0,5 e 10 s e a variação é de pelo menos 10 km/h. Mantém a janela de três pontos quando há histórico. Curvas passam a ser avaliadas com quatro observações. O tempo observado, a histerese e a separação por episódio continuam a controlar a detecção. Pacotes repetidos ou fora de ordem ficam sem processamento comportamental repetido.
- **Limite de velocidade.** Tracker e Dirija Bem consultam a política ativa por empresa e veículo canônico. O incidente guarda o limite aplicado e a versão cadastrada. A API usa a empresa da sessão na criação, leitura e ativação. O limite da política é operacional e depende do cadastro de quem administra a frota. A consulta a limites legais por trecho de via continua pendente.
- **Dirija Bem.** A velocidade usa os registros da viagem para manter a histerese sem depender da memória do worker. Em simulação, a curva usa o campo `VARDIRATU` gravado pelo simulador em graus por intervalo. A unidade em equipamentos reais do Dirija Bem ainda precisa ser comprovada para ativar esse detector em produção.
- **Modo sem política.** Sem limite ativo, a ingestão real fica sem detecção automática de excesso. O teto de 80 km/h permanece como cenário padrão do Tracker em simulação, e é substituído sempre que o veículo tem política ativa.

A política usa o cadastro existente `/api/detector-policies`, com `policy_key: vehicle-speed-limit`, `detector_type: speeding`, `scope_type: vehicle`, `scope_ref` igual ao ID canônico e `parameters.limit_kmh` entre 5 e 250. A ativação é uma operação explícita, com motivo. O ensaio criou e ativou as regras como configurador e verificou que a conta de outra empresa ficou sem acesso a elas.

## Validação

Reexecutei **37 casos e 129 posições** pelos simuladores Tracker e Dirija Bem. Os pontos e os resultados esperados são os mesmos da prova anterior. Nesta rodada, os limites operacionais de 30, 80 e 100 km/h dos cenários foram cadastrados para os veículos de teste. O resultado veio da fila autenticada do App 2, da API e do MariaDB isolado. [Matriz anterior](evidence/ensaio-cerca-revisao-2026-12-11/deteccao.json) · [Matriz desta etapa](evidence/ensaio-direcao-2026-12-11/deteccao.json)

| Resultado | Ensaio anterior | Ensaio atual |
|---|---:|---:|
| Ocorrências esperadas com incidente | 12 de 23 | 20 de 23 |
| Falsos negativos na fila de incidentes | 11 de 23 | 3 de 23 |
| Falsos positivos na fila de incidentes | 1 de 14 | 0 de 14 |

Os oito casos recuperados foram frenagem, aceleração e curva com menos amostras no Tracker, velocidade acima do limite de 30 km/h no Tracker, duas velocidades acima do limite cadastrado e duas curvas no Dirija Bem. O alerta indevido a 86 km/h com limite operacional de 100 km/h deixou de ser gerado. As **duas saídas breves de cerca** ficaram disponíveis para revisão sem incidente confirmado. A frenagem Dirija Bem entregue oito minutos depois continuou fora da fila.

A taxa observada de falso negativo foi **13,0%**, com IC 95% de Wilson **4,5%–32,1%**. A taxa observada de falso positivo foi **0/14**, com limite superior de **21,5%**. Esses resultados pertencem ao conjunto sintético e à configuração usada no ensaio.

O Chromium mostrou os dois incidentes de **48 km/h com limite de 30 km/h** no App 2, provenientes de Tracker e Dirija Bem. A regressão terminou com **625 testes de backend aprovados** e 12 integrações opt-in fora da suíte isolada. A interface usada foi o build do App 2 já validado com **101 testes de frontend**. [Captura da fila](evidence/ensaio-direcao-2026-12-11/incidentes-limite-operacional.png)

## Pendências

A ativação real precisa de limites operacionais aprovados para os veículos, confirmação da unidade de direção no Dirija Bem e nova medição com dados representativos. O próximo trabalho técnico é tratar eventos do Dirija Bem recebidos em atraso, preservando a distinção entre um episódio histórico e uma ação urgente. O exercício com dois operadores e um supervisor segue pendente. A frota real permanece sem liberação. [Plano incremental](../PLANO_INCREMENTAL_OPERACAO_REAL.md) · [Decisão de liberação](DECISAO_FROTA_REAL_6_DE_6_2026-12-11.md)

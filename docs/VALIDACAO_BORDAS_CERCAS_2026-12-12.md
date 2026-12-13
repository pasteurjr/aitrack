# Validação de saídas breves e bordas de cerca

**Data** 12/12/2026, Brasília. **Checkpoint** `a8f83e9`, às 22h33, publicado antes do ensaio. Quinta verificação após a decisão de frota real. A rodada original tem 74 tarefas concluídas.

## Resultado esperado

Medir saídas breves e trajetos perto da borda nas duas integrações, com círculo e polígono. Verificar quais situações abrem incidente, quais ficam para revisão e quais passam sem indicação. Registrar falsos positivos e negativos com rótulos definidos antes da execução.

## O que foi executado

Foram acrescentados **40 casos**, com **168 posições** gravadas em MariaDB descartável. O Tracker recebeu 84 pacotes Suntech por TCP local. O simulador VirtualDriver gravou 84 pontos Dirija Bem, consumidos pelo ingestor normal. A consulta usou sessões autenticadas, a API operacional, o banco unificado e o App 2 no Chromium.

Cada combinação de fonte e geometria recebeu dez casos. Os deslocamentos foram construídos em metros em relação à borda, com conversão geográfica independente do cálculo do detector. A margem cadastrada permaneceu em 30 m. A matriz registra coordenadas, velocidade, cadência, rótulo físico, confirmação esperada da regra, resposta observada e resultado.

| Caso | Rótulo físico do ensaio | Resposta observada em cada combinação |
|---|---|---|
| Trajeto interno | Permanece dentro | Sem incidente e sem revisão |
| Oscilação de GPS na borda | Permanece dentro, leitura até 5 m fora | Sem incidente e sem revisão |
| Saída breve, cadência 10 s | Sai e retorna | Revisão por cruzamento breve |
| Saída breve, cadência 1 s | Sai e retorna, deslocamento incompatível com velocidade informada | Revisão por deslocamento incompatível |
| Saída breve, cadência 5 s | Sai e retorna com deslocamento compatível | Revisão por cruzamento breve |
| Erro isolado com a mesma telemetria do caso anterior | Permanece dentro | A mesma revisão por cruzamento breve |
| Saída sustentada | Sai e permanece fora | Incidente de violação |
| Desvio persistente de GPS com a mesma telemetria do caso anterior | Permanece dentro | Incidente indevido de violação |
| Salto de GPS de 220 m em 1 s | Permanece dentro | Revisão por deslocamento incompatível |
| Saída física até 10 m além da borda | Sai e retorna dentro da margem de 30 m | Sem incidente e sem revisão |

O rótulo descreve a trajetória física definida pelo cenário. Nos controles de erro, a trajetória recebida inclui o deslocamento de GPS injetado. Os pares de rótulos opostos recebem exatamente as mesmas coordenadas, velocidade e cadência, e produziram a mesma resposta. A prova mantém explícita a insuficiência desses campos para resolver o par.

## Resultado obtido

| Medida | Resultado nos 40 casos adicionais |
|---|---:|
| Saídas sustentadas corretamente confirmadas | 4 |
| Incidentes indevidos por desvio persistente de GPS | 4 de 20 controles negativos |
| Saídas reais sem incidente confirmado | 16 de 20 casos positivos |
| Dessas saídas, quantas ficaram visíveis para revisão | 12 |
| Saídas reais sem incidente nem revisão | 4 |
| Total de revisões, incluindo controles de ruído | 20 |
| Ações automáticas produzidas pelos casos adicionais | 0 |

Cada fonte e geometria teve a mesma matriz, com 1 acerto positivo, 1 falso positivo, 4 falsos negativos e 4 acertos negativos. No conjunto adicional, a taxa observada de falso positivo foi 20%, com IC 95% de Wilson de 8,1% a 41,6%. A taxa de falso negativo para incidente confirmado foi 80%, com IC de 58,4% a 91,9%. O conjunto foi construído para pressionar os limites da regra e contém pares deliberadamente ambíguos. Essas taxas descrevem este ensaio.

O resultado de zero falsos positivos nos 37 casos anteriores continua restrito àquela matriz. Os 40 casos adicionais revelam uma lacuna. Os resultados são mantidos em arquivos distintos, com denominadores e condições explícitos. [Matriz adicional](evidence/ensaio-bordas-cercas-2026-12-12/bordas-cercas.json) · [Matriz anterior](evidence/ensaio-historico-dirijabem-2026-12-11/deteccao.json)

O Chromium confirmou no painel “Cercas ao vivo” o cruzamento breve para revisão, a violação da saída sustentada, a violação indevida do controle de GPS e o estado “Dentro” do cruzamento na banda neutra. A captura registra a revisão do veículo R7A0402. As imagens externas do mapa foram bloqueadas no ensaio local. A repetição do polling consumiu zero pontos adicionais. [Captura do App 2](evidence/ensaio-bordas-cercas-2026-12-12/bordas-cercas.png)

A regressão completa terminou com **628 testes backend aprovados**, incluindo os 37 cenários anteriores e os novos 40. Os 37 anteriores preservaram entradas e resultados. [Reexecução dos 37 casos](evidence/ensaio-bordas-cercas-2026-12-12/deteccao.json) As 12 integrações opt-in ficaram fora da execução isolada. Foi utilizado o build do App 2 da etapa anterior, validado com 102 testes e TypeScript.

## Decisão e próxima etapa

Esta entrega acrescenta medição, testes de integração e evidências. A regra de produção continua exigindo confirmação por amostras e aplicando a margem cadastrada.

A próxima correção deve implementar a triagem persistida das revisões de cerca no App 2. O operador precisa confirmar ou descartar a evidência com motivo e autoria, e consultar o resultado depois. A confirmação precisa criar ou vincular um incidente com idempotência e controle de concorrência. O catálogo deve manter os sinais incertos disponíveis à IA com sua qualidade explícita. A confirmação humana deve continuar identificável na medição de detecção automática.

O desvio persistente de GPS permanece uma limitação aberta. Sua resolução exige informação adicional confiável ou avaliação operacional. A obtenção de precisão de GPS, cadência e documentação dos protocolos deve fazer parte da validação das duas fontes. Uma posição válida do protocolo e uma velocidade compatível, isoladamente, ainda permitem os pares ambíguos demonstrados.

A operação com frota real permanece sem liberação. O exercício humano R7 com dois operadores e um supervisor continua como a etapa aberta da rodada de seis avaliações. [Plano incremental](../PLANO_INCREMENTAL_OPERACAO_REAL.md)

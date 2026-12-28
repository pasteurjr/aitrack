<div class="cover">
<p class="eyebrow">Apresentação de produto · Dezembro de 2026</p>
<h1>AITrack<br>Data Driver</h1>
<p class="subtitle">Monitoramento veicular, proteção patrimonial e triagem com inteligência artificial</p>
<p class="cover-lead">Uma central para acompanhar veículos e motoristas, entender ocorrências a partir de dados de rastreamento e organizar a resposta da operação.</p>
</div>

## Proposta de valor

Uma operação de frota precisa responder rapidamente a quatro perguntas. Onde está o veículo? O que aconteceu? Quais evidências sustentam essa interpretação? Quem vai tratar o caso? O AITrack Data Driver reúne essas informações em uma interface de monitoramento para centrais de rastreamento, gestores de frota e equipes de proteção patrimonial.

<div class="three">
<section><h3>Visibilidade</h3><p>Tracker e Dirija Bem em um mapa de operação, com origem, posição e hora da observação.</p></section>
<section><h3>Contexto</h3><p>Trajetos, eventos, áreas de interesse e estado do veículo reunidos na investigação.</p></section>
<section><h3>Resposta</h3><p>Fila de incidentes, responsáveis e agentes que analisam evidências e propõem ações.</p></section>
</div>

**Oferta atual** — demonstração técnica e piloto controlado com telemetria simulada persistida. A liberação para frota real depende dos critérios de homologação descritos ao final.

<!-- PAGE -->

## Rastreamento com duas fontes de telemetria

**Tracker** recebe pacotes TCP de rastreadores. A ingestão normaliza a identificação do equipamento, hora, coordenadas, velocidade e, conforme o protocolo, rumo, ignição e tensão. A central permite selecionar um veículo, acompanhar a última posição e visualizar a sequência de pontos disponível.

**Dirija Bem / DataDrivr** fornece dados de motoristas, viagens, GPS e sinais de condução registrados pelo aplicativo. A central permite selecionar um motorista e consultar posição e percurso. O modo de origem identifica a rota sintética separadamente da rota do celular.

A visão unificada vincula equipamentos, veículos e motoristas a identidades operacionais. A origem de cada observação permanece disponível para interpretar o que o sistema mostra, inclusive quando a posição é antiga.

<figure><img src="evidencias/auditoria-2026-12-24/dirijabem-rota-simulada.png" alt="Mapa do App 2 com rota do simulador Dirija Bem selecionada"><figcaption>Captura do aplicativo com uma viagem do simulador Dirija Bem, identificada no mapa como simulação.</figcaption></figure>

### O que a central mostra

- **Mapa e frota** com seleção de Tracker e Dirija Bem, posições, trilha e camadas operacionais.
- **Timeline e Eventos** com filtros por origem e tipo e abertura do contexto da ocorrência.
- **Análises** com intervalo de datas, fuso e comparação de períodos. Os indicadores comportamentais ainda passam por correção e calibração.
- **Histórico** com trilha Tracker e viagens persistidas no Dirija Bem. A busca unificada de viagens por alvo e período é uma evolução prevista.

<!-- PAGE -->

## Simuladores que exercitam a operação

Os dois simuladores geram dados sintéticos na mesma infraestrutura de ingestão e consulta utilizada pela aplicação. O mapa, os eventos e os incidentes consultam esses registros persistidos. Isso permite demonstrar o comportamento de uma frota mesmo quando não há veículos reais transmitindo.

| Simulador | Como alimenta a plataforma | O que permite verificar |
|---|---|---|
| **Tracker** | Envia pacotes TCP do tipo Maxtrack, Suntech e Queclink ao recebedor do sistema. Usa veículos identificados como teste. | Atualização de posição, percurso, aceleração ou frenagem em perfis de condução, ignição e sinais de protocolo conforme o cenário. |
| **Dirija Bem** | Registra GPS, viagens e telemetria em cadastros exclusivos de simulação no MySQL do Dirija Bem. A ingestão consulta a fonte e alimenta o monitoramento. | Acompanhamento de motorista, rota identificada como simulada, leitura de sinais de direção e comparação com o comportamento esperado. |

### Demonstração típica

1. Selecionar um veículo Tracker e acompanhar o avanço da posição no mapa.
2. Selecionar um motorista Dirija Bem simulado e abrir a trilha registrada da viagem.
3. Desenhar uma cerca no mapa e vincular a um alvo de ensaio. Reproduzir trajetórias de entrada, saída e retorno.
4. Abrir o evento correspondente, consultar as evidências e acompanhar a triagem e a decisão no painel operacional.

### Validação com cenários conhecidos

Cenários roteirizados permitem comparar o esperado com o observado, inclusive situações de GPS instável, telemetria atrasada, queda da fonte e velocidade acima da regra configurada. O resultado pode ser inspecionado no banco, na API e nas telas. O mesmo cenário pode ser repetido para verificar mudanças no detector.

<div class="note"><strong>Escala demonstrada.</strong> A auditoria de dezembro confirmou processamento de dados das duas fontes e dez alvos Tracker na amostra consultada. Esse número descreve o ensaio local. A capacidade para uma frota comercial deve ser medida no piloto.</div>

<!-- PAGE -->

## Cerca eletrônica e proteção patrimonial

O operador desenha **círculos pelo centro e raio** ou **polígonos por vértices** diretamente no mapa. O cadastro suporta prévia, edição versionada e atribuição a veículo, motorista ou grupo operacional. A cerca pode representar um perímetro permitido ou restrito. Agendas e vigência definem quando a regra se aplica.

<figure><img src="video-demo/screenshots/17_cerca_criacao_poligonal.png" alt="Ferramenta de desenho de polígono ao lado do mapa operacional"><figcaption>Captura do ambiente de simulação mostrando o editor de cercas e a opção de desenho poligonal.</figcaption></figure>

### Da posição à suspeita

- O motor de cercas avalia posições de Tracker e Dirija Bem e mantém o estado de entrada, saída e permanência.
- Cruzamentos incertos, como uma passagem curta com GPS instável, podem ser encaminhados para revisão de evidências.
- Sinais de ignição, alimentação, bateria e ausência de telemetria complementam a avaliação conforme o equipamento. As políticas de monitoração podem ser ativadas por alvo.
- O estado patrimonial armado ou desarmado orienta regras operacionais. Recursos físicos e comandos de dispositivo exigem equipamento compatível e confirmação em bancada.

**Uso ilustrativo** — um veículo que deveria permanecer no pátio transmite pontos fora da área quando a proteção está armada. A central reúne posição, horário, permanência e sinais disponíveis. O responsável analisa a suspeita e segue o procedimento configurado. A detecção em bordas continua em calibração antes de uso autônomo em frota real.

<!-- PAGE -->

## Agentes de IA que trabalham por monitor

Um monitor delimita o escopo do agente a um veículo, um motorista ou um conjunto de alvos. O agente recebe uma missão, instruções, fontes permitidas, consultas disponíveis e uma política de autonomia. A configuração é versionada e tem rascunho, ativação e histórico. A tela **Execuções IA** permite conferir qual provedor respondeu e qual decisão ficou registrada.

<div class="flow"><span>Evento</span><b>→</b><span>Contexto</span><b>→</b><span>Decisão</span><b>→</b><span>Autorização</span><b>→</b><span>Ação ou revisão</span></div>

Regras de telemetria detectam a ocorrência. O modelo interpreta o contexto permitido, relaciona evidências, explicita incerteza e propõe o próximo passo. A aplicação valida o formato da resposta e aplica a política persistida. O agente pode **observar**, **recomendar**, **pedir aprovação** ou **agir dentro dos limites** definidos. Uma proposta de contato passa pela política e pelo executor antes de chegar ao destinatário.

<figure><img src="evidencias/alpha-2026-12-16/AGENTES-UX-tela-final.png" alt="Tela de configuração de um agente no ambiente de teste" /><figcaption>Configuração versionada de um agente de teste com alvos Tracker e Dirija Bem.</figcaption></figure>

**Modelo de linguagem.** A integração Claude Code API é executada no backend, em segundo plano, com respostas estruturadas validadas. O cliente e seu tratamento de falhas foram verificados em testes. A conectividade da instalação ainda está em validação. Ensaios anteriores registraram respostas manuais de provedores externos e decisões por regras locais.

**Limite de operação.** O ciclo contínuo até mensagem ou ligação ao proprietário, com confirmação de entrega, permanece em homologação. A proposta comercial desta fase é automatizar triagem e reduzir trabalho repetitivo sob supervisão.

<!-- PAGE -->

## Central de incidentes, análises e controle

| Área | Capacidade da plataforma |
|---|---|
| **Fila de incidentes** | Correlação de eventos, identificação de fonte e gravidade, prioridade e prazo. O operador pode reconhecer, assumir, comentar e acompanhar a evolução. |
| **Auditoria** | Histórico de alterações, autoria e trilha de evidências. O supervisor pode classificar verdadeiros positivos, falsos positivos e falsos negativos para melhoria dos detectores. |
| **Concorrência** | Operações versionadas para que duas sessões não sobrescrevam silenciosamente o mesmo incidente. Ensaio isolado registrou uma única mudança válida na disputa. |
| **Avisos e ações** | Caixa de avisos, registro de propostas, políticas de autorização, estados de tentativa e recuperação. Mensageria e voz com entrega confirmada seguem em homologação. |
| **Análises e replay** | Painéis por período, comparações e ferramenta de replay por execução. Contratos de rota planejada, desvio, relatórios e exportações com diferentes níveis de validação. |
| **Saúde** | Frescor de ingestão, estado por integração e prontidão da API. A prontidão do ambiente de ensaio ainda indica pendência no serviço de ações. |

<figure><img src="video-demo/screenshots/11_incidentes_fila_sla.png" alt="Fila de incidentes com prioridades e mapa no ambiente simulado"><figcaption>Fila operacional e mapa no ambiente simulado. Os números da captura pertencem ao conjunto de demonstração.</figcaption></figure>

<!-- PAGE -->

## Arquitetura e escopo de implantação

<div class="flow architecture"><span>Tracker<br>Pacotes TCP</span><b>+</b><span>Dirija Bem<br>Viagens e GPS</span><b>→</b><span>Dados operacionais<br>MySQL / MariaDB</span><b>→</b><span>APIs e workers<br>Flask / Python</span><b>→</b><span>Central web<br>React / Leaflet</span></div>

As bases Tracker e Dirija Bem mantêm os dados de origem. Uma base operacional compartilhada guarda identidades, cercas, monitores, incidentes, configurações de agentes e auditoria. A interface web usa autenticação e escopo por organização. Tarefas de fundo tratam ingestão, detecção, análises e retentativas. A configuração de provedores fica no backend.

### O que pode ser apresentado hoje

- Navegação da central, entrada de telemetria pelos dois simuladores, identificação de origem e acompanhamento de rota Dirija Bem.
- Desenho e cadastro de cerca, vínculo operacional, consulta de eventos e gestão de incidentes.
- Configuração de monitores e agentes, decisões registradas e evidência de testes controlados de triagem, concorrência e recuperação.

### Critérios para um piloto assistido

1. **Visibilidade confiável.** Confirmar lista e rastreamento Tracker e Dirija Bem no navegador, normalizar horários e verificar o desempenho da aba Sensores com volume representativo.
2. **Detecção calibrada.** Aprovar falsos positivos e falsos negativos por fonte e cenário, especialmente em bordas de cerca. Corrigir a exibição de scores e distribuir os resultados sobre a população medida.
3. **Resposta comprovada.** Validar a conectividade do Claude Code, a prontidão dos workers e o ciclo automático até um aviso com confirmação em canal de teste.
4. **Aceite operacional.** Exercitar recuperação, passagem de turno, papéis de operador e supervisor e os equipamentos previstos no piloto. Definir os limites para mensagens, ligações e comandos físicos.

<div class="note"><strong>Forma de apresentação comercial.</strong> Demonstração com dados sintéticos e proposta de piloto acompanhado, com fontes, veículos, cenários e métricas combinados. A expansão para frota real segue o aceite do piloto.</div>

# Etapa 4 de 6 — Homologação de acesso e navegação por teclado

**Validação realizada em 11/12/2026.** Checkpoint anterior à etapa: `fd70a92`, de 10/12/2026 às 22h43 BRT.

## Resultado esperado

O usuário autenticado deve acessar a frota e os dados operacionais vinculados à sua empresa. Seu papel determina quais operações estão disponíveis. No App 2, o usuário deve conseguir operar a fila de incidentes e desenhar cercas por coordenadas usando o teclado.

## Implementação

- As consultas autenticadas de posição, frota, score e eventos do Tracker e de motoristas e viagens do Dirija Bem usam vínculos ativos da identidade externa. Um veículo que reúne as duas fontes pode aparecer nas duas empresas com a identidade de origem correspondente.
- Os vínculos de monitores, os controles de incidentes, as configurações de agentes, as atribuições de cerca, as notificações internas, as execuções de rota e o replay usam a empresa da sessão. O navegador respeita as permissões da sessão para criação de cercas, operações e classificação de incidentes.
- Relatórios e exportações usam definições e chaves por empresa. Os eventos Tracker vêm do histórico da fonte. O resumo de direção do Dirija Bem usa os episódios persistidos na timeline, com a empresa registrada no incidente.
- A migration 068 inclui a empresa dos monitores e dos grupos no banco operacional `monitoramento`. Ela deriva o dono do agente vinculado, das cercas que apontam para o grupo ou do ambiente com uma única empresa. Registros que continuam sem proprietário ficam fora das listas de sessão.
- O título do incidente virou um botão navegável. A abertura leva o foco para **Voltar à fila**. Ao sair, o foco retorna ao incidente. No editor de cerca, o foco retorna ao botão **Criar cerca**.

## Resultado obtido

| Fluxo | Evidência verificada |
|---|---|
| Frota Tracker e Dirija Bem | As duas empresas enxergaram apenas as identidades e posições vinculadas a cada fonte. Um mesmo veículo canônico foi exibido com a identidade Tracker para a Alfa e a identidade Dirija Bem para a Beta. A consulta do incidente Alfa retornou o dispositivo Tracker e nenhum motorista da Beta. |
| Papéis e sessão | Seis contas de ensaio cobriram visualizador, operador, configurador, supervisor, auditor e administrador em outra empresa. A API recusou ausência de sessão, tentativa de operação sem permissão e mutação sem token CSRF. |
| Monitores e agentes | Cada empresa recebeu seu monitor e seu agente. O monitor com dono indefinido ficou oculto. O configurador vinculou o Tracker da própria empresa. A pausa em incidente próprio foi auditada com o ator da sessão, e sua repetição retornou a operação original. |
| Cercas e grupos | Atribuição local a veículo e grupo persistiu. A API recusou vínculos de outras empresas. No veículo com duas fontes de proprietários diferentes, a posição Tracker alimentou a cerca Alfa e a posição Dirija Bem alimentou a cerca Beta. |
| Notificações | Cada empresa consultou somente a própria caixa de operações. Uma conta Beta recebeu 404 ao solicitar leitura da notificação Alfa. A confirmação de leitura da Alfa foi gravada. |
| Relatórios e exportações | O resumo trouxe 1 evento Tracker e 1 episódio Dirija Bem para Alfa, e 2 eventos Tracker para Beta. A mesma chave de exportação retornou dois downloads distintos, e sua repetição na Alfa retornou o mesmo artefato. |
| Rotas e replay | Cada empresa criou sua execução sobre o veículo canônico compartilhado. Somente a execução Alfa recebeu o ponto do Tracker Alfa. Consultas e alterações de execução de outra empresa receberam 404. |
| Falso negativo | O supervisor registrou uma ocorrência para um veículo de sua empresa. A repetição manteve o registro original e a Beta reutilizou a chave em seu próprio escopo. Este cenário verifica o registro operacional. As taxas de detecção serão medidas na etapa 5. |
| Chromium autenticado | Navegação com Tab, Enter e Espaço para seleção da frota, detalhe do incidente e retorno do foco. Configurador desenhou e salvou círculo e polígono por coordenadas. A leitura direta do MariaDB confirmou os dois tipos geométricos e a empresa. O perfil auditor abriu Saúde e integrações. |

### Capturas do App 2

- [Incidente e foco no botão Voltar à fila](evidence/ensaio-4-6-2026-12-10/incidente-leitura-foco-voltar.png)
- [Criação de círculo pelo teclado](evidence/ensaio-4-6-2026-12-10/cerca-circular-teclado.png)
- [Criação de polígono pelo teclado](evidence/ensaio-4-6-2026-12-10/cerca-poligonal-teclado.png)
- [Saúde e integrações com perfil de auditor](evidence/ensaio-4-6-2026-12-10/saude-perfil-auditor.png)

### Regressão

- Backend: **600 aprovados**, incluindo os cinco cenários desta etapa. **12 integrações opt-in** ficaram fora por usarem outro ambiente.
- App 2: **100 testes aprovados**, checagem TypeScript e build Vite aprovados. O build emitiu o aviso conhecido de tamanho do pacote principal, aproximadamente 577 kB antes de gzip.
- App 1: 1 teste aprovado.
- Os três cenários de integração de simuladores e agentes das etapas 2 e 3 passaram novamente, incluindo a rota Dirija Bem e o recibo do agente no Chromium.
- A migration 068 foi executada duas vezes na mesma instância de ensaio.

### Reprodução em MariaDB descartável

A prova gera contas, posições, incidentes e demais dados sintéticos em um MariaDB iniciado por socket privado. O Chromium acessa a API Flask real em loopback. As capturas foram feitas com requisições para domínios externos bloqueadas.

```bash
cd aitrackdatadrivr
aitrack_stage4_dist=$(mktemp -d)
(cd frontend && VITE_API_BASE_URL=/api npm run build -- --outDir "$aitrack_stage4_dist")
AITRACK_RUN_DB_INTEGRATION=0 AITRACK_HOMOLOGATION_DIST="$aitrack_stage4_dist" \
  python3 -m pytest -q tests/integration/test_tenant_homologation_isolated_mysql.py
```

## Liberação

**Aceite técnico para testes controlados.** A migration 068 foi aplicada apenas no MariaDB descartável. Antes de implantar a aplicação atualizada no ambiente compartilhado, a migration precisa ser aplicada lá e os vínculos reais de propriedade precisam ser conferidos. Os testes cobrem os acessos da tabela acima. Transferências históricas de rastreadores e a segregação de políticas e ferramentas de agentes para produção exigem revisão própria.

**Próxima etapa 5 de 6 — Exercício operacional R7.** Dois operadores e um supervisor devem executar o roteiro, registrar tempos de atendimento e revisar falsos positivos e falsos negativos por fonte e classe. A sessão com leitor de tela e o aceite humano continuam pendentes. O piloto com frota real permanece **NO-GO**.

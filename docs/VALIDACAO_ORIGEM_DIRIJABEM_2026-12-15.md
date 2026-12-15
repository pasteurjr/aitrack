# Correção da origem da posição do Dirija Bem

Data da validação: 15/12/2026, America/Sao_Paulo. Checkpoint anterior: `31c6bf7`.

## Problema e decisão

O simulador contínuo usava dez IDs de pessoas reais como padrão. Viagens SIM-Dn com posições de Belo Horizonte eram gravadas no cadastro pessoal, e o mapa escolhia a viagem ativa mais recente. A data recente escondia a origem sintética. A seleção do cadastro deve consultar os registros do celular separadamente dos geradores.

## Implementação

- A consulta normal usa `source=live` e exclui os marcadores legados SIM-Dn, REPLAY e SYNTHETIC. `source=simulation` permite consultar explicitamente essas viagens. Essa classificação usa os marcadores existentes, e não constitui autenticação da origem física do GPS.
- A API seleciona a última viagem com pontos da origem solicitada, inclusive encerrada. Retorna viagem, posição, coordenadas, horário, origem e idade em segundos.
- O indicador de atualidade exige idade entre -30 e 120 segundos, calculada pelo relógio do banco. O mapa acompanha o ponto somente quando recente. Atraso ou indisponibilidade limpam a trilha e exibem a situação ao operador.
- Respostas de uma seleção anterior são descartadas. Consultas simultâneas do mesmo polling são evitadas. A trilha tem limite de 5.000 pontos.
- A seleção pessoal oculta marcadores e eventos do Tracker e evita apresentar o veículo sintético vinculado como identidade da pessoa. O cabeçalho pode mostrar cadastro sem veículo resolvido.
- O simulador contínuo exige IDs explícitos de cadastros com nome iniciado por SIMULADO. A API legada de início de replay ou viagem sintética também exige esse cadastro reservado. A seleção do dashboard apenas consulta telemetria.

## Validação observada no banco e no Chrome

A consulta de 15/12 encontrou para CODUSU 1 a viagem `951602`, placa `PUV7890`, iniciada às 14:13:46. Último ponto `73163581`, às **14:19:33**, latitude `-12.6628336`, longitude `-38.0807003`. Na consulta HTTP feita durante a validação, a idade era 1.706 segundos, `source_kind=live` e `is_recent=false`.

O Chrome foi autenticado, o cadastro pessoal foi selecionado e Playwright confirmou a mensagem **Sem telemetria recente deste usuário** com a data de 15/12/2026 às 14:19:33. A captura foi inspecionada visualmente. O mapa deixou de exibir a posição da viagem sintética de Belo Horizonte.

![Cadastro pessoal com atraso explicitado](evidencias/origem-dirijabem-2026-12-15/cadastro-pessoal-sem-telemetria-recente.png)

## Testes

Resultado final às 14h53 BRT de 15/12/2026.

- Backend completo: **634 aprovados, 12 opt-in ignorados**, 91,19 segundos. Execução com banco remoto bloqueado para os testes e MariaDB local isolado.
- Interface: **108 aprovados em 25 arquivos**. TypeScript sem erros e build Vite concluído.
- Navegadores de integração: Chromium com API isolada e dados persistidos. Chrome da máquina: seleção pessoal e captura inspecionadas.
- `git diff --check` aprovado. Arquivo `backend.log` permanece ausente.

Evidências resumidas da execução: `/tmp/aitrack-origem-suite-aprovada.log`, `/tmp/aitrack-origem-ui-test-final.log`, `/tmp/aitrack-origem-types-final.log` e `/tmp/aitrack-origem-ui-build-final.log`. A captura versionada acima preserva a evidência visual; arquivos temporários podem ser removidos pelo sistema.

O teste de origem grava uma viagem de celular e viagens SIM-Dn, REPLAY e SYNTHETIC mais recentes em MariaDB isolado. Confere a seleção por origem, ausência de fallback, falta de telemetria, rejeição de origem inválida, indicador de atraso e recusa de geração no cadastro pessoal. Os testes da interface cobrem resposta atrasada de outra seleção, ocultação dos marcadores Tracker e identidade sintética. O ensaio de restauração compara os campos persistidos, excluindo idade e frescor calculados a cada leitura.

O fluxo dos dois simuladores continua validado em MariaDB isolado e Chromium, com quatro posições Tracker, quatro posições Dirija Bem simuladas e um ponto de celular separado. A seleção não inicia replay.

## Ambiente e limites

O simulador Dirija Bem que usava pessoas reais permanece parado. O Tracker continua executando. O backend foi reiniciado com stdout e stderr em `/dev/null`. A prontidão operacional permanece bloqueada por fontes atrasadas, embora a API e a interface estejam acessíveis.

Os registros sintéticos antigos permanecem identificados no banco. Vínculos de demonstração criados anteriormente ainda precisam de revisão antes da homologação da frota pessoal. A separação implementada nesta tarefa cobre a consulta de posição e rota do dashboard. Não representa uma reclassificação completa de todos os relatórios e detectores históricos.

Para validar acompanhamento pessoal ao vivo, ainda é necessário observar novos pontos recentes do aplicativo do celular neste banco. A validação desta tarefa comprova seleção correta e apresentação honesta do atraso. Não comprova a localização física atual do telefone.

A primeira rodada completa identificou ajustes necessários no ensaio de restauração. Uma repetição esgotou espaço para criar um banco temporário. Os diretórios temporários dessas rodadas encerradas foram removidos, liberando cerca de 4 GB. O resultado final está registrado acima.

O build para os testes de navegador usa `VITE_API_BASE_URL=/api`, para consultar a API isolada no mesmo servidor. Uma rodada com o endereço padrão de desenvolvimento foi interrompida e refeita com essa configuração. TypeScript e build passaram. O aviso de tamanho do bundle permanece.

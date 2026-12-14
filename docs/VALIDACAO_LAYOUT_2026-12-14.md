# Correção da visualização e da maximização do Chrome

**Data** 14/12/2026, Brasília. **Checkpoint anterior** 7425bde, às 12h10.

## Resultado esperado

Exibir a aplicação com a borda esquerda visível e acompanhar o tamanho real da janela do Chrome, incluindo redução e maximização. Redimensionar o mapa junto com o espaço disponível.

## Correção

O menu excedia a largura disponível e, ao selecionar uma aba à direita, o navegador deslocava horizontalmente o documento. A navegação agora ocupa uma área flexível com rolagem própria quando necessária. Cabeçalho, conteúdo, painel lateral e mapa têm dimensões limitadas ao espaço disponível. Em larguras menores, o cabeçalho passa a duas linhas e o painel lateral fica acima do mapa.

A janela de demonstração também havia sido criada com uma área fixa de visualização no Playwright. Ela foi reaberta com a área nativa do Chrome, permitindo que a maximização altere o espaço usado pela aplicação.

O mapa observa o tamanho do contêiner e recalcula sua área quando a janela ou o painel muda. O teste verifica a atualização e a liberação do observador ao desmontar o componente.

## Resultado obtido

- **105 testes de frontend aprovados**, TypeScript e build concluídos.
- Playwright autenticado verificou as larguras **360, 768, 1024, 1440 e 1920 pixels**. O documento ficou dentro da largura da janela, com deslocamento horizontal zero e mapa visível em todas elas. A navegação até Saúde e o retorno ao Dashboard preservaram o alinhamento.
- Na janela real reduzida, a área útil foi de **868 pixels** e o mapa teve **588 pixels**. Ao maximizar, a área útil passou a **1854 pixels** e o mapa a **1504 pixels**. A borda esquerda permaneceu visível.
- O Chrome foi deixado aberto, maximizado e autenticado na interface atualizada da porta 3003.

As larguras menores usam rolagem horizontal dentro da navegação quando as abas excedem o espaço disponível. [Medições](evidence/layout-2026-12-14/aitrack-layout-validacao.json) · [Chrome maximizado](evidence/layout-2026-12-14/aitrack-layout-maximizado.png) · [Janela reduzida](evidence/layout-2026-12-14/aitrack-layout-janela-menor.png)

O MySQL voltou a responder nesta sessão e o backend foi reiniciado. A conta inicial e os vínculos dos alvos simulados foram preparados conforme a solicitação do proprietário. A fila histórica do Dirija Bem continua exigindo acompanhamento antes de considerar a recepção operacional atualizada.

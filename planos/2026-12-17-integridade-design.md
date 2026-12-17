# Integridade das ofertas e das publicações

O comprador precisa encontrar no destino o produto e o preço coletados. A operação precisa preservar o histórico entre rodadas e distinguir uma postagem criada de uma oferta com link confirmado.

## Alternativas

- Ajustar apenas o prompt, os textos e os avisos de erro custa pouco, mas deixa o resultado dependente do modelo e mantém a perda silenciosa de estado.
- Centralizar a validação antes dos envios, proteger a restauração e confirmar efeitos de cada canal aproveita SQLite, GitHub Releases e as APIs existentes. Escolhi essa opção para cobrir as seis falhas com testes locais e poucas mudanças operacionais.
- Uma fila externa com trabalhadores por canal permitiria reprocessar entregas de forma independente. A infraestrutura, a migração e a operação adicional ficam fora desta correção.

## Contratos

1. Gemini escolhe SKUs e sugere texto. Só candidatos elegíveis com SKU reconhecido, preço positivo finito e link de compra válido podem sair. Nome, preço, desconto, link, mídia, loja, comissão e histórico vêm do catálogo. Descartar identificadores inventados ou repetidos e completar vagas com o ranking existente. Impedir que anúncios de preço, links ou mínimas inventados no texto livre contornem essa decisão.
2. O radar compara com os dias anteriores e com a mínima já conhecida de hoje, antes da gravação. Cinco dias anteriores continuam necessários. A mediana usa só os dias anteriores. Identificar mínimas observadas sem prometer cobertura integral de 180 dias. Separar queda sobre a mediana de desconto em relação ao preço anterior da loja. R$ 382,67 para R$ 357,74 representa R$ 24,93 e cerca de 6,51% de desconto, mesmo se a queda histórica for 12,4%.
3. Apenas uma execução por vez pode manipular db-latest. Uma restauração com erro, configuração incompleta ou banco inválido interrompe o fluxo antes de publicar. A primeira inicialização requer opção explícita e ausência confirmada do estado remoto. Só enviar um banco validado, com origem conhecida. Preservar backups, inclusive em caso de falha de envio.
4. Validar a página Meta de destino, sem escolher a primeira de várias. Ofertas no feed, Reels e Top 3 requerem a publicação e o comentário com os links. Repetir apenas o comentário em falha transitória explícita, com limite e registro de pendência se falhar. Não criar outro post para recuperar o link. No editorial o link continua opcional.
5. Registrar no SQLite cada SKU efetivamente publicado com canal e formato, inclusive quando o comentário ficar pendente. A trava global de 72h vale entre rodadas mesmo se o Telegram falhar e mesmo com estoque pequeno. Admitir uma oferta recente apenas com queda de pelo menos 5% sobre o último valor publicado, critério alinhado ao limiar de relevância do bot. Sem preço anterior válido, manter a trava. Uma rodada sem candidatos preserva a vitrine e o editorial.
6. Validar tudo com dados sintéticos, serviços simulados e banco temporário. Não alterar o agendamento, as cotas gerais, as credenciais, os dados reais ou o arquivo automático de ofertas. Não há garantia de preço após a coleta, nem de entrega exatamente uma vez em caso de falha de rede ambígua.

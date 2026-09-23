# CASE-004 — BGP e upstream

**Estado:** planejado; o MVP não consulta BGP nem equipamentos.

## Sintoma

Há suspeita de alteração no estado de peer, alcance de prefixo ou caminho de saída.

## Objetivo

Reunir informações comparáveis entre fabricantes sem executar mudanças.

## Testes

Para cada consulta, registrar equipamento de origem, peer ou prefixo, fabricante/provider, horário e evidência bruta. Campos normalizados candidatos: estado, uptime, rotas recebidas/anunciadas, melhor caminho, community e next-hop.

## Fonte dos testes

As consultas futuras devem ser originadas no roteador autorizado identificado pelo inventário e informar o provider/fabricante usado.

## Resultados possíveis

Apresentar o que foi efetivamente observado e as limitações do parser. Mapeamentos de community para upstream devem ser configuráveis e validados pelo operador, nunca embutidos como verdade universal.

## Próximo passo

Definir contrato comum de consulta e parser com saídas sanitizadas antes de implementar um provider.

## O que não fazer

Não limpar/resetar peers, nem alterar policies, communities, rotas ou upstreams. Não publicar dados operacionais sensíveis sem revisão.

## Automação possível

Comparar peer/prefixo entre horários ou equipamentos autorizados e preparar evidências para revisão; não escolher nem aplicar mudanças de upstream.

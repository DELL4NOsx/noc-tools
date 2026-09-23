# CASE-005 — POP parcial ou totalmente offline

**Estado:** planejado; não há diagnóstico composto nem inventário no MVP.

## Sintoma

Um POP é reportado como parcial ou totalmente indisponível.

## Objetivo

Organizar a verificação de dependências sem afirmar causa definitiva.

## Testes

Listar as dependências conhecidas e a origem dos testes: transporte, PE, switch e serviços de acesso. Para cada item, guardar status, horário, duração, evidência e limitações. O inventário mínimo deve conter apenas identificador, fabricante e função; segredos ficam fora dele.

## Fonte dos testes

Cada linha da coleta precisa informar o equipamento/origem. A estação do operador não representa automaticamente a perspectiva do POP.

## Resultados possíveis

Apresentar matriz de evidências e destacar itens sem resposta ou com falha observada. “Provável domínio” só pode ser uma hipótese acompanhada pelas evidências que a sustentam e por verificações pendentes.

## Próximo passo

Definir um inventário mínimo autorizado e validar providers antes de compor dependências.

## O que não fazer

Não declarar POP totalmente offline por um único teste, nem executar ações de recuperação.

## Automação possível

Após validar providers, montar matriz de dependências e preparar resumo para revisão humana; não enviar relatório automaticamente.

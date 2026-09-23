# CASE-002 — Falha DNS

**Estado:** parcialmente coberto pelo diagnóstico local A/PTR.

## Sintoma

Um nome não resolve, retorna resultado inesperado ou o operador recebeu um IP sem saber seu nome reverso.

## Objetivo

Separar falha de consulta, ausência de registro e erro de medição.

## Testes

1. `./noc.sh dns <domínio>` consulta A pelo resolvedor configurado no sistema.
2. `./noc.sh dns <IP>` consulta PTR reverso.
3. Registrar a origem, o resolvedor informado por `dig`, o status DNS, a quantidade de respostas e o tempo quando disponíveis.
4. Se o nome reverso não resolver ao mesmo endereço em A, registrar a divergência como observação; não presumir que seja erro sem confirmar a intenção do serviço.

## Fonte dos testes

As consultas rodam na estação do operador e usam o resolvedor configurado no sistema. Não há comparação entre origens ou resolvers no MVP.

## Resultados possíveis

- `NOERROR` com respostas: **PASS** para a consulta A ou PTR solicitada.
- `NOERROR` sem respostas ou `NXDOMAIN`: **FAIL** para aquela consulta; não significa que o host esteja offline.
- `SERVFAIL`, `REFUSED` ou outro status DNS negativo: **FAIL** da consulta observada.
- Falha de `dig` ou saída ilegível: **ERROR**.

## Próximo passo

Para aprofundar, repetir de outra origem autorizada e comparar resolvers manualmente. Não atribuir causalidade sem evidência.

## O que não fazer

Não trocar a configuração DNS do operador nem alterar zona.

## Automação possível

O MVP já registra status DNS, quantidade de respostas e duração; futuramente pode comparar explicitamente A/AAAA e resolvers escolhidos pelo operador, sempre read-only.

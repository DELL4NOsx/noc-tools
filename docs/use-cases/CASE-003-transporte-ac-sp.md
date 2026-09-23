# CASE-003 — Transporte AC–SP

**Estado:** modelo de caso futuro; coleta remota não implementada.

## Sintoma

Há suspeita de indisponibilidade ou degradação no transporte entre AC e SP.

## Objetivo

Reunir evidências de cada ponta e dependência, sem executar mudanças.

## Testes

- Identificar explicitamente o equipamento e a origem de cada consulta.
- Verificar alcançabilidade entre as pontas a partir do equipamento apropriado.
- Consultar estado de sessões e interfaces pertinentes em modo read-only.
- Registrar comandos, horários, saída bruta e resultado normalizado.
- Indicar verificações manuais pendentes, como estado de LAG no equipamento de transporte, quando aplicável.

## Fonte dos testes

Cada resultado futuro deve identificar o PE/equipamento que originou a consulta. Testes locais do notebook não comprovam conectividade entre as pontas.

## Resultados possíveis

Resultados devem separar transporte, PE, sessão e interfaces; nenhum único teste deve declarar a causa. Ausência de resposta em um salto não é prova suficiente de falha.

## Próximo passo

Depois de validar providers read-only e autorização de acesso, implementar apenas a coleta de um segmento por vez e fazer revisão operacional.

## O que não fazer

Não alterar rotas, BGP, LAG, QoS ou configuração de upstream.

## Automação possível

Uma futura rotina `troubleshoot transport` pode organizar coleta depois que providers read-only forem validados; o operador revisa as evidências.

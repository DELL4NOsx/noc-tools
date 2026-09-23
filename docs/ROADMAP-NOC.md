# Roadmap operacional do NOC Tools

## Prioridade do MVP

Prazo da V1: **24/09/2026**. Entregar uma CLI simples, read-only e portátil no sentido de permitir copiar o projeto e transferir o histórico. Fluxo: coletar → validar → armazenar quando solicitado → comparar → apresentar. Destinos são informados pelo operador; nenhum IP de rede é predefinido.

Critério central: executar um diagnóstico, optar por salvá-lo, recuperá-lo em `test list`/`test show` e comparar dois registros.

## Incrementos seguintes

1. Completar o contrato de resultado, incluindo horários com fuso, evidência bruta, métricas normalizadas, limitações e semântica PASS/FAIL/ERROR.
2. Comparar métricas reais de ping e DNS e documentar casos em `docs/use-cases/`.
3. Avaliar seleção de resolver e comparação A/AAAA/resolvedores sem misturar DNSSEC/EDE no mesmo incremento.
4. Desenhar a interface comum de Device Provider; manter o core independente da sintaxe de fabricante.
5. Estudar o EdgeData apenas com autorização de acesso e com foco arquitetural. Não copiar código, credenciais, chaves, dados de clientes ou informação proprietária.
6. Fazer uma PoC SSH mínima somente de leitura; depois, inventário mínimo sem segredos e um comando remoto validado.
7. Implementar coleta de um caso remoto por vez, começando pelo transporte AC–SP; BGP read-only e mapeamento configurável de communities vêm depois.
8. Preparar relatório para revisão do operador e só então troubleshooting composto. A ferramenta não toma decisão crítica nem envia relatório sozinha.

## Segurança invariável

Não implementar shutdown/reboot, alteração de rota, BGP, communities, route-policy, QoS, upstream, reset de peer ou qualquer mudança de configuração. Não presumir que ping local substitui teste originado em PE/equipamento.

## Regra de evolução

Ocorrência real → resolução operacional → documentação do caso → identificação de repetição → avaliação de automação segura → roadmap. GUI, dashboard, IA integrada, RBAC complexo, inventário avançado, integrações não essenciais, banco distribuído e microserviços ficam fora do MVP CLI.

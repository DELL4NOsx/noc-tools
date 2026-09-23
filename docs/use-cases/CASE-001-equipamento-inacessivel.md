# CASE-001 — Equipamento inacessível

**Estado:** procedimento inicial para diagnóstico local; acesso remoto a equipamentos não implementado.

## Sintoma

Um equipamento ou endereço de serviço não responde, ou há relato de indisponibilidade.

## Objetivo

Coletar evidências sem confundir falta de resposta ICMP com indisponibilidade total.

## Testes

1. `./noc.sh ping <destino>` para observar ICMP.
2. `./noc.sh route <destino>` para observar os saltos que respondem.
3. Se houver nome, `./noc.sh dns <domínio>`; se houver IP, `./noc.sh dns <IP>` para consultar PTR.
4. Salvar os resultados úteis com `--save` ou confirmar no menu.

## Fonte dos testes

Os comandos atuais partem da estação do operador. Um teste originado em PE ou equipamento pertinente é outra medição e precisa ser registrado como tal quando houver suporte futuro.

## Resultados possíveis

- **PASS:** o alvo respondeu ao teste específico; isso não confirma saúde geral.
- **FAIL:** o teste executou e observou uma condição negativa, como perda de pacotes ou destino não alcançado na rota.
- **ERROR:** dependência ausente, erro operacional ou saída impossível de interpretar.
- Ping sem resposta pode decorrer de filtro ICMP. Um salto intermediário sem resposta, seguido de outros que respondem, não comprova falha de encaminhamento.

## Próximo passo

Correlacionar com teste de origem apropriada e outras evidências antes de localizar o domínio da falha.

## O que não fazer

Não concluir que o equipamento está offline com base somente em ping local. Não alterar rotas, reiniciar equipamentos ou executar remediação.

## Automação possível

Futuramente, organizar coleta read-only repetível e comparação por origem/horário; decisão operacional permanece humana.

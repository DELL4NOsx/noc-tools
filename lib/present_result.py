#!/usr/bin/env python3
import json
import sys


def main():
    mode = sys.argv[1]
    data = json.load(sys.stdin)
    if mode == "show":
        print(f"Teste #{data['id']}")
        print(f"Data/hora   : {data['timestamp']}")
        print(f"Tipo        : {data['test_type']}")
        print(f"Origem      : {data['origin']}")
        print(f"Destino     : {data['destination']}")
        print(f"Parâmetros  : {json.dumps(data['parameters'], ensure_ascii=False)}")
        print(f"Status      : {data['status']}")
        if data["duration_ms"] is None:
            print("Duração     : indisponível")
        else:
            print(f"Duração     : {data['duration_ms']} ms")
        if data.get("started_at"):
            print(f"Início      : {data['started_at']}")
        if data.get("finished_at"):
            print(f"Fim         : {data['finished_at']}")
        if data["observations"]:
            print(f"Observações : {data['observations']}")
        normalized = data["normalized_result"]
        if isinstance(normalized, str):
            normalized = json.loads(normalized)
        if normalized.get("metrics"):
            print("Métricas:")
            print(json.dumps(normalized["metrics"], ensure_ascii=False, indent=2))
        print("\nResultado bruto:")
        print(data["raw_result"])
    elif mode == "compare":
        first, second = data["first"], data["second"]
        print("ID  TIPO    STATUS  DESTINO")
        for row in (first, second):
            print(f"{row['id']:<3} {row['test_type']:<7} {row['status']:<7} {row['destination']}")
        print(f"Status igual: {'sim' if data['same_status'] else 'não'}")
        if data["metrics"]:
            print("\nComparação de métricas (primeiro → segundo):")
            labels = {
                "packet_loss_percent": "Perda de pacotes (%)",
                "packets_sent": "Pacotes enviados",
                "packets_received": "Pacotes recebidos",
                "record_type": "Tipo de registro",
                "dns_status": "Status DNS",
                "answer_count": "Quantidade de respostas DNS",
                "resolver": "Resolvedor DNS",
                "response_time_ms": "Tempo de resposta DNS (ms)",
                "observed_hops": "Saltos observados",
                "unanswered_hops": "Saltos sem resposta",
                "latency_ms": "Latência (ms)",
            }
            for metric in data["metrics"]:
                name = metric["metric"]
                label = labels.get(name, name.replace("_", " ").capitalize())
                before, after = metric["first"], metric["second"]
                if name == "latency_ms" and isinstance(before, dict) and isinstance(after, dict):
                    print(f"{label}:")
                    fields = {"min": "mín", "avg": "média", "max": "máx", "mdev": "variação", "deviation": "variação"}
                    for field in ("min", "avg", "max", "mdev", "deviation"):
                        if field in before and field in after:
                            print(f"  {fields[field]}: {before[field]} → {after[field]}")
                else:
                    print(f"{label}: {before} → {after}")
        else:
            print("\nNão há métricas em comum para comparar entre esses testes.")
    else:
        raise SystemExit("unknown presentation mode")


if __name__ == "__main__":
    main()

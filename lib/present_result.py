#!/usr/bin/env python3
import json
import sys


def main():
    mode = sys.argv[1]
    data = json.load(sys.stdin)
    if mode == "show":
        print(f"Test #{data['id']}")
        print(f"Timestamp   : {data['timestamp']}")
        print(f"Type        : {data['test_type']}")
        print(f"Origin      : {data['origin']}")
        print(f"Destination : {data['destination']}")
        print(f"Parameters  : {json.dumps(data['parameters'], ensure_ascii=False)}")
        print(f"Status      : {data['status']}")
        print(f"Duration    : {data['duration_ms']} ms" if data["duration_ms"] is not None else "Duration    : unavailable")
        if data["observations"]:
            print(f"Observations: {data['observations']}")
        normalized = data["normalized_result"]
        if isinstance(normalized, str):
            normalized = json.loads(normalized)
        if normalized.get("metrics"):
            print("Metrics:")
            print(json.dumps(normalized["metrics"], ensure_ascii=False, indent=2))
        print("\nRaw result:")
        print(data["raw_result"])
    elif mode == "compare":
        first, second = data["first"], data["second"]
        print("ID  TYPE    STATUS  DESTINATION")
        for row in (first, second):
            print(f"{row['id']:<3} {row['test_type']:<7} {row['status']:<7} {row['destination']}")
        print(f"Status match: {'yes' if data['same_status'] else 'no'}")
    else:
        raise SystemExit("unknown presentation mode")


if __name__ == "__main__":
    main()

"""Quality gate: falha se a taxa de inválidos exceder o limiar."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from finance_platform.config import get_settings
from finance_platform.ingest import discover_csv_files, file_fingerprint, read_csv
from finance_platform.validate import validate_transactions


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Valida CSVs antes do merge Delta.")
    parser.add_argument("--input", default=None)
    args = parser.parse_args(argv)
    settings = get_settings()
    input_dir = Path(args.input or settings.volume_path)
    files = discover_csv_files(input_dir)
    if not files:
        print("Nenhum CSV encontrado")
        return 1

    total = invalid = 0
    for path in files:
        result = validate_transactions(read_csv(path))
        total += len(result.valid) + len(result.invalid)
        invalid += len(result.invalid)
        print(f"{path.name} fingerprint={file_fingerprint(path)[:12]} invalid={len(result.invalid)}")

    rate = 0.0 if total == 0 else invalid / total
    print(f"invalid_rate={rate:.4f} threshold={settings.invalid_rate_threshold}")
    if rate > settings.invalid_rate_threshold:
        print("QUALITY GATE FAILED")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

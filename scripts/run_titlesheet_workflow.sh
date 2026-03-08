#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "[1/3] Generate latest titlesheet via MCP..."
python scripts/generate_titlesheet_from_mcp.py

echo "[2/3] Validate output workbook..."
python scripts/test_titlesheet_output.py

echo "[3/3] Summarize output..."
python - <<'PY'
import json
from pathlib import Path

root = Path.cwd()
research = root / "output" / "research.json"
xlsx = root / "output" / "titlesheet_latest.xlsx"
todo = root / "output" / "todo_list.md"

with research.open("r", encoding="utf-8") as f:
    data = json.load(f)

print("DONE")
print(f"- output: {xlsx}")
print(f"- research: {research}")
print(f"- todo: {todo}")
print(f"- post_count: {data.get('post_count')}")
print(f"- sheet_counts: {data.get('sheet_counts')}")
PY

#!/usr/bin/env python3
import argparse
from pathlib import Path

from openpyxl import load_workbook


EXPECTED_SHEETS = [
    "親子旅遊",
    "生產力",
    "CANVA教學",
    "美食",
    "自架站wordpress",
    "電子書",
    "文章總表",
]
EXPECTED_HEADER = ["TITLE", "網址", "分類", "發佈日期", "更新日期"]


def main():
    parser = argparse.ArgumentParser(description="Validate generated titlesheet format.")
    parser.add_argument(
        "--output",
        default=str(Path(__file__).resolve().parent.parent / "output" / "titlesheet_latest.xlsx"),
    )
    args = parser.parse_args()

    output = Path(args.output)
    if not output.exists():
        raise FileNotFoundError(f"Output file not found: {output}")

    wb = load_workbook(output, data_only=True)
    if wb.sheetnames != EXPECTED_SHEETS:
        raise AssertionError(
            f"Sheet order mismatch: expected={EXPECTED_SHEETS}, got={wb.sheetnames}"
        )

    summary = wb["文章總表"]
    if summary.max_row < 2:
        raise AssertionError("文章總表 has no data rows.")

    for name in EXPECTED_SHEETS:
        ws = wb[name]
        header = [ws.cell(1, c).value for c in range(1, 6)]
        if header != EXPECTED_HEADER:
            raise AssertionError(
                f"Header mismatch in sheet '{name}': expected={EXPECTED_HEADER}, got={header}"
            )

        for row in range(2, ws.max_row + 1):
            title = (ws.cell(row, 1).value or "").strip()
            url = (ws.cell(row, 2).value or "").strip()
            category = (ws.cell(row, 3).value or "").strip()
            publish_date = (ws.cell(row, 4).value or "").strip()
            modified_date = (ws.cell(row, 5).value or "").strip()
            if not title:
                raise AssertionError(f"{name} row {row} missing title")
            if not url.startswith("http"):
                raise AssertionError(f"{name} row {row} invalid URL: {url}")
            if not category:
                raise AssertionError(f"{name} row {row} missing category")
            if not publish_date:
                raise AssertionError(f"{name} row {row} missing 發佈日期")
            if not modified_date:
                raise AssertionError(f"{name} row {row} missing 更新日期")

    print(
        f"PASS: validated sheets={len(EXPECTED_SHEETS)}, summary_rows={summary.max_row - 1}, file={output}"
    )


if __name__ == "__main__":
    main()

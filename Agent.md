# Agent Workflow

Use this workflow whenever you need to regenerate the latest titlesheet from WordPress MCP.

## Command

```bash
bash scripts/run_titlesheet_workflow.sh
```

## Workflow Steps

1. Generate workbook from MCP data:
   - `python scripts/generate_titlesheet_from_mcp.py`
2. Validate workbook structure and required columns:
   - `python scripts/test_titlesheet_output.py`
3. Confirm outputs in `output/`.

## Expected Outputs

- `output/titlesheet_latest.xlsx`
- `output/research.json`
- `output/todo_list.md`

## Validation Requirements

- Workbook has exactly 7 sheets in fixed order.
- Every sheet header is:
  - `TITLE`, `網址`, `分類`, `發佈日期`, `更新日期`
- Every data row contains non-empty title, URL, category, publish date, modified date.

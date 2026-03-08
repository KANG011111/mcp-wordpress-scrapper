# WordPress MCP Titlesheet Workflow (Public)

This repository contains a sanitized, push-ready workflow for generating a WordPress post titlesheet via MCP.

## What It Does

- Connects to WordPress MCP through a local guard proxy.
- Fetches all published posts:
  - Title
  - URL
  - Categories
  - Publish date
  - Modified date
- Generates an Excel workbook with 7 fixed sheets:
  - 親子旅遊
  - 生產力
  - CANVA教學
  - 美食
  - 自架站wordpress
  - 電子書
  - 文章總表
- Runs validation tests after generation.

## Quick Start

1. Copy `.env.example` to `.env`.
2. Fill in your own WordPress endpoint and credentials.
3. Run:

```bash
bash scripts/run_titlesheet_workflow.sh
```

## Output

Generated files:

- `output/titlesheet_latest.xlsx`
- `output/research.json`
- `output/todo_list.md`

## Required Environment Variables

```env
WP_API_URL=https://your-site.com/wp-json/mcp/mcp-adapter-default-server
WP_API_USERNAME=your-username
WP_API_PASSWORD=your-application-password
```

Optional policy guard:

```env
WORDPRESS_MCP_ALLOW_ABILITIES=
WORDPRESS_MCP_BLOCK_ABILITIES=novamira/delete-file
```

## MCP Guard

The guard runs at:

- `scripts/wordpress-mcp-guard.js`

Default policy blocks:

- `novamira/delete-file`

## Test

Run validation manually:

```bash
python scripts/test_titlesheet_output.py
```

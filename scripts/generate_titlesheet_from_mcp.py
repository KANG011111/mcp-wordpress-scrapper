#!/usr/bin/env python3
import argparse
import json
import os
import subprocess
import time
from pathlib import Path

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REFERENCE = ROOT / "reference" / "titlesheet_template.xlsx"
DEFAULT_OUTPUT_DIR = ROOT / "output"
DEFAULT_OUTPUT_XLSX = DEFAULT_OUTPUT_DIR / "titlesheet_latest.xlsx"
DEFAULT_OUTPUT_RESEARCH = DEFAULT_OUTPUT_DIR / "research.json"
DEFAULT_OUTPUT_TODO = DEFAULT_OUTPUT_DIR / "todo_list.md"
EXPECTED_SHEETS = [
    "親子旅遊",
    "生產力",
    "CANVA教學",
    "美食",
    "自架站wordpress",
    "電子書",
    "文章總表",
]
HEADER = ["TITLE", "網址", "分類", "發佈日期", "更新日期"]


def normalize_category(name: str) -> str:
    return "".join((name or "").strip().lower().split())


CATEGORY_ALIASES = {
    "親子旅遊": {"親子旅遊"},
    "生產力": {"生產力"},
    "CANVA教學": {"canva教學", "canva", "canva設計"},
    "美食": {"美食"},
    "自架站wordpress": {
        "自架站wordpress",
        "自架網站wordpress",
        "wordpress",
        "自架站",
        "自架網站",
    },
    "電子書": {"電子書", "kindle", "閱讀器"},
}

EBOOK_KEYWORDS = ("電子書", "ebook", "epub", "kindle", "calibre")


def load_dotenv(dotenv_path: Path) -> None:
    if not dotenv_path.exists():
        return
    for line in dotenv_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip()
        if value.endswith("\\"):
            value = value[:-1].rstrip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        os.environ.setdefault(key, value)


class MCPClient:
    def __init__(self, command):
        self.proc = subprocess.Popen(
            command,
            cwd=str(ROOT),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        self.next_id = 1
        self.initialized = False

    def _send(self, message):
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def _read_message(self, timeout_sec=60):
        assert self.proc.stdout is not None
        start = time.time()
        while True:
            if self.proc.poll() is not None:
                err = self.proc.stderr.read() if self.proc.stderr else ""
                raise RuntimeError(f"MCP process exited early: {err.strip()}")

            line = self.proc.stdout.readline()
            if line:
                line = line.strip()
                if line:
                    return json.loads(line)

            if time.time() - start > timeout_sec:
                raise TimeoutError("Timed out waiting for MCP response")

    def initialize(self):
        if self.initialized:
            return
        init_id = self.next_id
        self._send(
            {
                "jsonrpc": "2.0",
                "id": init_id,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {
                        "name": "titlesheet-generator",
                        "version": "2.0.0",
                    },
                },
            }
        )
        self.next_id += 1

        while True:
            msg = self._read_message()
            if msg.get("id") != init_id:
                continue
            if "error" in msg:
                raise RuntimeError(f"Initialize failed: {msg['error']}")
            self._send(
                {
                    "jsonrpc": "2.0",
                    "method": "notifications/initialized",
                    "params": {},
                }
            )
            self.initialized = True
            return

    def call_tool(self, tool_name, arguments):
        self.initialize()
        req_id = self.next_id
        self.next_id += 1
        self._send(
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "method": "tools/call",
                "params": {"name": tool_name, "arguments": arguments},
            }
        )

        while True:
            msg = self._read_message()
            if msg.get("id") != req_id:
                continue
            if "error" in msg:
                raise RuntimeError(f"Tool call failed: {msg['error']}")
            return msg.get("result", {})

    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def parse_tool_result(result):
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        return structured

    content = result.get("content") or []
    if content and isinstance(content[0], dict):
        text = content[0].get("text")
        if text:
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return {"raw_text": text}
    return {}


def fetch_posts_via_mcp(client):
    php_code = """
$posts = get_posts([
  'post_type' => 'post',
  'post_status' => 'publish',
  'numberposts' => -1,
  'orderby' => 'date',
  'order' => 'DESC'
]);

$result = [];
foreach ($posts as $post) {
  $categories = wp_get_post_categories($post->ID, ['fields' => 'names']);
  $result[] = [
    'title' => get_the_title($post),
    'url' => get_permalink($post),
    'categories' => $categories,
    'published' => get_the_date('Y-m-d', $post),
    'modified' => get_post_modified_time('Y-m-d', false, $post),
  ];
}

return $result;
""".strip()

    execute_result = client.call_tool(
        "mcp-adapter-execute-ability",
        {
            "ability_name": "novamira/execute-php",
            "parameters": {"code": php_code},
        },
    )
    parsed = parse_tool_result(execute_result)
    payload = parsed.get("data", parsed)
    if not isinstance(payload, dict):
        raise RuntimeError("Unexpected execute payload format")
    posts = payload.get("return_value", [])
    if not isinstance(posts, list):
        raise RuntimeError("Unexpected return_value format")
    return posts


def belongs_to_sheet(post_categories, sheet_name):
    if sheet_name == "文章總表":
        return True
    aliases = CATEGORY_ALIASES.get(sheet_name, {sheet_name})
    post_set = {normalize_category(x) for x in post_categories}
    alias_set = {normalize_category(x) for x in aliases}
    if post_set & alias_set:
        return True
    return False


def is_ebook_post(post):
    categories = post.get("categories") or []
    title = (post.get("title") or "").lower()
    url = (post.get("url") or "").lower()
    category_text = "/".join(str(x) for x in categories).lower()
    merged = f"{title} {url} {category_text}"
    return any(keyword in merged for keyword in EBOOK_KEYWORDS)


def reset_sheet(sheet):
    if sheet.max_row > 1:
        sheet.delete_rows(2, sheet.max_row - 1)
    for col_idx, val in enumerate(HEADER, start=1):
        sheet.cell(1, col_idx, val)


def write_rows(sheet, rows):
    for row_idx, post in enumerate(rows, start=2):
        categories = post.get("categories") or []
        if not isinstance(categories, list):
            categories = [str(categories)]
        category_text = "/".join([x.strip() for x in categories if str(x).strip()])
        sheet.cell(row=row_idx, column=1, value=(post.get("title") or "").strip())
        sheet.cell(row=row_idx, column=2, value=(post.get("url") or "").strip())
        sheet.cell(row=row_idx, column=3, value=category_text)
        sheet.cell(
            row=row_idx, column=4, value=(post.get("published") or "").strip()
        )
        sheet.cell(row=row_idx, column=5, value=(post.get("modified") or "").strip())


def write_excel(reference_path: Path, output_path: Path, posts):
    wb = load_workbook(reference_path)
    template = wb[wb.sheetnames[0]]

    # Keep only one template sheet first, then create required pages in fixed order.
    for name in list(wb.sheetnames)[1:]:
        del wb[name]

    template.title = EXPECTED_SHEETS[0]
    reset_sheet(template)

    sheets = {EXPECTED_SHEETS[0]: template}
    for name in EXPECTED_SHEETS[1:]:
        ws = wb.copy_worksheet(template)
        ws.title = name
        reset_sheet(ws)
        sheets[name] = ws

    for name in EXPECTED_SHEETS:
        if name == "電子書":
            rows = [p for p in posts if is_ebook_post(p)]
        else:
            rows = [
                p for p in posts if belongs_to_sheet(p.get("categories") or [], name)
            ]
        write_rows(sheets[name], rows)

    wb._sheets = [sheets[name] for name in EXPECTED_SHEETS]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)


def write_todo(todo_path: Path):
    content = """# TODO List

- [x] Read template workbook and lock target format.
- [x] Confirm MCP tools and parameters for `novamira/execute-php`.
- [x] Fetch latest published post title + URL + categories + publish/modified date via MCP.
- [x] Generate workbook with required 7 category pages and consistent header format.
- [x] Update and run verification test code.
"""
    todo_path.parent.mkdir(parents=True, exist_ok=True)
    todo_path.write_text(content, encoding="utf-8")


def sheet_counts(posts):
    result = {}
    for name in EXPECTED_SHEETS:
        if name == "電子書":
            result[name] = sum(1 for post in posts if is_ebook_post(post))
        else:
            result[name] = sum(
                1
                for post in posts
                if belongs_to_sheet(post.get("categories") or [], name)
            )
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Generate latest titlesheet via WordPress MCP."
    )
    parser.add_argument("--reference", default=str(DEFAULT_REFERENCE))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT_XLSX))
    parser.add_argument("--research", default=str(DEFAULT_OUTPUT_RESEARCH))
    parser.add_argument("--todo", default=str(DEFAULT_OUTPUT_TODO))
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    os.environ.setdefault("OAUTH_ENABLED", "false")

    reference_path = Path(args.reference)
    output_path = Path(args.output)
    research_path = Path(args.research)
    todo_path = Path(args.todo)

    if not reference_path.exists():
        raise FileNotFoundError(f"Reference file not found: {reference_path}")

    client = MCPClient(["node", "scripts/wordpress-mcp-guard.js"])
    try:
        tools = client.call_tool("mcp-adapter-discover-abilities", {})
        execute_info = client.call_tool(
            "mcp-adapter-get-ability-info",
            {"ability_name": "novamira/execute-php"},
        )
        posts = fetch_posts_via_mcp(client)
    finally:
        client.close()

    write_excel(reference_path, output_path, posts)
    write_todo(todo_path)

    research = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "post_count": len(posts),
        "required_sheets": EXPECTED_SHEETS,
        "sheet_counts": sheet_counts(posts),
        "sample": posts[:5],
        "discover_abilities": parse_tool_result(tools),
        "execute_php_info": parse_tool_result(execute_info),
        "output_file": str(output_path),
    }
    research_path.parent.mkdir(parents=True, exist_ok=True)
    research_path.write_text(
        json.dumps(research, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(
        json.dumps(
            {
                "ok": True,
                "post_count": len(posts),
                "required_sheets": EXPECTED_SHEETS,
                "sheet_counts": research["sheet_counts"],
                "output": str(output_path),
                "todo": str(todo_path),
                "research": str(research_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

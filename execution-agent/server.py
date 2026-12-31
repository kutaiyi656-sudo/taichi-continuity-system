#!/usr/bin/env python3
"""Minimal MCP server for execution-01. Runs as the execution user."""
import json
import os
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOME = Path(os.environ.get("EXECUTION_HOME", "/home/execution")).resolve()
WORKSPACE = Path(os.environ.get("EXECUTION_WORKSPACE", str(HOME / "workspace"))).resolve()
TOKEN_FILE = Path(os.environ.get("EXECUTION_TOKEN_FILE", "/etc/execution-agent/token"))
PORT = int(os.environ.get("EXECUTION_PORT", "8765"))
MAX_OUTPUT = 200_000

TOOLS = [
    {
        "name": "run_command",
        "description": "Run a shell command in the execution workspace and return stdout, stderr, and exit code.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "command": {"type": "string"},
                "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300, "default": 60},
            },
            "required": ["command"],
        },
    },
    {
        "name": "read_file",
        "description": "Read a text file under the execution user's home directory.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Write a text file under the execution user's home directory, creating parent directories.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "list_dir",
        "description": "List a directory under the execution user's home directory.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string", "default": "workspace"}},
        },
    },
]


def token() -> str:
    return TOKEN_FILE.read_text().strip()


def safe_path(raw: str) -> Path:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = HOME / path
    path = path.resolve()
    if HOME not in path.parents and path != HOME:
        raise ValueError("path must be under the execution user's home directory")
    return path


def call_tool(name: str, args: dict) -> str:
    if name == "run_command":
        timeout = min(max(int(args.get("timeout_seconds", 60)), 1), 300)
        WORKSPACE.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            args["command"],
            shell=True,
            cwd=WORKSPACE,
            text=True,
            capture_output=True,
            timeout=timeout,
        )
        return json.dumps(
            {
                "exit_code": proc.returncode,
                "stdout": proc.stdout[-MAX_OUTPUT:],
                "stderr": proc.stderr[-MAX_OUTPUT:],
            },
            ensure_ascii=False,
        )
    if name == "read_file":
        return safe_path(args["path"]).read_text()[-MAX_OUTPUT:]
    if name == "write_file":
        path = safe_path(args["path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(args["content"])
        return f"wrote {path} ({len(args['content'])} chars)"
    if name == "list_dir":
        path = safe_path(args.get("path", "workspace"))
        entries = []
        for child in sorted(path.iterdir(), key=lambda p: p.name):
            entries.append({"name": child.name, "type": "dir" if child.is_dir() else "file", "size": child.stat().st_size})
        return json.dumps(entries, ensure_ascii=False)
    raise ValueError(f"unknown tool: {name}")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args), flush=True)

    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def authorized(self) -> bool:
        return self.headers.get("Authorization", "") == f"Bearer {token()}"

    def do_GET(self):
        if self.path in ("/", "/health"):
            self.send_json(200, {"ok": True, "service": "execution-01", "mcp": "/mcp"})
        else:
            self.send_json(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/mcp":
            self.send_json(404, {"error": "not found"})
            return
        if not self.authorized():
            self.send_json(401, {"error": "unauthorized"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            request = json.loads(self.rfile.read(length) or b"{}")
        except Exception as exc:
            self.send_json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}})
            return
        method = request.get("method")
        req_id = request.get("id")
        params = request.get("params") or {}
        if method == "notifications/initialized":
            self.send_response(202)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        try:
            if method == "initialize":
                result = {
                    "protocolVersion": params.get("protocolVersion", "2025-03-26"),
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "execution-01", "version": "0.1.0"},
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                text = call_tool(params.get("name"), params.get("arguments") or {})
                result = {"content": [{"type": "text", "text": text}], "isError": False}
            else:
                raise ValueError(f"unknown method: {method}")
        except Exception as exc:
            if method == "tools/call":
                result = {"content": [{"type": "text", "text": f"error: {exc}"}], "isError": True}
            else:
                self.send_json(200, {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": str(exc)}})
                return
        self.send_json(200, {"jsonrpc": "2.0", "id": req_id, "result": result})


if __name__ == "__main__":
    WORKSPACE.mkdir(parents=True, exist_ok=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()

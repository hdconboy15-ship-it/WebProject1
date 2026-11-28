from __future__ import annotations

import ast
import json
import math
import operator
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parent
INDEX_FILE = ROOT / "index.html"
HOST = "127.0.0.1"
PORT = 8000
MAX_REQUEST_BYTES = 8192


class ArithmeticParser(ast.NodeVisitor):
    """Evaluate only basic numeric arithmetic; never execute arbitrary Python."""

    OPERATORS = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod,
        ast.Pow: operator.pow,
    }

    def visit_Expression(self, node: ast.Expression) -> float:
        return self.visit(node.body)

    def visit_Constant(self, node: ast.Constant) -> float:
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError("Only numbers are allowed.")
        return node.value

    def visit_UnaryOp(self, node: ast.UnaryOp) -> float:
        value = self.visit(node.operand)
        if isinstance(node.op, ast.UAdd):
            return value
        if isinstance(node.op, ast.USub):
            return -value
        raise ValueError("Unsupported arithmetic operator.")

    def visit_BinOp(self, node: ast.BinOp) -> float:
        operation = self.OPERATORS.get(type(node.op))
        if operation is None:
            raise ValueError("Unsupported arithmetic operator.")
        left = self.visit(node.left)
        right = self.visit(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 10:
            raise ValueError("That exponent is too large.")
        result = operation(left, right)
        if not math.isfinite(result) or abs(result) > 1e100:
            raise ValueError("That result is outside the supported range.")
        return result

    def generic_visit(self, node: ast.AST) -> float:
        raise ValueError("I can only calculate basic arithmetic expressions.")


def calculate(expression: str) -> str:
    if len(expression) > 100:
        return "That calculation is too long."
    try:
        tree = ast.parse(expression, mode="eval")
        result = ArithmeticParser().visit(tree)
    except (SyntaxError, ValueError, TypeError, ZeroDivisionError, OverflowError):
        return "I couldn't calculate that. Try an expression like 12 * (4 + 3)."
    if isinstance(result, float) and result.is_integer():
        return str(int(result))
    return str(result)


def get_reply(message: str) -> str:
    text = message.strip()
    normalized = text.casefold()
    now = datetime.now()

    if not text:
        return "I'm listening. What can I help with?"
    if any(word in normalized for word in ("hello", "hi", "hey")):
        return "Hello! I'm Jarvis, your local assistant. How can I help?"
    if "time" in normalized:
        return f"The time is {now.strftime('%I:%M %p').lstrip('0')}."
    if "date" in normalized or "today" in normalized or "day is it" in normalized:
        return f"Today is {now.strftime('%A, %B')} {now.day}, {now.year}."
    if normalized in {"help", "what can you do", "commands"}:
        return (
            "I work locally without an API key. Try asking for the time or date, "
            "or say 'calculate 12 * (4 + 3)'. I can also chat with simple greetings."
        )
    if normalized.startswith(("calculate ", "compute ", "what is ", "what's ")):
        expression = text.split(" ", 1)[1]
        if normalized.startswith("what's "):
            expression = text[6:]
        return f"The answer is {calculate(expression)}."
    if normalized.startswith("who are you") or "your name" in normalized:
        return "I'm Jarvis, a simple assistant running on this computer. No API key needed."
    return (
        "I'm running fully offline, so I don't use a cloud AI service. "
        "I can tell you the time or date and solve basic arithmetic. Type 'help' to see examples."
    )


class JarvisHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if urlparse(self.path).path != "/":
            self.send_error(404, "Not found")
            return
        try:
            page = INDEX_FILE.read_bytes()
        except OSError:
            self.send_error(500, "The Jarvis page could not be loaded")
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(page)

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/chat":
            self.send_error(404, "Not found")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > MAX_REQUEST_BYTES:
                self.send_error(400, "Invalid message size")
                return
            payload = json.loads(self.rfile.read(length))
            message = payload.get("message") if isinstance(payload, dict) else None
            if not isinstance(message, str):
                self.send_error(400, "Message must be text")
                return
            response = json.dumps({"reply": get_reply(message)})
        except (ValueError, json.JSONDecodeError):
            self.send_error(400, "Invalid JSON request")
            return

        encoded = response.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, format: str, *args: object) -> None:
        print(f"[{self.log_date_time_string()}] {format % args}")


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), JarvisHandler)
    print(f"Jarvis is ready at http://{HOST}:{PORT} — press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nJarvis is shutting down.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

"""What the shipped scripts are able to do, checked from their syntax.

A skill package is code that runs on a developer's machine with their credentials. These checks
hold the scripts under skills/ to a small, reviewable surface: the standard library only, no
network module, no dynamic code, and subprocesses limited to git, gh, the Python interpreter
running a script of this package, and the project's own commands in the few places listed here.
"""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = sorted(ROOT.glob("skills/*/scripts/*.py"))

NETWORK_MODULES = {"socket", "ssl", "http", "urllib", "ftplib", "smtplib", "poplib", "imaplib", "telnetlib", "xmlrpc", "socketserver",
                   "asyncio", "webbrowser", "smtpd", "nntplib"}
DYNAMIC_CODE = {"eval", "exec", "compile", "__import__"}
OTHER_PROCESS_APIS = {("os", "system"), ("os", "popen"), ("os", "execv"), ("os", "execve"), ("os", "execvp"), ("os", "spawnv"),
                      ("os", "spawnl"), ("os", "startfile"), ("pty", "spawn")}
PROGRAMS = {"git", "gh"}

# The only places a command that the project supplies is run through the shell: (script, function) -> why.
PROJECT_COMMANDS = {
    ("skills/scaffold/scripts/scaffold.py", "cmd_mark"): "runs the verify, boundary, invariants, and driver commands the developer passed to 'mark'",
    ("skills/scaffold/scripts/scaffold.py", "smoke_run"): "runs the smoke journey of the driver the developer passed to 'mark', several at once when asked",
    ("skills/verify/scripts/verify.py", "run_command"): "runs the gate commands and the product driver the scaffold marker recorded, with a journey name the tool or the contract check accepted",
}
# Wrappers that pass their arguments straight to subprocess: every caller is checked instead.
WRAPPERS = {("skills/publish/scripts/publish.py", "run")}


def fixed_program(node: ast.expr | None) -> bool:
    """True for "git", "gh", or sys.executable."""
    if isinstance(node, ast.Constant):
        return node.value in PROGRAMS
    return isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and (node.value.id, node.attr) == ("sys", "executable")


def enclosing(tree: ast.AST) -> dict[ast.AST, str]:
    """The name of the innermost function each node sits in."""
    owner: dict[ast.AST, str] = {}

    def visit(node: ast.AST, name: str) -> None:
        for child in ast.iter_child_nodes(node):
            owner[child] = name
            visit(child, child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else name)

    visit(tree, "<module>")
    return owner


def problems(rel: str, source: str) -> list[str]:
    tree = ast.parse(source)
    owner = enclosing(tree)
    found: list[str] = []
    for node in ast.walk(tree):
        where = f"{rel}:{getattr(node, 'lineno', 0)}"
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            if isinstance(node, ast.ImportFrom) and node.level:
                found.append(f"{where}: relative import; a published script stands alone")
            for name in names:
                top = name.split(".")[0]
                if top not in sys.stdlib_module_names:
                    found.append(f"{where}: imports '{name}', which is not in the standard library")
                elif top in NETWORK_MODULES:
                    found.append(f"{where}: imports the network module '{name}'")
        if not isinstance(node, ast.Call):
            continue
        function = node.func
        if isinstance(function, ast.Name) and function.id in DYNAMIC_CODE:
            found.append(f"{where}: calls {function.id}()")
        if isinstance(function, ast.Attribute) and isinstance(function.value, ast.Name):
            pair = (function.value.id, function.attr)
            if pair in OTHER_PROCESS_APIS:
                found.append(f"{where}: starts a process with {pair[0]}.{pair[1]}")
            if function.value.id == "subprocess" and function.attr[:1].islower() and function.attr not in ("run", "Popen"):
                found.append(f"{where}: uses subprocess.{function.attr}; use subprocess.run with an argument list")
            if pair in (("subprocess", "run"), ("subprocess", "Popen")):
                key = (rel, owner.get(node, "<module>"))
                shell = any(k.arg == "shell" and not (isinstance(k.value, ast.Constant) and k.value.value is False) for k in node.keywords)
                command = node.args[0] if node.args else None
                literal = isinstance(command, ast.List) and bool(command.elts) and fixed_program(command.elts[0])
                if key in PROJECT_COMMANDS or key in WRAPPERS and not shell:
                    continue
                if shell:
                    found.append(f"{where}: runs a shell command in {key[1]}(), which is not a listed project-command site")
                elif not literal:
                    found.append(f"{where}: runs a program that is not git, gh, or the Python interpreter, in {key[1]}()")
        if isinstance(function, ast.Name) and (rel, function.id) in WRAPPERS:
            if len(node.args) < 2 or not fixed_program(node.args[1]):
                found.append(f"{where}: calls {function.id}() with a program that is not git, gh, or the Python interpreter")
    return found


class ShippedScriptsTest(unittest.TestCase):
    def test_scripts_exist_for_every_skill_that_documents_one(self) -> None:
        self.assertGreaterEqual(len(SCRIPTS), 7)

    def test_shipped_scripts_stay_inside_the_reviewed_surface(self) -> None:
        found = [p for script in SCRIPTS for p in problems(script.relative_to(ROOT).as_posix(), script.read_text(encoding="utf-8"))]
        self.assertEqual(found, [])

    def test_every_listed_exception_still_exists(self) -> None:
        for rel, function in [*PROJECT_COMMANDS, *WRAPPERS]:
            tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
            names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
            self.assertIn(function, names, f"{rel} no longer defines {function}(); remove it from the list")

    def test_the_check_rejects_what_it_exists_to_reject(self) -> None:
        cases = {
            "import requests\n": "not in the standard library",
            "import urllib.request\n": "network module",
            "from http import client\n": "network module",
            "from . import sibling\n": "relative import",
            "eval('1')\n": "calls eval()",
            "import os\nos.system('ls')\n": "starts a process with os.system",
            "import subprocess\nsubprocess.run(['curl', 'https://example.invalid'])\n": "not git, gh, or the Python interpreter",
            "import subprocess\ndef f(c):\n    subprocess.run(c, shell=True)\n": "runs a shell command in f()",
            "import subprocess\nsubprocess.check_output(['git', 'status'])\n": "uses subprocess.check_output",
            "import subprocess\ndef f(args):\n    subprocess.run(args)\n": "not git, gh, or the Python interpreter",
        }
        for source, needle in cases.items():
            found = problems("skills/x/scripts/x.py", source)
            self.assertTrue(any(needle in p for p in found), f"{source!r} -> {found}")
        ok = "import subprocess, sys\nsubprocess.run(['git', 'status'])\nsubprocess.run([sys.executable, 'tool.py'])\n"
        self.assertEqual(problems("skills/x/scripts/x.py", ok), [])
        wrapper = "def go(root):\n    run(root, 'curl', 'x')\n    run(root, 'gh', 'pr', 'view')\n"
        found = problems("skills/publish/scripts/publish.py", wrapper)
        self.assertEqual(len(found), 1)
        self.assertIn("calls run() with a program", found[0])


if __name__ == "__main__":
    unittest.main()

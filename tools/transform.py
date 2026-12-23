"""Turn a file of the Korean edition into English by rules alone (used by import_from_kor.py).

Texts written as T("ko", "en"), tr("ko", "en") or Tr "ko" "en" become the English one, and Korean or Chinese comments go.
What the rules cannot translate stays as it is: the merge then shows it, or check.py stops on it.
"""
import ast
import io
import re
import tokenize

CJK = re.compile("[\u1100-\u11ff\u203b\u3000-\u30ff\u3130-\u318f\u3400-\u9fff\ua960-\ua97f\uac00-\ud7ff\uf900-\ufaff\uff00-\uffef]")
# Conditions whose value is fixed in this edition: the other branch is removed.
FOLD = {"EN": True, "CFG['upstream_live']": False}


def command(text, name):
    """Batch file: only the comments can be cleaned by rule."""
    return "\n".join(x for x in text.split("\n") if not (re.match(r"\s*rem\b", x, re.I) and CJK.search(x)))


def plain(text, name):
    return "\n".join(x for x in text.split("\n") if not (x.lstrip().startswith("#") and CJK.search(x)))


def pack(text, name):
    """Content pack: only the English display name is kept."""
    return re.sub(r'(?m)^\s*"ko": "(?:[^"\\]|\\.)*",\n', "", text)


class Source:
    def __init__(self, text):
        self.text = text
        self.lines = text.split("\n")
        self.start = [0]
        for x in self.lines:
            self.start.append(self.start[-1] + len(x) + 1)
        self.tree = ast.parse(text)

    def at(self, line, column):         # ast columns count UTF-8 bytes
        return self.start[line - 1] + len(self.lines[line - 1].encode("utf-8")[:column].decode("utf-8"))

    def span(self, node):
        return self.at(node.lineno, node.col_offset), self.at(node.end_lineno, node.end_col_offset)


def expression(src, node):
    a, b = src.span(node)
    text = src.text[a:b]
    simple = isinstance(node, (ast.Constant, ast.JoinedStr, ast.Name)) and "\n" not in text
    return text if simple else "(" + text + ")"


def replace(text, edits):
    done, last = [], -1
    for a, b, new in sorted(edits, key=lambda e: (e[0], -e[1])):
        if a >= last:
            done.append((a, b, new))
            last = b
    for a, b, new in reversed(done):
        text = text[:a] + new + text[b:]
    return text


def branch(src, node, body):
    """The chosen branch of an if statement, moved to the indentation of the if."""
    if not body:
        return "pass"
    first, last = body[0].lineno, body[-1].end_lineno
    cut = body[0].col_offset - node.col_offset
    rows = [src.lines[i][cut:] if src.lines[i][:cut].isspace() else src.lines[i] for i in range(first - 1, last)]
    return "\n".join(rows)[node.col_offset:]


def python(text, name):
    while True:
        src, edits = Source(text), []
        for node in ast.walk(src.tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("T", "tr"):
                if len(node.args) != 2 or node.keywords:
                    raise ValueError(f"{name}:{node.lineno}: {node.func.id}() needs two texts")
                edits.append((*src.span(node), expression(src, node.args[1])))
            elif isinstance(node, (ast.If, ast.IfExp)) and ast.unparse(node.test) in FOLD:
                on = FOLD[ast.unparse(node.test)]
                new = expression(src, node.body if on else node.orelse) if isinstance(node, ast.IfExp) else \
                    branch(src, node, node.body if on else node.orelse)
                edits.append((*src.span(node), new))
        if not edits:
            break
        text = replace(text, edits)
    # the language helper is gone, and docstrings in Korean or Chinese go with it
    edits = []
    for node in ast.walk(src.tree):
        if isinstance(node, ast.ImportFrom) and node.module == "kitlang":
            a, b = src.span(node)
            edits.append((a, src.start[node.end_lineno] - 1, ""))
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            doc = node.body[0]
            if isinstance(doc, ast.Expr) and isinstance(doc.value, ast.Constant) and isinstance(doc.value.value, str) \
                    and CJK.search(doc.value.value):
                if isinstance(node, ast.Module) and any(isinstance(x, ast.Name) and x.id == "__doc__" for x in ast.walk(node)):
                    continue             # shown on the screen: the English repository has its own text
                if len(node.body) == 1 and not isinstance(node, ast.Module):
                    edits.append((*src.span(doc), "pass"))
                else:                    # with its whole lines
                    edits.append((src.start[doc.lineno - 1], src.start[doc.end_lineno], ""))
    return tidy(comments(replace(text, edits)))


def comments(text):
    """Remove comments in Korean or Chinese. A block of comment lines goes as a whole, so no half sentences stay."""
    lines, own, drop, cut = text.split("\n"), set(), set(), {}
    for t in tokenize.generate_tokens(io.StringIO(text).readline):
        if t.type != tokenize.COMMENT:
            continue
        row, column = t.start
        foreign = CJK.search(t.string)
        if lines[row - 1][:column].strip():
            if foreign:
                cut[row] = column
        elif row > 2 or not re.match(r"#!|#.*coding", t.string):
            own.add(row)
            if foreign:
                drop.add(row)
    for row in list(drop):
        for step in (-1, 1):
            i = row + step
            while i in own:
                drop.add(i)
                i += step
    return "\n".join(x[:cut[n]] if n in cut else x for n, x in enumerate(lines, 1) if n not in drop)


def tidy(text):
    text = "\n".join(x.rstrip() for x in text.split("\n"))
    return re.sub(r"\n{4,}", "\n\n\n", text).strip("\n") + "\n"


def text(rel, value):
    """English version of one text file. PowerShell files are done together by ps_english.ps1 (its parser is needed)."""
    step = {".cmd": command, ".py": python, ".conf": plain}.get("." + rel.rsplit(".", 1)[-1])
    if rel.startswith("_b/content/") and rel.endswith(".json"):
        step = pack
    return step(value, rel) if step else value

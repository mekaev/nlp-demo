"""Independent checks for generated strings. Never run expressions supplied by a model."""
import ast
from fractions import Fraction
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys

from .core import BASE

INLINE = re.compile(r"\\\((.+?)\\\)|\\\[([\s\S]+?)\\\]|\$\$([\s\S]+?)\$\$|\$([^\n$]+?)\$")
EQUALS = re.compile(r"(\\approx|≈|(?<![<>!])=(?!=))")


def number(text, *, activity=False, parameter=None):
    """A small, bounded arithmetic subset. Symbolic expressions go to the reviewer."""
    text = re.sub(r"(?<=\d)(?:\\[,;! ]|\s)(?=\d{3}(?!\d))", "", text.strip())
    text = text.replace("{,}", ".").replace(",", ".").replace("−", "-")
    text = re.sub(r"\\(?:times|cdot)(?![A-Za-z])|[×·]", "*", text)
    text = re.sub(r"\\(?:d|t)?frac\{([0-9.+*/() -]+)\}\{([0-9.+*/() -]+)\}", r"((\1)/(\2))", text)
    text = re.sub(r"\^\{(\d+)\}", r"^\1", text).replace("^", "**")
    text = text.replace(r"\%", "%")
    if text.endswith("%"):
        text = "(" + text[:-1] + ")/100"
    allowed = r"[a-z0-9.()+*/ \t-]+" if activity else r"[0-9.()+*/ \t-]+"
    if len(text) > 160 or not re.fullmatch(allowed, text):
        return None

    def read(node):
        if isinstance(node, ast.Constant) and type(node.value) in (float, int):
            value = Fraction(str(node.value))
        elif activity and isinstance(node, ast.Name) and node.id == "x" and parameter is not None:
            value = parameter
        elif (activity and isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
              and len(node.args) == 1 and not node.keywords):
            operation = {"log":math.log, "log2":math.log2, "sqrt":math.sqrt,
                         "exp":math.exp, "abs":abs}.get(node.func.id)
            if not operation:
                raise ValueError
            value = Fraction(str(operation(read(node.args[0]))))
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            value = read(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
        elif isinstance(node, ast.BinOp):
            x, y = read(node.left), read(node.right)
            if isinstance(node.op, ast.Add):
                value = x+y
            elif isinstance(node.op, ast.Sub):
                value = x-y
            elif isinstance(node.op, ast.Mult):
                value = x*y
            elif isinstance(node.op, ast.Div):
                value = x/y
            elif isinstance(node.op, ast.Pow) and y.denominator == 1 and abs(y) <= 16:
                value = x**int(y)
            else:
                raise ValueError
        else:
            raise ValueError
        if max(value.numerator.bit_length(), value.denominator.bit_length()) > 512:
            raise ValueError
        return value

    try:
        return read(ast.parse(text.strip(), mode="eval").body)
    except (SyntaxError, ValueError, RecursionError, OverflowError):
        return None


def arithmetic(formula, *, prose=False):
    if r"\begin{aligned}" in formula:
        rows = formula.replace(r"\begin{aligned}", "").replace(r"\end{aligned}", "").replace("&", "")
        for row in re.split(r"\\\\(?!\s*(?:=|\\approx))", rows):
            yield from arithmetic(row.replace(r"\\", ""))
        return
    parts = EQUALS.split(formula)
    for i in range(1, len(parts), 2):
        lhs, op, rhs = parts[i-1:i+2]
        if prose:
            # Only strip clear prose boundaries. Never reduce "x + 2 = 4" to "2 = 4".
            lhs = re.sub(r"^[^=]*?:\s*|^[А-Яа-яЁё ]+\s+(?=\d)", "", lhs)
            rhs = re.split(r"(?<=\d)[,;]\s+|(?<=[\d%])\s+[А-Яа-яЁё]", rhs, maxsplit=1)[0].rstrip(".")
        try:
            a, b = number(lhs), number(rhs)
        except ZeroDivisionError:
            yield False, "Деление на ноль в " + formula
            continue
        if a is None or b is None:
            continue
        tolerance = Fraction(0)
        if op != "=":
            digits = re.fullmatch(r"-?\d+(?:[.,](\d+))?\s*(%)?", rhs.strip().replace("{,}", ",").replace(r"\%", "%"))
            if not digits:
                continue
            places = len(digits[1] or "") + (2 if digits[2] else 0)
            tolerance = Fraction(1, 2 * 10**places)
        yield abs(a-b) <= tolerance, f"{lhs.strip()} {op} {rhs.strip()} (слева {float(a):.10g}, справа {float(b):.10g})"


def math_errors(expressions):
    node = shutil.which("node") or Path(sys.executable).resolve().parents[2]/"node/bin/node"
    if not Path(node).is_file():
        return None
    script = """
    const katex = require(process.argv[1]);
    const items = JSON.parse(require("fs").readFileSync(0,"utf8"));
    console.log(JSON.stringify(items.map(tex=>{
      try {
        katex.renderToString(tex,{strict:"ignore",throwOnError:true,trust:false,maxExpand:500,maxSize:10});
        return "";
      } catch(e) {return e.message.slice(0,200)}
    })));
    """
    result = subprocess.run([node, "-e", script, str(BASE/"katex/katex.min.js")],
                            input=json.dumps(expressions), text=True, capture_output=True, timeout=15)
    if result.returncode:
        raise ValueError("Не удалось запустить локальную проверку формул KaTeX.")
    return json.loads(result.stdout)


def inspect(fields):
    errors, expressions = {}, []
    comparisons = 0

    def compare(path, formula, *, prose=False):
        nonlocal comparisons
        # A distractor can be an intentionally false equation. Still typeset it below.
        if path.startswith("quiz.") and ".alternatives." in path:
            return
        for ok, detail in arithmetic(formula, prose=prose):
            comparisons += 1
            if not ok:
                errors[path] = detail

    for path, value in fields.items():
        inline = list(INLINE.finditer(value))
        if path.startswith("formulas.") and path.endswith((".latex", ".calculation")):
            expressions.append((path, value))
        else:
            rest = INLINE.sub(" ", value)
            if re.search(r"\\[()[\]]", rest):
                errors[path] = "Незакрытые разделители LaTeX."
            for match in inline:
                expressions.append((path, next(g for g in match.groups() if g is not None)))
            if EQUALS.search(rest):
                compare(path, rest, prose=True)
    for path, formula in expressions:
        compare(path, formula)
    issues = math_errors([expr for _, expr in expressions]) if expressions else []
    if issues is not None:
        for (path, _), msg in zip(expressions, issues):
            if msg:
                errors[path] = msg
    return dict(errors=errors, comparisons=comparisons, expressions=len(expressions), katex=issues is not None)

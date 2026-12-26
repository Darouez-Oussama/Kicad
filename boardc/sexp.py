"""KiCad's file format: nested lists. Quoted strings become Q so that writing them back is lossless."""
import re

TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([()])|([^\s()"]+)', re.S)
_UNESC = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}


class Q(str):
    """A string that is written in quotes."""
    __slots__ = ()


def parse(text):
    stack = [[]]
    for quoted, bracket, atom in TOKEN.findall(text):
        if bracket == "(":
            stack.append([])
        elif bracket == ")":
            done = stack.pop()
            stack[-1].append(done)
        elif atom:
            stack[-1].append(atom)
        else:
            if "\\" in quoted:
                quoted = re.sub(r"\\(.)", lambda m: _UNESC.get(m[1], m[1]), quoted, flags=re.S)
            stack[-1].append(Q(quoted))
    if len(stack) != 1:
        raise ValueError("unbalanced brackets")
    return stack[0][0]


def num(x):
    """Six decimals is a nanometre: KiCad's own resolution."""
    s = f"{x:.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def dump(node, depth=0):
    if isinstance(node, list):
        if not any(isinstance(n, list) for n in node):
            return "(" + " ".join(dump(n) for n in node) + ")"
        out, pad = [], "\n" + "\t" * (depth + 1)
        for i, n in enumerate(node):
            if isinstance(n, list):
                out.append(pad + dump(n, depth + 1))
            else:
                out.append((" " if i else "") + dump(n))
        return "(" + "".join(out) + "\n" + "\t" * depth + ")"
    if isinstance(node, Q):
        return '"' + node.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    if isinstance(node, bool):
        return "yes" if node else "no"
    if isinstance(node, (int, float)):
        return num(node)
    return str(node)


def kids(node, key):
    return [n for n in node if isinstance(n, list) and n and n[0] == key]


def kid(node, key):
    return next((n for n in node if isinstance(n, list) and n and n[0] == key), None)


def val(node, key, default=None):
    k = kid(node, key)
    return k[1] if k and len(k) > 1 else default

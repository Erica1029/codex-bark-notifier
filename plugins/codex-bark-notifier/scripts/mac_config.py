"""Small, conservative TOML edits for the macOS installer. No file I/O."""
from __future__ import annotations

import json
import re
from typing import Optional

try:
    import tomllib
except ImportError:  # Apple's Python 3.9
    tomllib = None


# Keep token positions so comments, section order and unrelated values stay intact.
_TOKEN = re.compile(
    r"""[ \t\r]+|\n|\#[^\r\n]*|"(?:[^"\\\r\n]|\\.)*"|'[^'\r\n]*'|[\w-]+|."""
)
_ERROR = "无法安全更新 config.toml，请检查顶层 notify 和 [features] 中的 hooks。"


def _records(content):
    stack, tokens = [], []
    for token in _TOKEN.finditer(content):
        word = token.group()
        if word == "\n" and not stack:
            if tokens:
                yield tokens
                tokens = []
        elif not word.isspace() and not word.startswith("#"):
            if word[0] in ('"', "'") and (len(word) == 1 or content.startswith(word[0] * 3, token.start())):
                raise ValueError(_ERROR)  # Ambiguous multiline strings.
            if word in ("[", "{"):
                stack.append("]" if word == "[" else "}")
            if word in ("]", "}") and (not stack or stack.pop() != word):
                raise ValueError(_ERROR)
            tokens.append(token)
    if stack:
        raise ValueError(_ERROR)
    if tokens:
        yield tokens


def _string(token):
    if token.startswith('"'):
        return json.loads(token)
    if token.startswith("'"):
        return token[1:-1]
    raise ValueError(_ERROR)


def _name(token):
    return _string(token) if token[0] in ('"', "'") else token


def _arguments(words):
    if words[:1] != ["["] or words[-1:] != ["]"] or any(x != "," for x in words[2:-1:2]):
        raise ValueError(_ERROR)
    return [_string(word) for word in words[1:-1:2]]


def prepare_config(content: str, command: list[str]) -> tuple[str, Optional[list[str]]]:
    """Return updated config and any previous external notify command to forward."""
    try:
        return _prepare(content, command)
    except (ValueError, TypeError, IndexError, KeyError, RecursionError):
        # Parser errors may otherwise print parts of the user's configuration.
        raise ValueError(_ERROR) from None


def _prepare(content, command):
    if not isinstance(command, list) or not command or not command[0]:
        raise ValueError(_ERROR)
    if not all(isinstance(arg, str) and "\0" not in arg for arg in command):
        raise ValueError(_ERROR)
    newline = "\r\n" if "\r\n" in content else "\n"
    encoded = json.dumps(command, ensure_ascii=False)
    previous, section, header = None, "top", None
    edits, changed = [], set()
    for record in _records(content):
        words = [t.group() for t in record]
        if words[0] == "[":
            table = [_name(w) for w in words[1:-1] if w not in ("[", "]")]
            if not table or table[0] == "notify" or table[:3] == ["features", ".", "hooks"]:
                raise ValueError(_ERROR)
            section = "other"
            if table == ["features"]:
                if len(words) != 3 or header is not None:
                    raise ValueError(_ERROR)
                section, header = "features", content.find("\n", record[-1].end())
            continue
        if len(words) < 3 or "=" not in words or words[-1] == "=":
            raise ValueError(_ERROR)
        key = _name(words[0])
        if section == "top" and key == "features":
            raise ValueError(_ERROR)  # Inline and dotted tables cannot safely be extended here.
        if (section, key) not in {("top", "notify"), ("features", "hooks")}:
            continue
        if words[1] != "=" or key in changed:
            raise ValueError(_ERROR)
        changed.add(key)
        start, end = record[2].start(), record[-1].end()
        if key == "notify":
            args = _arguments(words[2:])
            if args and (not args[0] or any("\0" in arg for arg in args)):
                raise ValueError(_ERROR)
            if args and args != command and not any("codex_bark.py" in arg for arg in args):
                previous = args
            # Preserve any comments inside the old array as comments above the command.
            comments = [t.group() for t in _TOKEN.finditer(content, start, end) if t.group().startswith("#")]
            if comments:
                pos = record[0].start()
                edits.append((pos, pos, newline.join(comments) + newline))
            edits.append((start, end, encoded))
        elif words[2:] in (["true"], ["false"]):
            edits.append((start, end, "true"))
        else:
            raise ValueError(_ERROR)

    if "hooks" not in changed:
        if header is not None and header >= 0:
            edits.append((header + 1, header + 1, "hooks = true" + newline))
        else:
            suffix = newline if content and not content.endswith("\n") else ""
            if header is None:
                suffix += "[features]" + newline
            edits.append((len(content), len(content), suffix + "hooks = true" + newline))
    result = content
    for start, end, text in sorted(edits, reverse=True):
        result = result[:start] + text + result[end:]
    if "notify" not in changed:
        result = "notify = " + encoded + newline + result

    if tomllib is not None:
        expected = tomllib.loads(content)
        expected["notify"] = command
        expected.setdefault("features", {})["hooks"] = True
        if tomllib.loads(result) != expected:
            raise ValueError(_ERROR)
    return result, previous

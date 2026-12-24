"""Read and update the C keyboard bindings used by KestrelDesk."""

from dataclasses import dataclass
import re


TOKEN = re.compile(r'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|\w+|[^\s]', re.S)
PAIRS = {"(": ")", "{": "}", "[": "]"}
DEFINITION = re.compile(r"^[ \t]*#[ \t]*define[ \t]+(\w+)(?:\(([^\n)]*)\))?[ \t]+([^\n]*)", re.M)


def tokens(source):
    return [match for match in TOKEN.finditer(source) if not match[0].startswith(("/*", "//"))]


def fields(source, items, start, end):
    """Split the contents of a C initializer or call on its outer commas."""
    stack = []
    first = start
    for pos in range(start, end):
        value = items[pos][0]
        if value in PAIRS:
            stack.append(PAIRS[value])
        elif value in PAIRS.values():
            if not stack or value != stack.pop():
                raise ValueError("Unbalanced brackets in the keyboard configuration.")
        elif value == "," and not stack:
            yield source[items[first].start():items[pos - 1].end()]
            first = pos + 1
    if stack:
        raise ValueError("Unbalanced brackets in the keyboard configuration.")
    if first < end:
        yield source[items[first].start():items[end - 1].end()]


@dataclass(frozen=True)
class Shortcut:
    modifiers: str
    key: str


@dataclass(frozen=True)
class Binding:
    shortcut: Shortcut
    function: str
    argument: str


@dataclass(frozen=True)
class SourceEntry:
    start: int
    end: int
    bindings: tuple[Binding, ...]
    shortcut_spans: tuple[tuple[int, int], ...] = ()


class KeyConfig:
    def __init__(self, source):
        self.source = source
        definitions = DEFINITION.findall(re.sub(r"\\\n", " ", source))
        self.aliases = {name: body for name, params, body in definitions if not params}
        self.macros = {name: (params.split(","), body) for name, params, body in definitions if params}
        code = tokens(source)
        signature = ["Key", "keys", "[", "]", "=", "{"]
        start = next(
            (pos + len(signature) for pos in range(len(code))
             if [m[0] for m in code[pos:pos + len(signature)]] == signature),
            None,
        )
        if start is None:
            raise ValueError("Could not find keys[] in config.def.h.")
        self.entries = list(self.read_entries(source, code, start))
        self.bindings = [binding for entry in self.entries for binding in entry.bindings]

    def read_entries(self, source, code, pos, expand=True):
        while pos < len(code) and code[pos][0] != "}":
            first = code[pos]
            if first[0] == ",":
                pos += 1
                continue
            literal = first[0] == "{"
            opening = pos if literal else pos + 1
            if not literal and (not expand or first[0] not in self.macros
                                or opening >= len(code) or code[opening][0] != "("):
                raise ValueError(f"Unsupported keys[] entry near {first[0]!r}.")
            stack = [PAIRS[code[opening][0]]]
            end = opening
            while stack:
                end += 1
                if end >= len(code):
                    raise ValueError("Incomplete keys[] entry.")
                value = code[end][0]
                if value in PAIRS:
                    stack.append(PAIRS[value])
                elif value == stack[-1]:
                    stack.pop()

            values = list(fields(source, code, opening + 1, end))
            if literal:
                if len(values) != 4:
                    raise ValueError("Each keyboard binding must have four fields.")
                binding = Binding(Shortcut(*values[:2]), *values[2:])
                mod_start = code[opening + 1].start()
                key_start = code[opening + 2 + len(tokens(values[0]))].start()
                spans = ((mod_start, mod_start + len(values[0])),
                         (key_start, key_start + len(values[1])))
                yield SourceEntry(first.start(), code[end].end(), (binding,), spans)
            else:
                params, body = self.macros[first[0]]
                if len(params) != len(values):
                    raise ValueError(f"Invalid argument count for {first[0]}.")
                replacements = dict(zip(map(str.strip, params), values))
                expanded = TOKEN.sub(lambda match: replacements.get(match[0], match[0]), body)
                bindings = tuple(entry.bindings[0] for entry in
                                 self.read_entries(expanded, tokens(expanded), 0, expand=False))
                yield SourceEntry(first.start(), code[end].end(), bindings)
            pos = end + 1

    def modifiers(self, expression):
        return self._modifiers(expression, set())

    def _modifiers(self, expression, visited):
        masks = set()
        for token in tokens(expression):
            name = token[0]
            if name in {"0", "|", "(", ")"}:
                continue
            if not re.fullmatch(r"(Shift|Control|Lock|Mod[1-5])Mask", name):
                if name in visited or name not in self.aliases:
                    raise ValueError(f"Unsupported modifier expression {expression!r}.")
                masks.update(self._modifiers(self.aliases[name], visited | {name}))
            else:
                masks.add(name)
        return masks

    def render(self, changes):
        edits = []
        index = 0
        for entry in self.entries:
            replacements = [changes.get(index + offset) for offset in range(len(entry.bindings))]
            index += len(replacements)
            if not any(replacements):
                continue
            if entry.shortcut_spans:
                shortcut = replacements[0]
                for (start, end), value in zip(entry.shortcut_spans, (shortcut.modifiers, shortcut.key)):
                    edits.append((start, end, value))
                continue

            # Expand only the macro invocation that contains an edited binding.
            line_start = self.source.rfind("\n", 0, entry.start) + 1
            indent = re.match(r"[ \t]*", self.source[line_start:entry.start])[0]
            rows = []
            for binding, replacement in zip(entry.bindings, replacements):
                shortcut = replacement or binding.shortcut
                rows.append(f"{{ {shortcut.modifiers}, {shortcut.key}, {binding.function}, {binding.argument} }}")
            separator = ",\n" + indent
            tail = re.match(r"\s*,", self.source[entry.end:])
            edits.append((entry.start, entry.end, separator.join(rows) + ("" if tail else ",")))

        updated = self.source
        for start, end, value in reversed(edits):
            updated = updated[:start] + value + updated[end:]
        return updated

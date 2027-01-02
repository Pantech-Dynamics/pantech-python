"""Shared code generation: OpenAPI schemas to TypedDicts, and operations to method specs.

``generate_types.py`` writes the TypedDicts and ``generate_resources.py`` the
resource classes. Both build the same ``TypeRegistry``, so an inline schema
gets the same name in both files.
"""

from __future__ import annotations

import importlib.util
import json
import keyword
import re
import subprocess
import sys
import textwrap
from dataclasses import dataclass, field
from types import ModuleType
from typing import Any, Dict, FrozenSet, List, Optional, Set, Tuple

from _spec import ROOT, iter_operations

TYPING_NAMES = {"Any", "Dict", "List", "Literal", "Optional", "TypedDict", "Union"}


def load_table() -> ModuleType:
    """Loads src/pantech/_operations.py without importing the package."""
    path = ROOT / "src" / "pantech" / "_operations.py"
    spec = importlib.util.spec_from_file_location("_pantech_operations", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def not_in_sdk() -> FrozenSet[str]:
    """The operations the SDK deliberately leaves out (``NOT_IN_SDK``)."""
    return frozenset(load_table().NOT_IN_SDK)


def _refs(obj: Any, out: Set[str]) -> None:
    if isinstance(obj, dict):
        ref = obj.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
            out.add(ref.split("/")[-1])
        for v in obj.values():
            _refs(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _refs(v, out)


def _reachable(spec: Dict[str, Any], roots: List[Any]) -> Set[str]:
    seen: Set[str] = set()
    todo: Set[str] = set()
    for root in roots:
        _refs(root, todo)
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        found: Set[str] = set()
        _refs(spec["components"]["schemas"].get(name, {}), found)
        todo |= found - seen
    return seen


def schemas_only_for(spec: Dict[str, Any], op_ids: FrozenSet[str]) -> Set[str]:
    """The schemas that only the given operations use, so they are left out with them."""
    kept: List[Any] = []
    skipped: List[Any] = []
    for op_id, _method, _path, op, _item in iter_operations(spec):
        (skipped if op_id in op_ids else kept).append(op)
    return _reachable(spec, skipped) - _reachable(spec, kept)


def pascal(name: str) -> str:
    parts = re.split(r"[^0-9a-zA-Z]+", name)
    out = "".join(p[:1].upper() + p[1:] for p in parts if p)
    return out or "X"


def snake(name: str) -> str:
    s = re.sub(r"[^0-9a-zA-Z]+", "_", name)
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s).lower().strip("_")
    if keyword.iskeyword(s) or not s.isidentifier():
        s += "_"
    return s


def first_sentence(text: Optional[str]) -> str:
    if not text:
        return ""
    text = " ".join(text.split())
    # Sentence ends: a stop followed by a space and a capital, or the end. Not
    # "e.g." or "i.e.". A very short first sentence ("Optional.") takes the next.
    ends = [
        m.end(1)
        for m in re.finditer(r"([.!?])(?=\s+[A-Z`(]|$)", text)
        if not re.search(r"\b(e\.g|i\.e|etc|vs)\.$", text[: m.end(1)])
    ]
    if not ends:
        return text.strip()
    cut = ends[0]
    if cut < 20 and len(ends) > 1:
        cut = ends[1]
    return text[:cut].strip()


def ruff_format(text: str, filename: str) -> str:
    """Formats generated code with the project's ruff settings, so output is stable."""
    for args in (["check", "--select", "I", "--fix", "--quiet", "--exit-zero"], ["format"]):
        proc = subprocess.run(
            [sys.executable, "-m", "ruff", *args, "--stdin-filename", filename, "-"],
            input=text,
            capture_output=True,
            text=True,
            cwd=str(ROOT),
            check=False,
        )
        if proc.returncode != 0:
            raise SystemExit(f"ruff {args[0]} failed on {filename}:\n{proc.stderr}")
        text = proc.stdout
    return text


def docstring_text(text: str) -> str:
    """Escapes text for a plain triple-quoted docstring."""
    return text.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')


def comment_lines(text: str, indent: str, width: int = 96) -> List[str]:
    if not text:
        return []
    # The spec writes console menu paths with U+203A and products with U+00D7;
    # comments use ">" and "x".
    text = text.replace("\u203a", ">").replace("\u00d7", "x")
    return [indent + "# " + line for line in textwrap.wrap(text, width - len(indent) - 2)]


@dataclass
class TypedDictDef:
    name: str
    bases: List[str]
    fields: List[Tuple[str, str, bool, str]]  # (name, type, required, doc)
    doc: str = ""


@dataclass
class TypeRegistry:
    spec: Dict[str, Any]
    defs: Dict[str, TypedDictDef] = field(default_factory=dict)
    order: List[str] = field(default_factory=list)

    @property
    def schemas(self) -> Dict[str, Any]:
        return self.spec["components"]["schemas"]  # type: ignore[no-any-return]

    def resolve(self, schema: Dict[str, Any]) -> Dict[str, Any]:
        while "$ref" in schema:
            schema = self.schemas[schema["$ref"].split("/")[-1]]
        return schema

    # -- type expressions ---------------------------------------------------

    def py_type(self, schema: Optional[Dict[str, Any]], ctx: str) -> str:
        if not schema:
            return "Any"
        if "$ref" in schema:
            return schema["$ref"].split("/")[-1]
        for key in ("oneOf", "anyOf"):
            if key in schema:
                return self.union(schema[key], ctx)
        if "allOf" in schema:
            parts = schema["allOf"]
            if len(parts) == 1:
                return self.py_type(parts[0], ctx)
            return self.object_def(schema, ctx)
        types = schema.get("type")
        nullable = False
        if isinstance(types, list):
            nullable = "null" in types
            non_null = [t for t in types if t != "null"]
            types = non_null[0] if len(non_null) == 1 else None
        expr = self._base_type(schema, types, ctx)
        if nullable and expr != "Any":
            return f"Optional[{expr}]"
        return expr

    def union(self, parts: List[Dict[str, Any]], ctx: str) -> str:
        nullable = any(p.get("type") == "null" for p in parts)
        types: List[str] = []
        for i, part in enumerate(p for p in parts if p.get("type") != "null"):
            expr = self.py_type(part, f"{ctx}{i}" if i else ctx)
            if expr not in types:
                types.append(expr)
        if not types or "Any" in types:
            return "Any"
        expr = types[0] if len(types) == 1 else "Union[" + ", ".join(types) + "]"
        return f"Optional[{expr}]" if nullable else expr

    def _base_type(self, schema: Dict[str, Any], kind: Optional[str], ctx: str) -> str:
        enum = schema.get("enum")
        if enum and all(isinstance(v, str) for v in enum):
            return "Literal[" + ", ".join(json.dumps(v) for v in enum) + "]"
        if kind == "string":
            return "str"
        if kind == "integer":
            return "int"
        if kind == "number":
            return "float"
        if kind == "boolean":
            return "bool"
        if kind == "array":
            return f"List[{self.py_type(schema.get('items'), ctx + 'Item')}]"
        if kind == "object" or "properties" in schema:
            if schema.get("properties"):
                return self.object_def(schema, ctx)
            extra = schema.get("additionalProperties")
            if isinstance(extra, dict):
                return f"Dict[str, {self.py_type(extra, ctx + 'Value')}]"
            return "Dict[str, Any]"
        return "Any"

    # -- TypedDicts ---------------------------------------------------------

    def object_def(self, schema: Dict[str, Any], name: str) -> str:
        if name in self.defs:
            return name
        if name in TYPING_NAMES:
            raise SystemExit(f"schema name {name!r} collides with a typing name")
        bases: List[str] = []
        props: Dict[str, Any] = {}
        required: List[str] = []
        for part in schema.get("allOf", [schema]):
            if "$ref" in part and part is not schema:
                bases.append(part["$ref"].split("/")[-1])
                continue
            props.update(part.get("properties", {}))
            required.extend(part.get("required", []))
        td = TypedDictDef(name=name, bases=bases, fields=[], doc=first_sentence(schema.get("description")))
        self.defs[name] = td  # registered before fields, so recursive schemas terminate
        for prop, sub in props.items():
            if not prop.isidentifier():
                raise SystemExit(f"{name}.{prop}: not a Python identifier")
            ptype = self.py_type(sub, name + pascal(prop))
            doc = first_sentence(sub.get("description") if isinstance(sub, dict) else None)
            td.fields.append((prop, ptype, prop in required, doc))
        self.order.append(name)
        return name

    def build_components(self, skip: Optional[Set[str]] = None) -> None:
        for name, schema in self.schemas.items():
            if skip and name in skip:
                continue
            s = schema
            if "allOf" in s or s.get("type") == "object" or "properties" in s:
                self.object_def(s, name)

    # -- rendering ----------------------------------------------------------

    def render(self) -> str:
        # A TypedDict base is a runtime class, so bases are written before subclasses.
        out: List[str] = []
        done: set = set()  # type: ignore[type-arg]

        def emit(name: str) -> None:
            if name in done:
                return
            done.add(name)
            td = self.defs[name]
            for base in td.bases:
                emit(base)
            # The functional syntax (a field named like a keyword) evaluates its
            # field types at once, so the TypedDicts they name come first.
            if any(keyword.iskeyword(f[0]) for f in td.fields):
                for _fname, ftype, _req, _doc in td.fields:
                    for ref in re.findall(r"\b[A-Z][A-Za-z0-9]*\b", ftype):
                        if ref in self.defs:
                            emit(ref)
            out.extend(self._render_def(td))

        for name in self.order:
            emit(name)
        return "\n".join(out)

    def _render_def(self, td: TypedDictDef) -> List[str]:
        req = [f for f in td.fields if f[2]]
        opt = [f for f in td.fields if not f[2]]
        bases = td.bases or ["TypedDict"]
        lines: List[str] = ["", ""]
        if any(keyword.iskeyword(f[0]) for f in td.fields):
            return lines + self._functional(td, req, opt)
        if req and opt:
            base_name = f"_{td.name}Required"
            lines += self._class(base_name, bases, "", req, total=True)
            lines += ["", ""]
            lines += self._class(td.name, [base_name], td.doc, opt, total=False)
        elif req or (not opt and td.bases):
            lines += self._class(td.name, bases, td.doc, req, total=True)
        else:
            lines += self._class(td.name, bases, td.doc, opt, total=False)
        return lines

    def _class(
        self, name: str, bases: List[str], doc: str, fields: List[Tuple[str, str, bool, str]], total: bool
    ) -> List[str]:
        head = ", ".join(bases) + ("" if total else ", total=False")
        lines = [f"class {name}({head}):"]
        if doc:
            lines.append(f'    """{docstring_text(doc)}"""')
            if fields:
                lines.append("")
        for fname, ftype, _req, fdoc in fields:
            lines += comment_lines(fdoc, "    ")
            lines.append(f"    {fname}: {ftype}")
        if not doc and not fields:
            lines.append("    pass")
        return lines

    def _functional(
        self, td: TypedDictDef, req: List[Tuple[str, str, bool, str]], opt: List[Tuple[str, str, bool, str]]
    ) -> List[str]:
        """A TypedDict with a field named like a Python keyword (such as ``pass``).

        The class syntax cannot declare one, so the named class inherits its
        required and its optional fields from two private TypedDicts, and the
        one holding that field uses the functional syntax.
        """
        lines: List[str] = []
        parents = list(td.bases)
        for suffix, fields, total in (("Required", req, True), ("Optional", opt, False)):
            if not fields:
                continue
            part = f"_{td.name}{suffix}"
            parents.append(part)
            if not any(keyword.iskeyword(f[0]) for f in fields):
                lines += self._class(part, ["TypedDict"], "", fields, total=total)
                lines += ["", ""]
                continue
            lines.append(f"{part} = TypedDict(")
            lines.append(f'    "{part}",')
            lines.append("    {")
            for fname, ftype, _req, fdoc in fields:
                lines += comment_lines(fdoc, "        ")
                lines.append(f'        "{fname}": {ftype},')
            lines.append("    },")
            if not total:
                lines.append("    total=False,")
            lines.append(")")
            lines += ["", ""]
        lines.append(f"class {td.name}({', '.join(parents)}):")
        lines.append(f'    """{docstring_text(td.doc)}"""' if td.doc else "    pass")
        return lines


# -- operations --------------------------------------------------------------


@dataclass
class Param:
    name: str  # Python name
    wire: str  # name on the wire
    type: str
    required: bool
    doc: str


@dataclass
class OperationSpec:
    operation_id: str
    method: str
    path: str
    summary: str
    path_params: List[Param]
    query_params: List[Param]
    header_params: List[Param]  # request headers other than Idempotency-Key, e.g. If-Match
    body_params: List[Param]
    has_body: bool
    binary_body: bool  # True when requestBody is application/octet-stream
    body_extra_allowed: bool
    # A type expression, "None", "bytes", "octet-stream", "text", "yaml", "stream" or "csv-page" (CSV text and
    # the Pantech-Next-Cursor header, as a CSVPage).
    returns: str
    page_item: Optional[str]  # the item type when the response is a cursor page
    # True when the JSON body is any value rather than an object (a function
    # invoke's event): the method takes it whole as `body`.
    value_body: bool = False


def _param_schema(reg: TypeRegistry, p: Dict[str, Any]) -> Dict[str, Any]:
    if "$ref" in p:
        name = p["$ref"].split("/")[-1]
        return reg.spec["components"]["parameters"][name]  # type: ignore[no-any-return]
    return p


def build_operations(reg: TypeRegistry, skip: FrozenSet[str] = frozenset()) -> Dict[str, OperationSpec]:
    ops: Dict[str, OperationSpec] = {}
    for op_id, method, path, op, item in iter_operations(reg.spec):
        if op_id in skip:
            continue
        ctx = pascal(op_id)
        path_params: List[Param] = []
        query_params: List[Param] = []
        header_params: List[Param] = []
        for raw in list(item.get("parameters", [])) + list(op.get("parameters", [])):
            p = _param_schema(reg, raw)
            if p["in"] == "header" and p["name"].lower() == "idempotency-key":
                continue  # every write takes idempotency_key
            param = Param(
                name=snake(p["name"]),
                wire=p["name"],
                type=reg.py_type(p.get("schema"), ctx + pascal(p["name"])),
                required=bool(p.get("required")) or p["in"] == "path",
                doc=first_sentence(p.get("description")),
            )
            if p["in"] == "header":
                header_params.append(param)
            else:
                (path_params if p["in"] == "path" else query_params).append(param)
        # Path params in the order they appear in the path.
        order = re.findall(r"{([^}]+)}", path)
        path_params.sort(key=lambda prm: order.index(prm.wire))

        body_params: List[Param] = []
        has_body = False
        binary_body = False
        value_body = False
        extra_allowed = True
        rb = op.get("requestBody")
        if rb:
            rb_content = rb.get("content") or {}
            if "application/json" in rb_content:
                has_body = True
                content = rb_content["application/json"]
                body_schema = content.get("schema", {})
                type_name = reg.py_type(body_schema, ctx + "Body")
                resolved = reg.resolve(body_schema)
                extra_allowed = resolved.get("additionalProperties") is not False
                td = reg.defs.get(type_name)
                if td is None:
                    if resolved.get("type") == "object" or resolved.get("properties"):
                        raise SystemExit(f"{op_id}: request body is an object the generator cannot name")
                    # Any JSON value, sent as it is (a function invoke's event).
                    has_body, value_body, extra_allowed = False, True, False
                else:
                    for fname, ftype, req, fdoc in _all_fields(reg, td):
                        body_params.append(Param(name=fname, wire=fname, type=ftype, required=req, doc=fdoc))
            elif "application/octet-stream" in rb_content:
                binary_body = True
                extra_allowed = False
            else:
                raise SystemExit(f"{op_id}: unsupported request body content types: {sorted(rb_content)}")

        returns, page_item = _response_type(reg, op, ctx)
        ops[op_id] = OperationSpec(
            operation_id=op_id,
            method=method,
            path=path,
            summary=first_sentence(op.get("summary")) or op_id,
            path_params=path_params,
            query_params=query_params,
            header_params=header_params,
            body_params=body_params,
            has_body=has_body,
            binary_body=binary_body,
            body_extra_allowed=extra_allowed,
            returns=returns,
            page_item=page_item,
            value_body=value_body,
        )
    return ops


def _all_fields(reg: TypeRegistry, td: TypedDictDef) -> List[Tuple[str, str, bool, str]]:
    fields: List[Tuple[str, str, bool, str]] = []
    for base in td.bases:
        fields.extend(_all_fields(reg, reg.defs[base]))
    fields.extend(td.fields)
    return fields


def _response_type(reg: TypeRegistry, op: Dict[str, Any], ctx: str) -> Tuple[str, Optional[str]]:
    successes = sorted(
        ((str(code), resp) for code, resp in op.get("responses", {}).items() if str(code).startswith("2")),
        key=lambda kv: kv[0],
    )
    for _code, resp in successes:
        content = resp.get("content") or {}
        if not content:
            return "None", None
        if "text/event-stream" in content:
            return "stream", None
        if "application/json" not in content:
            # A CSV page: the rows, and the next page's cursor in a header.
            if any(ct.startswith("text/csv") for ct in content) and "Pantech-Next-Cursor" in (
                resp.get("headers") or {}
            ):
                return "csv-page", None
            if any(ct.startswith("text/") for ct in content):
                return "text", None
            if "application/yaml" in content:
                return "yaml", None
            if "application/octet-stream" in content:
                return "octet-stream", None
            return "bytes", None
        # Several JSON successes (200 with the result, 202 while it is on its
        # way) are a union of their bodies.
        others = [
            r["content"]["application/json"].get("schema", {})
            for _c, r in successes
            if r is not resp and "application/json" in (r.get("content") or {})
        ]
        schema = content["application/json"].get("schema", {})
        if others:
            return reg.union([schema, *others], ctx + "Response"), None
        expr = reg.py_type(schema, ctx + "Response")
        page_item = None
        resolved = reg.resolve(schema)
        props = resolved.get("properties", {})
        if "data" in props and "next_cursor" in props and props["data"].get("type") == "array":
            page_item = reg.py_type(props["data"].get("items"), expr + "DataItem")
        return expr, page_item
    return "None", None

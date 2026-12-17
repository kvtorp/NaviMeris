"""
Generates generated/formats.py from the NaviFication definitions, the git submodule in NaviFication/: the writers and
readers of the card files, so the pipeline cannot write a layout the device does not read.

    python generate_formats.py

The module is generated, and not kept in git: change the definitions in NaviFication, never the module. It is
written only when its text changes. For each shared file it holds:

- FILE_TYPE_<NAME> for every file type, and each format's sizes and constants
- pack_<format>_header(*, ...) and pack_<format>_record(*, ...): the bytes of a header or record, checksum appended.
  Every field is a required keyword, and the file type is filled in: a field added to or removed from the
  definitions breaks every call until it is brought into line. A value that does not fit its field raises.
- unpack_<format>_header(data) and unpack_<format>_record(data): a frozen dataclass, after the checksum is verified
- <format>_index(record, header): where the record belongs in its file, by the format's index rule
- <format>_out_of_bounds(record, header): the key field beyond its bound (NaviFication's index bounds), '' if none.
  Body 1, day 400 has the index of body 2, day 35 in a file of 365 days; the bound tells them apart
- read_<format>(path): the header and every record of a file, each checked: checksum, file type, and that every
  record sits at its own index, its key fields within their bounds
- LAYOUTS: each format's Layout, all of the above for one file together, for code that treats every file alike
- DATA_LAYOUTS: the Layouts of the masters the pipeline makes, the files of a data set; the collections' files
  (background information) take their names from the collections, and the others, such as the waypoints, are made
  on the device

Only the Python standard library is used, and the loader of NaviFication.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUBMODULE = os.path.join(HERE, "NaviFication")
OUTPUT = os.path.join(HERE, "generated")

STRUCT_CODES = {"u8": "B", "u16": "H", "u32": "I", "i8": "b", "i16": "h", "i32": "i", "f32": "f", "f64": "d"}


def camel(snake):
    return "".join(part.capitalize() for part in snake.split("_"))


def pack_expression(field):
    value = field.name

    if field.base == "ascii":
        return f"_pack_ascii({value}, {field.length}, {field.name!r})"

    if field.dimensions:
        return f"_pack_array({value}, {field.dimensions!r}, {field.base!r}, {field.name!r})"

    return f"_pack_scalar({value}, {field.base!r}, {field.name!r})"


def unpack_expression(field):
    if field.base == "ascii":
        return f"_unpack_ascii(data, {field.offset}, {field.length})"

    if field.dimensions:
        return f"_unpack_array(data, {field.offset}, {field.dimensions!r}, {field.base!r})"

    return f"_unpack_scalar(data, {field.offset}, {field.base!r})"


def part_code(format_name, part_name, part, type_constant):
    prefix = f"{format_name.upper()}_{part_name.upper()}"
    class_name = camel(format_name) + camel(part_name)
    is_header = part_name == "header"
    arguments = [f.name for f in part.fields if not (is_header and f.name == "file_type")]
    lines = ["@dataclass(frozen=True)", f"class {class_name}:"]

    for f in part.fields:
        python_type = "str" if f.base == "ascii" else "tuple" if f.dimensions else (
            "float" if f.base.startswith("f") else "int")
        unit = f"  # {f.unit}" if f.unit else ""
        lines.append(f"    {f.name}: {python_type}{unit}")

    lines += ["", "",
              f"def pack_{format_name}_{part_name}(*, {', '.join(arguments)}) -> bytes:"]

    if is_header:
        lines.append(f"    file_type = {type_constant}")

    lines.append("    data = b\"\".join((")

    for f in part.fields:
        lines.append(f"        {pack_expression(f)},")

    lines += ["    ))",
              "    return data + ubx_checksum(data)",
              "", "",
              f"def unpack_{format_name}_{part_name}(data: bytes) -> {class_name}:",
              f"    _verify(data, {prefix}_SIZE, {class_name.__repr__()})",
              f"    return {class_name}("]

    for f in part.fields:
        lines.append(f"        {f.name}={unpack_expression(f)},")

    lines += ["    )", "", ""]
    return lines


def operand_code(operand):
    if operand.kind == "number":
        return str(operand.value)

    if operand.kind == "header":
        return f"header.{operand.name}"

    return f"record.{operand.name}"


def index_code(file_format):
    rule = file_format.index
    terms = [" * ".join(operand_code(o) for o in term) for term in rule.terms]
    name = file_format.name
    lines = [f"def {name}_index(record: {camel(name)}Record, header: {camel(name)}Header) -> int:",
             f"    \"\"\"{rule.text}\"\"\"",
             f"    return {' + '.join(terms)}",
             "", "",
             f"def {name}_out_of_bounds(record: {camel(name)}Record, header: {camel(name)}Header) -> str:",
             "    \"\"\"The first key field beyond its bound, which the index alone does not show; '' if none.\"\"\""]

    for bound in rule.bounds:
        below = " * ".join(operand_code(o) for o in bound.below)
        lines += [f"    if record.{bound.field} >= {below}:",
                  f"        return \"{bound.field}\""]

    return lines + ["    return \"\"", "", ""]


def reader_code(file_format):
    name = file_format.name
    prefix = name.upper()
    return [f"def read_{name}(path) -> tuple:",
            f"    \"\"\"The header and records of a {file_format.file_type.file}, every one checked.\"\"\"",
            "    with open(path, \"rb\") as f:",
            "        data = f.read()",
            "",
            f"    header = unpack_{name}_header(data[:{prefix}_HEADER_SIZE])",
            "",
            f"    if header.file_type != FILE_TYPE_{file_format.file_type.name}:",
            f"        raise FormatError(f\"{{path}}: file type {{header.file_type}}, not "
            f"{{FILE_TYPE_{file_format.file_type.name}}}\")",
            "",
            f"    body = data[{prefix}_HEADER_SIZE:]",
            "",
            f"    if len(body) % {prefix}_RECORD_SIZE:",
            f"        raise FormatError(f\"{{path}}: {{len(body)}} bytes after the header, not whole records of "
            f"{{{prefix}_RECORD_SIZE}}\")",
            "",
            "    records = []",
            "",
            f"    for position in range(len(body) // {prefix}_RECORD_SIZE):",
            f"        start = position * {prefix}_RECORD_SIZE",
            f"        record = unpack_{name}_record(body[start:start + {prefix}_RECORD_SIZE])",
            "",
            f"        if {name}_index(record, header) != position:",
            f"            raise FormatError(f\"{{path}}: record {{position}} says it belongs at "
            f"{{{name}_index(record, header)}}\")",
            "",
            f"        beyond = {name}_out_of_bounds(record, header)",
            "",
            "        if beyond:",
            "            raise FormatError(f\"{path}: record {position} has its {beyond} beyond its bound\")",
            "",
            "        records.append(record)",
            "",
            "    return header, records",
            "", ""]


RUNTIME = '''
class FormatError(Exception):
    """Data that does not fit its field, or a file or record that is not what its format says."""


def ubx_checksum(data: bytes) -> bytes:
    """The two bytes of the UBX checksum that end every header and record."""
    check_a = 0
    check_b = 0

    for b in data:
        check_a = (check_a + b) & 0xFF
        check_b = (check_b + check_a) & 0xFF

    return bytes((check_a, check_b))


def _verify(data, size, what):
    if len(data) != size:
        raise FormatError(f"{what}: {len(data)} bytes, not {size}")

    if ubx_checksum(data[:-2]) != data[-2:]:
        raise FormatError(f"{what}: the checksum does not check")


def _pack_scalar(value, base, name):
    try:
        if base == "u24":
            return int(value).to_bytes(3, "little", signed=False)
        return struct.pack("<" + _CODES[base], value)
    except (struct.error, OverflowError, TypeError) as error:
        raise FormatError(f"{name}: {value!r} does not fit {base}: {error}") from error


def _pack_ascii(value, length, name):
    try:
        encoded = value.encode("ascii")
    except (UnicodeEncodeError, AttributeError) as error:
        raise FormatError(f"{name}: {value!r} is not ascii text") from error

    if len(encoded) > length:
        raise FormatError(f"{name}: {value!r} is longer than {length} bytes")

    return encoded.ljust(length, b"\\0")


def _pack_array(value, dimensions, base, name):
    if len(value) != dimensions[0]:
        raise FormatError(f"{name}: {len(value)} elements, not {dimensions[0]}")

    if len(dimensions) == 1:
        return b"".join(_pack_scalar(v, base, name) for v in value)

    return b"".join(_pack_array(v, dimensions[1:], base, name) for v in value)


def _unpack_scalar(data, offset, base):
    if base == "u24":
        return int.from_bytes(data[offset:offset + 3], "little")
    return struct.unpack_from("<" + _CODES[base], data, offset)[0]


def _unpack_ascii(data, offset, length):
    return data[offset:offset + length].rstrip(b"\\0").decode("ascii")


def _unpack_array(data, offset, dimensions, base):
    size = _SIZES[base]

    for d in dimensions[1:]:
        size *= d

    if len(dimensions) == 1:
        return tuple(_unpack_scalar(data, offset + i * size, base) for i in range(dimensions[0]))

    return tuple(_unpack_array(data, offset + i * size, dimensions[1:], base) for i in range(dimensions[0]))


@dataclass(frozen=True)
class Layout:
    """Everything about the format of one card file, for code that treats every file alike."""
    name: str
    file: str               # the file's name on the card
    file_type: int
    header: type            # the dataclasses of the header and of a record
    record: type
    pack_header: object     # pack_<format>_header, and the others below
    pack_record: object
    index: object
    out_of_bounds: object
    read: object

    def new_header(self, **values):
        """A header, its file type filled in."""
        return self.header(file_type=self.file_type, **values)
'''


def module_text(definitions):
    lines = ['"""',
             f"Generated by generate_formats.py from NaviFication {definitions.revision or '(no commit)'}. Do not edit:",
             "change the definitions in NaviFication, and run generate_formats.py again.",
             "",
             "The writers and readers of the card files; see generate_formats.py.",
             '"""', "",
             "import struct",
             "from dataclasses import dataclass",
             "",
             f"_CODES = {STRUCT_CODES!r}",
             f"_SIZES = {{'u8': 1, 'u16': 2, 'u24': 3, 'u32': 4, 'i8': 1, 'i16': 2, 'i32': 4, 'f32': 4, 'f64': 8}}",
             "",
             f"# File types, the first byte of every file header. Retired, never to be used again: "
             f"{', '.join(str(r.id) for r in definitions.retired)}"]

    for file_type in definitions.file_types:
        lines.append(f"FILE_TYPE_{file_type.name} = {file_type.id}  # {file_type.file}, made by the {file_type.made_by}")

    for file_format in definitions.formats.values():
        prefix = file_format.name.upper()
        lines += ["", f"{prefix}_HEADER_SIZE = {file_format.header.size}",
                  f"{prefix}_RECORD_SIZE = {file_format.record.size}"]

        for constant, value in file_format.constants.items():
            lines.append(f"{prefix}_{constant.upper()} = {value}")

    lines += RUNTIME.split("\n") + ["", ""]

    for file_format in definitions.formats.values():
        type_constant = f"FILE_TYPE_{file_format.file_type.name}"
        lines += [f"# ************** {file_format.file_type.file}: {file_format.name}", "", ""]
        lines += part_code(file_format.name, "header", file_format.header, type_constant)
        lines += part_code(file_format.name, "record", file_format.record, type_constant)
        lines += index_code(file_format)
        lines += reader_code(file_format)

    lines += ["# ************** All formats", "", "LAYOUTS = {"]

    for file_format in definitions.formats.values():
        name = file_format.name
        lines.append(f"    {name!r}: Layout({name!r}, {file_format.file_type.file!r}, "
                     f"FILE_TYPE_{file_format.file_type.name}, {camel(name)}Header, {camel(name)}Record,")
        lines.append(f"        pack_{name}_header, pack_{name}_record, {name}_index, {name}_out_of_bounds,")
        lines.append(f"        read_{name}),")

    lines.append("}")

    made = [f.name for f in definitions.formats.values() if f.file_type.storage == "master"]
    lines += ["", "# The files of a data set: the masters the pipeline makes; the collections' are named by the collections",
              "DATA_LAYOUTS = {name: LAYOUTS[name] for name in (" + "".join(f"{n!r}, " for n in made) + ")}"]

    return "\n".join(lines).rstrip("\n") + "\n"


def write_if_changed(path, text):
    if os.path.isfile(path):
        with open(path, encoding="utf-8", newline="") as f:
            if f.read() == text:
                return False

    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)

    return True


def main():
    if not os.path.isfile(os.path.join(SUBMODULE, "navification", "load.py")):
        print("The definitions are missing in NaviFication/. Fetch the submodule with:\n"
              "    git submodule update --init")
        return False

    sys.path.insert(0, SUBMODULE)
    from navification.load import DefinitionError, load

    try:
        definitions = load(SUBMODULE)
    except DefinitionError as error:
        print(error)
        return False

    os.makedirs(OUTPUT, exist_ok=True)
    write_if_changed(os.path.join(OUTPUT, "__init__.py"), "")
    written = write_if_changed(os.path.join(OUTPUT, "formats.py"), module_text(definitions))
    print(f"Formats: {len(definitions.formats)} formats from NaviFication {definitions.revision or '(no commit)'}; "
          f"{'written' if written else 'unchanged'}")
    return True


if __name__ == "__main__":
    sys.exit(0 if main() else 1)

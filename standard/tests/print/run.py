import os
import pathlib
import signal
import subprocess
import sys

binary = pathlib.Path(sys.argv[1])
portable = "--portable" in sys.argv[2:]
multi = next((pathlib.Path(arg) for arg in sys.argv[2:] if arg != "--portable"), None)
base = subprocess.run([binary, "basic"], capture_output=True, check=True)
newline = os.linesep.encode()
expected = b"Hello, world!\n%d literal\nAge: 25\ntrue false 3.14\n[1, 2, 3]\n\n".replace(b"\n", newline)
assert base.stdout == expected, (base.stdout, expected)
extended = subprocess.run([binary, "extended"], capture_output=True, check=True)
extended_expected = (
    b"[1, 2, 3]\n[[1, 2], [3, 4]]\n[1, 2, 3]\n[1, 2, 3]\n"
    b"[1, 2, 3]\n{\"x\": 10, \"y\": 20}\n(10, 20)\n"
    b"(42, true, \"Vix\")\noptional(42) nullopt\nvariant[0](42)\n"
    b"<null>\n\xc3\xa9\n[\"\xc3\xa9\"]\n"
).replace(b"\n", newline)
assert extended.stdout == extended_expected, (extended.stdout, extended_expected)
audit = subprocess.run([binary, "audit"], capture_output=True, check=True)
audit_lines = audit.stdout.splitlines()
assert len(audit_lines) == 39, len(audit_lines)
assert audit_lines[:7] == [b"42", b"1.25", b"true", b"x", b"narrow",
                           b"text", b"\xc3\xa9"]
assert audit_lines[7:10] == [b"[1, 2, 3]", b"[1, 2, 3]", b"[[1, 2], [3, 4]]"]
assert audit_lines[10:19] == [b"[1, 2, 3]", b"[1, 2, 3]", b"[true, false]",
                              b"[1, 2, 3]", b"[1, 2, 3]", b"[1, 2, 3]",
                              b"[1, 2, 3]", b"[1, 2, 3]", b"[1, 2, 3]"]
assert audit_lines[19] == b"[1, 2, 3]"
assert set(audit_lines[20][1:-1].split(b", ")) == {b"1", b"2", b"3"}
assert audit_lines[21:23] == [b"{\"x\": 10}", b"{\"x\": 10}"]
assert audit_lines[23:28] == [b"(10, 20)", b"(42, true, \"Vix\")",
                               b"optional(42)", b"nullopt", b"variant[0](42)"]
assert audit_lines[28:32] == [b"1", b"2", b"42", b"<null>"]
assert audit_lines[32].startswith(b"0x") and audit_lines[33] == b"<null>"
assert audit_lines[34:] == [b"[[1, 2]]", b"[\"x\"]", b"[]", b"", b"[(1, 2)]"]
large = subprocess.run([binary, "large"], capture_output=True, check=True)
assert large.stdout == b"L" * (2 * 1024 * 1024 + 17) + newline
for _ in range(10):
    concurrent = subprocess.run([binary, "concurrent"], capture_output=True, check=True)
    lines = concurrent.stdout.splitlines()
    assert len(lines) == 160
    seen = {(t, 4 if n % 2 == 0 else 30000): 0 for t in range(4) for n in range(40)}
    for line in lines:
        index, body = line.split(b" ", 1)
        t = int(index)
        assert t in range(4)
        assert len(body) in (4, 30000) and body == bytes([ord("a") + t]) * len(body)
        seen[t, len(body)] += 1
    assert all(value == 20 for value in seen.values())
if multi is not None:
    for _ in range(5):
        output = subprocess.run([multi], capture_output=True, check=True).stdout.splitlines()
        assert len(output) == 40
        for tag in (b"A", b"B"):
            assert output.count(tag + b" " + (b"a" if tag == b"A" else b"b") * 30000) == 20
if not portable:
    with open("/dev/full", "wb", buffering=0) as output:
        deferred = subprocess.run([binary, "deferred"], stdout=output, stderr=subprocess.PIPE)
        # stdio may discover /dev/full during the call (musl) or on flush
        # (glibc). Both must report failure; neither may claim both succeeded.
        assert deferred.returncode == 0 and deferred.stderr in (b"0 1\n", b"1 0\n", b"0 0\n"), deferred.stderr
    with open("/dev/full", "wb", buffering=0) as output:
        immediate = subprocess.run([binary, "large"], stdout=output, stderr=subprocess.PIPE)
        assert immediate.returncode == 2
    broken = subprocess.Popen([binary, "broken-pipe"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    broken.stdout.close()
    _, error = broken.communicate()
    assert broken.returncode == 0 and error == b"0\n", (broken.returncode, error)
    default = subprocess.Popen([binary, "broken-pipe-default"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    default.stdout.close()
    default.communicate()
    assert default.returncode == -signal.SIGPIPE, default.returncode
print("public output, large chunking, concurrency x10" +
      ("" if portable else ", immediate/deferred errors and broken pipe") + ": PASS")

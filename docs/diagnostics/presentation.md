# Diagnostic presentation and evidence

Status: proposed Phase 6 presentation and catalog documentation, pending human review. The internal semantic model and `present_diagnostic()` remain the only semantic presentation boundary. No new public command, option, parser framework or diagnostic API is introduced.

A heading states severity, proposed code and the instance message. Codes do not imply a fixed severity. Error headings are red, warnings yellow and notes cyan when color is enabled. Automatic color requires a supported stderr terminal; redirected output is plain. NO_COLOR takes precedence, including over an explicitly requested internal color mode. On Windows, the console must already support VT processing; Vix does not reconfigure it globally.

Multiline titles, annotations, notes and suggestions align beneath their first text column. Source arrows identify reported positions. Source gutters and precise markers require supplied source evidence and verified column conventions; source files are not reopened by the renderer. Unknown columns stay unknown. Inferred positions receive no exact caret. Tabs, Unicode or unavailable/generated/changed sources do not justify fabricated character widths or excerpts. Related locations retain roles such as allocation, deallocation, compiler candidate and conflicting access. A role is not repeated as an identical message.

Notes describe additional evidence. Help text expresses existing interpreter guidance; it is not an automatically verified source edit. There is no universal fix for a fallback code. Default output omits technical provenance details. Existing verbose/debug presentation exposes available origin, original domain issue code, claim basis and evidence references. Observed, backend-reported, interpreted and inferred claims remain distinct.

Untrusted terminal control bytes are escaped in every rendered field, including verbose origin and issue metadata. Plain and colored forms carry the same text and ordering. Ordinary child stdout/stderr preserve their stream identity and stay outside semantic rendering. A nonzero child exit is not automatically a Vix-owned failure, and sanitizer-shaped user output is not sanitizer provenance.

Dedicated sanitizer reports provide operational correlation to an owned invocation, not authentication against arbitrary same-privilege code. Corroborated report attribution remains unsupported on Windows; retain raw backend evidence there. Missing or malformed reports and sanitizer initialization failures must not become definitive sanitizer findings.

Parser, finding and retained-evidence limits report incompleteness. Inspection limits are not disk quotas. Producer logs can grow while a process runs; synchronous sinks can block; abnormal termination can leave artifacts. Interactive PTY output is not byte-equivalent to binary pipe output. These limitations remain explicit in the [qualification report](../engineering/vix-diagnostics-final-qualification.md).

## Reproducible visual references

The registered `vix_cli_diagnostic_catalog_examples_tests` compares actual renderer output against tracked plain and ANSI golden files under `modules/cli/tests/golden/`. Its `--dump-plain` and `--dump-color` modes are private test-fixture controls, not public Vix options. Each case is a constructed semantic diagnostic, clearly distinguished from real compiler or sanitizer execution. Native/external/direct-source and genuine sanitizer fixtures retain independent end-to-end coverage.

The complete [catalog](README.md) documents attribution, examples, correction guidance and limitations for all 27 proposed codes. The [129-component inventory](rule-inventory.md) explains why specialized interpreters do not each receive a separate number.

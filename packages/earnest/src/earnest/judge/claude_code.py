"""Claude Code's isolated noninteractive transport and strict structured answers."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Never

from earnest.index import unique


if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from earnest.index import Region
    from earnest.judge.change import Part


STATUS_TIMEOUT = 15.0
REQUEST_TIMEOUT = 180.0
BATCH_INSTRUCTION = (
    "Answer all the following questions together in one JSON object. For each Question label, "
    "use the label as the key and that question's complete verdict object as its value. "
    "Include exactly the requested keys.\n\n"
)
_ENVIRONMENT = ("HOME", "USER", "PATH", "TMPDIR", "TMP", "TEMP", "LANG", "LC_ALL", "LC_CTYPE", "CLAUDE_CONFIG_DIR")
# Passed only when not empty. No API key, token or switch that turns off certificate checks belongs here.
_NETWORK = (
    *("https_proxy", "HTTPS_PROXY", "http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY", "no_proxy", "NO_PROXY"),
    *("NODE_EXTRA_CA_CERTS", "SSL_CERT_FILE", "SSL_CERT_DIR", "CLAUDE_CODE_CERT_STORE"),
    *("CLAUDE_CODE_CLIENT_CERT", "CLAUDE_CODE_CLIENT_KEY", "CLAUDE_CODE_CLIENT_KEY_PASSPHRASE"),
)
# The CLI runs in an empty temporary folder, where a relative path would name nothing.
_PATHS = (
    *("CLAUDE_CONFIG_DIR", "HOME", "NODE_EXTRA_CA_CERTS", "SSL_CERT_FILE", "SSL_CERT_DIR"),
    *("CLAUDE_CODE_CLIENT_CERT", "CLAUDE_CODE_CLIENT_KEY"),
)
# Keep the user's CLAUDE.md, hooks and settings files away from the judge. Managed settings still apply.
_ISOLATION = ("--safe-mode", "--setting-sources", "")
_LOGIN_ERROR = "Claude Code could not confirm the existing subscription login"
_UNAVAILABLE = "Claude Code is unavailable"
_INVALID = "Claude Code returned an invalid structured answer"
_RESULTS = ("satisfied", "not-satisfied")


_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "result": {"type": "string", "enum": list(_RESULTS)},
        "reasoning": {"type": "string"},
        "location": {
            "type": "object",
            "properties": {"file": {"type": "string"}, "line": {"type": "integer"}},
            "required": ["file", "line"],
            "additionalProperties": False,
        },
    },
    "required": ["result", "reasoning", "location"],
    "additionalProperties": False,
}


_CHANGE_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {"answer": {"type": "string", "enum": ["yes", "no"]}, "reasoning": {"type": "string"}},
    "required": ["answer", "reasoning"],
    "additionalProperties": False,
}


EQUIVALENT = "equivalent"
_EQUIVALENCE = (EQUIVALENT, "not-equivalent")
EQUIVALENT_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {"result": {"type": "string", "enum": list(_EQUIVALENCE)}, "reasoning": {"type": "string"}},
    "required": ["result", "reasoning"],
    "additionalProperties": False,
}


type _Fields = tuple[str, str, str, int]


class CLIError(Exception):
    """A fixed diagnostic safe to show without disclosing the prompt, account or raw process output."""


def _verdict_schema(kinds: Iterable[str]) -> dict[str, object]:
    properties = dict.fromkeys(kinds, _SCHEMA)
    if not properties.keys() <= {"implemented", "tested"}:
        raise CLIError(_INVALID)
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def protocol(kinds: Sequence[str], change_prompt: str) -> dict[str, object]:
    """Describe the batch and comparison formats for the judge's schema fingerprint."""
    return {
        "batch": BATCH_INSTRUCTION,
        "change_prompt": change_prompt,
        "change": _CHANGE_SCHEMA,
        "verdicts": [_verdict_schema(kinds), *(_verdict_schema((kind,)) for kind in kinds)],
    }


def _reasoned(reasoning: object) -> bool:
    if not isinstance(reasoning, str) or not reasoning.strip():
        return False
    try:
        reasoning.encode()  # A lone surrogate in JSON cannot be written to the report.
    except UnicodeEncodeError:
        return False
    return True


def validated_verdict(answer: object, regions: Iterable[Region | Part]) -> _Fields | None:
    """Read a fresh or recorded answer only if it cites a line belonging to this question."""
    if not isinstance(answer, dict) or answer.keys() != {"result", "reasoning", "location"}:
        return None
    result, reasoning, where = answer["result"], answer["reasoning"], answer["location"]
    if result not in _RESULTS or not _reasoned(reasoning):
        return None
    if not isinstance(where, dict) or where.keys() != {"file", "line"}:
        return None
    path, line = where["file"], where["line"]
    if not isinstance(path, str) or not isinstance(line, int) or isinstance(line, bool) or line < 1:
        return None
    if not any(span.path == path and span.first <= line <= span.last for span in regions):
        return None
    return result, reasoning, path, line


def validated_equivalence(answer: object) -> tuple[str, str] | None:
    """Read a fresh or recorded answer to the equivalence question, or None if it is malformed."""
    if not isinstance(answer, dict) or answer.keys() != {"result", "reasoning"}:
        return None
    result, reasoning = answer["result"], answer["reasoning"]
    return (result, reasoning) if result in _EQUIVALENCE and _reasoned(reasoning) else None


@dataclass(frozen=True)
class ClaudeCode:
    """Ask the installed CLI only when the judge has an unresolved question."""

    id: str

    def verdicts(self, rendered: Mapping[str, tuple[str, tuple[Region, ...]]]) -> dict[str, _Fields]:
        """Validate all the requested kinds together before returning any answer."""
        if not rendered:
            return {}
        text = BATCH_INSTRUCTION + "\n".join(question for question, _ in rendered.values())
        data = _request(self.id.removeprefix("claude-code:"), text, _verdict_schema(rendered))
        if data.keys() != rendered.keys():
            raise CLIError(_INVALID)
        answers = {}
        for kind, (_, regions) in rendered.items():
            fields = validated_verdict(data[kind], regions)
            if fields is None:
                raise CLIError(_INVALID)
            answers[kind] = fields
        return answers

    def change(self, text: str) -> bool:
        """Ask the separate obligation question using only the two rendered versions."""
        data = _request(self.id.removeprefix("claude-code:"), text, _CHANGE_SCHEMA)
        if data.keys() != {"answer", "reasoning"} or not _reasoned(data["reasoning"]):
            raise CLIError(_INVALID)
        if data["answer"] not in ("yes", "no"):
            raise CLIError(_INVALID)
        return data["answer"] == "yes"

    def unmutable(self, _subject: str, text: str, tests: Sequence[Region]) -> _Fields:
        """Ask whether the tests would fail on wrong code, and return a verdict that cites one of them."""
        fields = validated_verdict(_request(self.id.removeprefix("claude-code:"), text, _SCHEMA), tests)
        if fields is None:
            raise CLIError(_INVALID)
        return fields

    def equivalent(self, text: str) -> tuple[str, str]:
        """Ask whether one mutant behaves like the original code, and return the result and its reasoning."""
        fields = validated_equivalence(_request(self.id.removeprefix("claude-code:"), text, EQUIVALENT_SCHEMA))
        if fields is None:
            raise CLIError(_INVALID)
        return fields


def _invalid_constant(_name: str) -> Never:
    raise ValueError


def _run(args: list[str], cwd: str, env: dict[str, str], text: str | None = None) -> dict[str, object]:
    status = text is None
    try:
        process = subprocess.run(  # noqa: S603  # Absolute executable and explicit flags, prompt only on stdin.
            args,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL if status else None,
            input=None if text is None else text.encode(),
            capture_output=True,
            timeout=STATUS_TIMEOUT if status else REQUEST_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        msg = "Claude Code login check timed out" if status else "Claude Code request timed out"
        raise CLIError(msg) from None
    if process.returncode:
        msg = f"{_LOGIN_ERROR}, or does not support --safe-mode" if status else "Claude Code request failed"
        raise CLIError(msg)
    invalid = _LOGIN_ERROR if status else _INVALID
    try:
        result = json.loads(process.stdout.decode(), object_pairs_hook=unique, parse_constant=_invalid_constant)
    except (ValueError, RecursionError):
        raise CLIError(invalid) from None
    if not isinstance(result, dict):
        raise CLIError(invalid)
    return result


def _structured(reply: dict[str, object]) -> dict[str, object]:
    if reply.get("stop_reason") == "refusal":
        msg = "Claude Code refused the request"
        raise CLIError(msg)
    data = reply.get("structured_output")
    if (
        reply.get("type") != "result"
        or reply.get("subtype") != "success"
        or reply.get("is_error") is not False
        or reply.get("stop_reason") not in (None, "end_turn", "tool_use")
        or not isinstance(data, dict)
    ):
        raise CLIError(_INVALID)
    return data


def _request(model: str, text: str, schema: dict[str, object]) -> dict[str, object]:
    """Confirm the same login immediately before the single bounded print request."""
    env = {name: os.environ[name] for name in _ENVIRONMENT if name in os.environ}
    env |= {name: os.environ[name] for name in _NETWORK if os.environ.get(name)}
    for name in _PATHS:
        if name not in env:
            continue
        # OpenSSL reads SSL_CERT_DIR as a list of folders and skips the empty entries.
        parts = filter(None, env[name].split(os.pathsep)) if name == "SSL_CERT_DIR" else (env[name],)
        if not all(Path(part).is_absolute() for part in parts):
            msg = f"Claude Code configuration requires an absolute {name}"
            raise CLIError(msg)
    try:
        found = shutil.which("claude")
        if found is None:
            raise CLIError(_UNAVAILABLE)
        executable = str(Path(found).absolute())
        with TemporaryDirectory() as cwd:
            status = _run([executable, *_ISOLATION, "auth", "status"], cwd, env)
            if (
                status.get("loggedIn") is not True
                or status.get("authMethod") != "claude.ai"
                or status.get("apiProvider", "firstParty") != "firstParty"
            ):
                raise CLIError(_LOGIN_ERROR)
            args = [
                executable,
                *_ISOLATION,
                "--print",
                "--model",
                model,
                "--output-format",
                "json",
                "--json-schema",
                json.dumps(schema),
                "--tools",
                "",
                "--strict-mcp-config",
                "--disallowedTools",
                "mcp__*",
                "--disable-slash-commands",
                "--no-session-persistence",
            ]
            return _structured(_run(args, cwd, env, text))
    except OSError:
        raise CLIError(_UNAVAILABLE) from None

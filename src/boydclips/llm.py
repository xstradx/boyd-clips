"""Model backends.

Backends are selected explicitly by `analysis.backend`:

  codex_cli   Runs the authenticated Codex CLI in an isolated temporary
              directory with an explicit model and JSON output schema.

  claude_cli  Shells out to the Claude Code CLI in headless mode, reusing the
              OAuth login you already have. No API key, no separate billing.
  sdk         The Anthropic SDK. Needs ANTHROPIC_API_KEY or an `ant auth`
              profile, and gives schema-enforced structured outputs.

The active Codex CLI route uses its output-schema support and then applies this
module's existing parser and validator as a second boundary. It makes one
attempt by default so an invalid response cannot silently spend another call.
The legacy Claude CLI route retains its older client-side retry behavior.
"""

from __future__ import annotations

import base64
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Protocol

MAX_ATTEMPTS = 3

# Rejected responses are kept verbatim. Diagnosing a malformed reply from a log
# line alone is guesswork: on 2026-09-16 a Producer response was rejected at
# "char 26652 of 26652" — the text ended exactly where the JSON parser expected
# a comma — and no copy of that text survived, so whether it was truncated by a
# token ceiling or malformed by the model could not be settled from evidence.
REJECTED_DIR = Path("logs") / "rejected"


def dump_rejected(label: str, attempt: int, raw: str,
                  usage: dict[str, Any] | None = None) -> None:
    """Keep a rejected response (and the turn's token usage) for diagnosis."""
    try:
        REJECTED_DIR.mkdir(parents=True, exist_ok=True)
        (REJECTED_DIR / f"{label}_attempt{attempt}.txt").write_text(raw, encoding="utf-8")
        if usage:
            (REJECTED_DIR / f"{label}_attempt{attempt}.usage.json").write_text(
                json.dumps(usage, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )
    except OSError:
        pass


# Analysis is pure text generation. Claude Code would otherwise happily go read
# files or search the web mid-task, which would be slower, non-deterministic,
# and outside anything these prompts ask for.
DISALLOWED_TOOLS = [
    "Bash", "Read", "Write", "Edit", "NotebookEdit", "Glob", "Grep",
    "WebSearch", "WebFetch", "Task", "TodoWrite",
]

def _neutral_dir() -> str:
    """An empty folder for brain calls, so no project CLAUDE.md is discovered."""
    path = Path(tempfile.gettempdir()) / "boydclips-brain-cwd"
    path.mkdir(exist_ok=True)
    return str(path)


JSON_CONTRACT = """

---

# OUTPUT CONTRACT

Respond with a single JSON object and nothing else.

- No prose before or after. No markdown code fences. No commentary.
- The response must parse as JSON on the first attempt.
- It must conform exactly to this schema, including every required field:

{schema}
"""


class BackendError(RuntimeError):
    pass


class ModelVisionDisabledError(BackendError):
    """Image interpretation is disabled by the owner's production policy."""


def model_vision_enabled() -> bool:
    """Read the current policy for every call, including cached/direct backends.

    This switch belongs to production, not to a model profile or constructor.
    Missing or unreadable policy fails closed. Local image measurements remain
    available; only sending images to a model is controlled here.
    """
    from .config import load_config
    from yaml import YAMLError
    try:
        return load_config().get("analysis.model_vision.enabled", False) is True
    except (OSError, ValueError, TypeError, KeyError, YAMLError):
        return False


def thumbnail_generation_enabled() -> bool:
    """Codex may receive real case frames to generate a thumbnail.

    Nathan 2026-10-14 allowed this one route while model vision stays off for
    review and judging (analysis.model_vision.thumbnail_generation). Missing or
    unreadable policy fails closed, like model_vision_enabled().
    """
    from .config import load_config
    from yaml import YAMLError
    try:
        return load_config().get("analysis.model_vision.thumbnail_generation", False) is True
    except (OSError, ValueError, TypeError, KeyError, YAMLError):
        return False


def _require_model_vision(images, label: str) -> None:
    if images and not model_vision_enabled():
        raise ModelVisionDisabledError(
            f"{label}: Claude/Codex vision is disabled by analysis.model_vision.enabled; "
            "use local media checks and record visual/editorial review as unresolved"
        )


class RefusalError(BackendError):
    """The model declined the request outright."""


class UsageLimitError(BackendError):
    """Explicit subscription exhaustion; never a policy or content refusal."""


def usage_exhausted(message: str) -> bool:
    return bool(re.search(
        r"you(?:'|’)?ve hit your limit|you(?:'|’)?ve reached your (?:usage )?limit|"
        r"usage limit(?: has been| is)? (?:reached|exceeded)|"
        r"(?:weekly|session|subscription) limit (?:reached|exceeded)|"
        r"out of (?:extra )?usage|rate_limit_error|usage_limit_reached",
        message, re.I))


class UsageFallbackBackend:
    """Pass the identical creative contract to a second authenticated CLI.

    A short-lived marker prevents each separate tool from hitting exhausted
    Opus again. Only explicit usage exhaustion activates it. Safety refusals,
    bad JSON, timeouts and unknown failures remain failures.
    """
    def __init__(self, primary, fallback, state: Path, cooldown_s=1800):
        self.primary, self.fallback = primary, fallback
        self.state, self.cooldown_s = Path(state), float(cooldown_s)
        self.active = primary
        self.last_route = {}
        self.on_fallback = None

    @property
    def name(self):
        return self.active.name

    @property
    def model(self):
        return self.active.model

    @property
    def supports_images(self):
        return self.primary.supports_images and self.fallback.supports_images

    @property
    def cli_runs(self):
        return self.primary.cli_runs + self.fallback.cli_runs

    @property
    def last_usage(self):
        return getattr(self.active, "last_usage", {})

    def _limited(self):
        try:
            data = json.loads(self.state.read_text(encoding="utf-8"))
            return (data.get("primary") == self.primary.model
                    and float(data["until"]) > time.time())
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def mark_limited(self):
        self.state.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                dir=self.state.parent, delete=False) as f:
            json.dump({"primary": self.primary.model,
                       "until": time.time() + self.cooldown_s}, f)
            tmp = Path(f.name)
        os.replace(tmp, self.state)

    def complete(self, system, user, schema, label, images=None):
        limited = self._limited()
        self.active = self.fallback if limited else self.primary
        self.last_route = {"primary_model": self.primary.model,
                           "fallback_model": self.fallback.model,
                           "reason": "subscription_usage_exhausted" if limited else "primary"}
        kwargs = {"images": images} if images else {}
        try:
            result = self.active.complete(system, user, schema, label, **kwargs)
        except UsageLimitError:
            if self.active is self.fallback:
                raise
            self.mark_limited()
            if self.on_fallback:
                self.on_fallback()  # reserve its real additional model call
            self.active = self.fallback
            self.last_route["reason"] = "subscription_usage_exhausted"
            result = self.active.complete(system, user, schema, label, **kwargs)
        self.last_route.update(backend=self.name, model=self.model)
        return result


class Backend(Protocol):
    name: str

    def complete(self, system: str, user: str, schema: dict[str, Any], label: str) -> dict[str, Any]:
        ...


# --------------------------------------------------------------- validation


def validate(value: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Validate against the JSON Schema subset these prompts use.

    Deliberately small — the schemas here only use type/properties/required/
    items/enum/additionalProperties, because that is all the structured-outputs
    API supports. Anything richer would not survive the sdk backend either.
    """
    errors: list[str] = []
    expected = schema.get("type")

    if expected == "object":
        if not isinstance(value, dict):
            return [f"{path}: expected object, got {type(value).__name__}"]
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}.{key}: required field missing")
        if schema.get("additionalProperties") is False:
            for key in value:
                if key not in schema.get("properties", {}):
                    errors.append(f"{path}.{key}: unexpected field")
        for key, sub in schema.get("properties", {}).items():
            if key in value:
                errors.extend(validate(value[key], sub, f"{path}.{key}"))

    elif expected == "array":
        if not isinstance(value, list):
            return [f"{path}: expected array, got {type(value).__name__}"]
        item_schema = schema.get("items")
        if item_schema:
            for i, item in enumerate(value):
                errors.extend(validate(item, item_schema, f"{path}[{i}]"))

    elif expected == "string":
        if not isinstance(value, str):
            errors.append(f"{path}: expected string, got {type(value).__name__}")
        elif "enum" in schema and value not in schema["enum"]:
            errors.append(f"{path}: {value!r} not in {schema['enum']}")

    elif expected == "integer":
        # bool is a subclass of int; an integer field must not accept True.
        if isinstance(value, bool) or not isinstance(value, int):
            errors.append(f"{path}: expected integer, got {type(value).__name__}")

    elif expected == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            errors.append(f"{path}: expected number, got {type(value).__name__}")

    elif expected == "boolean":
        if not isinstance(value, bool):
            errors.append(f"{path}: expected boolean, got {type(value).__name__}")

    return errors


def prune_unknown(value: Any, schema: dict[str, Any]) -> Any:
    """Drop keys the schema does not declare, recursively.

    The CLI backend has to describe the wanted shape by pasting the JSON schema
    into the prompt, and models sometimes mirror schema *metadata* back as if
    it were data — an observed failure was a `safety` object returned with a
    `required` key copied straight out of the schema. That is harmless: nothing
    downstream reads undeclared fields.

    Treating it as fatal was not harmless. One echoed key burned all three
    retries and dropped a 20-case docket. Prune first, then validate what
    remains, so retries are spent on real problems — missing required fields
    and wrong types.
    """
    if isinstance(value, dict) and schema.get("type") == "object":
        properties = schema.get("properties", {})
        return {
            k: prune_unknown(v, properties[k]) if k in properties else v
            for k, v in value.items()
            if k in properties
        }

    if isinstance(value, list) and schema.get("type") == "array":
        item_schema = schema.get("items")
        if item_schema:
            return [prune_unknown(v, item_schema) for v in value]

    return value


_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.MULTILINE)

# JavaScript literals in value position. Models reach for `undefined` when they
# invent an optional field they have nothing to put in — observed in the wild as
# `"safety_rule_violations_note":undefined`, which fails the whole docket even
# though prune_unknown() would have dropped that key a moment later.
_JS_LITERAL = re.compile(r"(:\s*)(undefined|NaN|-?Infinity)(\s*[,}\]])")
# \' is never a valid JSON escape; models emit it when quoting inside a string.
_BAD_ESCAPE = re.compile(r"\\(['`])")
_TRAILING_COMMA = re.compile(r",(\s*[}\]])")


def repair_json(text: str) -> str:
    """Fix malformations models produce that carry no semantic content.

    Deliberately conservative: only value-position JS literals, invalid escapes
    and trailing commas. Anything that could change the meaning of valid JSON is
    left alone — a response we cannot repair honestly should fail and retry
    rather than be silently reinterpreted.
    """
    text = _JS_LITERAL.sub(r"\1null\3", text)
    text = _BAD_ESCAPE.sub(r"\1", text)
    text = _TRAILING_COMMA.sub(r"\1", text)
    return text


def extract_json(text: str) -> dict[str, Any]:
    """Pull a JSON object out of a model response.

    Tries the whole string first, then strips markdown fences, then repairs
    known-benign malformations, then falls back to the outermost braced span —
    models sometimes prepend a sentence despite being told not to.
    """
    for candidate in (text, _FENCE.sub("", text), repair_json(_FENCE.sub("", text))):
        candidate = candidate.strip()
        if not candidate:
            continue
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    repaired = repair_json(text)
    start, end = repaired.find("{"), repaired.rfind("}")
    if start != -1 and end > start:
        text = repaired
        span = text[start:end + 1]
        # Must not let a JSONDecodeError escape: complete() catches
        # BackendError to drive its retry, so a raw decode error here would
        # bypass the retry loop entirely and abort the run.
        try:
            parsed = json.loads(span)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError as exc:
            # Two different failures wore the same message until 2026-09-16.
            # A parse error AT the end of the text means the reply stops where
            # the JSON was still expecting more — the shape of a generation that
            # stopped early (measured on a Producer reply that ended at char
            # 26652 of 26652, while the same model and backend emitted 52,010
            # output tokens in one clean turn, so no output ceiling is involved).
            # Anything earlier is a structurally malformed object. The
            # distinction is the whole diagnosis, and it is in the error text.
            if exc.pos >= len(span):
                detail = ("the reply stops where the JSON still expected more - it "
                          "ended early rather than carrying a bad object")
            else:
                detail = "the reply is malformed mid-response"
            raise BackendError(
                f"response is not valid JSON ({exc.msg} at char {exc.pos} of "
                f"{len(text)}); {detail}; raw reply: logs/rejected/"
            ) from exc

    raise BackendError(f"no JSON object in response (first 200 chars: {text[:200]!r})")


# -------------------------------------------------------------- Codex CLI


class CodexCliBackend:
    """Structured generation through the authenticated Codex CLI. Images ride along with `codex exec --image`
    (attached to the prompt by the CLI itself; the model's own view_image tool stays disabled)."""

    name = "codex_cli"
    @property
    def supports_images(self):
        return not self.provider and model_vision_enabled()

    def __init__(self, model: str, effort: str = "medium", timeout_s: int = 1800,
                 attempts: int = 1, log=None, provider: dict[str, Any] | None = None):
        # Resolve once, and run the absolute path. On Windows the CLI is an npm
        # shim (`codex.CMD`); CreateProcess searches PATH for `codex` but will
        # not append `.CMD`, so passing the bare name raises
        # "[WinError 2] The system cannot find the file specified" before any
        # model call is made.
        self.codex = shutil.which("codex") or shutil.which("codex.cmd")
        if self.codex is None:
            raise BackendError(
                "analysis.backend is 'codex_cli' but the codex CLI is not on PATH."
            )
        if attempts < 1:
            raise BackendError("analysis.cli_attempts must be at least 1")
        self.model = model
        self.effort = effort
        self.timeout_s = timeout_s
        self.attempts = attempts
        self.log = log
        # Token usage of the most recent turn; recorded even when the response
        # is rejected so the rejection's cause can be measured (a response that
        # stops at the model's output ceiling looks exactly like a truncated
        # one, and the usage numbers are the difference).
        self.last_usage: dict[str, Any] = {}
        self.cli_runs = 0
        self.provider = dict(provider or {})
        # images only on the ChatGPT login's own models; a configured API provider (DeepSeek) is text-only
        env_key = self.provider.get("env_key")
        if env_key and not os.environ.get(str(env_key)):
            # Fail at construction rather than three stages into a nightly run.
            raise BackendError(
                f"analysis.provider.env_key is {env_key!r} but that variable is "
                "not set. Put it in config/.env (gitignored) or export it."
            )

    def _provider_flags(self) -> list[str]:
        """Point the isolated CLI session at an explicitly configured provider.

        Every production call runs with `--ignore-user-config` so no local hook,
        skill or stray setting can reach it. That also hides the provider the
        user's own `~/.codex/config.toml` selects, so when `analysis.provider`
        is set it is passed in explicitly here.

        The API key itself is never an argv entry: the provider is told which
        environment variable carries it (`env_key`) and config.load_env()
        supplies that variable from the gitignored config/.env.
        """
        if not self.provider:
            return []
        name = str(self.provider.get("name") or "").strip()
        if not name:
            raise BackendError("analysis.provider is set but has no name")
        flags = [f'model_provider="{name}"', f'model_providers.{name}.name="{name}"']
        for field in ("base_url", "wire_api", "env_key"):
            value = self.provider.get(field)
            if value:
                flags.append(f'model_providers.{name}.{field}="{value}"')
        return flags

    def complete(self, system: str, user: str, schema: dict[str, Any], label: str,
                  images: list[Path] | None = None) -> dict[str, Any]:
        _require_model_vision(images, label)
        self._images = [Path(p).resolve() for p in (images or [])]
        for p in self._images:
            if not p.is_file():
                raise BackendError(f"image for the codex call is missing: {p}")
        prompt = (
            system + JSON_CONTRACT.format(schema=json.dumps(schema, indent=2))
            + "\n\n---\n\n# USER INPUT\n\n" + user
            + "\n\nDo not call tools. Return only the requested JSON object."
        )
        last_error = ""
        base_prompt = prompt
        attempt_limit = self.attempts
        output_ceiling_retry_added = False
        attempt = 1
        while attempt <= attempt_limit:
            raw = ""
            self.last_usage = {}
            try:
                self.cli_runs += 1
                raw = self._invoke(prompt, schema, label, attempt)
                data = prune_unknown(extract_json(raw), schema)
                errors = validate(data, schema)
                if not errors:
                    return data
                last_error = "; ".join(errors[:8])
            except RefusalError:
                raise
            except (BackendError, ValueError) as exc:
                last_error = str(exc)

            if self.log:
                usage_note = ""
                if self.last_usage:
                    usage_note = (
                        f" (in {self.last_usage.get('input_tokens')} / "
                        f"out {self.last_usage.get('output_tokens')} tokens)"
                    )
                self.log.warning("  %s: Codex response rejected — %s%s",
                                 label, last_error, usage_note)
            # Keep the exact bytes the parser refused. A rejected response is
            # the only evidence of whether the model malformed the JSON or the
            # request was cut short, and the temporary file is gone by now.
            if raw:
                dump_rejected(label, attempt, raw, self.last_usage)
            # The CLI can lose an otherwise valid turn when its response stream
            # ends at max_output_tokens. Give that exact transport failure one
            # bounded recovery try without increasing normal model attempts.
            if (
                attempt == attempt_limit
                and not output_ceiling_retry_added
                and "max_output_tokens" in last_error.lower()
            ):
                attempt_limit += 1
                output_ceiling_retry_added = True
            # 2026-09-16: the retry used to resend the identical prompt, so a
            # model that malformed the JSON once (measured on deepseek-v4-pro:
            # one docket scored as malformed and no second attempt was made)
            # had no better chance on attempt 2. Carry the rejection back.
            prompt = (
                base_prompt
                + "\n\nYour previous reply was rejected: " + last_error
                + "\nReturn only the JSON object described above, with every required field present."
                + " Keep every free-text value concise."
            )
            attempt += 1

        raise BackendError(
            f"{label}: Codex response failed after {attempt_limit} attempt(s). "
            f"Last error: {last_error}"
        )

    def _invoke(self, prompt: str, schema: dict[str, Any], label: str, attempt: int) -> str:
        _require_model_vision(getattr(self, "_images", None), label)
        with tempfile.TemporaryDirectory(prefix="boyd-codex-") as tmp:
            work = Path(tmp)
            schema_path = work / "output-schema.json"
            output_path = work / "last-message.json"
            # Codex structured output requires every declared property in
            # required, including repair lists that may legitimately be empty.
            # Keep the shared application schema intact for the other backend
            # and retain the existing response validation after this call.
            wire_schema = json.loads(json.dumps(schema))
            def require_declared(node):
                if isinstance(node, dict):
                    if node.get('type') == 'object' and 'properties' in node:
                        node['required'] = list(node['properties'])
                    for child in node.values():
                        require_declared(child)
                elif isinstance(node, list):
                    for child in node:
                        require_declared(child)
            require_declared(wire_schema)
            schema_path.write_text(json.dumps(wire_schema), encoding="utf-8")
            command = [
                self.codex, "exec",
                "--ignore-user-config",
                "--ignore-rules",
                "--ephemeral",
                "--skip-git-repo-check",
                "--sandbox", "read-only",
                "--disable", "shell_tool",
                "--disable", "unified_exec",
                "--disable", "multi_agent",
                "--disable", "image_generation",
                "--disable", "apps",
                "--disable", "plugins",
                "--disable", "computer_use",
                "--disable", "view_image",
                "--model", self.model,
                "--config", f'model_reasoning_effort="{self.effort}"',
                "--config", 'web_search="disabled"',
                "--config", 'approval_policy="never"',
                *[arg for flag in self._provider_flags() for arg in ("--config", flag)],
                "--output-schema", str(schema_path),
                "--output-last-message", str(output_path),
                *[arg for img in getattr(self, "_images", []) for arg in ("--image", str(img))],
                "--json",
                "--color", "never",
                "--cd", str(work),
                "-",
            ]
            try:
                proc = subprocess.run(
                    command,
                    input=prompt,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=self.timeout_s,
                    cwd=work,
                )
            except subprocess.TimeoutExpired as exc:
                raise BackendError(
                    f"{label}: codex CLI timed out after {self.timeout_s}s"
                ) from exc
            except OSError as exc:
                raise BackendError(f"{label}: could not start codex CLI: {exc}") from exc

            events = self._events(proc.stdout)
            failure = next((e for e in events if e.get("type") in ("error", "turn.failed")), None)
            if failure:
                detail = json.dumps(failure.get("error") or failure.get("message") or failure)
                if "refus" in detail.lower() or "declin" in detail.lower():
                    raise RefusalError(f"{label}: model declined the request")
                raise BackendError(f"{label}: codex CLI reported an error: {detail[:400]}")
            tool_event = next((e for e in events if self._is_tool_event(e)), None)
            if tool_event:
                raise BackendError(
                    f"{label}: codex CLI emitted a forbidden tool event: "
                    f"{json.dumps(tool_event)[:400]}"
                )
            if proc.returncode != 0:
                raise BackendError(
                    f"{label}: codex CLI exited {proc.returncode}: "
                    f"{(proc.stderr or '').strip()[:400]}"
                )
            if not output_path.exists():
                raise BackendError(f"{label}: codex CLI produced no final response file")

            completed = next((e for e in reversed(events) if e.get("type") == "turn.completed"), {})
            self.last_usage = dict(completed.get("usage") or {})
            if self.log:
                usage = self.last_usage
                self.log.debug(
                    "  %s attempt %d: %s in / %s out",
                    label, attempt, usage.get("input_tokens"), usage.get("output_tokens"),
                )
            return output_path.read_text(encoding="utf-8")

    @staticmethod
    def _events(stdout: str) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        for line in stdout.splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(event, dict):
                events.append(event)
        return events

    @staticmethod
    def _is_tool_event(event: dict[str, Any]) -> bool:
        event_type = str(event.get("type") or "")
        if event_type.startswith("tool.") or event_type in ("tool_call", "tool_result"):
            return True
        if event_type not in ("item.started", "item.completed"):
            return False
        item = event.get("item") or {}
        # Codex reports local configuration diagnostics (for example a hook
        # timeout clamp) as item.type=error even when the model turn succeeds
        # and writes the schema-validated final response. It is not a tool call.
        # A real failed turn is still caught by turn.failed, nonzero exit, or a
        # missing final-response file above.
        return str(item.get("type") or "") not in ("reasoning", "agent_message", "error")


# ------------------------------------------------------------- claude CLI


class ClaudeCliBackend:
    name = "claude_cli"
    # Images go in as base64 content blocks on a stream-json user message, so a
    # vision call keeps `--tools ""`: nothing is read from disk by the model.
    @property
    def supports_images(self):
        return model_vision_enabled()

    def __init__(self, model: str, timeout_s: int = 1800, log=None, attempts: int = MAX_ATTEMPTS):
        if shutil.which("claude") is None:
            raise BackendError(
                "analysis.backend is 'claude_cli' but the claude CLI is not on PATH."
            )
        if attempts < 1:
            raise BackendError("analysis.claude_cli_attempts must be at least 1")
        self.model = model
        self.timeout_s = timeout_s
        self.log = log
        # Attempts are JSON-repair retries (a malformed response is re-asked
        # with the error). Every real CLI run is counted so the per-run call
        # budget and the manifest can report actual model runs, not requests.
        self.attempts = attempts
        self.cli_runs = 0

    def complete(self, system: str, user: str, schema: dict[str, Any], label: str,
                  images: list[Path] | None = None) -> dict[str, Any]:
        _require_model_vision(images, label)
        full_system = system + JSON_CONTRACT.format(
            schema=json.dumps(schema, indent=2)
        )
        prompt = user
        last_error = ""

        for attempt in range(1, self.attempts + 1):
            self.cli_runs += 1
            raw = self._invoke(full_system, prompt, label, attempt, images)
            try:
                data = extract_json(raw)
            except (BackendError, ValueError) as exc:
                last_error = str(exc)
                if self.log:
                    self.log.warning(
                        "  %s: unparseable response on attempt %d — %s",
                        label, attempt, last_error,
                    )
                    self._dump(label, attempt, raw)
                prompt = self._correction(user, last_error)
                continue

            data = prune_unknown(data, schema)
            errors = validate(data, schema)
            if not errors:
                return data

            last_error = "; ".join(errors[:8])
            if self.log:
                self.log.warning(
                    "  %s: schema mismatch on attempt %d — %s", label, attempt, last_error
                )
            prompt = self._correction(user, last_error)

        raise BackendError(
            f"{label}: response failed schema validation after {self.attempts} "
            f"attempts. Last error: {last_error}"
        )

    @staticmethod
    def _dump(label: str, attempt: int, raw: str) -> None:
        """Keep the rejected response. Diagnosing a malformed reply from a log
        line alone is guesswork, and these only appear on failures."""
        dump_rejected(label, attempt, raw)

    @staticmethod
    def _correction(original: str, error: str) -> str:
        return (
            f"{original}\n\n---\n\nYour previous response was rejected:\n"
            f"  {error}\n\n"
            "Return the corrected JSON object and nothing else. The schema "
            "describes the shape your output must take — do not copy schema "
            "keywords such as \"required\", \"type\", \"properties\" or "
            "\"enum\" into the output itself. Emit data only.\n\n"
            "These four mistakes caused every failure observed so far. Check "
            "for them specifically:\n"
            "  1. Every object you open must be closed. A dropped `}` on one "
            "case invalidates the entire response — count your braces.\n"
            "  2. No `undefined`, `NaN` or `Infinity`. They are JavaScript, not "
            "JSON. Use null, or omit the field.\n"
            "  3. Do not invent fields the schema does not define (no "
            "`*_note`, no commentary keys). Put reasoning in the field that "
            "already exists for it.\n"
            "  4. Inside a string, write an apostrophe as ' — never \\'. The "
            "only valid escapes are \\\" \\\\ \\/ \\b \\f \\n \\r \\t \\uXXXX."
        )

    @staticmethod
    def _image_message(prompt: str, images: list[Path]) -> str:
        """One stream-json user message: the images, then the text."""
        media = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
        content: list[dict[str, Any]] = []
        for path in images:
            kind = media.get(Path(path).suffix.lower())
            if kind is None:
                raise BackendError(f"unsupported image type for the brain: {path}")
            content.append({"type": "image", "source": {
                "type": "base64", "media_type": kind,
                "data": base64.b64encode(Path(path).read_bytes()).decode("ascii")}})
        content.append({"type": "text", "text": prompt})
        return json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"

    def _invoke(self, system: str, prompt: str, label: str, attempt: int,
                images: list[Path] | None = None) -> str:
        _require_model_vision(images, label)
        # The system prompt goes via file and the user prompt via stdin.
        # Neither can be an argv entry: Windows caps a command line at ~32KB
        # and a three-hour docket transcript is well over 100KB.
        with tempfile.NamedTemporaryFile(
            "w", suffix=".txt", delete=False, encoding="utf-8"
        ) as fh:
            fh.write(system)
            system_path = Path(fh.name)

        # With images the prompt is a stream-json message carrying base64
        # image blocks (measured 2026-09-28, CLI 2.1.284: the model describes
        # the frame with tools: []). The reply is then a stream of events and
        # the envelope is the final "result" event.
        io_flags = (["--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]
                    if images else ["--output-format", "json"])
        stdin = self._image_message(prompt, images) if images else prompt
        try:
            # ISOLATED (2026-09-28). Run from an empty folder with no settings
            # files, no tools and no MCP servers. Measured: from the repo folder
            # the brain's context also carried the working-directory
            # environment block (and CLAUDE.md auto-discovery applies there);
            # isolated it reports nothing but this system prompt. `--bare` is
            # not usable - it refuses the subscription (OAuth) login.
            proc = subprocess.run(
                [
                    "claude", "-p",
                    *io_flags,
                    "--model", self.model,
                    "--system-prompt-file", str(system_path),
                    "--setting-sources", "",
                    "--tools", "",
                    "--strict-mcp-config",
                    "--no-session-persistence",
                ],
                input=stdin,
                cwd=_neutral_dir(),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=self.timeout_s,
            )
        except subprocess.TimeoutExpired as exc:
            raise BackendError(
                f"{label}: claude CLI timed out after {self.timeout_s}s"
            ) from exc
        finally:
            system_path.unlink(missing_ok=True)

        if proc.returncode != 0:
            diagnostic = (proc.stderr or "") + "\n" + (proc.stdout or "")
            try:
                failed = json.loads(proc.stdout)
            except (ValueError, TypeError):
                failed = None
            if isinstance(failed, dict) and failed.get("stop_reason") == "refusal":
                raise RefusalError(f"{label}: model declined the request")
            if usage_exhausted(diagnostic):
                raise UsageLimitError(f"{label}: Claude subscription usage exhausted")
            raise BackendError(
                f"{label}: claude CLI exited {proc.returncode}: "
                f"{(proc.stderr or proc.stdout or '').strip()[:400]}"
            )

        try:
            if images:
                events = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
                envelope = next(e for e in reversed(events)
                                if isinstance(e, dict) and e.get("type") == "result")
            else:
                envelope = json.loads(proc.stdout)
        except (json.JSONDecodeError, StopIteration) as exc:
            raise BackendError(
                f"{label}: CLI did not return a JSON envelope: {proc.stdout[:300]!r}"
            ) from exc

        if envelope.get("stop_reason") == "refusal":
            raise RefusalError(f"{label}: model declined the request")
        if envelope.get("is_error"):
            message = str(envelope.get("result") or envelope.get("error") or "")
            if usage_exhausted(message):
                raise UsageLimitError(f"{label}: Claude subscription usage exhausted")
            raise BackendError(f"{label}: CLI reported an error: {message}")

        self.last_usage = dict(envelope.get("usage") or {})

        if self.log:
            usage = envelope.get("usage") or {}
            self.log.debug(
                "  %s attempt %d: %s in / %s out, %.1fs",
                label, attempt,
                usage.get("input_tokens"), usage.get("output_tokens"),
                (envelope.get("duration_api_ms") or 0) / 1000,
            )

        return envelope.get("result") or ""


# ------------------------------------------------------------------- SDK


class ApiCapError(BackendError):
    """The per-case Anthropic API spend cap is reached. Never falls back to the
    Max-plan CLI: the run stops and Nathan decides."""


SPEND_LEDGER = Path(__file__).resolve().parents[2] / "state" / "api_spend.json"
_LEDGER_LOCK = threading.Lock()
_CASE: list[str] = [""]

# $ per million tokens; the config copy (analysis.api_prices) overrides these.
DEFAULT_PRICES = {
    "claude-opus-5-5": {"input": 4.00, "output": 20.00, "cache_write": 5.00, "cache_read": 0.20},
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00, "cache_write": 2.50, "cache_read": 0.20},
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_write": 0.125, "cache_read": 0.01},
}
# Models the server-side refusal fallback beta accepts.
_FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-1"}


def set_case(key: str) -> None:
    """Scope following SDK calls (and their cap) to one case key."""
    _CASE[0] = str(key or "")


@contextmanager
def case_scope(key: str):
    """Scope SDK calls to one case for the block, then restore the previous scope (docket-level
    calls afterwards fall back to the shared unscoped bucket, never the last case)."""
    prev = _CASE[0]
    set_case(key)
    try:
        yield
    finally:
        _CASE[0] = prev


def spend_key() -> str:
    return _CASE[0] or "unscoped:" + time.strftime("%Y-%m-%d")


def usage_usd(usage: dict[str, Any], model: str, prices: dict[str, Any] | None = None) -> float:
    table = prices or DEFAULT_PRICES
    # An unknown model is priced as the dearest known one, so the cap errs safe.
    p = table.get(model) or table.get("claude-opus-5-5") or DEFAULT_PRICES["claude-opus-5-5"]
    return (usage.get("input", 0) * p["input"] + usage.get("output", 0) * p["output"]
            + usage.get("cache_write", 0) * p["cache_write"]
            + usage.get("cache_read", 0) * p["cache_read"]) / 1e6


def _read_ledger(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError,ValueError) as exc:
        raise ApiCapError('Per-case accounting is unreadable; inspect before paid use') from exc
    if not isinstance(data,dict) or any(not isinstance(row,dict) or not isinstance(row.get('usd'),(int,float)) or not math.isfinite(row['usd']) or row['usd']<0 for row in data.values()):
        raise ApiCapError('Per-case accounting is malformed; inspect before paid use')
    return data


def ledger_total(key: str, path: Path | None = None) -> float:
    return float((_read_ledger(path or SPEND_LEDGER).get(key) or {}).get("usd", 0.0))


def ledger_add(key: str, usd: float, path: Path | None = None) -> float:
    path = path or SPEND_LEDGER
    with _LEDGER_LOCK:
        data = _read_ledger(path)
        row = data.get(key) or {"usd": 0.0, "calls": 0}
        row["usd"] = round(float(row["usd"]) + usd, 6)
        row["calls"] = int(row["calls"]) + 1
        data[key] = row
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, path)
        return row["usd"]


class SdkBackend:
    name = "sdk"
    supports_images = False

    def __init__(self, model: str, effort: str, max_tokens: int, log=None, *,
                 prices: dict[str, Any] | None = None, cap_usd: float = 0.0,
                 cap_unscoped_usd: float = 0.0, ledger: Path | None = None,
                 cache_user_min_chars: int = 40000, client: Any = None):
        # Client construction waits until shared accounting accepts capacity.
        # Actual transport waits until the reservation is durable.
        self.client = client
        from .shared_budget import SharedBudget
        self.shared_budget = SharedBudget('ttt')
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens
        self.log = log
        self.prices = prices or DEFAULT_PRICES
        self.cap_usd = float(cap_usd or 0)
        self.cap_unscoped_usd = float(cap_unscoped_usd or 0)
        self.ledger = Path(ledger) if ledger else SPEND_LEDGER
        self.cache_user_min_chars = int(cache_user_min_chars)
        self.last_usage: dict[str, Any] = {}
        self.cli_runs = 0
        self.force_unscoped = False   # bulk readers (banger finder) never bill a case

    def capnum(self, key: str) -> float:
        return self.cap_unscoped_usd if key.startswith("unscoped:") else self.cap_usd

    def _check_cap(self, label: str) -> str:
        key = spend_key() if not self.force_unscoped else "unscoped:" + time.strftime("%Y-%m-%d")
        cap = self.capnum(key)
        spent = ledger_total(key, self.ledger)
        if cap and spent >= cap:
            raise ApiCapError(
                f"API cap reached for {key}: ${spent:.2f} of ${cap:.0f} - ask Nathan "
                f"(blocked {label}; raise analysis.api_cap_usd_per_case only on his OK)")
        return key

    def complete(self, system: str, user: str, schema: dict[str, Any], label: str) -> dict[str, Any]:
        key = self._check_cap(label)
        user_block: dict[str, Any] = {"type": "text", "text": user}
        kwargs: dict[str, Any] = dict(
            model=self.model,
            max_tokens=self.max_tokens,
            system=[{"type": "text", "text": system}],
            messages=[{"role": "user", "content": [user_block]}],
            service_tier="standard_only",inference_geo="global",
            output_config={
                "effort": self.effort,
                "format": {"type": "json_schema", "schema": schema},
            },
        )
        def prepare_once():
            if os.environ.get('ANTHROPIC_BASE_URL'):
                raise BackendError('Shared budget permits the existing first-party Anthropic route only')
            if self.client is None:
                import anthropic
                self.client=anthropic.Anthropic(max_retries=0,timeout=600)
            elif type(self.client).__module__.split('.')[0]=='anthropic':
                if str(self.client.base_url).rstrip('/')!='https://api.anthropic.com':
                    raise BackendError('Unexpected Anthropic destination')
                self.client=self.client.with_options(max_retries=0,timeout=600)
            # Reject unsupported installed-SDK arguments while provably unsent.
            import inspect
            inspect.signature(self.client.messages.stream).bind(**kwargs)
        def request_once():
            self.cli_runs += 1
            return self._stream(self.client.messages,kwargs)
        message=self.shared_budget.execute(self.model,self.max_tokens,label,kwargs,request_once,prepare=prepare_once)

        _log_api_usage(self.model, label, message)
        u = message.usage
        usage = {"input": getattr(u, "input_tokens", 0) or 0,
                 "output": getattr(u, "output_tokens", 0) or 0,
                 "cache_write": getattr(u, "cache_creation_input_tokens", 0) or 0,
                 "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0}
        served = getattr(message, "model", None)
        # The shared standard-route accounting owns the billed tier (including
        # Haiku's whole-request >100k tier); local custom prices cannot lower it.
        usd = float(self.shared_budget.last_receipt['actual_usd'])
        total = ledger_add(key, usd, self.ledger)
        self.last_usage = {**usage, "input_tokens": usage["input"], "output_tokens": usage["output"],
                           "usd": round(usd, 6), "case": key, "case_total_usd": total,
                           "model": self.model,"shared_budget":dict(self.shared_budget.last_receipt)}
        if self.log:
            self.log.debug("  %s: $%.4f (case %s total $%.2f)", label, usd, key, total)
        if message.stop_reason == "refusal":
            category = getattr(getattr(message, "stop_details", None), "category", None)
            raise RefusalError(f"{label}: model declined the request (category={category})")
        if message.stop_reason == "max_tokens":
            raise BackendError(
                f"{label}: hit max_tokens ({self.max_tokens}); response is truncated. "
                "Raise analysis.max_tokens."
            )

        text = next((b.text for b in message.content if b.type == "text"), None)
        if not text:
            raise BackendError(f"{label}: no text block in response")
        return json.loads(text)

    @staticmethod
    def _stream(namespace: Any, kwargs: dict[str, Any]) -> Any:
        with namespace.stream(**kwargs) as stream:
            return stream.get_final_message()


def sdk_from_config(cfg, model: str, effort: str | None = None, log=None) -> "SdkBackend":
    return SdkBackend(
        model=model,
        effort=effort or cfg.get("analysis.effort", "high"),
        max_tokens=cfg.get("analysis.max_tokens", 32000),
        log=log,
        prices=cfg.get("analysis.api_prices") or None,
        cap_usd=cfg.get("analysis.api_cap_usd_per_case", 15),
        cap_unscoped_usd=cfg.get("analysis.api_cap_usd_per_day_unscoped", 25),
        cache_user_min_chars=cfg.get("analysis.cache_user_min_chars", 40000),
    )


API_USAGE_LOG = Path(__file__).resolve().parents[2] / "logs" / "api_usage.jsonl"


def _log_api_usage(model: str, label: str, message: Any) -> None:
    """One line per API call so the real cost of a run can be measured from
    evidence (tools/api_cost.py), not guessed. Never fails the call."""
    try:
        u = message.usage
        row = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "model": model, "label": label,
               "input": getattr(u, "input_tokens", 0) or 0,
               "output": getattr(u, "output_tokens", 0) or 0,
               "cache_write": getattr(u, "cache_creation_input_tokens", 0) or 0,
               "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0}
        API_USAGE_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(API_USAGE_LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
    except Exception:
        pass


def build_backend(cfg, log=None) -> Backend:
    kind = cfg.get("analysis.backend", "codex_cli")
    model = cfg.require("analysis.model")

    if kind == "codex_cli":
        return CodexCliBackend(
            model=model,
            effort=cfg.get("analysis.effort", "medium"),
            timeout_s=cfg.get("analysis.cli_timeout_s", 1800),
            attempts=cfg.get("analysis.cli_attempts", 1),
            log=log,
            provider=cfg.get("analysis.provider"),
        )
    if kind == "claude_cli":
        primary = ClaudeCliBackend(
            model=model, timeout_s=cfg.get("analysis.cli_timeout_s", 1800), log=log,
            attempts=int(cfg.get("analysis.claude_cli_attempts", MAX_ATTEMPTS)),
        )
        if cfg.get("analysis.fallback.enabled", False):
            # Deliberately exclude analysis.provider: this uses ChatGPT login,
            # never the old separately billed DeepSeek API configuration.
            fallback = CodexCliBackend(
                model=cfg.require("analysis.fallback.model"),
                effort=cfg.get("analysis.fallback.effort", "high"),
                timeout_s=cfg.get("analysis.cli_timeout_s", 1800),
                attempts=1, log=log, provider=None)
            return UsageFallbackBackend(primary, fallback,
                Path(__file__).resolve().parents[2] / "work" / "opus_usage_limit.json",
                cfg.get("analysis.fallback.cooldown_s", 1800))
        return primary
    if kind == "sdk":
        return sdk_from_config(cfg, model, log=log)
    raise BackendError(
        f"unknown analysis.backend: {kind!r} (expected codex_cli, claude_cli or sdk)"
    )


def backend_str(backend, name: str) -> str | None:
    """`backend.<name>` when it is a real non-empty string, else None.

    Manifests are JSON: an attribute that is not a string (a test double, a
    model object) must fall back to the configured value instead of breaking
    json.dumps (2026-10-07, "Mock in manifest")."""
    v = getattr(backend, name, None)
    return v if isinstance(v, str) and v else None


def routing(cfg, backend=None) -> dict[str, Any]:
    """The effective production route, for manifests and receipts.

    Which profile is live, which backend/model the plan/edit/caption stages
    actually call, whether that brain can view images, and which judge the
    watch-back uses. Recorded next to every artifact so a later reader can tell
    DeepSeek mode from Opus mode without reading the config that was live then
    (2026-10-07: "makes routing visible").
    """
    provider = cfg.get("analysis.provider") or {}
    fallback = cfg.get("analysis.fallback") or {}
    fallback_model = str(fallback.get("model") or "") if fallback.get("enabled") else ""
    supports = getattr(backend, "supports_images", None)
    supports = supports if isinstance(supports, bool) else None
    main_model = str(backend_str(backend, "model") or cfg.get("analysis.model") or "")
    watch_backend = str(cfg.get("analysis.watch_backend", "codex_cli"))
    backend_name = str(backend_str(backend, "name") or cfg.get("analysis.backend", "codex_cli"))
    return {
        "profile": str(cfg.get("analysis.active_profile") or "flat"),
        "backend": backend_name,
        "model": main_model,
        # analysis.provider is inert unless the CLI backend uses it.
        "provider": (str(provider.get("name") or "")
                     if backend_name == "codex_cli" and isinstance(provider, dict) else ""),
        "supports_images": supports,
        "watch_backend": watch_backend,
        # `main` is not a model name: the watch reuses the brain above.
        "watch_model": main_model if watch_backend == "main"
        else str(cfg.get("analysis.watch_model") or cfg.get("analysis.model") or ""),
        "fallback_model": fallback_model,
    }

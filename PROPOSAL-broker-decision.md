# P2 — Approval-Broker Decision: Design Proposal (no code changes)

**Date:** 2026-11-27 · **Branch:** `arena/d206dfe7-macubuntu` (at `c3c6ec6` = merged master) · **Status:** proposal awaiting explicit approval — nothing implemented.

---

## 1. Current state (observed facts, with locations)

| Component | Location | State today |
|---|---|---|
| Central dispatch gate | `features/celina/celina_pkg/tools.py:5460-5481` | Fail-closed: only **T1 ∩ READ_ONLY ∩ non-approval-map** dispatch → **32/106**. All Tier-2 (42) + mutating Tier-1 (32) return *"Denied: this tool requires a trusted approval broker, which is not available."* |
| Fast intents | `tools.py:5615` `_trusted_fast_intent_dispatch_available()` | Hard-returns `False`; only unit-conversion/calculator remain. Docstring `tools.py:1-5` states direct paths "have not been fully migrated or isolated". |
| ApprovalBroker state machine | `approval_broker.py` (`create_request` → `accept_ui_response` → `execute` with one-use grant) | Implemented; unit-tested (16 tests pass here). **No production caller.** |
| Wire helpers | `approval_transport.py` | Docstring: *"NOT an authenticated transport by themselves… not connected to production."* |
| Host coordinator | `broker_host.py` (`BrokerHost.request_and_execute`, `create_ui_socketpair`) | Docstring: *"so a **future** isolated launcher can wire sensitive actuators…"*. Sole `ApprovalBroker()` instantiation in repo. **No production caller.** |
| In-process confirmation bridge | `approval.py:426` `ApprovalEngine` + `verify_and_consume(token, tool, args)` call sites in `tools.py` (run_shell_command, write_file, edit_file, …) | Implemented; fails closed without an interactive callback; **unreachable from model-initiated dispatch** because the gate denies before handlers run. |
| Existing test posture | 91 `xfail(strict)` markers; ~20 test files assert `Denied`/`Blocked` (e.g. `test_gate47_tool_dispatch_guard.py`) | CI encodes "denial is correct" as the expected behavior. |
| Protected manifest | `selfimprove/protected_hashes.json` — 6 entries incl. `approval.py` (`e029e14e…`) | Any `approval.py` edit invalidates its hash → GATE47 §6.2 explicitly requests authorization for that single re-pin. |
| Documented intent | `GATE47_APPROVAL_SECURITY_DESIGN.md` | Marked *"proposed, not yet approved"*; §6 lists the three outstanding decisions (below). |

**Doc-vs-code gaps found during the assessment (would be fixed by Option B):**

1. `README.md:54` — "High-risk actions … **require fresh confirmation**" — via model-initiated dispatch they are **denied**, not confirmed; the confirmation flow exists but the gate never reaches it.
2. `LIMITATIONS.md:58` — `autonomous_gui_task` status "**Experimental (Approval-Gated)**" — it is in the gate's deny set (`tools.py:5474`), i.e. **disabled** today; "approval-gated" implies it can currently be approved.
3. `features/celina/README.md:36` — "**approval-gated** `trigger_iot_webhook`" — Tier-2, denied by the gate today.
4. No doc states the headline number: **32 of 106 tools dispatch**; broker stack is unit-tested but unwired.

---

## 2. What the existing design document requires

From `GATE47_APPROVAL_SECURITY_DESIGN.md` (§1, §3, §5, §6):

- A sensitive action must not execute unless a **trusted, separately protected broker/executor** displays the canonical request, receives the human approval, and atomically consumes a one-use grant for exactly those arguments.
- **"A check that returns a boolean to an untrusted caller which then invokes an actuator is *not* this boundary."** Same-process code (island UI + router + executor) cannot guarantee unforgeable approvals against compromised in-process code.
- **"The current repository does not establish this deployment boundary. If it cannot be built and independently verified on the target host, affected sensitive actions must remain disabled/fail closed."**
- §6 outstanding decisions: **(1)** approve the separately-protected broker/executor + isolated-worker design; **(2)** authorize re-pinning *only* `approval.py`'s hash if that file changes; **(3)** accept that without real host isolation/trusted display the implementation stays **marked incomplete**, never described as a finished boundary.

---

## 3. Options

### Option A — Wire the broker now (in-process)

Construct `BrokerHost` + socketpair at island/router startup; replace the gate's deny branch with `broker.request_and_execute(...)` for Tier-2/mutating tools; island renders the approval card over the private channel.

- **Delivers:** restores a confirmation UX for the 74 gated tools; single chokepoint; makes README's "fresh confirmation" wording true; big test flip (≈91 strict xfails + gate47 dispatch-guard tests) to un-xfail/rewrite.
- **Does not deliver:** the §1 boundary — same-process wiring is explicitly *not* that; must be labeled *"incomplete / defence-in-depth"* per §6.3. The three bypass classes (§5 below) remain unless separately closed.
- **Touch surface:** `tools.py` (unprotected) + island wiring; **only** if `approval.py` itself changes does §6.2's protected-hash authorization trigger.
- **Risk:** creates the appearance of a working trusted-approval boundary where the design doc says none exists in-process; a security-policy change (denial → prompt-then-allow) that standing rules require explicit approval for.

### Option B — Re-scope docs to the fail-closed reality (no code)

Fix the four doc gaps above; add a "Dispatch status" paragraph; enumerate the user-initiated direct paths as documented intent paths.

- **Delivers:** full honesty alignment with code + design doc §1 ("must remain fail closed"); zero code/security risk; no protected files; no test churn.
- **Does not deliver:** any UX change — the 74 tools stay denied (as they already are).

### Option C — B now, A gated on §6 (recommended)

Execute B immediately. Keep A as the follow-up that may only start after §6.1 (boundary/deployment scope approved), §6.2 (hash re-pin authorization *if* `approval.py` changes), §6.3 (host-verification plan) are decided. P3 bypass proposals ride along under either path.

### Comparison

| | A (wire now) | B (docs only) | C (B then gated A) |
|---|---|---|---|
| Honesty vs. code | needs "incomplete" label | ✅ immediately | ✅ immediately |
| Security value | UX layer only; **not** the §1 boundary | none (status quo) | none now; correct sequencing later |
| Test churn | ≈91 xfail flips + guard-test rewrites | zero | zero now |
| Protected files | possibly `approval.py` (§6.2) | none | none now |
| Standing rules | needs explicit security-policy approval | needs approval for doc edits | same |
| Docs-vs-code gaps (4 above) | fixed only if docs also edited | ✅ fixed | ✅ fixed |

**Recommendation: C** — B's wording drafts (§4) are ready to apply as one small batch; A stays blocked on the §6 decisions, which are deployment-scope questions this sandbox cannot answer.

---

## 4. Option B — exact wording drafts (for your review before any edit)

**`README.md:54`** replace:
> High-risk actions (shell, destructive files, messaging, webhooks, MCP, raw coordinates, terminal/password typing, skill promotion, Android/AirPlay mirroring) are **denied by default** in model-initiated dispatch: `execute_tool` fails closed with *"requires a trusted approval broker, which is not available"* until the Gate 4.7 broker is deployed (`GATE47_APPROVAL_SECURITY_DESIGN.md`). The argument-bound confirmation flow (`ApprovalEngine` / `verify_and_consume`) exists and is unit-tested, but the central dispatcher does not reach it today.

**`LIMITATIONS.md:58`** status cell → **Disabled (fail-closed)**; caveat append:
> Denied by `execute_tool` pending the Gate 4.7 broker; the mission-approval + per-action re-confirmation flow exists in code but is not reachable from model-initiated dispatch today.

**`features/celina/README.md:36`** replace "approval-gated `trigger_iot_webhook`" with:
> `trigger_iot_webhook` (Tier-2 — currently denied by the central dispatcher pending the Gate 4.7 broker; host/port/method allowlisting in `iot-allowlist.json` still applies when reached via an approved path)

**New "Dispatch status" paragraph** (README security section, and a short form in `features/celina/README.md`):
> **Current dispatch status (Gate 4.7):** of the 106 declared tools, **32** (Tier-1 ∩ read-only) dispatch through `execute_tool`; the remaining **74** (all Tier-2 + mutating Tier-1) fail closed with a denial message. The approval-broker stack (`approval_broker.py`, `approval_transport.py`, `broker_host.py`) is implemented and unit-tested but **not connected to production**. A small set of handlers is reachable only through **user-initiated** paths — Dynamic Island buttons (media, notifications, OCR) and typed chat shortcuts (skill save/heal, `remember k=v`) — where the human, not the model, is the direct actor; these are documented intent paths, not a model-facing approval bypass. Model-initiated dispatch has no allow-side around the gate.

---

## 5. P3 bypass inventory (proposals only — no changes without approval)

| # | Path | Who triggers | Proposed treatment |
|---|---|---|---|
| 1 | `gear0_media_execute` ignores its `dry_run` argument (`gear0_media.py:142-159`; runs `pactl`/`amixer` even for `simulate:` prompts) | user prompt (but **violates dry-run expectation**) | **Code fix (small):** honor `dry_run` → return *"Would adjust volume ±5%"* without subprocess; add static test. Correctness bug, not an approval bypass. |
| 2 | Island direct calls: `control_media`, `send_notification`, `live_text_ocr` (`island_ui.py:1296/:1412/:789`) | human click | **Document** as user-initiated intent paths (Option B wording above). Optional later: route through `execute_tool` with an explicit user-intent marker — only if you want one chokepoint for everything. |
| 3 | Router typed shortcuts: `save_last_actions_as_skill`, `heal_skill_from_last_trace`, `remember k=v`, recorder stop (`router.py:2839-3033`) | human typing | Same documentation treatment. Note: these bypass `execute_tool` but are not model-initiated. |
| 4 | `everyday_agents` GUI tools / fast intents | model | Already fail-closed (65 strict xfails). No change. |

---

## 6. Decision requested

1. **Adopt Option C?** (apply the four Option-B wording edits now as an uncommitted batch; A stays gated on GATE47 §6.)
2. **Include the `gear0_media` dry-run fix** (P3 #1) in the same batch, or leave it purely as a proposal?
3. If later pursuing **A**: confirm whether you authorize (a) §6.1 boundary scope, (b) §6.2 single-hash re-pin of `approval.py` *if* needed, (c) the "incomplete" labeling until host verification exists.

Nothing in this document has been implemented; no files outside this proposal were created or modified.

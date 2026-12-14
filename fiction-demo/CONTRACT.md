# Demo implementation contract

Python 3.9+, standard library only. Root: fiction-demo. Package: fiction_demo. CLI: `python3 -m fiction_demo` from this directory. This is software, not a Skill. No web app or external publication.

Public engine API (`fiction_demo.engine`):
- `WorkflowError` for expected errors.
- `create_run(run: Path, brief: dict, provider='manual', model='manual', max_calls=24, max_tokens=200000, max_output_tokens=6000) -> dict`
- `status(run: Path) -> dict`
- `advance(run: Path) -> dict`: manual prepares pending request; API executes the next task; approvals are never automatic. One task per call.
- `submit(run: Path, response_file: Path, request_id: str) -> dict`: validate and accept a JSON object matching pending request, manual mode only.
- `approve(run: Path, stage: str, version: str, note='') -> dict`: requires exact current version and corresponding design/sample/final review state.
- `revise(run: Path, stage: str, feedback: str) -> dict`: accepts design/sample/final. Explicit design/sample revisions are also allowed between drafting tasks or after cancelling a blocked request, so a detected design deviation can be escalated; never while a request is pending. Final revision only at final review or complete. Design/sample invalidate dependent active artifacts/approvals, retain historical files. Final queues final_edit with feedback and current full text.
- `retry(run: Path) -> dict`: explicitly retry a failed/uncertain API request, charges a new call/reservation, no automatic retry.
- `cancel(run: Path) -> dict`: archive pending task without accepting output; no budget refund. Revert to task-ready state. Used to recover from a stuck/manual request; active prior artifact retained.

Brief: question (nonempty), genre, audience, experience, constraints (list[str]), target_chars (1000..20000), scene_count (2..8). Defaults filled by create_run.
State: schema_version=1, phase, provider, model, brief, active(dict stage -> version), approvals(dict stage -> version), pending (null or request object), budget (max_calls,max_tokens,max_output_tokens,calls,reserved_tokens,reported_tokens), scene_cursor, revision_counts, audit list. Phase values: design_ready, awaiting_design_review, sample_ready, awaiting_sample_review, drafting, review_ready, final_edit_ready, awaiting_final_review, complete. pending does not change phase.
Requests: request_id, task (design|sample|scene|review|final_edit), target (design|sample|scene_01...|review|final), attempt, status (prepared|inflight|failed), prompt, response_schema, estimated_input_tokens, reservation. At disk requests/<request_id>.json and .md. Stable IDs bound to run by pending; reject stale IDs.
Artifacts: artifacts/<target>-vNNN.json and .md, version is `<target>-vNNN`, active references exact version. Raw responses kept in responses. Immutable artifact files, no overwrite. Novel collected from scene prose to novel.md after all scenes. Review is advisory, not a human stamp. Final artifact contains prose, review, checks, applied_changes and warnings. Export final via CLI; never publishes.
Schemas (required fields; validate nonempty strings/lists and cross-references):
- design: candidates[2..3]{id,premise,difference,choice,cost,ending}; selected_id; selection_reason; title; premise; hook; characters[2..8]{name,wants,blind_spot,speech}; outline[scene_count]{id,scene,gag,she_does,they_read,turn}; engine; ending; sample_scene_id. Outline IDs `S1`, `S2`, ...; selected_id and sample_scene_id must exist. hook must be the verbatim opening paragraph (<=80 Han characters as guidance, not enforced) that states an absurd premise as a household fact; ending is a verbatim joke or cold line, not a theme summary. `engine` describes how the cast's misreading builds, escalates and bursts; it must not be a documentary/contract/legal-countermeasure mechanism. No separate voice field: narration style comes from the hook, the approved sample, and the knowledge snapshot.
- sample: scene_id (equals design.sample_scene_id), prose, notes (list[str]).
- scene: scene_id (equals requested outline ID), prose, new_facts (list[str]), knowledge_updates (list[str]), open_threads (list[str]), design_deviation (string, empty if none). Nonempty design_deviation must reject acceptance and expose explicit need for human design revision; never advance cursor silently.
- review: issues(list[{severity:major|minor, location, evidence, suggestion}]), strengths(list[str]), summary.
- final_edit: prose, changes(list[str]), unresolved(list[str]). Do not silently change approved design. This is an explicit user-authorized revision, ends at optional final review.

All new requests reserve estimated prompt tokens + configured output cap. Conservative local estimate, not provider billing. Actual API usage separately recorded; missing usage is null, not zero. No refunds on failures; revisions max 3 per stage; file lock + atomic state writes. Pending output not accepted without validation. No automatic gate pass in manual, API or tests except explicit approve function calls.

CLI: init --run PATH --question TEXT [--provider manual|api] [--model NAME] [--target-chars N] [--scenes N] [--max-calls N] [--max-tokens N] [--max-output-tokens N] [--genre TEXT] [--audience TEXT] [--experience TEXT] [--constraint TEXT repeated]; status --run; advance --run; submit --run --response PATH --request-id ID; approve --run --stage design|sample|final --version VERSION [--note TEXT]; revise --run --stage ... --feedback TEXT; retry --run; cancel --run; export --run --output PATH. CLI errors nonzero and no traceback for expected errors.

Environment for API: FICTION_API_BASE (HTTPS base ending /v1, HTTP allowed localhost only), FICTION_API_KEY, FICTION_MODEL fallback at init. OpenAI-compatible chat/completions. No silent test/stub fallback; no credential persistence. Fixture walkthrough is explicitly simulated, separate from real model generation.

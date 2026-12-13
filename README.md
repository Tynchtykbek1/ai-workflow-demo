# AI workflow engine — small learning demo

A tiny, **really working** workflow engine in Python. It is a learning demo,
not the exam project. The example domain is the knowledge cards of
[info_rag_bot](https://github.com/Tynchtykbek1/info_rag_bot) (Telegram bot for
Messina students). All card data here is **synthetic** (not real facts).

## Run it (Python 3.10+, one dependency)

```bash
pip install -r requirements.txt

python run.py --reset workflows/card_update.yaml --flaky-ai 1   # success (AI fails once, retry fixes it)
python run.py workflows/card_update.yaml                        # page did not change -> ends early
python run.py --reset workflows/card_update.yaml --set bot=down # failure -> Saga rollback to v1
python run.py --reset workflows/card_update.yaml --set notify_channel=broken  # failure ignored (continue)
python run.py --reset workflows/card_update.yaml --set source_page=data/sources/ersu_scholarship_bad_link.txt
python run.py workflows/answer.yaml --set "question=When is the ERSU scholarship deadline?"
python run.py workflows/answer.yaml --set "question=Where can I buy a bike?"   # bot refuses
python run.py --list-steps                                      # all plugins
python watch.py                                                 # trigger: check all sites in sources.yaml once
python watch.py --every 60                                      # ... every 60 minutes (Ctrl+C to stop)
python -m unittest -v                                           # 18 tests
```

Every run prints its log and saves it to `state/runs/*.json`.
The current cards are in `state/cards.json`.

## Real Gemini (optional)

By default the AI is a **stub** (заглушка): fixed rules, no network, no key.
To use real Gemini, set the key in your environment (never in code or Git):

```powershell
$env:GEMINI_API_KEY = "..."        # optional: $env:GEMINI_MODEL = "gemini-2.5-flash"
python run.py --reset workflows/card_update.yaml
```

## Automatic updates from official sites (триггер)

`watch.py` is the **trigger** (триггер). It reads `sources.yaml` (which page
feeds which card) and runs `card_update.yaml` for every source. A page can be
a local file or a real `https://` URL. For a URL the source plugin:

- checks `robots.txt` first and refuses if the site does not allow it;
- uses a short timeout; a slow or down site is a temporary error, so the
  `detect` step retries 3 times;
- turns HTML into plain text (drops menus, scripts) and compares its hash.

One failing site does not stop the others. Telegram (group chat, info channel)
is **not** automated: those cards are updated by hand for now.

Known limits: a page with changing parts (date, counters) will look "changed"
every time; the stub AI writes poor drafts from real pages (use Gemini); the
moderator is still simulated, so for real sites a human must approve.

## Folders

| Folder | What | Knows the domain? |
|---|---|---|
| `engine/` | The generic engine: YAML loader + validator, runner, retry, Saga, run log | **No** |
| `plugins/` | Step plugins (плагины шагов): `ai.draft_update`, `checks.links`, `cards.publish`, ... | Yes |
| `knowledge/` | Domain code: card store, AI client (stub / Gemini), text helpers | Yes |
| `workflows/` | Workflows in YAML. Change the process here, not in Python | Yes |
| `run.py` | Command line: builds services, runs a workflow | Glue |
| `watch.py`, `sources.yaml` | Trigger: check all official pages, once or every N minutes | Glue |

## Key ideas (what to explain at the exam)

1. **Workflow as data** (workflow как данные). The process is in YAML. To change
   the order of steps or a retry policy, edit YAML, not Python.
   `card_update.yaml` and `answer.yaml` run on the same engine without code changes.
2. **Plugins / registry** (реестр плагинов). A step says `uses: cards.publish`.
   The registry maps the name to a Python function. New step = new plugin,
   the engine does not change (Open/Closed principle).
3. **Validation before run** (проверка до запуска). Unknown plugin, duplicate id,
   reference to a later step → error before any step runs.
4. **Data between steps**: `${inputs.x}` and `${steps.draft.version}`.
   `when:` skips a step. `end_if:` finishes the run early.
5. **Retry with backoff** (повтор с задержкой). Only for `TransientError`
   (timeout, 503). A `StepError` (bad data, rejected) is never retried.
6. **Failure policy** (политика отказа): `on_failure: compensate` (default) or
   `continue` (for steps that are not important, like notify).
7. **Saga compensation** (компенсация). Steps with side effects have an undo
   function. When a step fails for good, the engine runs the undo functions of
   finished steps in **reverse order**. Example: bot reload fails → restore old
   index → unpublish v2 (v1 active again) → delete draft v2.
   If an undo also fails, the run ends as `failed_needs_manual_fix`.
8. **AI only proposes**. AI writes a draft or picks a card id. Checks and a
   (simulated) moderator decide. AI cannot invent a card id.
9. **Run log** (журнал запуска): every event with time; answers "what happened?".

## Flow of `card_update.yaml`

```
detect ─(no change)→ end
  │ changed
draft (AI, retry 3) → check_dates → check_links → check_duplicates → approve
  → publish (v2 active, v1 stale) → reindex → bot_reload (retry 3) → notify (continue)
any failure ⇒ undo in reverse: bot_reload ← reindex ← publish ← draft
```

## Not in this demo (on purpose)

No database, Docker, CI, REST API, users/RBAC, parallel steps, choreography or
MCP. The steps run one by one in one process. These are ideas for the real
project.

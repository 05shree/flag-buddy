# Flag Buddy 🤖🚩

**Your terminal assistant for Flagsmith A/B tests.** It sets them up, explains the results, cleans up afterwards, and catches the silent mistakes that waste your time.

Built for the [Flagsmith Experimentation Hackathon](https://www.wemakedevs.org/hackathons/flagsmith):
- **Track 02: AI Agents and Feature Flags**: an AI agent that sets up, reads and cleans up Flagsmith experiments, with a human approving every step.
- **Track 03: Build on Open Source Flagsmith**: built and tested entirely on self-hosted open-source Flagsmith (Docker Compose), and it works against any Flagsmith instance.

```
flagbuddy doctor       🩺  find hidden Flagsmith problems in your code and setup
flagbuddy experiment   🧪  add an A/B test to your code and start it in Flagsmith
flagbuddy results      📊  explain who is winning, in plain English
flagbuddy cleanup      🧹  keep the winner, remove the test code, then delete the flag safely
```

Every change is shown as a diff first and only happens after you type **`y`**.

---

## The problem

I ran my first Flagsmith A/B test by hand. It took two evenings, and I hit **five silent traps**. None of them gave a clear error:

| # | What happened | What I saw |
|---|---|---|
| 1 | Flag name typo (`button_colour` vs `button_color`) | The app crashed: `Feature does not exist` |
| 2 | `EventProcessorConfig(max_buffer_items=1)` | Exposures were dropped and click rate showed **0%** |
| 3 | Events enabled but never flushed before the script exited | The last events were lost |
| 4 | After **ending** an experiment, a system segment override (`experiment-N-rollout`) stays behind | I changed the flag to the winner, **users still got the old value**, and the override **is not shown in the dashboard** |
| 5 | Removing flag code in the wrong order | Deleting a flag that code still reads crashes the app |

Flagsmith's own docs say *"flags accumulate"*. Its stale-flag detection is on paid plans and only **finds** stale flags; it does not remove the code. Flag Buddy covers the whole lifecycle and catches these traps automatically.

---

## The four commands

### 🩺 `flagbuddy doctor`: find hidden problems (no AI, deterministic)
```bash
flagbuddy doctor ./my_app
```
```
╭─ ⚠️  Hidden override on 'button_color' in Development ───────────────────────╮
│ 📍 segment 'experiment-1-rollout' (managed by experiment)                    │
│ 💡 This override isn't shown in the dashboard and beats the flag's main      │
│    value. If its experiment has ended, users may still be getting the old    │
│    value.                                                                    │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ ⚠️  Flag 'hello_flag' is used in your code but doesn't exist in Flagsmith ──╮
│ 📍 ./my_app/hello_flag.py:14                                                 │
│ 💡 Create the flag in Flagsmith, or fix the name.                            │
╰──────────────────────────────────────────────────────────────────────────────╯
```
What it checks:
- flag names used in code but missing from Flagsmith, with a "did you mean…?" suggestion
- hidden system overrides left behind by experiments
- event settings that silently lose data (`max_buffer_items=1`, events never flushed, experiment flags without events)

### 🧪 `flagbuddy experiment`: set up an A/B test
```bash
flagbuddy experiment demo/app.py --flag green_signup --variation new \
  --idea "a green button that says 'Sign up free 🚀'" --event signup_clicked
```
1. The AI adds the code: Flagsmith client with events, a stable visitor ID, `get_experiment_flag`, the new version, and `track_event` where success happens.
2. You review the **red/green diff** and type `y`. If you type `n`, nothing changes anywhere.
3. You confirm again, and Flag Buddy creates the **flag + variation + metric + experiment** through the Flagsmith Admin API, then starts the experiment.

### 📊 `flagbuddy results`: the answer, not just statistics
```bash
flagbuddy results --flag green_signup
```
Example output (numbers vary from run to run):
```
📊 green_signup test (running)
   control  103 visitors, 21 conversions (20.4%)
   new      97 visitors, 36 conversions (37.1%)
   'new' vs control: 98% chance it's better, +82% (likely between +21% and +143%)
🏆 'new' wins. Next: flagbuddy cleanup <file> --flag green_signup --keep new
```
If there isn't enough data yet (fewer than 50 visitors or 5 conversions per version), it says so.

### 🧹 `flagbuddy cleanup`: keep the winner, safely
```bash
flagbuddy cleanup demo/app.py --flag green_signup --keep new
```
1. The AI removes the experiment code and the losing version. You review the diff and type `y`.
2. **Safety check:** if the flag is still used anywhere in the code, Flag Buddy **refuses to delete it**.
3. Only then, after another `y`, it completes the experiment and deletes the flag. Code is always removed first and the flag second.

---

## Human in control

- The AI **only suggests**. Every code change is shown as a diff and needs `y`; anything else means no.
- Flagsmith is only changed after a separate `y`.
- `doctor` and the safety checks are plain Python, not AI, so they behave the same every time.
- Keys come from environment variables and are never written to files.

---

## Quick start (about 5 minutes)

**1. Run Flagsmith locally** (self-hosted, Experimentation included):
```bash
curl -o docker-compose.yml https://raw.githubusercontent.com/Flagsmith/flagsmith/main/docker-compose.yml
docker compose up -d
```
Open http://localhost:8000, create an account, an organisation and a project. In **Environment Settings → Warehouse**, enable **Flagsmith database**.

**2. Install Flag Buddy** (needs [uv](https://docs.astral.sh/uv/)):
```bash
git clone https://github.com/05shree/flag-buddy.git
cd flag-buddy
uv sync
```

**3. Set your keys:**
```bash
export FLAGSMITH_ADMIN_KEY=...      # Organisation Settings → API Keys
export FLAGBUDDY_AI_KEY=...         # e.g. a free Groq key from console.groq.com
```

**4. Try it:**
```bash
uv run flagbuddy doctor .
```

**Try the full journey on the demo app:**
```bash
export FLAGSMITH_KEY=...            # Development → SDK Keys (client-side key)
uv run flagbuddy experiment demo/app.py --flag green_signup --variation new \
  --idea "a green button that says 'Sign up free 🚀'" --event signup_clicked
uv run --group demo python demo/app.py            # terminal 1: the demo site on :5001
uv run --group demo python demo/robot_visitors.py # terminal 2: SIMULATED visitors
uv run flagbuddy results --flag green_signup      # wait ~1 minute first
uv run flagbuddy cleanup demo/app.py --flag green_signup --keep new
```

---

## Configuration

| Variable | Default | What it is |
|---|---|---|
| `FLAGSMITH_ADMIN_KEY` | (required) | Flagsmith Admin API key |
| `FLAGSMITH_API_URL` | `http://localhost:8000/api/v1` | Your Flagsmith API |
| `FLAGBUDDY_AI_URL` | `https://api.groq.com/openai/v1` | Any OpenAI-compatible API |
| `FLAGBUDDY_AI_KEY` | (none) | Key for that API (not needed for Ollama) |
| `FLAGBUDDY_AI_MODEL` | `openai/gpt-oss-120b` | Model name |

**Works with any OpenAI-compatible AI**, including a free, fully offline one:
```bash
export FLAGBUDDY_AI_URL=http://localhost:11434/v1   # Ollama on your machine
export FLAGBUDDY_AI_MODEL=qwen2.5-coder
```

---

## How Flag Buddy uses Flagsmith

Flagsmith is at the core of every command:

| Flagsmith piece | Used by | How |
|---|---|---|
| **Admin API**: organisations, projects, environments, features | all commands | read flags and their live state per environment |
| **Multivariate flags + variations** | `experiment` | create the flag (control) and the new variation, with keys so exposures count |
| **Experimentation: metrics, experiments, start/complete, results** | `experiment`, `results`, `cleanup` | create the metric, create and start the 50/50 experiment, read win probability, lift and credible intervals, complete it |
| **Segment overrides** (`feature-segments`) | `doctor` | find system overrides left behind by ended experiments |
| **Python SDK**: `get_experiment_flag`, `track_event`, events processor | code written by `experiment` | serve variations, record exposures and conversions |
| **Self-hosted open-source Flagsmith** (Docker Compose, Flagsmith database warehouse) | development and demo | everything runs locally |

## How it works

```
 👤 you ──▶ flagbuddy (cli.py)
              ├── checks.py         doctor's checklist (no AI)
              ├── flagsmith_api.py  Flagsmith Admin API: flags, metrics, experiments, results
              ├── ai.py             asks the AI to rewrite a file
              └── diff.py           shows the diff, asks y/n, saves
```
The API calls follow Flagsmith's own [set up with a coding agent](https://docs.flagsmith.com/experimentation/set-up-with-a-coding-agent) guide.

---

## Time saved

| | By hand (my first time) | With Flag Buddy |
|---|---|---|
| Set up an A/B test (flag, variation, metric, experiment, SDK code) | ~2 evenings, including the traps above | 1 command, 2 approvals |
| Understand the results | Read lift, credible intervals and win probability | One plain-English line |
| Clean up | Edit code by hand, remember the safe order | 1 command, 2 approvals |
| Find hidden problems | Hours of confusion (the hidden override) | `flagbuddy doctor` |

---

## Findings for the Flagsmith team

Found while building this, and reported in good faith:
1. **Ending an experiment leaves its `experiment-N-rollout` system segment override in place.** It keeps serving the control value, beats the flag's main value, and doesn't appear in the dashboard. We reproduced it with two separate experiments.
2. The coding-agent guide suggests `EventProcessorConfig(max_buffer_items=1)` for Python test scripts. With the Python SDK, a buffer of 1 dropped the exposure whenever a conversion event followed immediately, so the conversion was then ignored.

---

## Honest notes

- **Traffic in the demo is simulated.** `demo/robot_visitors.py` sends robot visitors through the real demo site and is clearly labelled. The events, the experiment and the statistics are real Flagsmith.
- Flag Buddy currently edits **Python** files and was tested on Flask apps.
- Flagsmith Experimentation is in **Beta**, so API details may change.
- AI-written code can be wrong, which is why every change needs your approval.

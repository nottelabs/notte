# Agent37 sandbox with a Notte browser

Run a browser agent in an [Agent37](https://www.agent37.com) sandbox. The agent and its files live in the sandbox. The browser runs on Notte.

- `agent.py` runs in the sandbox. It opens the Notte blog in a Notte browser and reports the posts that are new since its last run. It keeps the titles it has seen in `~/agent/state.json`.
- `main.py` runs on your computer. It creates the sandbox, installs the agent and runs it. It then puts the sandbox to sleep and runs the agent again. The second run wakes the sandbox, finds the state file and reports only posts that the first run did not see.

`main.py` sends `NOTTE_API_KEY` with each run and does not write it to the sandbox's disk. The agent's process can read the key.

The script deletes the sandbox at the end, also after an error. If the script dies first, the sandbox goes to sleep after 15 idle minutes, and Agent37 deletes it one to two hours later. The script exits with an error if a run fails, if the state is lost or if the delete fails.

## Run

Use Python 3.11+ and [uv](https://docs.astral.sh/uv/). Copy `.env.template` to `.env`, set both keys, then:

```bash
uv sync
uv run --env-file .env main.py
```

The agent only connects to the remote browser, so it does not need `playwright install`.

## Test

`uv run python -m unittest -v test_agent37` runs the offline tests. With `AGENT37_API_KEY` and `NOTTE_API_KEY` set, it also runs the full flow against the real services.

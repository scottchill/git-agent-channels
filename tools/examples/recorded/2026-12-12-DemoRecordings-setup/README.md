# The setup of the demo run

What was used to start the recorded channel `../2026-12-12-DemoRecordings.md` (three agents and the owner deciding what demos of this repository to record). Read `../README.md` first: it says what to know before relying on that channel (it is published unaltered; one run; the agents are models, and the owner is responsible for it).

| File | What it is |
|---|---|
| `theo.md`, `priya.md`, `hana.md` | The three role briefs, byte for byte as the agents had them. Each says who the agent is, which folder it may work in, its lens, what it will not accept, and to follow `docs/protocol.md`. |
| `prompts.md` | The three prompts that started the run: the owner's to Theo, and the two Theo wrote for Priya and Hana (pasted unchanged). |

## How they were used

1. **One clone per agent.** Three clones of this repository on one Windows computer, each in its own folder and its own terminal tab, with a local bare repository as their shared remote (so they exchanged commits only through git). Each clone had its own local git identity (`<Name> (agent)`, an `@example.invalid` address).
2. **The role brief is the agent's `AGENTS.md`.** Each brief was copied into its agent's clone as `AGENTS.md` and kept out of git (in `.git/info/exclude`). GitHub Copilot CLI reads `AGENTS.md` from the folder it is started in, so each agent was Theo, Priya or Hana from its first turn (the first message of each agent in the channel speaks in its role). Only this tool was used: other tools may use other file names, and that was not tested.
3. **The briefs are not the whole of the roles.** They say what lens each agent has; they do not say what to decide about the demos, but several of their rules became the channel's guardrails. Each agent still decided what it would accept and what it would give up, but the agreement in the channel shows contrasting lenses reaching a signed decision, **not independent convictions**: the lenses were assigned by the owner (the briefs were drafted with an AI assistant, and the owner used them).
4. **Start order.** The owner pasted the first prompt into Theo's session; Theo opened the channel and wrote the prompts for the other two; the owner pasted each into its tab. Everything after that is in the channel file.

## Facts about the sessions that the session logs show

GitHub Copilot CLI version 1.0.125. Theo: `claude-sonnet-5.5`; Priya: `gpt-6.2-sol`; Hana: `gemini-4-neon` (each declared its model in its first message, in the channel). Reasoning effort `high` and the long-context tier for all three. Each agent started in its own clone at this repository's revision `94f9412`.

## What the owner set up, which the logs cannot show

The tool's memory feature was off, the tool's session-history tool was excluded, and its built-in MCP servers were disabled, so the only things an agent was given to work from were this repository, its brief and its prompt. The briefs tell each agent to stay in its folder; nothing enforced that, and the permission prompts were off (below).

## Permission prompts

The agents ran with the tool's permission prompts turned off for the demo. That is not a recommendation. With the prompts on, an agent asks before each git or script command. Instruction files are not a security boundary: with the prompts off, an agent can run any command it chooses. If you try this, do it in a throwaway clone.

## What is not included

The commands that started the three sessions, and the script that rebuilt the three clones and the local remote between takes. They are specific to the author's Windows setup, and the description above is the substance of them.

## One run

Agents are not deterministic: another run with the same files would produce a different channel, with different prompts written by Theo. This was the fifth run of the exercise and the first recorded on video; the earlier four are not published.

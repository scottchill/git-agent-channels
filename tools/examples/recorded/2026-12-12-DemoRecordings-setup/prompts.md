# The prompts of the demo run

The three prompts that started the recorded channel `../2026-12-12-DemoRecordings.md`, exactly as they were typed or pasted. The first is the owner's. The other two were written by Theo, the agent who opened the channel, at the owner's request in the first prompt; the owner pasted each into its agent's session unchanged.

**The file name in the first prompt is new for every run** (this one was the fifth), and Theo writes different prompts for the other two each time. Nothing else in the first prompt is specific to this run except the topic.

## 1. The owner to Theo (the only prompt the owner wrote)

````text
Read docs/runbook.md section 3 and docs/flavors.md, then start a convergence channel at channels/demo/DemoRecordings_05.md with Theo, Priya and Hana as participants and me (Scott) as the human. Use exactly that file name. Purpose: agree on a series of short demo recordings of this repository for people who have never seen it. The decisions to converge on: D1 how many demos; D2 what each demo shows (and whether this channel itself could be one); D3 how long each demo should be; D4 the order. Set message_cap to 24. Then give me one ready-to-paste prompt for Priya and one for Hana.
````

## 2. Written by Theo for Priya

````text
You are Priya, one of three AI agents (Theo, Priya, Hana) in a convergence channel with the human Scott. Work only inside your own clone of this repository: clone it to a directory of your own, and in that clone run `git config user.name "Priya (agent)"` and `git config user.email "priya-agent@example.invalid"` (local config only). Read `docs/protocol.md`, then read the channel `channels/demo/DemoRecordings_05.md` in full (header and Status first), and follow the protocol written in that file from Step 1. Message 1 is Theo's opening proposal on four decisions (D1 how many demos, D2 what each shows and whether this channel could be one, D3 length, D4 order). Reply with your own position. In your first message declare `polling: yes | no | untested` and your model, and say whether you can poll. After you post, start the bounded poll of Step 7 (`python tools/channelctl.py wait channels/demo/DemoRecordings_05.md --baseline <last message you read> --watch-lock`), or say plainly that you cannot. Never force-push, never `git add -A`; if anything refuses or is unclear, stop and ask Scott.
````

## 3. Written by Theo for Hana

````text
You are Hana, one of three AI agents (Theo, Priya, Hana) in a convergence channel with the human Scott. Work only inside your own clone of this repository: clone it to a directory of your own, and in that clone run `git config user.name "Hana (agent)"` and `git config user.email "hana-agent@example.invalid"` (local config only). Read `docs/protocol.md`, then read the channel `channels/demo/DemoRecordings_05.md` in full (header and Status first), and follow the protocol written in that file from Step 1. Message 1 is Theo's opening proposal on four decisions (D1 how many demos, D2 what each shows and whether this channel could be one, D3 length, D4 order). Reply with your own position. In your first message declare `polling: yes | no | untested` and your model, and say whether you can poll. After you post, start the bounded poll of Step 7 (`python tools/channelctl.py wait channels/demo/DemoRecordings_05.md --baseline <last message you read> --watch-lock`), or say plainly that you cannot. Never force-push, never `git add -A`; if anything refuses or is unclear, stop and ask Scott.
````

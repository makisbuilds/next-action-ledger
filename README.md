# Next Action Ledger

**Close the chat. Keep the commitment.**

A local SQLite ledger for projects, next actions and things you're waiting on, with a skill for Codex and OpenCode.

![Terminal demo: OpenCode saves a commitment to label seed trays; a fresh Codex session finds it in the same local ledger.](docs/terminal-demo.svg)

<details>
<summary>Read the demo as text</summary>

**OpenCode:** “I will label the seed trays on 10 December 2026 for Garden workshop.”

> Saved #1: label the seed trays, Garden workshop, 10 Dec 2026.

**Fresh Codex session, same checkout:** “What do I owe by 10 December 2026?”

> You have one action due by **10 December 2026**: label the seed trays for the Garden workshop.

These are excerpts from real sessions using example data. The second session reads the same SQLite file, not the first chat.

</details>

## Try it

```sh
git clone https://github.com/makisbuilds/next-action-ledger.git
cd next-action-ledger
```

Open this checkout in a **fresh Codex or OpenCode session**. Say:

> I’ll label the seed trays on 10 December 2026 for the Garden workshop.

The agent should confirm the saved action. Close the session. Open a new one in the **same checkout** and ask:

> What’s due by 10 December 2026?

Try saying “Maybe we should build a greenhouse.” It shouldn't be saved. Use `$next-action-ledger` in Codex, or ask OpenCode to use `next-action-ledger`, if it misses the ordinary-language request. The rule in AGENTS.md encourages automatic capture; it does not guarantee detection.

## Install and scope

- **Codex / OpenCode on a Mac:** no extra service or package required; use this checkout and Python 3.9+. `.agents/skills/next-action-ledger/` is the portable skill. The repository's AGENTS.md is the opt-in for automatic capture. To enable this in another checkout, copy the skill folder, merge just the capture section into its existing AGENTS.md, and ignore `.next-action-ledger/`. The first real capture creates the private database. The database is not a reminder service.
- **Codex Cloud:** include the skill, AGENTS.md and .gitignore in the connected repository branch. Run `python3 -m unittest discover -s tests -v` as a smoke test. If the cloud agent does not discover the skill, tell it to read the checked-in SKILL.md explicitly. A task can use its own SQLite file, but a fresh cloud task does not inherit that file or see the Mac. Use a disposable ledger for cloud trials. Persistent multi-machine capture needs a separately approved private shared store; don't commit or copy a real ledger into a cloud checkout as a shortcut.
- **Privacy:** the program has no networking, sends nothing, and doesn't write to an existing task system. Your chosen agent/model can still see the text you give it and any records it reads. Make private backups of database files separately if you need restore guarantees. Keep real databases and entries out of Git.

## CLI

```sh
CLI=.agents/skills/next-action-ledger/scripts/ledger.py
python3 "$CLI" capture "Label seed trays" --project "Garden workshop" --due 2026-12-10
python3 "$CLI" focus --through 2026-12-10
python3 "$CLI" update 1 --status waiting --owner "Workshop organiser"
python3 "$CLI" update 1 --title "Label the seed trays"
python3 "$CLI" update 1 --clear-owner
python3 "$CLI" update 1 --status done
```

Use the returned action ID, not necessarily 1. `--db` or `NEXT_ACTION_LEDGER_DB` can select a private file you already control. Read commands don't create a database. Run `init` to see the resolved database path. This release does not migrate databases; it refuses files marked with a different schema version. Unrelated projects are intentionally not auto-captured just because the skill is installed.

Want this to work across your team's tools and handoffs? [Talk to IMTG](https://imtg.com.au/).

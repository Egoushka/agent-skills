---
title: "Troubleshooting"
description: "Fixes for the failures you can hit installing skills, running the daily sync, using the refs index and server, vendoring and checking the repository."
order: 8
section: "Guides"
---

Each entry gives the message or symptom, the cause and the fix. Every message below is quoted from the scripts in this repository. Finding codes such as E002 or W104 from `tools/validate.py` are listed in [the reference](reference.md#finding-codes), so they are not repeated here.

## An installed skill does not show up in the agent

An agent reads its skills when a session starts. A session that was already open does not see a skill you installed after it began.

Start a new session. Then check where your agent keeps its skills; [Keep agents up to date](keep-agents-up-to-date.md#where-each-agent-keeps-its-skills) lists the folders. A user-wide install (`-g`) is stored once and symlinked into each agent, so a missing symlink means the agent was not named in the install. Add it with `-a`, for example `-a claude-code`.

## npx not found; install Node.js

`tools/sync/sync-skills.sh` logs this line and exits with status 1. The daily sync runs `npx skills update`, and `npx` comes with Node.js.

Install Node.js, then run the script again. The script adds Homebrew's directories and, if present, nvm to `PATH` before it looks for `npx`, because a scheduled job starts with a bare `PATH`. If Node.js lives somewhere else, put it in one of those places. [Keep agents up to date](keep-agents-up-to-date.md#install-the-daily-job-on-macos) describes the job.

## skip NAME: not installed

The sync script logs `skip <name>: not installed (npx skills add Egoushka/agent-skills -g -s <name>)` for a skill it was asked to stage that is not installed user-wide. It is a skip, not a failure.

Run the command the line prints to install the skill, or leave the skill out of the list.

## README.md catalog is stale: run `python3 tools/catalog.py` and commit the result.

`make check` and CI fail with this message when the catalog block in `README.md` no longer matches the skills on disk. It happens after you add, remove or change a skill without regenerating the block.

Run `python3 tools/catalog.py`, commit the changed `README.md`, and run `make check` again. `python3 tools/catalog.py --check` runs only this test.

## refs: no index at PATH. Run `python3 .../refs.py update` once

`dev-references` searches a local index, and the index does not exist yet. The message names the full command to run.

Run it once: `refs.py update` clones the configured repositories (the message says roughly 90 MB) and builds the index. It needs git 2.25 or later and network access. Afterwards `search` and `show` work offline. `REFS_HOME` changes where the index lives, so set it the same way for `update` and for the commands that read it. [The refs service](reference.md#the-refs-service) lists the commands and variables.

## refs: query has no searchable words

The search text had nothing the index can match, for example only punctuation. Use at least one word.

## refs: kind must be 'link' or 'section'

`--kind` accepts two values, `link` and `section`. Use one of them or leave the option out.

## refs: unknown id: ID (ids come from search results)

`show` takes the id from a search result. Run `search QUERY` first and copy the id from its output, or use `--json` to read it. An id from an older index may stop existing after `update` rebuilds the index.

## refs: unknown source(s): NAME; known: ...

`--source` or `source` named a corpus that is not in the sources file. The message lists the names that are. Run `refs.py sources` to see the same list with commit and license, or check that `REFS_SOURCES` points at the file you meant.

## refs: sources file not found: PATH

`REFS_SOURCES` points at a file that does not exist. Unset it to use the skill's own `assets/sources.json`, or fix the path.

## refs: git ... failed

A `git` command inside `sync` or `update` failed, and the message ends with git's own output. Typical causes are no network, a repository that moved or went private, or a git older than 2.25. Fix what git reports and run `update` again. The index you already have is unchanged until a build succeeds.

## The refs server answers 401 with {"error":"unauthorized"}

`REFS_TOKEN` is set on the server, so every path except `/healthz` and `/metrics` requires the header `Authorization: Bearer <token>`. A missing or wrong token gets this answer.

Send the same token the server was started with. If you do not want auth, start the server without `REFS_TOKEN`; then it is off, so only do that on a network you trust, because the default listener address is `0.0.0.0`. Set `REFS_HOST` to narrow it. [refs/README.md](../../refs/README.md) shows how to run the server.

## The refs server rejects requests by Host name

When `REFS_ALLOWED_HOSTS` is set, the server turns on DNS-rebinding protection and accepts only the Host values on the list. A client that reaches the server under another name, such as a different hostname or port, is refused.

Add the exact Host value the client uses, with its port if it is not the default, to the comma-separated list. Leave the variable empty to disable the check. The exact status code and body text of the refusal come from the MCP library and were not verified here.

## The refs tools say the index is being built, or that there is no index yet

The server's tools answer `the index is being built (first start); retry in about a minute` while the first build runs, and `no index yet; the server builds it on start, check the container logs` when there is no index and no build running.

Wait a minute and retry the first message. For the second, read the server log and the `refs_refresh_failures_total` counter on `/metrics`: a failed sync raises it, and an existing index keeps serving. `/healthz` shows `ready` and `building`. `REFS_REFRESH_HOURS=0` builds the index on first start only.

## vendor.py: ref REF not found

`tools/vendor.py` printed `<repo>: ref <ref> not found`. It looks the ref up with `git ls-remote` on the upstream repository, and the ref in `vendor.json` does not exist there, or the repository name is wrong.

Check `repo` and `ref` in the entry against the upstream repository. A branch or tag may have been renamed or deleted. Leaving `ref` out follows `HEAD`. The entry fields are described in [the reference](reference.md#vendorjson) and the workflow in [Vendor an upstream skill](vendor-a-skill.md).

## vendor.py: PATCH no longer applies

The message is `<name>: <patch> no longer applies to <repo>@<sha7>: ...`. Upstream changed the lines a patch under `patches/<skill>/` edits, so the patch does not fit the new commit.

Look at the new upstream text, rewrite the patch against it, or drop it if the change it made is no longer needed. Remove it from the entry's `patches` field in the same commit. The tool never edits the vendored files by hand.

## vendor.py: no SKILL.md under PATH

The message is `<repo>@<sha7>: no SKILL.md under <path>`. The `path` in the `vendor.json` entry does not hold a skill at that commit, often because upstream moved the folder. Find the new path upstream and update the entry.

## vendor.py: SKILL.md declares name X, vendor.json expects Y

The `name` in the upstream `SKILL.md` differs from the `name` in the `vendor.json` entry. The skill folder name and the declared name must agree. Rename the entry, or choose another upstream path, so both match.

## Report a problem

If your failure is not above, open an issue at [github.com/Egoushka/agent-skills/issues/new/choose](https://github.com/Egoushka/agent-skills/issues/new/choose). The form is "Skill or corpus request" ([skill-request.yml](../../.github/ISSUE_TEMPLATE/skill-request.yml)) for a skill to write or vendor or a repository to index. Blank issues are allowed, so use one for a bug.

Include:

- the commit or version of `agent-skills` you installed, and the agent you use;
- your operating system, and the versions of Python, git and Node.js;
- the exact command you ran;
- the full output, including any line that starts with `refs:`.

For a security problem, follow [SECURITY.md](../../SECURITY.md) and do not open a public issue.

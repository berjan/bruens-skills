---
name: sentry-fix
description: >
  Triage and fix production errors from Sentry. Use when the user asks to check Sentry errors,
  fix a Sentry issue, or runs /sentry-fix. Follows a strict workflow: investigate, reproduce
  with a failing test, fix, run all tests, commit, resolve in Sentry, and push.
---

# Sentry Bug Fix Workflow

Follow these steps in order. Do not skip steps.

## Setup

Resolve the absolute path of `scripts/sentry.py` relative to this skill's directory. Use this path as `$SENTRY_CLI` in all commands below.

Run `python $SENTRY_CLI` first. If config is missing, the script prints setup instructions including which environment variables are needed and how to get a Sentry auth token. Show these instructions to the user and help them create a `.env` file in their project root with the required values. Do not proceed until setup is complete.

## Step 1: Get the latest errors

```bash
python $SENTRY_CLI
```

Show the list to the user and ask which issue to work on. If no issues are found, inform the user and stop.

## Step 2: Investigate the error

```bash
python $SENTRY_CLI --issue <ID>
```

- Read the stacktrace.
- Find the relevant source file and function in the codebase.
- Understand the root cause before writing any code.

## Step 3: Write a failing test

- Create a test that reproduces the exact failure from Sentry.
- Run only the new test and confirm it **fails**.
- Show the user the failing test output before proceeding.

## Step 4: Fix the code

- Make the minimal change needed to fix the bug.
- Run the failing test again and confirm it **passes**.

## Step 5: Run all tests

All tests must pass. Do not proceed if any test fails.

## Step 6: Commit the fix

Reference the Sentry issue in the commit message using `SENTRY-<ID>`:

```bash
git add <files>
git commit -m "Fix description here (SENTRY-<ID>)"
```

## Step 7: Resolve the Sentry issue

```bash
python $SENTRY_CLI --resolve <ID>
```

This automatically adds a comment with the commit hash and link, and marks the issue as resolved.

## Step 8: Push

```bash
git push
```

## Quick reference

| Command | Description |
|---|---|
| `python $SENTRY_CLI` | List unresolved issues |
| `python $SENTRY_CLI --issue 31` | Show stacktrace for issue |
| `python $SENTRY_CLI --resolve 31` | Resolve with commit link |
| `python $SENTRY_CLI --resolve 31 --comment "..."` | Resolve with custom comment |
| `python $SENTRY_CLI --resolved` | List resolved issues |
| `python $SENTRY_CLI --project other-project` | Check another project |

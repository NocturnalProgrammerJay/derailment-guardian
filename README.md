# Derailment Guardian

A team of AI agents that checks whether a pull request does what its ticket asked for. If the code goes off track, the check fails and the agents suggest a fix.

**See it work:** open the [pull requests](../../pulls?q=is%3Apr). Each one has a check and a report from the agents.

## How it works

1. **Jira agent** reads the ticket named in the pull request title, like `DER-1/add-derivatives`.
2. **PR agent** reads every line the pull request changes.
3. **Scope agent** scores how well they match, from 0 to 10. A score of 8 or more passes.
4. **Refactor agent** writes code that would meet the ticket.
5. **Advice agent** gives one tip for next time.

The first three run in order. The last two run at the same time. It's built with Google's Agent Development Kit and runs on GitHub Actions.

## Where it came from

I built the original with Isaiah Cruz and Luciano Scarpaci at ShellHacks 2025. You can [watch the original demo](https://www.loom.com/share/5def83cfd5f847cc9c7af4770569b9eb).

This is a cleaned-up version. It keeps the core agents and scoring rules. It leaves out the Slack messages, the learning log and the document search. The test pull requests reuse code from our original tests. The tickets live in the `tickets` folder, and it can also read them from Jira.

## Good to know

- A pull request can't change its own check, because the check always runs from `main`.
- If the AI is down, the check says so. It never counts as a pass or a verdict on the code.
- Pull requests from other accounts are skipped, because GitHub doesn't share the AI key with them.

## Run the tests

No keys needed. The tests use a stand-in AI and a stand-in GitHub.

```
pip install -r requirements.txt
python -m unittest tests.test_check
```

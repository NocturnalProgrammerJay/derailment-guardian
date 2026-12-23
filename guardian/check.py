"""Runs the agents on one pull request. Exit code 0 is a pass, 1 is a fail, 2 means the check itself broke."""
import asyncio
import json
import os
import sys
import time

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from .agents import MODELS, PASS_SCORE, Scope, build_team
from .tools import github, load_ticket, ticket_from_title

MARK = "<!-- derailment-guardian -->"


async def run_agents(ticket_id: str, number: int, model: str) -> tuple[dict, float]:
    started = time.monotonic()
    sessions = InMemorySessionService()
    session = await sessions.create_session(app_name="guardian", user_id="github", state={"ticket_id": ticket_id, "pr_number": number})
    runner = Runner(agent=build_team(model), app_name="guardian", session_service=sessions)
    ask = types.Content(role="user", parts=[types.Part(text=f"Does pull request {number} match ticket {ticket_id}?")])
    async for event in runner.run_async(user_id="github", session_id=session.id, new_message=ask):
        for part in (event.content.parts if event.content and event.content.parts else []):
            at = f"{time.monotonic() - started:5.1f}s  {event.author:<14}"
            if part.function_call:
                print(f"{at} calls {part.function_call.name}", flush=True)
            elif part.function_response:
                print(f"{at} got the answer from {part.function_response.name}", flush=True)
            elif part.text and part.text.strip():
                print(f"{at} {part.text.strip()}", flush=True)
    done = await sessions.get_session(app_name="guardian", user_id="github", session_id=session.id)
    return dict(done.state), time.monotonic() - started


def review(ticket_id: str, number: int) -> tuple[dict, Scope, float, str]:
    """Run the team. If the first model fails, start over with the backup."""
    for model in MODELS:
        try:
            state, seconds = asyncio.run(run_agents(ticket_id, number, model))
            return state, Scope.model_validate(state["scope"]), seconds, model
        except Exception as error:
            print(f"{model} could not finish: {type(error).__name__}: {str(error)[:600]}", flush=True)
            problem = error
    raise problem


def clean_key() -> str:
    """Tidy the AI key and describe any problem with its shape. The key itself is never printed."""
    raw = os.getenv("GEMINI_API_KEY", "")
    key = raw.strip().strip("\"'").strip()
    os.environ["GEMINI_API_KEY"] = key
    if not key:
        return "The AI key is empty."
    if any(c.isspace() for c in key) or "=" in key:
        return "The AI key has extra text in it. Save only the key."
    if "*" in key or "." * 3 in key or "…" in key or len(key) < 30:
        return "The AI key looks cut short. Use the copy button."
    if not key.startswith(("AIza", "AQ.")):
        return "The AI key doesn't start like a Gemini key. It may belong to another service."
    return ""


def bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items) or "- Nothing"


def write_report(state: dict, scope: Scope, seconds: float, model: str) -> str:
    passed = scope.score >= PASS_SCORE
    ticket, pull = state["ticket"], state["pull"]
    files = ", ".join(f"`{f['filename']}`" for f in pull["files"]) or "none"
    return f"""{MARK}
## {'✅ On track' if passed else '❌ Off track'}: {scope.score} out of 10

{scope.reason}

**Ticket {ticket['id']}:** {ticket['summary']}
**Files changed:** {files}

**Missing from the ticket**
{bullets(scope.missing)}

**Nobody asked for**
{bullets(scope.extra)}

<details{'' if passed else ' open'}><summary><b>Suggested fix</b></summary>

{state.get('fix', 'No fix was written.')}

</details>

**Tip:** {state.get('advice', '')}

<sub>Checked in {seconds:.0f} seconds by five agents using {model}. A score of {PASS_SCORE} or more passes.</sub>
"""


def publish(number: int, report: str) -> None:
    """Show the report on the run page and as one comment that is updated each time."""
    if path := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as f:
            f.write(report)
    comments = github("GET", f"/issues/{number}/comments", params={"per_page": 100}).json()
    mine = next((c for c in comments if c["body"].startswith(MARK) and c["user"]["type"] == "Bot"), None)
    if mine:
        github("PATCH", f"/issues/comments/{mine['id']}", json={"body": report})
    else:
        github("POST", f"/issues/{number}/comments", json={"body": report})


def main() -> int:
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
        pull = json.load(f)["pull_request"]
    number, ticket_id = pull["number"], ticket_from_title(pull["title"])
    if not ticket_id:
        print("::error::Start the title with a ticket, like DER-1/add-derivatives.")
        return 1
    try:
        load_ticket(ticket_id)
    except LookupError as error:
        print(f"::error::{error}")
        return 1
    problem = clean_key()
    try:
        state, scope, seconds, model = review(ticket_id, number)
        publish(number, write_report(state, scope, seconds, model))
    except Exception as error:  # A broken check must never look like a pass or a real fail.
        why = " ".join(str(error).split())[:300]
        print(f"::error::The check could not finish. This is not a verdict on the code. {problem} {type(error).__name__}: {why}")
        return 2
    if scope.score < PASS_SCORE:
        print(f"::error::Off track. Score {scope.score} out of 10.")
        return 1
    print(f"::notice::On track. Score {scope.score} out of 10.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

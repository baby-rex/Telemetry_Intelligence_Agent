"""Interactive terminal agent for telemetry intelligence."""

from __future__ import annotations

import os
import sys

import click
from dotenv import load_dotenv

from src.agent.runner import TelemetryAgent
from src.db.connection import get_client


@click.command()
@click.option("--no-llm", is_flag=True, help="Run tools-only REPL without LLM (for testing Mongo)")
def main(no_llm: bool) -> None:
    load_dotenv()
    click.echo("Telemetry Intelligence Agent")
    click.echo("Commands: /help, /reset, /bounds, exit | quit")
    click.echo("Tip: type /reset after many questions to avoid Groq token limits.")
    click.echo("")

    try:
        get_client().admin.command("ping")
    except Exception as exc:
        click.echo(f"MongoDB connection failed: {exc}", err=True)
        click.echo("Set MONGO_URI and ensure data is imported (see README).", err=True)
        sys.exit(1)

    agent = None
    if not no_llm:
        if not os.environ.get("LLM_API_KEY"):
            click.echo("Warning: LLM_API_KEY not set. Use --no-llm or set the key.", err=True)
            sys.exit(1)
        agent = TelemetryAgent()

    while True:
        try:
            user_input = click.prompt(">", prompt_suffix=" ")
        except (EOFError, KeyboardInterrupt):
            click.echo("\nGoodbye.")
            break

        text = user_input.strip()
        if not text:
            continue
        if text.lower() in ("exit", "quit"):
            click.echo("Goodbye.")
            break
        if text == "/help":
            click.echo("Ask about system health, error rates, checkout latency, or RCA.")
            click.echo("Examples:")
            click.echo("  What is the overall health of the system right now?")
            click.echo("  Run RCA on the most recent incident you can find in the data")
            continue
        if text == "/reset" and agent:
            agent.reset()
            click.echo("Conversation reset.")
            continue
        if text == "/bounds":
            from src.tools.queries import describe_data_bounds

            click.echo(describe_data_bounds())
            continue

        if agent:
            try:
                reply = agent.chat(text)
                click.echo(reply)
            except Exception as exc:
                click.echo(f"Error: {exc}", err=True)
        else:
            click.echo("LLM disabled. Use /bounds or set LLM_API_KEY.")


if __name__ == "__main__":
    main()

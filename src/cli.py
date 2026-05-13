"""CLI entry point for the FastAPI Docs Copilot.

Subcommands:
    ingest        rebuild the persistent Chroma index from sources.DEFAULT_URLS
    ask "..."     ask a question over the indexed docs

Usage:
    python -m src.cli ingest
    python -m src.cli ask "How do I declare a path parameter?"
    python -m src.cli ask "..." --json
    python -m src.cli ask "..." --k 6
"""

from __future__ import annotations

import argparse
import json
import logging
import sys

from src import answer, ingest, retrieve


def cmd_ingest(_args: argparse.Namespace) -> int:
    stats = ingest.run_ingest(rebuild=True)
    print(
        f"Ingested {stats.pages} pages -> {stats.chunks} chunks "
        f"(collection now holds {stats.count_in_collection})."
    )
    return 0


def cmd_ask(args: argparse.Namespace) -> int:
    try:
        result = answer.answer(args.question, k=args.k)
    except retrieve.CollectionMissingError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except answer.LLMCallError as exc:
        print(f"error: LLM call failed: {exc}", file=sys.stderr)
        return 3
    except answer.CitationError as exc:
        print(
            f"error: model output failed citation validation: {exc}\n"
            f"       (the LLM likely did not use [N] citations — try rerunning, "
            f"or switch MODEL in src/answer.py to a larger Ollama model)",
            file=sys.stderr,
        )
        return 4

    if args.json:
        print(json.dumps(result.to_json(), indent=2))
        return 0

    print(result.answer)
    print()
    if result.sources:
        print("Sources:")
        for i, src in enumerate(result.sources, start=1):
            print(f"  [{i}] {src.title} — {src.heading}")
            print(f"      {src.url}")
    else:
        print("(no sources cited)")
    print()
    print(f"confidence: {result.confidence:.3f}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="src.cli",
        description="FastAPI Docs Copilot — local RAG over the official FastAPI docs.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="log INFO messages to stderr (useful during ingest)",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    sp_ingest = subparsers.add_parser(
        "ingest",
        help="rebuild the Chroma index from sources.DEFAULT_URLS",
    )
    sp_ingest.set_defaults(func=cmd_ingest)

    sp_ask = subparsers.add_parser(
        "ask",
        help="ask a question over the indexed docs",
    )
    sp_ask.add_argument("question", help="the question to ask")
    sp_ask.add_argument(
        "--k",
        type=int,
        default=retrieve.DEFAULT_K,
        help=f"top-k chunks to retrieve (default: {retrieve.DEFAULT_K})",
    )
    sp_ask.add_argument(
        "--json",
        action="store_true",
        help="output SPEC-shaped JSON instead of human-readable form",
    )
    sp_ask.set_defaults(func=cmd_ask)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

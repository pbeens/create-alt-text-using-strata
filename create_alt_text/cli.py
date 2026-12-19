"""
Command line: opens the web interface, or runs `run`, `status` or `check` in the terminal.
"""

from __future__ import annotations

import argparse
import getpass
import os
import signal
import sqlite3
import sys
from pathlib import Path

from .catalog import CATALOG_NAME, CatalogError, past_rate, reading, survey
from .processor import Processor, Progress, Settings
from .scanner import inside_catalog
from .strata import DEFAULT_PROMPT, DEFAULT_URL, KEY_VARIABLE, StrataClient, StrataUnavailable, is_local
from .web import DEFAULT_PORT, App, serve


def duration(seconds: float) -> str:
    """
    Write a length of time in words.
    """
    minutes = round(seconds / 60)
    if minutes < 1:
        return "under a minute"
    if minutes < 60:
        return f"{minutes} min"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min" if hours < 48 else f"{hours // 24} days {hours % 24} h"


def progress_line(progress: Progress) -> str:
    """
    Summarize progress on one line.
    """
    parts = [f"{progress.described:,} of {progress.total:,} described", f"{progress.remaining:,} left"]
    if progress.failed:
        parts.append(f"{progress.failed:,} failed")
    if progress.images_per_hour:
        parts.append(f"{progress.images_per_hour:,.0f} images/hour")
    if progress.tokens_in_per_second and progress.tokens_out_per_second:
        parts.append(f"{progress.tokens_in_per_second:,.0f} tokens/s in, {progress.tokens_out_per_second:,.0f} out")
    if progress.remaining and progress.seconds_left:
        parts.append(f"about {duration(progress.seconds_left)} left")
    return " | ".join(parts)


def positive(text: str) -> int:
    """
    Accept whole numbers from 1.
    """
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def build_parser() -> argparse.ArgumentParser:
    """
    Describe the commands and options.
    """
    defaults = Settings()
    parser = argparse.ArgumentParser(prog="create_alt_text", description="Create alt text for a folder of JPEGs with a "
                                     "vision model running locally in Strata. With no command, it opens the web interface.")
    commands = parser.add_subparsers(dest="command")

    server = argparse.ArgumentParser(add_help=False)
    server.add_argument("--url", default=DEFAULT_URL, help="Strata address (default: %(default)s)")
    server.add_argument("--model", default="", help="model name (default: whichever is loaded)")
    server.add_argument("--allow-remote", action="store_true", help="allow a Strata address on another computer, "
                        "which sends reduced copies of your photos there")

    web = commands.add_parser("web", parents=[server], help="open the web interface (the default)")
    web.add_argument("folder", type=Path, nargs="?", help="photo folder to show first")
    web.add_argument("--port", type=int, default=DEFAULT_PORT, help="port to use if it is free (default: %(default)s)")
    web.add_argument("--no-browser", action="store_true", help="only print the address")

    outputs = argparse.ArgumentParser(add_help=False)
    outputs.add_argument("--no-piccraft", action="store_true", help="do not write PicCraft files beside the photos")

    run = commands.add_parser("run", parents=[server, outputs], help="describe photos that have no alt text yet",
                              description="Describe photos that have no alt text yet. Press Ctrl+C to stop after the "
                              f"current batch. The Strata key is read from {KEY_VARIABLE}, or asked for.")
    run.add_argument("folder", type=Path)
    run.add_argument("--limit", type=positive, default=0, help="describe at most this many photos")
    run.add_argument("--batch-size", type=positive, default=defaults.batch_size, help="images per request (default: %(default)s)")
    run.add_argument("--requests", type=positive, default=defaults.requests, help="requests at the same time (default: %(default)s)")
    run.add_argument("--image-size", type=positive, default=defaults.max_edge, help="longest image edge sent to Strata, in pixels (default: %(default)s)")
    run.add_argument("--workers", type=positive, default=defaults.workers, help="thumbnail workers (default: %(default)s)")
    run.add_argument("--retry-failed", action="store_true", help="try photos again that failed in several sessions")
    run.add_argument("--no-csv", action="store_true", help="do not write the CSV file")
    run.add_argument("--prompt", default=DEFAULT_PROMPT, help="instructions for the model")
    run.add_argument("--quiet", action="store_true", help="do not print each description")

    status = commands.add_parser("status", parents=[outputs], help="show what is done and what is left, without using Strata")
    status.add_argument("folder", type=Path)
    commands.add_parser("check", parents=[server], help="check that Strata is ready")
    return parser


def get_key() -> str:
    """
    Read the key from the environment, or ask without showing it.
    """
    key = os.environ.get(KEY_VARIABLE, "").strip()
    if not key and sys.stdin.isatty():
        key = getpass.getpass("Strata API key (leave empty if none): ").strip()
    return key


def show_status(folder: Path, piccraft: bool) -> int:
    """
    Print the counts for a folder. Changes nothing.
    """
    root = folder.resolve()
    if not root.is_dir():
        raise ValueError(f"The folder does not exist: {root}")
    if inside_catalog(root):
        raise ValueError("This folder belongs to this tool. Choose the photo folder instead.")
    found = survey(root, piccraft=piccraft, probe=False)
    for path, problem in found.problems.items():
        print(f"Problem: {path}: {problem}")
    with reading(root / CATALOG_NAME) as db:
        rate = db and past_rate(db)
    print(progress_line(Progress(
        total=len(found.described) + len(found.pending) + len(found.blocked), described=len(found.described),
        remaining=len(found.pending), blocked=len(found.blocked), images_per_hour=rate and rate * 3600,
        seconds_left=rate and len(found.pending) / rate)))
    return 0


def run_folder(options: argparse.Namespace, client: StrataClient) -> int:
    """
    Process a folder, printing progress.
    """
    state = ""

    def on_progress(progress: Progress) -> None:
        """
        Print each change of state and each finished batch.
        """
        nonlocal state
        if progress.state == "running":
            print(progress_line(progress), flush=True)
        elif progress.state != state:
            print("Looking for photos..." if progress.state == "scanning" else f"{progress.state.capitalize()}.", flush=True)
        state = progress.state

    def on_described(photo, thumbnail, text) -> None:
        """
        Print one description.
        """
        if not options.quiet:
            print(f"  {photo.relative}: {text}")

    if not options.no_piccraft:
        print("Keep PicCraft (https://peter.beens.ca/PicCraft/) closed while this runs.")
    processor = Processor(
        options.folder, client,
        Settings(batch_size=options.batch_size, requests=options.requests, max_edge=options.image_size,
                 workers=options.workers, limit=options.limit, retry_failed=options.retry_failed, piccraft=not options.no_piccraft,
                 csv=not options.no_csv),
        on_progress, on_described, lambda path, message: print(f"Problem: {path}: {message}", file=sys.stderr))

    def interrupt(*_) -> None:
        """
        Stop gently the first time, and at once the second time.
        """
        print("Stopping after the current batch. Press Ctrl+C again to stop now.", flush=True)
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        processor.stop()

    previous = signal.signal(signal.SIGINT, interrupt)
    try:
        result = processor.run()
    finally:
        signal.signal(signal.SIGINT, previous)
    print(progress_line(result))
    if result.message:
        print(result.message, file=sys.stderr)
    return 0 if result.state in ("finished", "stopped") else 1


def open_web(options: argparse.Namespace) -> int:
    """
    Run the web interface until it is closed. The page asks for a missing key.
    """
    if not options.allow_remote and not is_local(options.url):
        raise ValueError("The Strata address is not on this computer. Use --allow-remote to send photos there.")
    app = App(options.url, os.environ.get(KEY_VARIABLE, "").strip(), options.model, options.allow_remote)
    if options.folder:
        app.choose(str(options.folder.resolve()))
    serve(app, options.port, not options.no_browser)
    return 0


def main(arguments: list[str] | None = None) -> int:
    """
    Run one command and return the exit code.
    """
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    arguments = sys.argv[1:] if arguments is None else arguments
    options = build_parser().parse_args(arguments or ["web"])
    try:
        if options.command == "status":
            return show_status(options.folder, not options.no_piccraft)
        if options.command == "web":
            return open_web(options)
        client = StrataClient(get_key(), options.url, options.model, getattr(options, "prompt", DEFAULT_PROMPT),
                              allow_remote=options.allow_remote)
        if options.command == "check":
            print(f"Strata is ready. Model: {client.check()}")
            return 0
        return run_folder(options, client)
    except (ValueError, CatalogError, StrataUnavailable, OSError, sqlite3.Error) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

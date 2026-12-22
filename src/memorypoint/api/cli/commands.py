"""Handle one terminal request or native start hook."""

import argparse
import sys

from memorypoint import application
from memorypoint.api import hooks
from memorypoint.api.rendering.context import context_text
from memorypoint.application.context.models import GetContextParams
from memorypoint.application.plugins import IntegrationParams
from memorypoint.application.request.pipeline import EXPECTED_ERRORS, RequestPipeline

from . import archive, store
from .output import error_text, plugin_text
from .parser import parser


def run(argv: list[str]) -> int:
    """Include parsing and rendering in the request, falling back to help without Tk."""
    hook = argv[:1] == ["hook"]
    args: argparse.Namespace | None = None
    try:
        with RequestPipeline("hook" if hook else "cli") as call:
            call.log.parameters(argument_count=len(argv))
            args = parser().parse_args(argv or ["--help"])
            print(_dispatch(call, args))
    except Exception as error:
        if hook:
            print(hooks.failure(error))
        elif isinstance(error, EXPECTED_ERRORS):
            print(error_text(error, getattr(args, "action", None)), file=sys.stderr)
            return 1
        else:
            raise
    return 0


def _dispatch(call: RequestPipeline, args: argparse.Namespace) -> str:
    if args.command == "store":
        return store.run(call, args)
    if args.command == "archive":
        return archive.run(call, args)
    if args.command == "hook":
        call.log.client = args.client
        return hooks.session_start(call, sys.stdin)
    if args.command == "get_context":
        call.log.operation = application.get_context.__name__
        params = GetContextParams(paths=tuple(args.paths))
        return context_text(call.run(application.get_context, params)).rstrip("\n")
    if args.command in ("install", "uninstall"):
        call.log.client = args.client
        operation = (
            application.install if args.command == "install" else application.uninstall
        )
        change = call.run(operation, IntegrationParams(client=args.client))
        return plugin_text(change)
    raise AssertionError(f"Unhandled command {args.command}")

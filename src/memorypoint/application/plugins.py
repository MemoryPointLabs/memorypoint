"""Application operations for native client integration."""

from typing import Self

from pydantic import model_validator

from memorypoint.application.request import CommandError
from memorypoint.application.request.context import RequestContext
from memorypoint.application.request.contract import Contract
from memorypoint.interfaces import plugins
from memorypoint.interfaces.logging import LogCollector
from memorypoint.interfaces.plugins import MissingClient as MissingClient
from memorypoint.interfaces.plugins import PluginChange as PluginChange

SUPPORTED_CLIENTS = plugins.CLIENT_TITLES


class IntegrationParams(Contract):
    client: str

    @model_validator(mode="after")
    def supported_client(self) -> Self:
        if self.client not in SUPPORTED_CLIENTS:
            raise CommandError(f"Unknown plugin client {self.client!r}.")
        return self


def install(ctx: RequestContext[IntegrationParams], log: LogCollector) -> PluginChange:
    """Install or refresh the requested client's local plugin."""
    plan = plugins.prepare_install(ctx.params.client)
    ctx.user.install()
    change = plugins.install(plan, ctx.home)
    log.result("installed")
    return change


def uninstall(
    ctx: RequestContext[IntegrationParams], log: LogCollector
) -> PluginChange:
    """Unregister the plugin and keep the user's knowledge."""
    change = plugins.uninstall(ctx.params.client, ctx.home)
    log.result("uninstalled")
    return change

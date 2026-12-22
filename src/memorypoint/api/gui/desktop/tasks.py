"""Run one application request off the Tk event loop."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from tkinter import ttk
from typing import TypeVar

from memorypoint.api.rendering.confirmation import rejection_text
from memorypoint.application.confirmation.models import RejectedConfirmation
from memorypoint.application.request.pipeline import EXPECTED_ERRORS

T = TypeVar("T")


class Requests:
    """One active operation. Only the UI thread can show or approve a proposal."""

    def __init__(
        self, root: tk.Tk, workspace: ttk.Frame, worker: ThreadPoolExecutor
    ) -> None:
        self.root = root
        self.workspace = workspace
        self.worker = worker
        self.loading = ttk.Label(root, anchor="center")
        self.busy = False

    def run(
        self,
        title: str,
        operation: Callable[[], T],
        success: Callable[[T], None],
        failure: Callable[[str], None],
    ) -> None:
        """Keep the original widgets alive but unavailable during the operation."""
        if self.busy:
            return
        focus = self.root.focus_get()
        self.workspace.pack_forget()
        self.loading.configure(text=title + "…")
        self.loading.pack(fill="both", expand=True)
        self.root.focus_set()
        self.busy = True
        task = self.worker.submit(operation)

        def poll() -> None:
            if not task.done():
                self.root.after(40, poll)
                return
            self.loading.pack_forget()
            self.workspace.pack(fill="both", expand=True)
            self.busy = False
            if focus and focus.winfo_exists():
                focus.focus_set()
            try:
                response = task.result()
            except RejectedConfirmation as error:
                failure(rejection_text(error))
            except EXPECTED_ERRORS as error:
                failure(str(error))
            except Exception as error:
                failure(f"{title} — {type(error).__name__}: {error}")
            else:
                success(response)

        self.root.after(40, poll)

"""The app's small window: how far the start is, and what to do with the
running app. Closing it ends the app."""
import logging
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

from . import paths
from .accounts import set_password, usernames
from .launcher import explain

log = logging.getLogger("desktop")


def _(text):
    """Translated once Django runs; before that, as it is."""
    from django.apps import apps
    from django.utils.translation import gettext
    return gettext(text) if apps.ready else text


def open_folder(path):
    if sys.platform == "win32":
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


class Window:
    def __init__(self, app, browser=True):
        self.app, self.browser, self.news = app, browser, queue.Queue()
        self.root = root = tk.Tk()
        root.title(paths.NAME)
        root.resizable(False, False)
        self.icon = tk.PhotoImage(file=str(paths.ROOT / "desktop" / "icon.png"))
        root.iconphoto(True, self.icon)
        frame = ttk.Frame(root, padding=20)
        frame.grid()
        ttk.Label(frame, text=paths.NAME, font=("Georgia", 16, "bold")).grid(
            row=0, column=0, columnspan=4, sticky="w")
        self.text = tk.StringVar(value=_("Starting ..."))
        ttk.Label(frame, textvariable=self.text, wraplength=420, justify="left").grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(8, 12))
        self.bar = ttk.Progressbar(frame, mode="indeterminate", length=420)
        self.bar.grid(row=2, column=0, columnspan=4, pady=(0, 12))
        self.bar.start(15)
        self.buttons = [
            ttk.Button(frame, text=text, command=command, state="disabled") for text, command in (
                (_("Open in the browser"), self.open), (_("New password"), self.new_password),
                (_("Data folder"), lambda: open_folder(paths.data_dir())))]
        for column, button in enumerate(self.buttons):
            button.grid(row=3, column=column, padx=(0, 6))
        ttk.Button(frame, text=_("Quit"), command=self.quit).grid(row=3, column=3)
        ttk.Label(frame, text=_("Version %s") % paths.app_version(), foreground="#6b5d4f").grid(
            row=4, column=0, columnspan=4, sticky="w", pady=(12, 0))
        root.protocol("WM_DELETE_WINDOW", self.quit)
        if sys.platform == "darwin":
            root.createcommand("::tk::mac::Quit", self.quit)

    def run(self):
        threading.Thread(target=self._start, daemon=True, name="start").start()
        self.root.after(100, self._listen)
        self.root.mainloop()

    def _start(self):
        try:
            self.app.start(lambda text: self.news.put(("text", text)))
            self.news.put(("ready", ""))
        except Exception as error:
            log.exception("Start failed")
            self.news.put(("failed", explain(error)))

    def _listen(self):
        """What the starting thread reports; only this thread may draw."""
        while not self.news.empty():
            kind, text = self.news.get()
            if kind == "text":
                self.text.set(_(text))
                continue
            self.bar.stop()
            self.bar.grid_remove()
            if kind == "failed":
                self.text.set(text)
                self.buttons[2].state(["!disabled"])
                return
            self.text.set(_("It runs in your browser, at %(url)s. Keep this window open while you use it.") % {
                "url": self.app.url})
            for button in self.buttons:
                button.state(["!disabled"])
            if self.browser:
                self.open()
            return
        self.root.after(100, self._listen)

    def open(self):
        webbrowser.open(self.app.url)

    def quit(self):
        if self.app.url and self.app.busy() and not messagebox.askokcancel(
                paths.NAME, _("A city is still being generated. If you quit now, it has to be started again."),
                parent=self.root):
            return
        self.app.stop()
        self.root.destroy()

    def new_password(self):
        """Whoever sits at this computer owns the data, so the old one is not asked."""
        names = usernames()
        if not names:
            messagebox.showinfo(paths.NAME, _("There is no account yet. Open the page in your browser to make one."),
                                parent=self.root)
            return
        box = tk.Toplevel(self.root)
        box.title(_("New password"))
        box.resizable(False, False)
        box.transient(self.root)
        frame = ttk.Frame(box, padding=16)
        frame.grid()
        name, first, second = tk.StringVar(value=names[0]), tk.StringVar(), tk.StringVar()
        for row, (label, field) in enumerate((
                (_("Account"), ttk.Combobox(frame, textvariable=name, values=names, state="readonly")),
                (_("New password"), ttk.Entry(frame, textvariable=first, show="*")),
                (_("Once more"), ttk.Entry(frame, textvariable=second, show="*")))):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 10), pady=3)
            field.grid(row=row, column=1, sticky="ew")

        def save():
            problem = set_password(name.get(), first.get(), second.get())
            if problem:
                messagebox.showerror(paths.NAME, problem, parent=box)
                return
            box.destroy()
            messagebox.showinfo(paths.NAME, _("The new password is set."), parent=self.root)
        ttk.Button(frame, text=_("Save"), command=save).grid(row=3, column=1, sticky="e", pady=(10, 0))
        box.grab_set()

"""modules/exports/ui.py — Export service (CSV, JSON).

NOTE: Despite the ui.py filename (historical), ExportsService contains no
Tkinter widgets. It is a pure service class that handles file dialogs and
disk I/O. If this module grows a UI, extract service logic to services.py.
"""
import csv
import json
import datetime
from tkinter import filedialog

from core.shared import database as db
from core.shared.helpers import fmt_duration
from core.shared.message_dialog import alert


class ExportsService:
    def __init__(self, app):
        self._app = app

    def export_csv(self, project: str = "All", **kwargs):
        """Export sessions to CSV. project='All' exports everything."""
        sessions = db.load_sessions()
        if project != "All":
            sessions = [s for s in sessions if s["project"] == project]
        if not sessions:
            alert(self._app.root, title="Export", message="No sessions to export.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile=f"trackit_{project.replace(' ', '_')}.csv")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["Project", "Date", "Duration (s)", "Duration",
                        "Timestamp", "Note", "Auto"])
            for s in sessions:
                w.writerow([s["project"], s["date"], s["duration"],
                             fmt_duration(s["duration"]),
                             s.get("timestamp", ""), s.get("note", ""),
                             "yes" if s.get("auto") else "no"])
        alert(self._app.root, title="Export",
              message=f"Exported {len(sessions)} sessions:\n{path}")

    def export_json(self, project: str = "All", **kwargs):
        """Export sessions to JSON."""
        sessions = db.load_sessions()
        if project != "All":
            sessions = [s for s in sessions if s["project"] == project]
        if not sessions:
            alert(self._app.root, title="Export", message="No sessions to export.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json")],
            initialfile=f"trackit_{project.replace(' ', '_')}.json")
        if not path:
            return
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(sessions, fh, indent=2)
        alert(self._app.root, title="Export",
              message=f"Exported {len(sessions)} sessions:\n{path}")

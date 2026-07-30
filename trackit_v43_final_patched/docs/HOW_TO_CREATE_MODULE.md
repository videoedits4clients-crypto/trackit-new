# HOW TO CREATE A MODULE

A TrackIt module is a folder under `modules/` with at least `module.py`.

---

## Minimal structure

```
modules/
  myfeature/
    __init__.py
    module.py        ← required: Module class
    ui.py            ← optional: Tkinter UI
    services.py      ← optional: business logic
    config.py        ← optional: constants
```

---

## module.py template

```python
class Module:
    id           = "myfeature"      # unique slug, matches folder name
    name         = "My Feature"     # display name
    version      = "1.0"
    dependencies = ["tracker"]      # other module IDs this requires

    def __init__(self):
        self._ui = None

    def register(self, app) -> None:
        """Called at startup. Add tabs, subscribe to events here."""
        from modules.myfeature.ui import MyFeatureUI
        self._ui  = MyFeatureUI(app)
        frame     = self._ui.build(app._content)
        app.add_tab("MYFEATURE", "MY FEATURE", frame)

    def unregister(self, app) -> None:
        """Called on shutdown. Unsubscribe events here."""
        from core.shared.events import bus
        # bus.off("some.event", self._ui.handler)
```

---

## Accessing shared services

```python
from core.shared.events  import bus
from core.shared         import database as db
from core.shared         import theme
from core.shared.helpers import mk_btn, fmt_duration
```

---

## Listening to events

```python
# In register():
bus.on("tracker.tick", self._on_tick)
bus.on("app.tab_switched", self._on_tab_switched)

# Handler signature must match emitted kwargs:
def _on_tick(self, project, elapsed, is_active, exe, title):
    pass

def _on_tab_switched(self, tab_name):
    if tab_name == "MYFEATURE":
        self._refresh()
```

---

## Emitting events

```python
bus.emit("myfeature.something_happened", data=my_data)
```

Document your events in your module's docstring so other modules
can subscribe to them.

---

## Building a scrollable tab

```python
from core.shared.helpers import scrollable_frame

def build(self, parent):
    t = theme.T()
    self._frame = tk.Frame(parent, bg=t["BG"])
    canvas, inner = scrollable_frame(self._frame, t["BG"])
    # Add widgets to `inner`
    return self._frame
```

---

## Enabling in a build

Add your module ID to `builds/<variant>.json`:

```json
{
  "name": "pro",
  "label": "TrackIt Pro",
  "version": "37",
  "modules": ["tracker", "history", "reports", "myfeature", "settings"]
}
```

Order matters only if you declare `dependencies`. The loader
resolves the correct load order automatically.

---

## Testing outside a full build

```bash
TRACKIT_BUILD=pro python main.py
```

Or run with a custom config:

```bash
python main.py --build=myfeature_test
```

(After creating `builds/myfeature_test.json`.)

---

## Key events reference

| Event                       | Kwargs                                    | Who emits      |
|-----------------------------|-------------------------------------------|----------------|
| `tracker.tick`              | project, elapsed, is_active, exe, title   | tracker        |
| `tracker.project_started`   | project                                   | tracker        |
| `tracker.project_stopped`   | project, elapsed                          | tracker        |
| `tracker.project_switched`  | old_project, new_project                  | tracker        |
| `tracker.new_creative`      | exe, title, suggested_name               | tracker        |
| `tracker.ghost_project`     | suggested, exe, title                    | tracker        |
| `session.saved`             | session                                   | database       |
| `session.added`             | session                                   | history        |
| `session.deleted`           | session                                   | history        |
| `session.edited`            | old, new                                  | history        |
| `project.created`           | project                                   | tracker        |
| `project.updated`           | old, new                                  | tracker        |
| `project.deleted`           | project_name                              | tracker        |
| `invoice.saved`             | entry                                     | invoices       |
| `invoice.generate_from_history` | project                               | history        |
| `invoice.open_manual_dialog`| —                                         | history        |
| `data.changed`              | —                                         | any            |
| `app.tab_switched`          | tab_name                                  | core/app       |
| `app.theme_changed`         | theme_name                                | core/theme     |
| `app.quit`                  | —                                         | core/app       |
| `ui.toggle_auto`            | —                                         | header badge   |
| `settings.inactivity_timeout_changed` | seconds                       | settings       |
| `settings.never_ask_cleared`| —                                         | settings       |
| `export.csv`                | project                                   | any            |
| `export.json`               | project                                   | any            |

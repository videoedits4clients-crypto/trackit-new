"""
Cross-cutting concerns package.

Everything here (`config`, `logging_config`, `exceptions`, `security`) is
infrastructure that the rest of the app depends on but that has no
dependency of its own on API routes, database models, or business logic.
Keeping it in its own package makes that direction of dependency explicit.
"""

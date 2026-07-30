"""
Pydantic schema package: request/response models exposed over the API.
Kept separate from `app/models/` (ORM) so the two can evolve independently —
an API response shape should not be dictated by a database table's columns.
"""

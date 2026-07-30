"""
Business-logic service layer.

Route handlers under `app.api` should stay thin (parse request, call a
service, shape the response) and delegate real logic here. This keeps HTTP
concerns separate from domain logic, so services stay unit-testable without
spinning up FastAPI or a test client.

Not every resource gets a service: plain CRUD (Customers, Machines,
Blacklist, ...) goes straight from an endpoint to its repository, since
there's no rule to enforce. A service exists only where genuine logic
lives — e.g. `license_service.py` (audit-event emission on license
create/status/tier changes) — so this layer never becomes empty
pass-throughs duplicated across every resource.
"""

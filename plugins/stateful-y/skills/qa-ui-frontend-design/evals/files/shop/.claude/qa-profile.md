# QA profile

## Package
(none)

## Scope
(none)

## Data contract
(none)

## Conventions
- Every call to the backend goes through `frontend/src/api/client.ts`. (source: `CLAUDE.md`)

## Naming
(none)

## Documentation
(none)

## Front end
- Source root: `frontend/src`; test folder: `frontend/src/test`.
- API client: `frontend/src/api/client.ts`; types: `frontend/src/api/types.ts`.
- Entry points: `main.tsx`.
- Backend application: `shop.app:app`.
- Shared-parts folders: `frontend/src/components`.
- Routes not meant for the client: (none).
- Route groups: orders (`frontend/src/pages/Orders.tsx`), suppliers (`frontend/src/pages/Suppliers.tsx`).

## Deterministic gates
(none)

## Layering
- Front end: `pages` may import `api` and `components`; `components` imports neither `pages` nor `api`. (unconfirmed default)

## Families
(none)

## Test suite
(none)

## Library idioms
(none)

## Patterns
(none)

## Docs
(none)

## Extra categories
(none)

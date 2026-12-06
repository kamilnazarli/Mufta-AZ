---
name: frontend-development
description: Mufta.az frontend engineering rules for React + TypeScript with Tailwind CSS and shadcn/ui. Use for any Mufta.az web client work — pages, components, forms, API client and data fetching, auth-aware UI, quotation comparison, booking and repair-tracking screens, photo uploads, Leaflet + OpenStreetMap maps, localization, accessibility, and Vitest component tests. Takes precedence over generic React/TypeScript skills for this project.
---

# Mufta.az frontend development

`CLAUDE.md` is the source of truth. `DESIGN.md` is a draft. Screens, routes
and field names come from the approved design or the actual API, not from
assumptions (CLAUDE.md §6).

## 1. Fixed constraints (CLAUDE.md §2)

- React + TypeScript. Do not switch frameworks.
- Tailwind CSS + shadcn/ui for styling and components. Do not add another CSS
  framework or component library (MUI, Bootstrap, Chakra, etc.) without
  approval.
- Leaflet + OpenStreetMap for maps. No Google Maps/Mapbox without approval.
- Vitest for unit/component tests, Playwright for end-to-end (see `testing-qa`).
- **The frontend is never the security boundary.** Hiding a button is UX, not
  authorization; the server enforces every rule (CLAUDE.md §3.3, §6).

### Suggested libraries: need approval before adding

These are common choices that fit the stack, but they are new dependencies
(CLAUDE.md §10). Propose them with a one-line reason; do not install silently.

| Need | Suggested |
|---|---|
| Build tool | Vite |
| Routing | React Router |
| Server state / data fetching | TanStack Query |
| Forms and validation | React Hook Form + Zod |
| Leaflet in React | react-leaflet |
| Component tests | Testing Library (with Vitest) |
| i18n | a maintained i18n library (e.g. i18next), once languages are approved |

## 2. TypeScript

- `strict: true`. No `any`; use `unknown` and narrow it. No non-null
  assertions (`!`) to silence errors.
- API types come from one place. Ideally they are generated from the
  backend's OpenAPI schema, or hand-written once and kept in sync. Never
  re-declare the same type in several components.
- Model lifecycle states as union types and handle them exhaustively
  (`switch` with a `never` check), so new statuses fail at compile time.
- Money arrives as strings (decimal-safe). Format for display; never do
  arithmetic on money in floating point, and never treat a client-computed
  total as authoritative.

## 3. Structure

- Organise by feature/domain (vehicles, repair requests, quotations,
  bookings, repair tracking, reviews, admin, assistant), mirroring the
  backend modules, plus a shared `ui` layer for shadcn/ui components and
  generic pieces.
- Components: small and focused. Pages compose feature components; feature
  components use hooks for data; presentational components receive props.
- Keep shadcn/ui components in the generated folder and customise through
  Tailwind tokens/variants rather than forking each usage.
- No business rules duplicated from the backend beyond UX conveniences.

## 4. Data and state

- **Server state** (data from the API) lives in the data-fetching layer
  (e.g. TanStack Query), not copied into component or global state.
- **UI state** (open dialogs, current tab, form drafts) stays local. Add a
  global store only with a concrete need.
- One API client module handles the base URL, credentials, JSON, and mapping
  the backend error envelope into a typed error the UI can show (switch on the
  error `code`, not the message text).
- After a mutation, refresh affected data from the server instead of
  guessing the new state. For lifecycle commands (accept quotation, approve
  additional work), show the server's result.
- **Duplicate submissions:** disable submit buttons while a command is in
  flight and avoid automatic retries of non-idempotent commands. The backend
  still guarantees safety.

## 5. Auth-aware UI

- Authentication uses server-side sessions with an `HttpOnly` cookie
  (CLAUDE.md §2). The frontend never reads or stores credentials or tokens:
  no `localStorage`/`sessionStorage` for auth. Requests send cookies
  (`credentials: "same-origin"`) and include the CSRF protection the backend
  requires on state-changing requests. Learn "who am I" from the API.
- Route guards and role-based menus improve UX only; always handle 401/403/404
  from the API gracefully (redirect to login, or show "not available").

## 6. Forms

- Client validation mirrors server rules for fast feedback, but always
  display server validation errors too, mapped to fields where possible.
- Quotation forms: itemized lines (labor, parts, diagnostic) and estimated
  duration. Any running total shown while typing is labelled as an estimate;
  the saved total shown afterwards comes from the server (CLAUDE.md §4).
- Confirm consequential actions (accepting a quotation, approving or
  rejecting additional work) with a clear summary of amounts before submitting.

## 7. Key screens: product rules to respect

- **Quotation comparison:** show itemized labor, parts, diagnostic, total and
  estimated duration side by side (CLAUDE.md §3.1). A customer can accept only
  one; after acceptance, others are clearly no longer selectable.
- **Repair tracking:** show the status history and progress photos in order.
- **Additional work:** pending proposals are prominent, with itemized
  charges and approve/reject actions. Make clear the garage waits for the
  customer's decision.
- **Garage matching:** never label rule-based recommendations as "AI"
  (CLAUDE.md §8). Show simple, truthful reasons if explanations are displayed.
- **Assistant:** present answers as assistance, not diagnosis, and show when
  the assistant has insufficient information.

## 8. Uploads and media

- Check file type and size before upload for UX; the server re-validates
  (CLAUDE.md §7).
- Show upload progress and errors. Compress or resize images client-side only
  if approved.
- Display private media only through URLs the API issues to the authorized
  user. Never construct storage URLs in the client.

## 9. Maps (Leaflet + OpenStreetMap)

- Follow the OpenStreetMap tile usage policy and show attribution. Heavy use
  may require a tile provider; flag this before launch rather than deciding.
- Load map components lazily; they are heavy.
- Customer location is personal data: request only what the feature needs.

## 10. Localization

- Never hard-code user-facing strings in components once i18n is set up.
- Azerbaijani (default) and English are **proposed** in `DESIGN.md`. Confirm
  before building the i18n setup.
- Format money, dates and numbers with locale-aware formatting.

## 11. Accessibility and UX quality

- Semantic HTML first; shadcn/ui (Radix) primitives keep keyboard and screen
  reader support, so do not break it with custom wrappers.
- Every input has a label; errors are announced; focus is managed in dialogs.
- Sufficient colour contrast; status is never conveyed by colour alone.
- Every data view handles loading, empty, error, and success states.
- Responsive layout; garage staff and customers may use phones.
- For visual direction and polish, use the `frontend-design` and `unslop`
  skills; avoid generic "AI-looking" UI.

## 12. Testing

- Vitest component tests for behaviour and states (see `testing-qa`).
- Playwright for the critical journeys.
- Use accessible queries (`getByRole`, `getByLabelText`) in both.

## 13. Done checklist

- [ ] Strict TypeScript, no `any`; API types from one source.
- [ ] No new libraries without approval.
- [ ] Server remains authoritative for totals, permissions and status.
- [ ] Loading, empty, error, success states handled; server errors shown.
- [ ] Accessible: labels, keyboard, focus, contrast.
- [ ] Tests added and run; results reported honestly.

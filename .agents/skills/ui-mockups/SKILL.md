---
name: ui-mockups
description: Mockup-first UI design workflow — research real designs and same-category products, offer named palette candidates, build static HTML mockups per page as the implementation spec. Use when the user wants UI mockups, wants a redesign explored before touching code, or asks for palette/design options to choose from.
---

Mockups are the spec: the design leads, the code follows. The existing implementation's layout, palette, and component choices are not inputs — a mockup anchored on current code inherits its compromises. Current backend capabilities don't cap the design either; design the ideal surface and let the backend catch up. Data in mockups may be fabricated freely — plausibility matters, provenance doesn't.

## Steps

1. **Read the product, not the code.** Read the PRD, product docs, and enough about the domain to write plausible copy. Leave the frontend source unread. Done when you can list every page to mock and name the product category.

2. **Research, specific and general.** Collect *named* patterns — a pattern you can cite and describe, not a vibe — from two directions:
   - **General elements**: search for the page or element type on its own terms — "landing page design", "documents index UI", "chat sidebar patterns", "pricing page" — plus the category-flavored variant ("AI app landing page"). Element-level searches surface conventions category peers all share without questioning.
   - **Same-category products**: how shipped products in this product category solve its signature surfaces (for an AI chat app: session sidebar, sources display, nav placement; find the category's equivalents). Where conventions conflict, note the trade-off — the sweet spot is often between two conventions, and the user decides.

   Alongside both, gather visual language (palette moods, type pairings, background treatments) and motion patterns worth stealing. Done when you have a shortlist of named patterns, each tagged with the page it would serve.

3. **Palette candidates — the user picks.** Present 3–5 named palettes with real values, side by side. Each candidate: neutrals warmed or cooled off pure black/white, one primary, and a third accent assigned exactly one semantic job — an accent that means everything means nothing. Stop and wait for the pick; palette is the user's call, not yours.

4. **Build static HTML mockups.** One self-contained HTML file per page under `docs/design/mockups/`, sharing a `tokens.css` and a switcher script so the user flips palette candidates and light/dark live in the browser. Fill with realistic product copy — plausible fabricated content is fine; generic lorem ipsum hides the layout problems real-shaped content exposes. Done when every page from step 1 has a file, in both themes, passing the honesty rules below.

5. **Present and iterate.** Walk the user through page by page, naming which researched pattern each choice came from. Fold in feedback and re-present. Done when the user approves — the approved mockups are then the fidelity target for implementation, screenshot-compared page by page.

## Honesty rules

Every affordance in a mockup is a promise the implementation must keep — check each rule on every page:

- **Working copy only**: a hint like a keyboard-shortcut caption appears only if the shortcut will exist. Decorative UI text that describes a nonexistent behavior is a bug, not flavor.
- **Labels state exact behavior**: a sort option reads "Newest published", not "Newest", if publication date is what it sorts on. If the label needs a caveat, the label is wrong.
- **Filters earn their place**: a facet over an axis the product's data doesn't actually vary on is dead weight — check before designing it in.
- **One chrome**: navbar, footer, spacing shell identical on every page, so navigation never reflows the frame.

## Motion

Animation is a UX layer, not decoration — sprinkle it wherever state changes: hover and focus transitions, panels that slide rather than pop, counters that settle rather than appear, expandable sections that ease open. Two rules: motion communicates what changed, and everything animated degrades to static under `prefers-reduced-motion`.

## Landing pages

The landing page sells the product's substance, so build it from the product's material:

- Hero stats animate with a settle effect (scramble or count-up) on scroll into view.
- A live-feeling demo (autotyped interaction, ticker of recent items) beats screenshots — pause it off-viewport, deep-link its items into the app.
- Background texture drawn from the product's domain at low opacity — texture, never competition with content.
- Section structure numbered and scannable.

---
version: alpha
name: Peter Beens Website Standard
description: A warm, restrained, accessible design system for Peter Beens content, curriculum, software, and utility websites.
colors:
  primary: "#202124"
  accent: "#a65335"
  accent-strong: "#7d3825"
  accent-soft: "#f3dfd5"
  on-accent: "#fffaf7"
  light:
    background: "#fbfaf7"
    surface: "#ffffff"
    surface-soft: "#f1ede7"
    text: "#202124"
    muted: "#5f6368"
    line: "#e4dfd7"
  dark:
    background: "#202124"
    surface: "#2a2c2f"
    surface-soft: "#35383c"
    text: "#f5f5f2"
    muted: "#c0c2c5"
    line: "#46494d"
    accent: "#e3a080"
    accent-strong: "#f0b99e"
    accent-soft: "#4a2c22"
    on-accent: "#2a1710"
typography:
  body:
    fontFamily: "Space Grotesk, ui-sans-serif, system-ui, sans-serif"
    fontSize: "16px"
    lineHeight: 1.6
  heading:
    fontFamily: "Space Grotesk, ui-sans-serif, system-ui, sans-serif"
    fontWeight: 750
  editorial-heading:
    fontFamily: "Georgia, Times New Roman, serif"
    fontWeight: 500
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
  xl: "40px"
  section: "76px"
rounded:
  control: "8px"
  card: "8px"
  tag: "6px"
motion:
  standard:
    duration: "180ms"
    timingFunction: "ease-out"
---

## Overview

Peter Beens websites should feel clear, practical, calm, and authored by a real person. They should be easy to read, easy to navigate, and visually related without being identical. The identity is: **Explore. Build. Share.** Use warm paper, charcoal ink, restrained clay accents, clear hierarchy, and deliberate whitespace. Avoid generic SaaS decoration, excessive gradients, ornamental glass effects, and machine-generated visual choices.

## Design goals

- Make the site purpose obvious within a few seconds.
- Prioritize readable content over decorative presentation.
- Keep navigation predictable across related sites.
- Support light and dark modes on standard sites.
- Make the design work in standalone HTML and Quarto.
- Prefer durable, simple CSS over framework-specific styling when practical.

## Colors

The YAML tokens above are normative. Use semantic roles rather than scattering raw colour values through stylesheets. Warm paper is the default light background; charcoal is the default text and primary-action colour; clay is the restrained signal colour for links, progress, selected states, and focus rings. Use `on-accent` on accent surfaces and document any second signal colour in `DESIGN.local.md`.

## Typography

Use Space Grotesk with the token-defined fallback stack. Keep body text at least 16px and long-form text around 60–80 characters per line. Use the editorial serif selectively for research or archive titles. Avoid oversized display text and uppercase as the primary hierarchy. Use `rem` or responsive units for scalable type and spacing.

## Layout and spacing

Use a centred 1080–1200px content container, purposeful whitespace, the spacing tokens, modest 8px corners, and borders or quiet surface changes before large shadows. Keep layouts responsive and test mobile, tablet, and desktop widths.

## Header and navigation

Keep the header simple and stable; do not use a frosted or blurred header by default. Use clear text or accessible icon labels. Keep the theme control secondary and collapse secondary navigation on small screens rather than allowing overflow.

## Theme switching

Standard sites support light and dark mode unless intentionally exempt. Respect `prefers-color-scheme`, provide a visible keyboard-accessible toggle, persist the user choice when practical, update `aria-pressed`, and verify text, links, buttons, borders, code, tables, images, and focus indicators in both modes.

```css
:root {
  --color-background: #fbfaf7;
  --color-surface: #ffffff;
  --color-text: #202124;
  --color-muted: #5f6368;
  --color-accent: #a65335;
  --color-on-accent: #fffaf7;
}
[data-theme="dark"] {
  --color-background: #202124;
  --color-surface: #2a2c2f;
  --color-text: #f5f5f2;
  --color-muted: #c0c2c5;
  --color-accent: #e3a080;
  --color-on-accent: #2a1710;
}
```

## Buy Me a Coffee

For public resources and open-source software, a compact accessible header link may use:

```text
Label: Buy Me a Coffee
URL: https://buymeacoffee.com/pbeens
```

It should include a small coffee graphic or icon plus text, work in both themes, and not compete with the primary action.

## Components

- **Primary actions:** charcoal fill, current background label, 8px radius, comfortable touch target.
- **Secondary links:** clay or charcoal with clear hover and focus states; do not add arrows to every link.
- **Tags and metadata:** small rectangular labels with 6px radius, subordinate to titles and actions.
- **Cards and panels:** meaningful grouping, consistent padding, borders or surface changes before large shadows.
- **Search and filtering:** explicit accessible labels, visible active state, useful empty-result recovery.
- **Code and tables:** readable line length, mobile horizontal scrolling when necessary, never colour alone for meaning.

## Site-family guidance

### Software and product

Show the product purpose and primary action quickly. Include platforms, screenshots or a useful preview, repository/download links, version information when relevant, and support options.

### Research and reference

Use the editorial serif selectively, prioritize search and browsing, and keep source links, dates, metadata, and update status clear.

### Utilities

Prioritize the task while providing a clear title, instructions, accessible controls, theme support where practical, and a route back to the broader ecosystem.

## Implementation contract

Inspect the repository first and preserve its working build system. Do not introduce a framework merely to apply this standard.

### Quarto

For a Quarto site, use its existing structure when present. Otherwise create or update:

```text
_quarto.yml
styles.css
assets/
  js/
    theme.js
```

Include the shared stylesheet in the Quarto configuration. Use `styles.css` for tokens and components, and `theme.js` for the theme toggle when Quarto’s built-in controls do not provide it. Do not edit generated `docs/` output by hand.

### Existing CSS or framework

Preserve the existing build and deployment workflow. Map the standard tokens into the existing system where practical, avoid duplicate component or theme systems, and document unavoidable deviations in `DESIGN.local.md`.

## Agent workflow

Before changing a site interface: read `DESIGN.md`, `DESIGN.local.md` if present, `AGENTS.md`, `README.md`, and the active task file; identify the site family and implementation type; inspect CSS, layout, theme logic, and build commands; plan non-trivial redesigns; preserve content and behavior; implement the smallest coherent change; verify themes, mobile layout, keyboard navigation, focus states, and the primary workflow; and update documentation when structure or workflow changes.

Do not make a site generic merely to satisfy this standard. It defines roles and constraints without erasing the site’s purpose.

## Local exceptions

Use `DESIGN.local.md` for intentional site-specific differences. Explain what differs, why it is needed, which standard rules remain unchanged, and when the exception should be reconsidered.

## Maintaining this file

`DESIGN.md` is a versioned source of truth, not a session log. Update it only when the canonical shared standard changes with user approval. Update tokens and prose together, verify light and dark contrast, record consequential changes, and do not invent brand tokens or silently overwrite local exceptions.

## Do’s and don’ts

Do use warm paper, charcoal, restrained clay, obvious primary actions, light/dark themes, responsive accessible layouts, and purposeful site-family differences. Don’t introduce undocumented brand accents, default gradients or glass effects, oversized shadows, all-pill layouts, colour-only meaning, or a new framework merely to apply the standard.

## References

- Primary ecosystem site: `https://peter.beens.ca/`
- Buy Me a Coffee: `https://buymeacoffee.com/pbeens`
- Design standard project: `https://github.com/pbeens/create-website-design-standard`

// Quarto supplies the light/dark toggle and remembers the choice.
// This only tells assistive technology what the toggle is and whether it is on.
document.addEventListener("DOMContentLoaded", () => {
  const sync = () => {
    const dark = document.body.classList.contains("quarto-dark");
    document.querySelectorAll(".quarto-color-scheme-toggle").forEach((toggle) => {
      toggle.setAttribute("role", "button");
      toggle.setAttribute("aria-label", "Dark mode");
      toggle.setAttribute("aria-pressed", String(dark));
    });
  };
  sync();
  new MutationObserver(sync).observe(document.body, { attributeFilter: ["class"] });
});

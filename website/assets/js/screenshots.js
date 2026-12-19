// Opens a screenshot in a pop-up window over the page.
// The browser's own <dialog> handles the Esc key, keyboard focus and returning to the page.
document.addEventListener("DOMContentLoaded", () => {
  const popup = document.createElement("dialog");
  popup.className = "shot-window";
  popup.setAttribute("aria-label", "Screenshot");
  popup.innerHTML = `
    <div class="shot-bar">
      <a target="_blank" rel="noopener">Open full size in a new tab</a>
      <button type="button" autofocus>Close</button>
    </div>
    <img alt="">
    <p></p>`;
  document.body.append(popup);

  const picture = popup.querySelector("img");
  const caption = popup.querySelector("p");
  const fullSize = popup.querySelector("a");
  popup.querySelector("button").addEventListener("click", () => popup.close());
  // A click on the dialog itself, not its contents, is a click on the dimmed page around it.
  popup.addEventListener("click", (event) => {
    if (event.target === popup) popup.close();
  });

  document.querySelectorAll("#quarto-content figure img").forEach((img) => {
    const open = document.createElement("button");
    open.type = "button";
    open.className = "shot-open";
    open.setAttribute("aria-haspopup", "dialog");
    open.setAttribute("aria-label", `Enlarge: ${img.alt}`);
    img.replaceWith(open);
    open.append(img);
    open.addEventListener("click", () => {
      picture.src = img.src;
      picture.alt = img.alt;
      fullSize.href = img.src;
      caption.textContent = open.closest("figure").querySelector("figcaption")?.textContent ?? "";
      popup.showModal();
    });
  });
});

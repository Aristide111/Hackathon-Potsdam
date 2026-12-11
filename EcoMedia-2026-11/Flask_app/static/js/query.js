/*
 * FR : Comportement de la page de recherche (aucun code inline, compatible avec la CSP « script-src 'self' »).
 * EN : Search page behaviour (no inline code, compatible with the "script-src 'self'" CSP).
 */
(() => {
  "use strict";

  const EXTENSIONS = [".png", ".jpg", ".jpeg", ".webp"];

  const form = document.getElementById("search-form");
  if (!form) return;

  const coll = document.getElementById("coll");
  const text = document.getElementById("text");
  const file = document.getElementById("file");
  const drop = document.getElementById("drop");
  const preview = document.getElementById("preview");
  const dropLabel = document.getElementById("drop-label");
  const fileClear = document.getElementById("file-clear");
  const fileError = document.getElementById("file-error");
  const priorityHint = document.getElementById("priority-hint");
  const submit = document.getElementById("submit");

  /**
   * FR : Affiche la zone d'image uniquement pour la collection « Image ».
   * EN : Shows the image area only for the "Image" collection.
   */
  function applyVisibility() {
    const isImage = coll.value === "Image";
    document.querySelectorAll("[data-only='image']").forEach((el) => { el.hidden = !isImage; });
    updatePriorityHint();
  }

  /**
   * FR : Prévient que l'image est prioritaire quand une image ET du texte sont renseignés.
   * EN : Warns that the image takes priority when both an image AND text are provided.
   */
  function updatePriorityHint() {
    const hasFile = file.files && file.files.length > 0;
    priorityHint.hidden = !(hasFile && text.value.trim() !== "" && coll.value === "Image");
  }

  /**
   * FR : Vide le champ fichier et remet l'aperçu à zéro (libère l'URL objet).
   * EN : Clears the file input and resets the preview (releases the object URL).
   */
  function clearFile(event) {
    if (event) event.preventDefault(); // FR : le bouton est dans le <label> / EN: the button is inside the <label>
    if (preview.src) URL.revokeObjectURL(preview.src);
    file.value = "";
    preview.removeAttribute("src");
    preview.hidden = true;
    dropLabel.textContent = "Image…";
    fileClear.hidden = true;
    updatePriorityHint();
  }

  /**
   * FR : Valide l'extension du fichier choisi et affiche une miniature et son nom. Aucune limite de
   *      taille. Le serveur revalide tout : ce contrôle ne sert qu'au confort.
   * EN : Validates the chosen file's extension and shows a thumbnail and its name. No size limit.
   *      The server validates everything again: this check is only for convenience.
   */
  function showPreview() {
    fileError.hidden = true;
    const chosen = file.files && file.files[0];
    if (!chosen) return clearFile();

    const lower = chosen.name.toLowerCase();
    if (!EXTENSIONS.some((ext) => lower.endsWith(ext))) {
      fileError.textContent = "Format non supporté (PNG, JPEG ou WEBP).";
      fileError.hidden = false;
      return clearFile();
    }
    if (preview.src) URL.revokeObjectURL(preview.src);
    preview.src = URL.createObjectURL(chosen);
    preview.hidden = false;
    dropLabel.textContent = chosen.name;
    fileClear.hidden = false;
    updatePriorityHint();
  }

  /**
   * FR : Échappe les caractères spéciaux d'une chaîne pour une expression régulière.
   * EN : Escapes a string's special characters for use in a regular expression.
   */
  function escapeRegExp(value) {
    return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  /**
   * FR : Surligne les termes recherchés dans un élément en créant des nœuds DOM (jamais innerHTML :
   *      le texte venant de la base ne peut pas injecter de HTML).
   * EN : Highlights the searched terms inside an element by creating DOM nodes (never innerHTML:
   *      text coming from the database cannot inject HTML).
   */
  function highlight(element, terms) {
    const source = element.dataset.text || "";
    element.textContent = "";
    if (!terms.length) {
      element.textContent = source;
      return;
    }
    const pattern = new RegExp("(" + terms.map(escapeRegExp).join("|") + ")", "gi");
    source.split(pattern).forEach((part, index) => {
      if (index % 2 === 1) {
        const mark = document.createElement("mark");
        mark.textContent = part;
        element.appendChild(mark);
      } else if (part) {
        element.appendChild(document.createTextNode(part));
      }
    });
  }

  coll.addEventListener("change", applyVisibility);
  text.addEventListener("input", updatePriorityHint);
  file.addEventListener("change", showPreview);
  fileClear.addEventListener("click", clearFile);

  // FR : glisser-déposer / EN : drag and drop
  ["dragenter", "dragover"].forEach((name) =>
    drop.addEventListener(name, () => drop.classList.add("over")));
  ["dragleave", "drop"].forEach((name) =>
    drop.addEventListener(name, () => drop.classList.remove("over")));

  // FR : état « en cours » à l'envoi, réactivé au retour arrière / EN: busy state on submit, re-enabled on back navigation
  form.addEventListener("submit", () => { submit.disabled = true; submit.textContent = "Recherche en cours…"; });
  window.addEventListener("pageshow", () => { submit.disabled = false; submit.textContent = "Rechercher"; });

  const terms = (form.dataset.terms || "").trim().split(/\s+/).filter(Boolean).sort((a, b) => b.length - a.length);
  document.querySelectorAll(".highlighted-content").forEach((el) => highlight(el, terms));

  applyVisibility();
})();

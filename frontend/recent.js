// Recent conditions choices of a signed-in member: the one-tap list at the top of the Your activity settings.
// The list lives on the member's account (/api/me/recent); signed out, the settings look as they always did.

export const MAX_RECENT = 5;

// "Pasir Ris Beach (Carpark E)" -> "Pasir Ris Beach": the chip names the place, not the car park.
export function shortSpot(name) {
  if (typeof name !== "string") return "";
  return name.replace(/\s*\([^)]*\)\s*$/, "").trim() || name.trim();
}

// The chip's words: the sport, then the route for an expedition or the spot otherwise. No level (agreed).
export function choiceLabel({ sport, spot, route }) {
  const where = route || shortSpot(spot);
  return [sport, where].filter((x) => typeof x === "string" && x).join(" · ").slice(0, 60);
}

// One chip per sport, spot, trip, route and craft: the level isn't part of it.
export function sameChoice(a, b) {
  if (!a || !b) return false;
  const v = (x) => x || "";
  return a.activity === b.activity && a.spot === b.spot && (a.trip || "rec") === (b.trip || "rec")
    && ((a.trip || "rec") === "exp" ? v(a.route) === v(b.route) : true) && v(a.craft) === v(b.craft);
}

// Draw the chips into `el`; the current choice is pressed. onPick(choice) runs on a tap.
export function renderRecent(el, list, current, onPick) {
  if (!el) return;
  const doc = el.ownerDocument;
  const kids = (Array.isArray(list) ? list : []).slice(0, MAX_RECENT).map((c) => {
    const b = doc.createElement("button");
    b.type = "button";
    b.className = "recent-chip";
    b.textContent = c.label;
    b.setAttribute("aria-pressed", String(sameChoice(c, current)));
    b.addEventListener("click", () => onPick(c));
    return b;
  });
  el.replaceChildren(...kids);
}

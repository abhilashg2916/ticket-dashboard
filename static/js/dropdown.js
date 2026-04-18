/* ==========================================================
📌 dropdown.js

Purpose:
- Handles dropdown selections (status, priority, etc.)
- Sends updates to backend

========================================================== */
// DROPDOWN CONTROL (FIXES OVERLAP + CLICK ISSUE)

document.addEventListener("click", function (e) {
  const dropdowns = document.querySelectorAll(".dropdown");

  dropdowns.forEach(drop => {
    const menu = drop.querySelector(".dropdown-content");

    // If clicked inside this dropdown
    if (drop.contains(e.target)) {
      // Toggle
      menu.style.display =
        menu.style.display === "block" ? "none" : "block";
    } else {
      // Close others
      menu.style.display = "none";
    }
  });
});
/* ==========================================================
📌 owner.js

Purpose:
- Handles user name selection (no login system)
- Tracks active users
- Sends heartbeat to server

========================================================== */

const owners = [
  "AbhilashG",
  "NiheshM",
  "RavindraM",
  "TaniaH",
  
];

const input = document.getElementById("ownerInput");
const box = document.getElementById("ownerSuggestions");

if (input) {
  input.addEventListener("input", function () {
    const value = this.value.toLowerCase();
    box.innerHTML = "";

    if (!value) {
      box.style.display = "none";
      return;
    }

    const filtered = owners.filter(o =>
      o.toLowerCase().includes(value)
    );

    filtered.forEach(name => {
      const div = document.createElement("div");
      div.textContent = name;

      div.onclick = () => {
        input.value = name;
        box.style.display = "none";
      };

      box.appendChild(div);
    });

    box.style.display = filtered.length ? "block" : "none";
  });

  // Close on outside click
  document.addEventListener("click", function (e) {
    if (!input.contains(e.target) && !box.contains(e.target)) {
      box.style.display = "none";
    }
  });
}
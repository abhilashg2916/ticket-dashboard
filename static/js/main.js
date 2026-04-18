
/* ==========================================================
📌 main.js

Purpose:
- Handles ticket operations (add, update, delete)
- API calls to Flask backend
- UI refresh logic

Depends on:
- app.py routes

========================================================== */
// MAIN ACTIONS

function markResolved(id) {
  if (!confirm("Mark this ticket as resolved?")) return;

  fetch(`/resolve/${id}`, {
    method: "POST"
  })
  .then(() => location.reload());
}

function deleteTicket(id) {
  if (!confirm("Delete this ticket?")) return;

  fetch(`/delete/${id}`, {
    method: "POST"
  })
  .then(() => location.reload());
}

// STOP COUNTDOWN WHEN STATUS CHANGES

document.querySelectorAll("select[name='status']").forEach(select => {
  select.addEventListener("change", function () {
    if (this.value !== "Pending") {
      console.log("Stop countdown for this row");
      // 👉 your timer stop logic here
    }
  });
});

// STOP COUNTDOWN WHEN ANY IMPORTANT FIELD CHANGES

const fields = [
  "status",
  "priority",
  "ticket_type",
  "product"
];

fields.forEach(name => {
  document.querySelectorAll(`select[name='${name}']`).forEach(select => {

    select.addEventListener("change", function () {
      console.log(`${name} changed → stop timer`);

      // 👉 Put your countdown stop logic here
      stopCountdownForRow(this);
    });

  });
});


// Example function (you can adjust based on your timer logic)
function stopCountdownForRow(element) {
  // Find the row (if inside table)
  const row = element.closest("tr");

  if (!row) return;

  // Example: clear timer stored in row
  if (row.timerInterval) {
    clearInterval(row.timerInterval);
  }

  console.log("Countdown stopped for row");
}
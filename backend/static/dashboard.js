console.log("dashboard loaded");

// 1) Load bar chart stats
fetch("/stats")
  .then(res => res.json())
  .then(data => {
    if (data.error) {
      console.error("Stats error:", data.error);
      return;
    }
    const ctx = document.getElementById("barChart").getContext("2d");
    new Chart(ctx, {
      type: "bar",
      data: {
        labels: ["Human", "Bot"],
        datasets: [{
          label: "Prediction Count",
          data: [data.human, data.bot],
          backgroundColor: ["#007bff", "#dc3545"]
        }]
      },
      options: {
        responsive: true,
        scales: {
          y: { beginAtZero: true }
        }
      }
    });
  })
  .catch(err => console.error("Failed to load stats", err));

// 2) Load session table
fetch("/dashboard-data")
  .then(res => res.json())
  .then(data => {
    if (data.error) {
      console.error("Dashboard data error:", data.error);
      return;
    }
    const tbody = document.querySelector("#sessionTable tbody");
    tbody.innerHTML = "";

    data.sessions.forEach(session => {
      const tr = document.createElement("tr");

      const uaShort = session.userAgent
        ? session.userAgent.slice(0, 40) + (session.userAgent.length > 40 ? "..." : "")
        : "";

      tr.innerHTML = `
        <td>${session.timestamp || "-"}</td>
        <td>${session.label}</td>
        <td>${Number(session.timeOnPage || 0).toFixed(1)}</td>
        <td>${session.mouseCount ?? "-"}</td>
        <td>${session.clickCount ?? "-"}</td>
        <td>${session.scrollCount ?? "-"}</td>
        <td title="${session.userAgent || ""}">${uaShort}</td>
      `;
      tbody.appendChild(tr);
    });
  })
  .catch(err => console.error("Failed to load dashboard data", err));

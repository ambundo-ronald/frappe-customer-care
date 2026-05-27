frappe.ready(() => {
  const params = new URLSearchParams(window.location.search);
  const contact = params.get("contact");
  const feedbackType = params.get("type") || "CSAT";
  const maxScore = feedbackType === "NPS" ? 10 : 5;
  let selectedScore = null;

  const grid = document.getElementById("feedback-score-grid");
  for (let score = 1; score <= maxScore; score += 1) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-default feedback-score";
    button.textContent = score;
    button.addEventListener("click", () => {
      selectedScore = score;
      document.querySelectorAll(".feedback-score").forEach((item) => item.classList.remove("btn-primary"));
      button.classList.add("btn-primary");
    });
    grid.appendChild(button);
  }

  document.getElementById("feedback-submit").addEventListener("click", () => {
    const status = document.getElementById("feedback-status");
    if (!contact || !selectedScore) {
      status.textContent = __("Please choose a score.");
      return;
    }
    frappe.call({
      method: "frappe_customer_care.customer_care.api.capture_feedback",
      args: {
        contact,
        feedback_type: feedbackType,
        score: selectedScore,
        comment: document.getElementById("feedback-comment").value,
      },
      callback() {
        status.textContent = __("Thank you. Your feedback has been received.");
        document.getElementById("feedback-submit").disabled = true;
      },
    });
  });
});


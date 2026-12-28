/* =====================================================================
   ScholarConnect – Frontend JavaScript (Phase 1)
   Features:
     1. Bootstrap 5 form validation + custom password/mobile checks
     2. Password visibility toggle buttons
     3. Real-time search & multi-filter for Scholarship Listing page
     4. Optional eligibility sample filter helper
   ===================================================================== */

document.addEventListener("DOMContentLoaded", function () {
  initFormValidation();
  initPasswordToggles();
  initScholarshipFilters();
  initResultStatusTabs();
  initDeleteConfirmations();
  initRuleRows();
});

/**
 * 1. Client-side Bootstrap validation + custom field rules
 */
function initFormValidation() {
  const forms = document.querySelectorAll(".needs-validation");

  forms.forEach(function (form) {
    form.addEventListener("submit", function (event) {
      // Custom rule: Confirm password match on Registration page
      const passwordInput = form.querySelector("#password");
      const confirmInput = form.querySelector("#confirm_password");
      if (passwordInput && confirmInput) {
        if (confirmInput.value !== passwordInput.value) {
          confirmInput.setCustomValidity("Passwords do not match.");
        } else {
          confirmInput.setCustomValidity("");
        }
      }

      // Custom rule: Indian 10-digit mobile number validation
      const mobileInput = form.querySelector("#mobile_number");
      if (mobileInput && mobileInput.value.trim() !== "") {
        const mobilePattern = /^[6-9]\d{9}$/;
        if (!mobilePattern.test(mobileInput.value.trim())) {
          mobileInput.setCustomValidity("Please enter a valid 10-digit mobile number.");
        } else {
          mobileInput.setCustomValidity("");
        }
      }

      // Custom rule: Non-negative annual income
      const incomeInputs = form.querySelectorAll('input[name="income"]');
      incomeInputs.forEach(function (inc) {
        if (inc.value !== "" && Number(inc.value) < 0) {
          inc.setCustomValidity("Income cannot be negative.");
        } else {
          inc.setCustomValidity("");
        }
      });

      // Custom rule: Percentage between 0 and 100
      const pctInputs = form.querySelectorAll('input[name="marks"]');
      pctInputs.forEach(function (pct) {
        if (pct.value !== "" && (Number(pct.value) < 0 || Number(pct.value) > 100)) {
          pct.setCustomValidity("Percentage must be between 0 and 100.");
        } else {
          pct.setCustomValidity("");
        }
      });

      if (!form.checkValidity()) {
        event.preventDefault();
        event.stopPropagation();
      }

      form.classList.add("was-validated");
    });

    // Clear confirm-password mismatch error live while typing
    const passwordField = form.querySelector("#password");
    const confirmField = form.querySelector("#confirm_password");
    if (passwordField && confirmField) {
      const validateMatch = function () {
        if (confirmField.value && confirmField.value !== passwordField.value) {
          confirmField.setCustomValidity("Passwords do not match.");
        } else {
          confirmField.setCustomValidity("");
        }
      };
      passwordField.addEventListener("input", validateMatch);
      confirmField.addEventListener("input", validateMatch);
    }

    const mobileField = form.querySelector("#mobile_number");
    if (mobileField) {
      mobileField.addEventListener("input", function () {
        mobileField.setCustomValidity("");
      });
    }
  });
}

/**
 * 2. Show/Hide password toggle for Login & Registration pages
 */
function initPasswordToggles() {
  const toggleButtons = document.querySelectorAll("[data-toggle-password]");
  toggleButtons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      const targetId = btn.getAttribute("data-toggle-password");
      const input = document.getElementById(targetId);
      if (!input) return;

      const icon = btn.querySelector("i");
      if (input.type === "password") {
        input.type = "text";
        if (icon) {
          icon.classList.remove("bi-eye");
          icon.classList.add("bi-eye-slash");
        }
        btn.setAttribute("aria-label", "Hide password");
      } else {
        input.type = "password";
        if (icon) {
          icon.classList.remove("bi-eye-slash");
          icon.classList.add("bi-eye");
        }
        btn.setAttribute("aria-label", "Show password");
      }
    });
  });
}

/**
 * 3. Search & Filter interface on Scholarship Listing page
 */
function initScholarshipFilters() {
  const searchInput = document.getElementById("schemeSearch");
  const schemeItems = document.querySelectorAll(".scheme-item");
  if (!schemeItems.length || !searchInput) return;

  const ids = ["filterType", "filterState", "filterEducation", "filterCategory",
               "filterAge", "filterOccupation", "filterIncome"];
  const controls = [searchInput].concat(ids.map((id) => document.getElementById(id)));
  const [, typeSelect, stateSelect, educationSelect, categorySelect, ageInput,
         occupationSelect, incomeSelect] = controls;
  const resetBtn = document.getElementById("resetFilters");
  const countEl = document.getElementById("resultsCount");
  const emptyState = document.getElementById("noResultsState");

  // An empty list means the scheme has no rule on that field, so anyone matches.
  function allows(list, value) {
    if (!value || !list) return true;
    return list.toLowerCase().split(",").map((item) => item.trim()).includes(value.toLowerCase());
  }

  function applyFilters() {
    const query = searchInput.value.trim().toLowerCase();
    const age = Number(ageInput.value || 0);
    const income = Number(incomeSelect.value || 0);
    let visibleCount = 0;

    schemeItems.forEach(function (card) {
      const data = card.dataset;
      const state = data.state === "All India" ? "" : data.state;
      const maxIncome = Number(data.maxIncome || 0);

      const visible =
        (!query || (data.search || "").includes(query)) &&
        (!typeSelect.value || data.type === typeSelect.value) &&
        allows(state, stateSelect.value) &&
        allows(data.education, educationSelect.value) &&
        allows(data.categories, categorySelect.value) &&
        allows(data.occupations, occupationSelect.value) &&
        (!age || ((!data.minAge || age >= Number(data.minAge)) && (!data.maxAge || age <= Number(data.maxAge)))) &&
        (!income || maxIncome === 0 || maxIncome >= income);

      card.classList.toggle("d-none", !visible);
      if (visible) visibleCount += 1;
    });

    if (countEl) countEl.textContent = visibleCount;
    if (emptyState) emptyState.classList.toggle("d-none", visibleCount > 0);
  }

  controls.forEach(function (control) {
    control.addEventListener("input", applyFilters);
    control.addEventListener("change", applyFilters);
  });

  if (resetBtn) {
    resetBtn.addEventListener("click", function () {
      controls.forEach((control) => { control.value = ""; });
      applyFilters();
    });
  }
}

/**
 * 4. Status filter tabs on Eligibility Results page
 */
function initResultStatusTabs() {
  const buttons = document.querySelectorAll(".result-filter-btn");
  const cards = document.querySelectorAll(".result-card");
  if (!buttons.length || !cards.length) return;

  buttons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      const targetStatus = btn.getAttribute("data-status");

      buttons.forEach(function (other) {
        other.classList.remove("btn-sc-primary");
        other.classList.add("btn-sc-outline");
      });
      btn.classList.remove("btn-sc-outline");
      btn.classList.add("btn-sc-primary");

      cards.forEach(function (card) {
        const status = card.getAttribute("data-status");
        const show = targetStatus === "all" || status === targetStatus;
        card.classList.toggle("d-none", !show);
      });
    });
  });
}

/**
 * 5. Confirmation prompt before deleting a scheme in Admin Dashboard
 */
function initDeleteConfirmations() {
  const forms = document.querySelectorAll(".delete-scheme-form");
  forms.forEach(function (form) {
    form.addEventListener("submit", function (event) {
      const ok = window.confirm("Are you sure you want to permanently delete this scheme?");
      if (!ok) {
        event.preventDefault();
      }
    });
  });
}

/**
 * 6. Add and remove eligibility rule rows on the Admin scheme form
 */
function initRuleRows() {
  const container = document.getElementById("ruleRows");
  const addButton = document.getElementById("addRule");
  if (!container || !addButton) return;

  addButton.addEventListener("click", function () {
    const row = container.querySelector(".rule-row").cloneNode(true);
    row.querySelector('[name="rule_field"]').value = "";
    row.querySelector('[name="rule_operator"]').value = "=";
    row.querySelector('[name="rule_value"]').value = "";
    container.appendChild(row);
  });

  container.addEventListener("click", function (event) {
    const button = event.target.closest(".remove-rule");
    if (!button) return;
    const rows = container.querySelectorAll(".rule-row");
    const row = button.closest(".rule-row");
    if (rows.length > 1) {
      row.remove();
    } else {
      row.querySelector('[name="rule_field"]').value = "";
      row.querySelector('[name="rule_value"]').value = "";
    }
  });
}

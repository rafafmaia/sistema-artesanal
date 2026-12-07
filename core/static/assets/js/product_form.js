(() => {
  const form = document.getElementById("product-form");
  const rows = document.getElementById("material-rows");
  const addButton = document.getElementById("add-material");
  const template = document.getElementById("empty-material-form");
  const totalInput = document.getElementById("id_utilizacoes-TOTAL_FORMS");
  const output = document.getElementById("raw-cost");
  if (!form || !rows || !addButton || !template || !totalInput || !output) return;

  let costs = {};
  try {
    costs = JSON.parse(document.getElementById("material-costs")?.textContent || "{}");
  } catch {
    costs = {};
  }

  const parse = (value) => {
    const normalized = String(value || "").trim().replace(/\./g, "").replace(",", ".");
    const number = Number(normalized);
    return Number.isFinite(number) ? number : 0;
  };
  const updateTotal = () => {
    let total = 0;
    rows.querySelectorAll(".material-row").forEach((row) => {
      if (row.hidden || row.querySelector('input[name$="-DELETE"]')?.checked) return;
      const select = row.querySelector('select[name$="-material"]');
      const quantity = row.querySelector('input[name$="-quantidade"]');
      total += (Number(costs[select?.value] || 0) * parse(quantity?.value));
    });
    output.textContent = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }).format(total);
  };

  addButton.addEventListener("click", () => {
    const index = Number(totalInput.value);
    const html = template.innerHTML.replaceAll("__prefix__", String(index));
    const wrapper = document.createElement("div");
    wrapper.innerHTML = html.trim();
    rows.append(wrapper.firstElementChild);
    totalInput.value = String(index + 1);
    updateTotal();
  });

  rows.addEventListener("click", (event) => {
    const button = event.target.closest("[data-remove-material]");
    if (!button) return;
    const row = button.closest(".material-row");
    const deleted = row.querySelector('input[name$="-DELETE"]');
    if (deleted) {
      deleted.checked = true;
      row.hidden = true;
    } else {
      row.remove();
    }
    updateTotal();
  });
  rows.addEventListener("input", updateTotal);
  rows.addEventListener("change", updateTotal);
  updateTotal();
})();

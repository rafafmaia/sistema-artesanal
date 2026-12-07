(() => {
  const form = document.getElementById("pricing-form");
  if (!form) return;

  const numeric = (value) => {
    const text = String(value || "").trim();
    return Number(text.includes(",") ? text.replace(/\./g, "").replace(",", ".") : text);
  };
  form.querySelectorAll("[data-default-note]").forEach((note) => {
    const control = note.parentElement.querySelector("input.control");
    const key = control?.name;
    if (!control || !key) return;
    const expectedKey = {
      tempo_producao: "tempo_producao",
      valor_hora: "valor_hora",
      margem_percentual: "margem_percentual",
      comissao_percentual: "comissao_percentual",
    }[key];
    const expected = () => window.pricingDefaults?.[expectedKey];
    const changed = () => {
      const current = numeric(control.value);
      const original = numeric(expected());
      note.classList.toggle("is-default", current === original);
    };
    control.addEventListener("input", changed);
    changed();
    note.querySelector("[data-restore]")?.addEventListener("click", () => {
      control.value = expected() || "";
      control.dispatchEvent(new Event("input", { bubbles: true }));
      control.dispatchEvent(new Event("change", { bubbles: true }));
    });
  });

  const productSelect = form.querySelector('select[name="produto"]');
  const timeInput = form.querySelector('input[name="tempo_producao"]');
  if (productSelect && timeInput) {
    productSelect.addEventListener("change", () => {
      const value = window.productDefaults?.[productSelect.value];
      if (value == null) return;
      timeInput.value = String(value).replace(".", ",");
      window.pricingDefaults.tempo_producao = value;
      timeInput.dispatchEvent(new Event("input", { bubbles: true }));
      timeInput.dispatchEvent(new Event("change", { bubbles: true }));
    });
  }

  const token = document.getElementById("calculation-token");
  if (token) {
    form.querySelectorAll("input, select").forEach((control) => {
      if (control.name === "calculation_token") return;
      const clearToken = () => { token.value = ""; };
      control.addEventListener("input", clearToken);
      control.addEventListener("change", clearToken);
    });
  }
})();

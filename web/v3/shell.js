(() => {
  const menu = document.querySelector("#menu");
  const mobile = matchMedia("(max-width: 900px)");
  function show(expanded) {
    document.body.classList.toggle("compact", !expanded);
    menu.setAttribute("aria-expanded", String(expanded));
  }
  function reset() {
    let compact = false;
    try { compact = localStorage.getItem("kt-compact") === "yes"; } catch {}
    show(!mobile.matches && !compact);
  }
  menu.onclick = () => {
    const expand = document.body.classList.contains("compact");
    show(expand);
    if (mobile.matches && expand) document.querySelector(".navigation a").focus();
    if (!mobile.matches) {
      try { localStorage.setItem("kt-compact", expand ? "no" : "yes"); } catch {}
    }
  };
  document.addEventListener("keydown", e => {
    if (mobile.matches && e.key === "Escape") {
      show(false);
      menu.focus();
    }
  });
  mobile.addEventListener("change", reset);
  reset();
})();

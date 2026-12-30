document.addEventListener("DOMContentLoaded", () => {
  const toggle = document.querySelector(".menu-toggle");
  const nav = document.querySelector(".nav-links");
  if (toggle && nav) toggle.addEventListener("click", () => {
    const open = nav.classList.toggle("nav-open");
    toggle.setAttribute("aria-expanded", String(open));
  });
  document.querySelectorAll(".flash-close").forEach(button => {
    button.addEventListener("click", () => button.parentElement.remove());
  });
  document.querySelectorAll('input[type="file"]').forEach(input => {
    input.addEventListener("change", () => {
      if (input.files[0] && input.files[0].size > 5 * 1024 * 1024) {
        alert("Please choose an image smaller than 5 MB.");
        input.value = "";
      }
    });
  });
});

document.addEventListener("DOMContentLoaded", () => {
    const sidebar = document.getElementById("msSidebar");
    const backdrop = document.getElementById("msSidebarBackdrop");
    const toggleBtn = document.getElementById("msSidebarToggle");

    if (toggleBtn && sidebar && backdrop) {
        const closeSidebar = () => {
            sidebar.classList.remove("open");
            backdrop.classList.remove("show");
        };
        toggleBtn.addEventListener("click", () => {
            sidebar.classList.toggle("open");
            backdrop.classList.toggle("show");
        });
        backdrop.addEventListener("click", closeSidebar);
    }

    // Confirmation handler for forms/buttons with data-confirm
    document.querySelectorAll("[data-confirm]").forEach((el) => {
        el.addEventListener("click", (e) => {
            const msg = el.getAttribute("data-confirm") || "Are you sure?";
            if (!window.confirm(msg)) {
                e.preventDefault();
            }
        });
    });
});

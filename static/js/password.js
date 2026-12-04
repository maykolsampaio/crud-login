document.querySelectorAll(".password-toggle").forEach(function (button) {
    button.addEventListener("click", function () {
        const input = document.getElementById(button.dataset.target);
        const isPassword = input.type === "password";
        input.type = isPassword ? "text" : "password";
        button.textContent = isPassword ? "Ocultar" : "Mostrar";
    });
});

document.querySelectorAll('input[type="password"]').forEach(function (input) {
    input.addEventListener("keydown", function (event) {
        const warning = document.getElementById("caps-warning");
        if (warning && typeof event.getModifierState === "function") {
            warning.hidden = !event.getModifierState("CapsLock");
        }
    });
});

def body_fat_category(imc, age, sex):
    fat = (1.20 * imc) + (0.23 * age) - (10.8 * (1 if sex == "masculino" else 0)) - 5.4
    if sex == "masculino":
        limits = [(6, "Essencial"), (13, "Atletico"), (17, "Fitness"),
                  (25, "Aceitavel"), (float("inf"), "Obesidade")]
    else:
        limits = [(14, "Essencial"), (20, "Atletico"), (24, "Fitness"),
                  (32, "Aceitavel"), (float("inf"), "Obesidade")]
    category = "Obesidade"
    for limit, label in limits:
        if fat < limit:
            category = label
            break
    return round(fat, 1), category


def imc_category(imc):
    if imc < 18.5:
        return "Magreza", "info"
    if imc < 25:
        return "Normal", "success"
    if imc < 30:
        return "Sobrepeso", "warning"
    return "Obesidade", "danger"

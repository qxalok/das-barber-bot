# Услуги барбера
# Формат: (название, цена, длительность ДАС, длительность не ДАС)

SERVICES = [
    ("✂️ Стрижка", 1000, 60, 90),
    ("✂️🧔 Стрижка + борода", 1700, 120, 150),
    ("🧔 Борода", 700, 60, 90),
    ("💆 Воск", 300, 15, 15),
    ("💈 Стрижка + борода + воск", 2000, 135, 165),
]


def get_service_by_name(name):
    for s in SERVICES:
        if s[0] == name:
            return s
    return None


def get_duration(service_name, is_das):
    s = get_service_by_name(service_name)
    if not s:
        return 60
    return s[2] if is_das else s[3]


def get_price(service_name):
    s = get_service_by_name(service_name)
    return s[1] if s else 0


def calc_price_with_discount(service_name, client):
    """Рассчитывает финальную цену с учётом скидок."""
    base_price = get_price(service_name)
    discount = 0
    discount_label = ""

    # Скидка на первую стрижку — только "✂️ Стрижка"
    if service_name == "✂️ Стрижка" and not client.get("first_haircut_used"):
        discount = int(base_price * 0.20)
        discount_label = "−20% первая стрижка"

    final_price = base_price - discount
    return base_price, discount, final_price, discount_label

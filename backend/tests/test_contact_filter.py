"""Contact details in chats (2026-12-19) and public texts (2026-12-21)."""

import pytest

from app.core.contact_filter import ContactKind, find_contacts


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        # Phones, in the ways people in Azerbaijan write them.
        ("Zəng edin: +994 50 123 45 67", ContactKind.PHONE),
        ("+994501234567", ContactKind.PHONE),
        ("994 55 123 45 67", ContactKind.PHONE),
        ("00994 70 123 45 67", ContactKind.PHONE),
        ("Nömrəm 050-123-45-67", ContactKind.PHONE),
        ("call 0551234567 please", ContactKind.PHONE),
        ("(055) 123.45.67", ContactKind.PHONE),
        ("055 123 45 67", ContactKind.PHONE),
        ("77 123 45 67-yə yazın", ContactKind.PHONE),
        ("012 498 76 54 ofis", ContactKind.PHONE),
        ("mənə 123-45-67 zəng et", ContactKind.PHONE),
        ("+7 912 345 67 89", ContactKind.PHONE),
        ("０５０１２３４５６７", ContactKind.PHONE),  # full-width digits
        # Emails.
        ("yazın: usta.baku@gmail.com", ContactKind.EMAIL),
        ("Usta.Baku@Mail.RU", ContactKind.EMAIL),
        ("usta [at] gmail [dot] com", ContactKind.EMAIL),
        ("usta at mail dot ru", ContactKind.EMAIL),
        # Links and websites.
        ("https://example.com/price", ContactKind.LINK),
        ("bax www.ustabaku.az", ContactKind.LINK),
        ("saytımız ustabaku.az", ContactKind.LINK),
        ("wa.me/994501234567", ContactKind.LINK),
        ("t.me/ustabaku", ContactKind.LINK),
        # Messenger handles.
        ("instagram: usta_baku", ContactKind.HANDLE),
        ("Telegram - ustabaku", ContactKind.HANDLE),
        # Naming a messenger app is enough (owner decision, 2026-12-21).
        ("Write me on WhatsApp", ContactKind.MESSENGER),
        ("wp-dən yazın", ContactKind.MESSENGER),
        ("Vatsapda danışaq", ContactKind.MESSENGER),
        ("I saw your Instagram page, nice work", ContactKind.MESSENGER),
        ("напишите в телеграм", ContactKind.MESSENGER),
        ("Viber var?", ContactKind.MESSENGER),
        ("yaz @usta_baku", ContactKind.HANDLE),
        # Street addresses.
        ("Nizami küçəsi 25-ə gəlin", ContactKind.ADDRESS),
        ("Azadlıq pr. 12", ContactKind.ADDRESS),
        ("Azadlıq prospekti, 112", ContactKind.ADDRESS),
        ("İnşaatçılar küç. 7", ContactKind.ADDRESS),
        ("ev 5, mənzil 12", ContactKind.ADDRESS),
        ("ул. Низами 25", ContactKind.ADDRESS),
        ("кв. 12", ContactKind.ADDRESS),
        ("12 Baker street 221", ContactKind.ADDRESS),
    ],
)
def test_finds_contact_details(text: str, kind: ContactKind) -> None:
    found = find_contacts(text)
    assert [m.kind for m in found][:1] == [kind], found


@pytest.mark.parametrize(
    "text",
    [
        "Are you open on Saturday?",
        "Yes, 9 to 18.",
        "Bazar ertəsi saat 10:30-da gələ bilərəm",
        "Qiymət 85 AZN, ehtiyat hissə 1 200 AZN",
        "Total 120 manat",
        "Yürüş 150 000 km, 2015-ci il",
        "Toyota Camry 2015, 2.5 l mühərrik",
        "Probeg 155 000 км",
        "Part number 04465-33450",
        "Oil 5W-30, 4.5 litres",
        "VIN JTDBR32E720123456",
        "Gələn həftə 19.12.2026 və ya 20.12.2026",
        "Between 10 and 12 o'clock",
        "Yasamal rayonunda, 28 May metrosunun yanında",
        "Nizami küçəsində yaşayıram",
        "See mufta.az/garages/usta-baku for our services",
        "https://mufta.az/help",
        "e.g. brake pads and discs",
        "The noise starts at 60 km/h",
        "Kod P0301, P0420",
        "3 il zəmanət, 2 il",
        "Ev ünvanına gələ bilərsiniz?",
        "",
    ],
)
def test_ordinary_repair_talk_passes(text: str) -> None:
    assert find_contacts(text) == []


def test_reports_each_detail_as_written() -> None:
    found = find_contacts("Call 050 123 45 67 or write usta@gmail.com")
    assert [(m.kind, m.text) for m in found] == [
        (ContactKind.PHONE, "050 123 45 67"),
        (ContactKind.EMAIL, "usta@gmail.com"),
    ]

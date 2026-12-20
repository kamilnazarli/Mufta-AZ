"""Made-up community content in Azerbaijani, for local demonstrations only.

The people do not exist; their emails use the reserved `.example` domain.
"""

from dataclasses import dataclass

# Key -> full name. The site shows "Orxan M.".
PEOPLE: dict[str, str] = {
    "orxan": "Orxan Məmmədov",
    "leyla": "Leyla Həsənova",
    "tural": "Tural Əliyev",
    "gunel": "Günel Quliyeva",
    "kenan": "Kənan İsmayılov",
}
GARAGE = "garage"  # a comment written by the garage's staff


@dataclass(frozen=True)
class DemoPost:
    author: str
    category: str
    title: str
    body: str
    days_ago: int
    car: tuple[str, str, int] | None = None
    comments: tuple[tuple[str, str], ...] = ()
    likes: tuple[str, ...] = ()


POSTS: tuple[DemoPost, ...] = (
    DemoPost(
        "orxan",
        "BRAKES",
        "Əyləc basanda cırıltı səsi gəlir",
        "Son bir həftədir aşağı sürətdə əyləc basanda ön təkərlərdən cırıltı səsi gəlir. "
        "Əyləc normal tutur. Bəndləri dəyişmək vaxtıdır, yoxsa başqa səbəb ola bilər?",
        1,
        ("Toyota", "Corolla", 2016),
        (
            (
                GARAGE,
                "Çox vaxt bəndlərin yeyilməsindən olur, amma diskləri də yoxlamaq lazımdır. "
                "Çox gözləməyin, yeyilmiş bənd diski də xarab edir.",
            ),
            ("tural", "Məndə də belə idi, bəndləri dəyişəndən sonra səs kəsildi."),
        ),
        ("tural", "leyla", "kenan"),
    ),
    DemoPost(
        "leyla",
        "AIR_CONDITIONING",
        "Kondisioner zəif soyudur",
        "Tıxacda dayananda kondisioner demək olar ki, soyutmur, yolda gedəndə isə normal işləyir. "
        "Qaz doldurmaq kömək edər?",
        3,
        ("Hyundai", "Elantra", 2018),
        (
            (
                "kenan",
                "Əvvəlcə radiatorun ventilyatorunu yoxlatdırın. Məndə problem qazda deyildi.",
            ),
            (
                GARAGE,
                "Dayananda soyutmursa, ventilyator və kondensatorun çirklənməsi yoxlanmalıdır. "
                "Qazın təzyiqini ölçmədən doldurmaq düzgün deyil.",
            ),
        ),
        ("gunel", "orxan"),
    ),
    DemoPost(
        "tural",
        "OIL_SERVICE",
        "Yağı neçə min kilometrdən bir dəyişirsiniz?",
        "Maşını əsasən şəhər içində, tıxacda sürürəm. Kitabçada 15 000 km yazılıb, "
        "amma tanışlar 7-8 min deyir. Siz necə edirsiniz?",
        5,
        ("Kia", "Cerato", 2019),
        (
            ("orxan", "Mən şəhərdə 8 mindən bir dəyişirəm, filtrlə birlikdə."),
            (
                "gunel",
                "Kitabçada ağır şərait üçün ayrıca qrafik olur, tıxac da ora aiddir. Ona baxın.",
            ),
        ),
        ("orxan", "leyla", "gunel", "kenan"),
    ),
    DemoPost(
        "gunel",
        "ELECTRICAL",
        "Səhərlər maşın çətin işə düşür",
        "Hava soyuyandan sonra səhərlər starter zəif fırlanır, günün qalan hissəsində problem "
        "yoxdur. Akkumulyator dörd ildir dəyişilməyib.",
        8,
        ("Chevrolet", "Cruze", 2014),
        (
            ("tural", "Dörd il az deyil. Akkumulyatoru yük altında yoxlatdırın."),
            (
                GARAGE,
                "Akkumulyatorla yanaşı generatorun doldurmasını və klemmaları da yoxlatdırın.",
            ),
        ),
        ("tural",),
    ),
    DemoPost(
        "kenan",
        "TYRES",
        "Qış təkəri, yoxsa dörd mövsüm?",
        "Əsasən Bakıda sürürəm, ayda bir dəfə Qubaya gedirəm. Ayrıca qış təkəri almağa dəyər?",
        11,
        ("Nissan", "Qashqai", 2017),
        (
            ("leyla", "Dağ yoluna çıxırsınızsa, qış təkəri daha etibarlıdır."),
            ("orxan", "Mən də Qubaya görə qış təkəri aldım, peşman deyiləm."),
        ),
        ("leyla", "orxan"),
    ),
    DemoPost(
        "orxan",
        "SUSPENSION",
        "Çaladan keçəndə sağ tərəfdən tıqqıltı",
        "Kiçik çalalardan keçəndə ön sağ tərəfdən tıqqıltı eşidilir, hamar yolda səs yoxdur. "
        "Haradan başlamaq lazımdır?",
        15,
        ("Toyota", "Corolla", 2016),
        (
            (
                GARAGE,
                "Adətən stabilizatorun dayaqlarından başlayırıq. Maşını qaldırıb boşluqları "
                "yoxlamaq lazımdır.",
            ),
        ),
        ("kenan", "tural"),
    ),
    DemoPost(
        "leyla",
        "DIAGNOSTICS",
        "Mühərrik lampası yanıb-sönür",
        "Dünən yolda sarı mühərrik lampası yandı, bu gün isə sönüb. Maşın normal gedir. "
        "Yenə də diaqnostikaya aparmalıyam?",
        20,
        ("Hyundai", "Elantra", 2018),
        (
            ("tural", "Aparın, xəta kodu yaddaşda qala bilər."),
            (
                GARAGE,
                "Lampa sönsə də, kodu oxutmaq məsləhətdir. Sürərkən yanıb-sönərsə, "
                "yükü azaldıb tez yoxlatdırın.",
            ),
        ),
        ("gunel", "tural", "kenan"),
    ),
    DemoPost(
        "tural",
        "TRANSMISSION",
        "Avtomat qutuda yağ dəyişmək lazımdır?",
        "Maşını 120 min yürüşlə almışam, qutunun yağının dəyişilib-dəyişilmədiyini bilmirəm. "
        "Bəziləri toxunma deyir, bəziləri mütləq dəyiş. Təcrübəniz necədir?",
        26,
        ("Kia", "Cerato", 2019),
        (("kenan", "Əvvəl yağın rənginə və vəziyyətinə baxdırın, sonra qərar verin."),),
        ("orxan",),
    ),
    DemoPost(
        "gunel",
        "BODYWORK",
        "Qapıdakı kiçik əziyi rəngsiz düzəltmək olar?",
        "Dayanacaqda qapını vurublar, rəng qopmayıb, sadəcə kiçik əzik var. "
        "Rəngləmədən düzəltdirən olub?",
        33,
        ("Chevrolet", "Cruze", 2014),
        (("leyla", "Mən düzəltdirmişəm, rəng zədələnməyibsə, yaxşı alınır."),),
        ("leyla", "orxan"),
    ),
    DemoPost(
        "kenan",
        "ENGINE",
        "İşlənmiş maşın alanda mühərrikdə nəyə baxım?",
        "Yeni maşın axtarıram, büdcəm 20 min manata qədərdir. Usta yoxlamasından əvvəl "
        "özüm nəyə diqqət edə bilərəm?",
        40,
        None,
        (
            ("orxan", "Soyuq mühərriki işə salıb səsə və tüstüyə baxın."),
            (
                GARAGE,
                "Yağ sızması, soyuducu mayenin vəziyyəti və xəta kodları. "
                "Almazdan əvvəl mütləq ustaya yoxlatdırın.",
            ),
        ),
        ("orxan", "leyla", "tural", "gunel"),
    ),
)

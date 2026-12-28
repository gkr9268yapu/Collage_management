"""The 7 provinces and 77 districts of Nepal, so that a place is written in one way and the charts are right (Stage 13)."""
import re
from difflib import get_close_matches

PROVINCES: dict[str, tuple[str, ...]] = {
    "Koshi": ("Bhojpur", "Dhankuta", "Ilam", "Jhapa", "Khotang", "Morang", "Okhaldhunga", "Panchthar", "Sankhuwasabha",
              "Solukhumbu", "Sunsari", "Taplejung", "Terhathum", "Udayapur"),
    "Madhesh": ("Bara", "Dhanusha", "Mahottari", "Parsa", "Rautahat", "Saptari", "Sarlahi", "Siraha"),
    "Bagmati": ("Bhaktapur", "Chitwan", "Dhading", "Dolakha", "Kathmandu", "Kavrepalanchok", "Lalitpur", "Makwanpur",
                "Nuwakot", "Ramechhap", "Rasuwa", "Sindhuli", "Sindhupalchok"),
    "Gandaki": ("Baglung", "Gorkha", "Kaski", "Lamjung", "Manang", "Mustang", "Myagdi", "Nawalparasi East", "Parbat",
                "Syangja", "Tanahun"),
    "Lumbini": ("Arghakhanchi", "Banke", "Bardiya", "Dang", "Gulmi", "Kapilvastu", "Nawalparasi West", "Palpa", "Pyuthan",
                "Rolpa", "Rukum East", "Rupandehi"),
    "Karnali": ("Dailekh", "Dolpa", "Humla", "Jajarkot", "Jumla", "Kalikot", "Mugu", "Rukum West", "Salyan", "Surkhet"),
    "Sudurpashchim": ("Achham", "Baitadi", "Bajhang", "Bajura", "Dadeldhura", "Darchula", "Doti", "Kailali", "Kanchanpur"),
}
PROVINCE_OF = {d: p for p, districts in PROVINCES.items() for d in districts}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


# other ways to write the same place, as files often have them: only names that can mean one place
_ALSO = {
    "province": {**{f"{word}{i}": p for i, p in enumerate(PROVINCES, 1) for word in ("", "province", "provinceno")},
                 "sudurpaschim": "Sudurpashchim", "farwest": "Sudurpashchim", "madhes": "Madhesh"},
    "district": {"kavre": "Kavrepalanchok", "kavrepalanchowk": "Kavrepalanchok", "sindhupalchowk": "Sindhupalchok", "tanahu": "Tanahun",
                 "chitawan": "Chitwan", "makawanpur": "Makwanpur", "kapilbastu": "Kapilvastu", "tehrathum": "Terhathum",
                 "dhanusa": "Dhanusha", "nawalpur": "Nawalparasi East", "eastnawalparasi": "Nawalparasi East",
                 "parasi": "Nawalparasi West", "westnawalparasi": "Nawalparasi West", "eastrukum": "Rukum East",
                 "easternrukum": "Rukum East", "westrukum": "Rukum West", "westernrukum": "Rukum West"},
}
_NAMES = {kind: {_norm(n): n for n in names} | _ALSO[kind] for kind, names in (("province", PROVINCES), ("district", PROVINCE_OF))}


def is_nepal(country: str | None) -> bool:
    """An empty country counts as Nepal."""
    return _norm(country or "") in ("", "nepal", "np")


def find(kind: str, text: str) -> str:
    """The name from the list ("KASKI" -> "Kaski"). A ValueError says what is wrong. kind: province / district."""
    names, n = _NAMES[kind], _norm(text)
    if hit := names.get(n) or names.get(re.sub(f"({kind}|pradesh)$", "", n)):
        return hit
    near = get_close_matches(n, names, 1, 0.75)
    raise ValueError(f"“{text}” is not a {kind} of Nepal" + (f". Did you mean {names[near[0]]}?" if near else ""))

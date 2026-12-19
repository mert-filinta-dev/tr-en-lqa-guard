"""Turkish Unicode and casing helpers with explicit I/İ/ı/i handling."""

from __future__ import annotations

import re

COMBINING_DOT_ABOVE = "\u0307"

# High-confidence Turkish words commonly corrupted when lower/upper-cased with ASCII rules
# or left without Turkish diacritics in formal UI/support copy.
ASCII_TYPO_MAP: dict[str, str] = {
    "islem": "işlem",
    "isleminiz": "işleminiz",
    "islemler": "işlemler",
    "odeme": "ödeme",
    "odemeler": "ödemeler",
    "odemeniz": "ödemeniz",
    "cekim": "çekim",
    "yatirim": "yatırım",
    "cuzdan": "cüzdan",
    "cuzdaniniz": "cüzdanınız",
    "guvenlik": "güvenlik",
    "dogrulama": "doğrulama",
    "dogrulayin": "doğrulayın",
    "sifre": "şifre",
    "sifreniz": "şifreniz",
    "sifremi": "şifremi",
    "giris": "giriş",
    "cikis": "çıkış",
    "hosgeldiniz": "hoş geldiniz",
    "lutfen": "lütfen",
    "destekle": "destekle",
    "tesekkur": "teşekkür",
    "tesekkurler": "teşekkürler",
    "musteri": "müşteri",
    "kimlik": "kimlik",
    "uyari": "uyarı",
    "baglanti": "bağlantı",
    "baglantiniz": "bağlantınız",
    "hesabiniz": "hesabınız",
    "basarisiz": "başarısız",
    "basarili": "başarılı",
    "iptal": "iptal",
    "guncelleme": "güncelleme",
    "ayarlarinizi": "ayarlarınızı",
    "bildirimler": "bildirimler",
    "ulasilamadi": "ulaşılamadı",
    "kullanici": "kullanıcı",
    "gecersiz": "geçersiz",
    "suresi": "süresi",
    "turkiye": "Türkiye",
    "istanbul": "İstanbul",
    "izmir": "İzmir",
    "ankara": "Ankara",
    "cerez": "çerez",
    "sozlesme": "sözleşme",
}

# Proper nouns or common UI tokens intentionally exempt from diacritic checks
EXEMPT_ASCII_WORDS: set[str] = {
    "kimlik",
    "iptal",
    "bildirimler",
    "ankara",
    "destekle",
}

# Frequent untranslated English UI words that should rarely appear verbatim in Turkish UI text
ENGLISH_UI_LEAKS: set[str] = {
    "please",
    "verify",
    "submit",
    "cancel",
    "continue",
    "password",
    "account",
    "settings",
    "balance",
    "deposit",
    "withdrawal",
    "withdraw",
    "transfer",
    "wallet",
    "pending",
    "completed",
    "failed",
    "invalid",
    "expired",
    "click",
    "button",
    "download",
    "upload",
    "confirm",
    "confirmation",
    "support",
    "security",
    "verification",
    "successfully",
    "error",
    "warning",
    "required",
    "loading",
    "login",
    "logout",
    "signup",
    "username",
    "dashboard",
    "privacy",
    "terms",
}

# Words commonly kept in English inside Turkish tech/crypto UI
ALLOWLIST_IN_TR: set[str] = {
    "api",
    "cli",
    "sdk",
    "csv",
    "json",
    "pdf",
    "url",
    "html",
    "http",
    "https",
    "sql",
    "sms",
    "otp",
    "2fa",
    "kyc",
    "aml",
    "nft",
    "defi",
    "usdt",
    "usdc",
    "btc",
    "eth",
    "usd",
    "eur",
    "try",
    "email",
    "e-mail",
    "online",
    "token",
    "stake",
    "staking",
    "swap",
    "app",
    "web",
    "ai",
    "ml",
    "crm",
    "sop",
    "qa",
}

TURKISH_CHARS_RE = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
WORD_RE = re.compile(r"[A-Za-zÇĞİÖŞÜçğıöşü\u0307']+")
LOWER_I_DOT_RE = re.compile(r"i\u0307")
SUSPICIOUS_ASCII_TR_I_RE = re.compile(
    r"\b(?:Işlem|Islem|Iptal|Istanbul|Izmir|Için|Icerik|İptal edil|İslem)\b"
)


def tr_lower(text: str) -> str:
    """Lowercase text according to Turkish I -> ı and İ -> i rules."""
    return text.replace("I", "ı").replace("İ", "i").lower().replace(COMBINING_DOT_ABOVE, "")


def tr_upper(text: str) -> str:
    """Uppercase text according to Turkish i -> İ and ı -> I rules."""
    return text.replace("i", "İ").replace("ı", "I").upper()


def has_broken_combining_dot(text: str) -> bool:
    """Detect Python/JS ASCII lowercasing artifact 'i\\u0307' produced from 'İ'.lower()."""
    return bool(LOWER_I_DOT_RE.search(text))


def find_ascii_turkish_typos(text: str) -> list[tuple[str, str]]:
    """Return list of (found_word, suggested_turkish_word) for high-confidence missing diacritics."""
    hits: list[tuple[str, str]] = []
    seen: set[str] = set()
    for match in WORD_RE.finditer(text):
        word = match.group(0)
        key = word.lower()
        if key in EXEMPT_ASCII_WORDS or key not in ASCII_TYPO_MAP:
            continue
        suggested = ASCII_TYPO_MAP[key]
        if word != suggested and key not in seen:
            # Avoid flagging proper Turkish forms that already contain diacritics
            if tr_lower(word) == tr_lower(suggested) and word == suggested:
                continue
            seen.add(key)
            hits.append((word, suggested))
    return hits


def find_untranslated_english_tokens(source: str, target: str) -> list[str]:
    """Find English UI words from the source that leaked unchanged into the Turkish target."""
    src_tokens = {w.lower() for w in WORD_RE.findall(source)}
    found: list[str] = []
    seen: set[str] = set()
    for w in WORD_RE.findall(target):
        lw = w.lower()
        if lw in ALLOWLIST_IN_TR or lw in seen:
            continue
        if lw in ENGLISH_UI_LEAKS and lw in src_tokens:
            seen.add(lw)
            found.append(w)
    return found


def has_turkish_diacritics(text: str) -> bool:
    return bool(TURKISH_CHARS_RE.search(text))

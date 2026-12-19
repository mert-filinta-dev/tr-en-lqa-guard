"""Turkish Unicode, casing, and EN->TR MT calque helpers."""

from __future__ import annotations

import re

COMBINING_DOT_ABOVE = "\u0307"

ASCII_TYPO_MAP: dict[str, str] = {
    "islem": "işlem",
    "isleminiz": "işleminiz",
    "islemler": "işlemler",
    "islemleriniz": "işlemleriniz",
    "odeme": "ödeme",
    "odemeler": "ödemeler",
    "odemeniz": "ödemeniz",
    "cekim": "çekim",
    "cekimler": "çekimler",
    "yatirim": "yatırım",
    "cuzdan": "cüzdan",
    "cuzdaniniz": "cüzdanınız",
    "cuzdaniniza": "cüzdanınıza",
    "guvenlik": "güvenlik",
    "dogrulama": "doğrulama",
    "dogrulayin": "doğrulayın",
    "dogrulandi": "doğrulandı",
    "sifre": "şifre",
    "sifreniz": "şifreniz",
    "sifrenizi": "şifrenizi",
    "sifremi": "şifremi",
    "giris": "giriş",
    "cikis": "çıkış",
    "hosgeldiniz": "hoş geldiniz",
    "lutfen": "lütfen",
    "tesekkur": "teşekkür",
    "tesekkurler": "teşekkürler",
    "musteri": "müşteri",
    "uyari": "uyarı",
    "baglanti": "bağlantı",
    "baglantiniz": "bağlantınız",
    "hesabiniz": "hesabınız",
    "hesabinizi": "hesabınızı",
    "basarisiz": "başarısız",
    "basarili": "başarılı",
    "guncelleme": "güncelleme",
    "guncellendi": "güncellendi",
    "ayarlarinizi": "ayarlarınızı",
    "ulasilamadi": "ulaşılamadı",
    "kullanici": "kullanıcı",
    "gecersiz": "geçersiz",
    "suresi": "süresi",
    "turkiye": "Türkiye",
    "istanbul": "İstanbul",
    "izmir": "İzmir",
    "cerez": "çerez",
    "sozlesme": "sözleşme",
    "onayla": "onayla",
    "tamamlandi": "tamamlandı",
    "gonderildi": "gönderildi",
    "ucret": "ücret",
    "ucreti": "ücreti",
}

EXEMPT_ASCII_WORDS: set[str] = {
    "kimlik",
    "iptal",
    "bildirimler",
    "ankara",
    "onayla",
}

# Classic literal machine-translation calques in EN -> TR SaaS / fintech / support copy
MT_CALQUE_RULES: list[tuple[str, str, str]] = [
    (
        r"\bprivacy policy\b",
        r"\bözel politika\b",
        "Use 'gizlilik politikası' instead of literal 'özel politika'.",
    ),
    (
        r"\bterms of service\b",
        r"\bservis şartları\b",
        "Prefer idiomatic 'hizmet şartları' or 'kullanım koşulları'.",
    ),
    (
        r"\bsupport ticket\b",
        r"\bdestek bileti\b",
        "Prefer 'destek talebi' over literal 'destek bileti' in Turkish UI.",
    ),
    (
        r"\bsubmit a ticket\b",
        r"\bbilet gönder\b",
        "Prefer 'destek talebi oluştur' over literal 'bilet gönder'.",
    ),
    (
        r"\breset your password\b",
        r"\bşifrenizi tekrar ayarlayın\b",
        "Prefer 'şifrenizi sıfırlayın'.",
    ),
    (
        r"\bmake sense\b",
        r"\bduyu yap",
        "Use 'mantıklı olmak' instead of literal 'duyu yapmak'.",
    ),
    (
        r"\btake a look\b",
        r"\bbir bakış al",
        "Use 'göz atın' instead of literal 'bir bakış al'.",
    ),
    (
        r"\bfree trial\b",
        r"\bbedava mahkeme\b",
        "Mistranslation! Use 'ücretsiz deneme'.",
    ),
    (
        r"\bcancel anytime\b",
        r"\bherhangi bir zaman iptal\b",
        "Prefer idiomatic 'istediğiniz zaman iptal edebilirsiniz'.",
    ),
    (
        r"\blog in\b|\bsign in\b",
        r"\biçeri gir\b",
        "Prefer 'giriş yapın' or 'oturum açın'.",
    ),
    (
        r"\bforgot password\b",
        r"\bşifreyi unuttun\b",
        "Prefer 'şifrenizi mi unuttunuz?' or 'şifremi unuttum'.",
    ),
    (
        r"\bcontact us\b",
        r"\bbize dokun\b",
        "Use 'bize ulaşın' or 'bizimle iletişime geçin'.",
    ),
]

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


def find_ascii_turkish_typos(text: str, allowlist: set[str] | None = None) -> list[tuple[str, str]]:
    """Return list of (found_word, suggested_turkish_word) for high-confidence missing diacritics."""
    extra_allow = allowlist or set()
    hits: list[tuple[str, str]] = []
    seen: set[str] = set()
    for match in WORD_RE.finditer(text):
        word = match.group(0)
        key = word.lower()
        if key in EXEMPT_ASCII_WORDS or key in extra_allow or key not in ASCII_TYPO_MAP:
            continue
        suggested = ASCII_TYPO_MAP[key]
        if word != suggested and key not in seen:
            # Preserve capitalization if original was capitalized
            if word[0].isupper() and suggested[0].islower():
                suggested = tr_upper(suggested[0]) + suggested[1:]
            if word == suggested:
                continue
            seen.add(key)
            hits.append((word, suggested))
    return hits


def find_untranslated_english_tokens(
    source: str,
    target: str,
    allowlist: set[str] | None = None,
) -> list[str]:
    """Find English UI words from the source that leaked unchanged into the Turkish target."""
    extra_allow = allowlist or set()
    src_tokens = {w.lower() for w in WORD_RE.findall(source)}
    found: list[str] = []
    seen: set[str] = set()
    for w in WORD_RE.findall(target):
        lw = w.lower()
        if lw in ALLOWLIST_IN_TR or lw in extra_allow or lw in seen:
            continue
        if lw in ENGLISH_UI_LEAKS and lw in src_tokens:
            seen.add(lw)
            found.append(w)
    return found


def find_mt_calques(source: str, target: str) -> list[tuple[str, str]]:
    """Detect literal machine-translation calques when source matches an EN idiom."""
    src_low = source.lower()
    tgt_low = tr_lower(target)
    hits: list[tuple[str, str]] = []
    for src_pat, tgt_pat, advice in MT_CALQUE_RULES:
        if re.search(src_pat, src_low) and re.search(tgt_pat, tgt_low):
            m = re.search(tgt_pat, tgt_low)
            hits.append((m.group(0) if m else tgt_pat, advice))
    return hits


def has_turkish_diacritics(text: str) -> bool:
    return bool(TURKISH_CHARS_RE.search(text))

"""
Gündem — haber yayınlarının kendi RSS akışlarından en önemli olayları çıkarır.

Yapay zekâ kullanmaz. Aynı olayı anlatan başlıkları birleştirir ve olayları,
kaç AYRI yayının haber yaptığına göre sıralar. Günde iki kez (08.00 ve 20.00),
önceki özetten bu yana öne çıkan olaylardan bir özet hazırlar.

Bir haber özete bir kez girer. Gösterilen haberler bir hafta hatırlanır; aynı konu
ancak yeni bir bilgi birkaç ayrı yayında birden çıkarsa "yeni gelişme" olarak döner.

takip.py her çalışmada guncelle() işlevini çağırır; kaynak listesi gundem.yaml'dadır.
Tek başına denemek için:  python gundem.py
"""
from __future__ import annotations

import html
import math
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlparse

import feedparser
import yaml
from bs4 import BeautifulSoup

TR_SAAT = timezone(timedelta(hours=3))
# Uygulamada görünen konular. Türkiye, ekonomi, kültür ve bilim-teknoloji haberleri de tanınır ama gösterilmez;
# tanınmasalardı dünya haberlerinin arasına karışırlardı. Türkçe genel yayınlar bu yüzden okunmaya devam eder.
KONULAR = ("dunya", "yapayzeka", "spor")

# Birleştirme eşikleri (gerçek başlıklarla ayarlandı)
ESIK_KATIL = 0.27          # başlık, olayın ortalamasına bu kadar benziyorsa katılır (olay büyüdükçe artar)
ESIK_TEK = 0.50            # ya da olaydaki tek bir başlığa bu kadar benziyorsa
ESIK_BIRLESTIR = 0.46      # iki olay birbirine bu kadar benziyorsa tek olaya indirilir
OLAY_PENCERE_SAAT = 30     # son haberi bundan eski olaya yeni haber eklenmez
YARI_OMUR_SAAT = 7         # bir haberin sıralamadaki ağırlığı bu sürede yarıya iner
YAYIN_BASINA_EN_FAZLA = 60 # bir akıştan en çok kaç haber alınsın
CIKTI_OLAY = 90            # uygulamaya gönderilecek en fazla (özete girmemiş) olay
OZET_SAKLA = 3             # en üstteki özet ve altında son 2 özet (haftanın özeti açıksa 14 tutulur: 7 gün)

# Tekrar önleme
OZET_SAATLERI = ("08:00", "20:00")
HAFIZA_GUN = 7             # özete girmiş haberler kaç gün hatırlansın
ESIK_AYNI = 0.34           # özete girmiş bir habere bu kadar benzeyen olay "aynı haber" sayılır (zamanla artar)
ESIK_YENI = 0.50           # gösterilen habere bundan çok benzeyen başlık "yeni gelişme" sayılmaz
ESIK_DIL = 0.30            # İngilizce olay, Türkçe olaya bu kadar benziyorsa aynı olaydır
# Özete girmek için en az kaç AYRI yayın? Az yayının izlediği konularda sınır daha düşüktür.
ESIK_KONU = {"gundem": 8, "dunya": 5, "ekonomi": 8, "yapayzeka": 2, "spor": 7, "tekirdag": 2}
TEKIRDAG_EN_FAZLA = 10       # bölge haberlerinden özete en çok kaçı girsin
HAFTA_HABER = 10           # haftanın özetinde kaç haber olsun


# ───────────────────────── metin ─────────────────────────

def sade(metin: str) -> str:
    metin = (metin or "").replace("İ", "i").replace("I", "ı").lower()
    return metin.translate(str.maketrans("ışğüöçâîû’‘´`", "isguocaiu''''"))


DURAK = set("""
ve ile icin bir bu su o da de ki mi mu ne en cok daha gibi kadar sonra once ama fakat ya veya hem her hic
olan oldu olarak olacak olmak ise iste yeni son dakika haberi haberleri haber dakikasi flas gelisme gelismesi
acikladi aciklama aciklamasi dedi diyor belli oldugu etti edildi ediyor eden edecek var yok iddia iddiasi
nasil neden nicin kim kimdir hangi kac nerede zaman bugun dun yarin gun gunu aralik ocak subat mart nisan mayis
haziran temmuz agustos eylul ekim kasim pazartesi sali carsamba persembe cuma cumartesi pazar
karsi uzerine uzerinden hakkinda tarafindan arasinda icinde dolayi gore beri ilk iki uc dort bes
video foto galeri canli izle ozel detay detaylar ortaya cikti geldi verdi aldi yapti
""".split())
DURAK_EN = set("""
the a an of to in on at for and or but with from by as is are was were be been has have had it its his her their this that
after before over under into out up down off not no new says say said more than about amid against between during while who what when
where why how will would could may might can us uk live updates update news video watch latest report reports world
""".split())
DURAK5 = {x[:5] for x in DURAK}

_GUN = re.compile(r"\b\d{1,2} (?:ocak|subat|mart|nisan|mayis|haziran|temmuz|agustos|eylul|ekim|kasim|aralik)(?: 20\d\d)?\b")
# Aynı kurumun iki adı tek kök sayılsın
_ES_AD = [(re.compile(r"\b(?:turkiye cumhuriyet )?merkez banka\w*"), "tcmb"), (re.compile(r"\bbasin ilan kurumu\w*"), "bik"),
          (re.compile(r"\bamerika birlesik devletleri\w*"), "abd"), (re.compile(r"\bbirlesmis milletler\w*"), "bm"),
          (re.compile(r"\bavrupa birligi\w*"), "ab"), (re.compile(r"\bsanli urfa"), "sanliurfa")]
_SOZCUK = re.compile(r"[a-z0-9]+(?:[.,][0-9]+)*(?:'[a-z]+)?")


def kokler(metin: str, dil: str = "tr") -> list[tuple[str, float]]:
    """Başlığı (kök, ağırlık) çiftlerine ayırır. Türkçe ekler, sözcüğün ilk 5 harfi alınarak atılır;
    özel ad ve sayılar olayı ayırt ettiği için daha ağır sayılır."""
    sonuc = []
    ham = re.findall(r"\S+", metin or "")
    buyuk = {sade(w).strip(".,:;!?\"'()[]“”«»…").split("'")[0] for i, w in enumerate(ham) if i and w[:1].isupper()}
    # bütün başlık büyük harfle (ya da Her Sözcük Büyük) yazılmışsa özel ad ayrımı yapılamaz
    if len(buyuk) > 0.75 * max(1, len(ham)):
        buyuk = set()
    duz = _GUN.sub(" ", sade(metin))            # "19 Aralık 2026" her haberde geçer, olayı ayırt etmez
    if dil == "tr":
        for rx, ad in _ES_AD:
            duz = rx.sub(ad, duz)
    for m in _SOZCUK.finditer(duz):
        s = m.group(0).split("'")[0].replace(",", ".")
        sayi = s[0].isdigit()
        if dil == "en":
            if s in DURAK_EN or (len(s) < 3 and not sayi):
                continue
            k = s if sayi else s[:6]
        else:
            if s in DURAK or (len(s) < 3 and not sayi):
                continue
            k = s if sayi else s[:5]
            if k in DURAK5 and s not in buyuk:
                continue
        sonuc.append((k, 1.35 if ((sayi and len(s) > 1) or s in buyuk) and not _YIL.fullmatch(s) else 1.0))
    return sonuc


_YIL = re.compile(r"20[23]\d")
_YERLER: set[str] = set()


def genel_mi(k: str) -> bool:
    """Yer adı, yıl, unvan ya da para birimi: ortak olması iki haberi aynı olay yapmaya yetmez."""
    if not _YERLER:
        _YERLER.update(_yer_kokleri())
        _YERLER.update(k for k, _ in kokler("ceo karar kararı başkan bakan genel müdür şirket yüzde milyon milyar trilyon dolar lira "
                                            "euro kişi toplantı mesaj uyarı ünlü dikkat kritik yıllık "
                                            # başlık kalıpları: ortak olmaları iki haberi aynı olay yapmaz ("yıla damga vuran 8 grafik")
                                            "damga vuran sosyal medya yürek yakan korkutan sevindiren acı haber flaş gelişme detaylar "
                                            "merak edilen dikkat çeken gündeme oturdu şok "
                                            "tekirdağ çorlu çerkezköy süleymanpaşa malkara edirne keşan kırklareli lüleburgaz babaeski trakya"))
    return k in _YERLER or bool(_YIL.fullmatch(k))


_ON_EK = re.compile(r"^\s*(?:son dakika(?: haberi| gelişmesi)?|flaş(?: gelişme| haber)?|canlı(?: anlatım| blog)?|"
                    r"özel haber|özel|video|foto galeri|breaking|live|watch)\s*[:!|–—-]+\s*", re.I)
_SON_EK = re.compile(r"\s*(?:\((?:güncellendi|güncelleme|video|foto)\)|[|–—-]\s*(?:son dakika(?: haberleri)?|video|foto galeri|"
                     r"ntv haber|ntv|trt haber|haberler|live updates?|dw[^|]{0,14}|bbc[^|]{0,14}|euronews|cnn türk))\s*$", re.I)


def basligi_temizle(b: str) -> str:
    b = re.sub(r"\s+", " ", html.unescape(BeautifulSoup(b or "", "html.parser").get_text(" ") if "<" in (b or "") else b or "")).strip()
    for _ in range(2):
        b = _SON_EK.sub("", _ON_EK.sub("", b)).strip()
    return b


# Pek çok sitenin her gün yayımladığı, haber değeri taşımayan arama sayfaları. Yayın sayısı yüksek
# çıktığı için süzülmezse listenin başına yerleşirler.
_DOLGU = re.compile(
    r"\b(?:burc|burclar|astroloj\w*|fal|ruya|namaz vakt\w*|ezan|iftar|sahur|imsak\w*|cuma mesaj\w*|hutbe\w*|yayin akis\w*|"
    r"reyting|hangi kanalda|saat kacta|sifresiz|canli izle|mac izle|muhtemel 11|ilk 11|iddaa|cilgin sayisal|sayisal loto|super loto|"
    r"sans topu|on numara|milli piyango|cekilis sonuc\w*|bulmaca|nobetci eczane|tarif\w*|indirim kod\w*|aktuel urun\w*|katalog\w*|"
    r"son bolum\w*|yeni bolum\w*|fragman\w*|kim milyoner|kac yasinda|nereli|kimdir|kimlerdir|ne demek|nasil yapilir|"
    r"cizgilik|karikatur\w*|bu hafta ne oldu|while you were sleeping|stories we loved|what we know|"
    r"(?:altin|doviz|dolar|euro|bitcoin|akaryakit|benzin|motorin) fiyatlari \d|bolum izle|full hd|eleme aday\w*|dokunulmazlik oyun\w*|odul oyunu\w*|deprem mi oldu|son depremler|sinav sonuc\w*|konuk edecek|konuk ediyor|mac(?:i|inin)? ne zaman|puan durumu|altin yorumu|"
    r"hava durumu|bugun hava|(?:altin|doviz|akaryakit|benzin) fiyatlari (?:bugun|ne kadar|kac|canli|guncel)|(?:gram|ceyrek) altin (?:bugun|ne kadar|kac)|dolar (?:ne kadar|kac)|euro (?:ne kadar|kac)|"
    r"is ilanlari|personel alim\w*|gazete mansetleri|gunun mansetleri|tarihte bugun|gunun sozu|resmi ilan\w*|"
    r"horoscope|wordle|crossword|quiz|recipe\w*|pictures of the (?:day|week)|in pictures|newsletter|podcast)\b")


def dolgu_mu(baslik: str, url: str = "") -> bool:
    b = sade(baslik)
    if _DOLGU.search(b):
        return True
    yol = urlparse(url).path.lower()
    return bool(re.search(r"/(?:astroloji|burclar|yazarlar|yazar|kose-yazi\w*|ilan\w*|galeri|video|foto\w*|tv-rehberi|"
                          r"lifestyle|crosswords|opinion|commentisfree)(?:/|$|-)", yol))


# ───────────────────────── konu ─────────────────────────

_YOL_KONU = [
    ("kultur", r"kultur|sanat|kultur-sanat|kultur-ve-sanat|kultur_sanat|magazin|sinema|muzik|dizi|diziler|televizyon|kitap|kelebek|"
               r"culture|film|movies|music|books|stage|tv|tv-and-radio|television-radio|entertainment|entertainment-arts|artanddesign|arts"),
    ("spor", r"spor|futbol|basketbol|voleybol|sport|sports|football"),
    ("ekonomi", r"ekonomi|finans|borsa|piyasa\w*|para|sirketler|emtia|doviz|is-dunyasi|economy|business|markets"),
    ("bilimtek", r"teknoloji|bilim|bilim-teknoloji|bilim-ve-teknoloji|bilim-teknik|uzay|science|technology|tech"),
    ("dunya", r"dunya|dis-haberler|uluslararasi|avrupa|ortadogu|amerika|asya|world|international"),
    ("gundem", r"gundem|siyaset|politika|turkiye|guncel|yasam|toplum|adalet|egitim|saglik|polis-adliye|son-dakika"),
]
_SOZ_KONU = [
    # "bir dizi görüşme" gibi kullanımlar karışmasın diye yalın "dizi" ve "film" aranmaz
    ("kultur", r"\b(?:dizisi\w*|dizinin|filmi\w*|filmler\w*|film festival\w*|gise rekor\w*|vizyona|sinema\w*|netflix\w*|disney\w*|hbo|exxen|mubi|"
               r"oscar\w*|altin kure|emmy|grammy|eurovision\w*|altin portakal|konser\w*|albumu\w*|sarkici\w*|sarkisi\w*|unlu oyuncu\w*|oyuncusu .{0,30}(?:dizi|film)\w*|"
               r"basrol\w*|yonetmen\w*|tiyatro\w*|sergisi\w*|muzikal\w*|o ses turkiye|masterchef\w*|survivor\w*|magazin\w*|nobel edebiyat|booker|"
               r"box office|movie\w*|premiere\w*|singer\w*|actor|actress|hollywood)\b"),
    ("spor", r"\b(?:super lig|galatasaray|fenerbahce|besiktas|trabzonspor|sampiyonlar ligi|avrupa ligi|konferans ligi|milli takim|"
             r"teknik direktor|transfer|gol|derbi|fifa|uefa|tff|euroleague|voleybol|basketbol|formula 1|olimpiyat\w*)\b"),
    ("ekonomi", r"\b(?:merkez bankasi|tcmb|faiz\w*|enflasyon\w*|borsa\w*|bist|dolar\w*|altin\w*|asgari ucret\w*|emekli maas\w*|zam\w*|"
                r"ihracat\w*|ithalat\w*|butce\w*|vergi\w*|kredi\w*|issizlik|tuik|fed|ecb|petrol\w*|bddk|spk)\b"),
    ("dunya", r"\b(?:abd|trump\w*|putin\w*|rusya\w*|ukrayna\w*|zelenski\w*|israil\w*|netanyahu\w*|gazze\w*|filistin\w*|iran\w*|irak\w*|"
              r"suriye\w*|cin|avrupa birligi|ab|nato|bm|almanya\w*|fransa\w*|ingiltere\w*|japonya\w*|hindistan\w*|pakistan\w*|"
              r"yunanistan\w*|beyaz saray|kremlin|lubnan\w*|yemen\w*|husi\w*|libya\w*|venezuela\w*)\b"),
    ("bilimtek", r"\b(?:yapay zeka\w*|openai|nasa|spacex|uzay\w*|iphone|apple|google|microsoft|samsung|bilim insan\w*|"
                 r"arastirmacilar|robot\w*|uydu\w*|siber)\b"),
]
_SOZ_KONU = [(k, re.compile(r)) for k, r in _SOZ_KONU]
_KULTUR = _SOZ_KONU[0][1]


# Yapay zekâ haberi mi? (tek bir şirketin borsa haberi girmesin diye çip üreticileri listede yok)
_YZ = re.compile(r"\b(?:yapay zeka\w*|openai\w*|chatgpt\w*|gpt-?[4-9]\w*|anthropic\w*|antropic\w*|deepseek\w*|deepmind\w*|"
                 r"gemini\w*|copilot\w*|perplexity\w*|midjourney\w*|grok\w*|xai|llms?|buyuk dil model\w*|makine ogrenme\w*|"
                 r"derin ogrenme\w*|sohbet robot\w*|artificial intelligence|machine learning|chatbots?|superintelligence|"
                 r"ai|a\.i)\b|(?<![\w-])claude\b")


def yz_mi(baslik: str) -> bool:
    return bool(_YZ.search(sade(baslik)))


def konu_bul(url: str, baslik: str, etiketler: list[str], akis_konusu: str | None) -> dict[str, float]:
    """Haberin konusuna dair oylar: adresteki bölüm adı en güçlü işarettir."""
    oy: dict[str, float] = defaultdict(float)
    p = urlparse(url)
    if "spor" in p.netloc:
        oy["spor"] += 3
    parcalar = [x for x in sade(p.path).split("/") if x][:3]
    for k, r in _YOL_KONU:
        rx = re.compile(r"(?:" + r + r")(?:-haber\w*)?$")
        if any(rx.match(x) for x in parcalar[:-1] or parcalar[:1]):
            oy[k] += 2
            break
    for e in etiketler[:3]:
        for k, r in _YOL_KONU:
            if re.fullmatch(r, sade(e).replace(" ", "-")):
                oy[k] += 1.5
                break
    if akis_konusu:
        oy[akis_konusu] += 1.5
    b = sade(baslik)
    for k, rx in _SOZ_KONU:
        if rx.search(b):
            oy[k] += 1
    # "gündem" çoğu sitede genel bölümdür; daha belirli bir işaret varsa onu bastırmasın
    if oy.get("gundem") and len(oy) > 1:
        oy["gundem"] *= 0.4
    return dict(oy) or {"gundem": 0.5}


# ───────────────────────── akış okuma ─────────────────────────

def _tarih(e, simdi: datetime) -> datetime:
    t = e.get("published_parsed") or e.get("updated_parsed")
    if not t:
        return simdi
    try:
        d = datetime(*t[:6], tzinfo=timezone.utc)
    except ValueError:
        return simdi
    if d > simdi + timedelta(minutes=10):        # bazı siteler Türkiye saatini "GMT" diye yazıyor
        d -= timedelta(hours=3)
    return min(d, simdi)


def arama_adresi(sorgu: str) -> str:
    return f"https://news.google.com/rss/search?q={quote(sorgu + ' when:1d')}&hl=tr&gl=TR&ceid=TR:tr"


# Bölge aramasında çıkan ama haber olmayan sayfalar
_YEREL_DOLGU = re.compile(r"\b(?:nobetci eczane\w*|hava durumu|namaz|imsakiye|ezan|satilik|kiralik|icra\w*|is ilan\w*|personel alim\w*|"
                          r"vefat eden\w*|cenaze ilan\w*|sahibinden|resmi ilan\w*|ihale ilan\w*|yol tarifi|nerede|canli mac|mac sonucu)\b")


def yer_deseni(kaynaklar: list[dict]) -> re.Pattern | None:
    """Arama satırlarındaki yer adları; "Ergene" yazınca "Ergenekon" eşleşmesin diye sözcük bütün aranır."""
    l = [sade(x.strip(' "()')) for k in kaynaklar if k.get("tur") == "arama" for x in k["ara"].split(" OR ")]
    return re.compile(r"\b(?:" + "|".join(map(re.escape, l)) + r")(?:l[iu](?:lar|ler)?|spor)?\b") if l else None


def yerel_yayin(ad: str) -> str | None:
    """Google aramasındaki yayın adı. Sosyal medya gönderileri alınmaz; ajans haberini aynen basan
    Haberler ve Son Dakika siteleri tek yayın sayılır."""
    if re.search(r"instagram|facebook|youtube|tiktok|twitter|^x$", ad, re.I):
        return None
    return "Haberler.com" if re.fullmatch(r"(?:haberler|son ?dakika)(?:\.com)?", sade(ad)) else ad


def akis_oku(k: dict, al, simdi: datetime, yedek: bool = False) -> list[dict]:
    """Yayının RSS akışını okur. yedek=True: site bulut sunucularını engelliyorsa son 1 günün
    haberleri Google Haberler'in o siteye ait listesinden alınır (başlık yine yayının kendi başlığıdır)."""
    arama = k.get("tur") == "arama"             # bölge haberleri: Google Haberler'de yer adıyla arama
    adres = arama_adresi(k["ara"]) if arama else arama_adresi("site:" + k["yedek"]) if yedek else k["url"]
    yer = yer_deseni([k])
    a = feedparser.parse(al(adres))
    if not a.entries:
        raise ValueError("akışta haber yok")
    sonuc = []
    for e in a.entries[:100 if yedek or arama else YAYIN_BASINA_EN_FAZLA]:
        baslik, url = e.get("title", ""), (e.get("link") or "").strip()
        yayin = k["ad"]
        if arama:
            yayin = yerel_yayin(((e.get("source") or {}).get("title") or "").strip() or "Google Haberler")
            if not yayin:
                continue
        if yedek or arama:
            baslik = re.sub(r"\s+-\s+[^-]{1,40}$", "", baslik)      # Google başlığın sonuna " - Yayın adı" ekler
        baslik = basligi_temizle(baslik)
        if len(baslik) < 15 or not url.startswith("http") or dolgu_mu(baslik, url):
            continue
        if arama and (_YEREL_DOLGU.search(sade(baslik)) or not yer.search(sade(baslik))):
            continue                            # yer adı başlıkta geçmiyorsa haber o bölgenin değildir
        t = _tarih(e, simdi)
        if t < simdi - timedelta(hours=24):
            continue
        ozet = re.sub(r"\s+", " ", BeautifulSoup(e.get("summary", "") or "", "html.parser").get_text(" ")).strip()[:220]
        etiketler = [x.get("term") or "" for x in e.get("tags") or [] if isinstance(x, dict)]
        sonuc.append({"yayin": yayin, "grup": k.get("grup") or yayin, "dil": "yr" if arama else k.get("dil", "tr"), "baslik": baslik,
                      "url": url, "t": t, "ozet": "" if yedek or arama else ozet,
                      "oy": konu_bul(url, baslik, etiketler, "bilimtek" if k.get("suz") else k.get("konu")),
                      "yz": k.get("konu") == "yapayzeka" and not k.get("suz") or yz_mi(baslik)})
    return sonuc


def hepsini_oku(kaynaklar: list[dict], al, simdi: datetime) -> tuple[list[dict], list[dict]]:
    def bir(k):
        d = {"ad": k["ad"], "url": arama_adresi(k["ara"]) if k.get("tur") == "arama" else k["url"], "konu": k.get("konu") or "gundem", "haber": 0, "hata": None}
        h = []
        try:
            h = akis_oku(k, al, simdi)
        except Exception as e:
            d["hata"] = re.sub(r"https?://\S+\s*", "", str(e))[:120] or type(e).__name__
            if k.get("yedek"):
                try:
                    h = akis_oku(k, al, simdi, yedek=True)
                    d["yedek"], d["hata"] = d["hata"], None      # asıl akışın hatası not olarak kalsın
                except Exception:
                    d["hata"] += " · yedek de okunamadı"
        d["haber"] = len(h)
        if h:
            d["yeni"] = _yaz(max(x["t"] for x in h))
        if k.get("suz"):                          # teknoloji yayınından yalnızca yapay zekâ haberleri alınır
            h = [x for x in h if x["yz"]]
        return h, d
    with ThreadPoolExecutor(max_workers=10) as h:
        cikti = list(h.map(bir, kaynaklar))
    haberler, gorulen = [], set()
    for l, _ in cikti:
        for x in l:
            anahtar = (x["dil"] == "yr", x["url"].split("?")[0].split("#")[0])
            if anahtar not in gorulen:
                gorulen.add(anahtar)
                haberler.append(x)
    return haberler, [d for _, d in cikti]


# ───────────────────────── olaylara ayırma ─────────────────────────

class Vektorler:
    """TF-IDF: her yerde geçen sözcük (Türkiye, bakan…) az, olaya özgü sözcük çok ağırlık alır."""

    def __init__(self, basliklar: list[tuple[str, str]]):
        self.df: dict[str, Counter] = {"tr": Counter(), "en": Counter(), "yr": Counter()}
        self.n: Counter = Counter()
        for dil, b in basliklar:
            self.n[dil] += 1
            self.df[dil].update({k for k, _ in kokler(b, dil)})

    def idf(self, k: str, dil: str) -> float:
        n = max(self.n[dil], 60)
        return math.log((n + 1) / (self.df[dil][k] + 0.5))

    def vektor(self, baslik: str, ozet: str, dil: str) -> dict[str, float]:
        v: dict[str, float] = defaultdict(float)
        for k, a in kokler(baslik, dil):
            v[k] = max(v[k], a)
        for k, a in kokler(ozet, dil):
            v[k] = max(v[k], 0.35 * a)          # açıklama yalnızca destekler, tek başına birleştirmez
        v = {k: a * self.idf(k, dil) for k, a in v.items()}
        boy = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {k: x / boy for k, x in v.items()}


def carpim(a: dict, b: dict) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(k, 0.0) for k, x in a.items())


class Olay:
    __slots__ = ("kayit", "vek", "top", "yayin", "df")

    def __init__(self, kayit: dict):
        self.kayit, self.vek, self.top, self.yayin, self.df = kayit, [], defaultdict(float), [], Counter()

    def vektor_ekle(self, v: dict, yayin: str = ""):
        self.vek.append(v)
        self.yayin.append(yayin)
        self.df.update(v.keys())
        for k, x in v.items():
            self.top[k] += x

    def baskalari(self, yayin: str) -> tuple[dict, list, Counter]:
        """Olayın, verilen yayının kendi başlıkları dışında kalan kısmı. Bir yayın aynı kalıpla başlayan dizi
        başlıkları atar ("Ruşen Çakır yorumladı: …", "X yazdı: …"); bunlar kendi aralarında olay kurmasın ve
        o kalıptaki adı taşıyan ilgisiz haberleri (ör. Uğurcan Çakır) içine çekmesin."""
        if not yayin or yayin not in self.yayin:
            return self.top, self.vek, self.df
        top, vek, df = defaultdict(float), [], Counter()
        for v, y in zip(self.vek, self.yayin):
            if y != yayin:
                vek.append(v)
                df.update(v.keys())
                for k, x in v.items():
                    top[k] += x
        return top, vek, df

    def benzerlik(self, v: dict, yayin: str = "") -> tuple[float, float, dict, Counter, int]:
        top, vek, df = self.baskalari(yayin)
        boy = math.sqrt(sum(x * x for x in top.values())) or 1.0
        return carpim(v, top) / boy, max((carpim(v, u) for u in vek[-14:]), default=0.0), top, df, len(vek)

    def merkez(self) -> dict:
        boy = math.sqrt(sum(x * x for x in self.top.values())) or 1.0
        return {k: x / boy for k, x in self.top.items()}


_TAKIM: set[str] = set()
CEKIRDEK_BASLIK = 4      # bu kadar ya da daha çok başlıklı olayda, olaya katılmak için ortak kökler en az iki başlıkta geçmeli


def _takim_kokleri() -> set[str]:
    if not _TAKIM:
        _TAKIM.update(k for k, _ in kokler("galatasaray fenerbahçe beşiktaş trabzonspor aslan cimbom kanarya kartal fırtına "
                                            "sarı-kırmızı sarı-lacivert siyah-beyaz bordo-mavi sarı kırmızı lacivert siyah beyaz bordo mavi"))
    return _TAKIM


def _ortak(v: dict, top: dict, vek: Vektorler, dil: str, df: Counter | None = None, n: int = 0) -> int:
    """İki tarafta da geçen, ayırt edici (sık geçmeyen) kök sayısı. Yer adları ve yıllar sayılmaz.
    Büyük takımların adları en çok bir kez sayılır: "Galatasaray'da ayrılık" ile "Fenerbahçe'de ayrılık" ya da
    takımların ortak sponsor haberi, takım adı yüzünden aynı olay olmasın. Olay üç ya da daha çok başlıklıysa
    yalnızca en az iki başlığında geçen kökler sayılır: tek bir başlığın sözcüğü (ör. "sosyal medyadan veda etti")
    ilgisiz haberi ("Valilik sosyal medyadan ilan etti") olaya bağlamasın. (Bu sayı küçük olaylarda uygulanmaz:
    "Dursun Özbek" ile "Özbek" gibi farklı yazılışlar ayrı kalmasın.)"""
    takimlar, takim, say = _takim_kokleri(), False, 0
    for k in v:
        if k not in top or vek.idf(k, dil) <= 2.2 or (dil != "en" and genel_mi(k)):
            continue
        if df is not None and n >= CEKIRDEK_BASLIK and df[k] < 2:
            continue
        if k in takimlar:
            if takim:
                continue
            takim = True
        say += 1
    return say


def _ayirt_ediciler(v: dict, vek: Vektorler, dil: str, sinir: float) -> list[str]:
    """Aday aramada kullanılacak kökler. Büyük bir olayda olayın sözcükleri her başlıkta geçip sıradanlaşır;
    bu yüzden en ağır dört kök, ne kadar sık geçerse geçsin her zaman kullanılır."""
    agir = set(sorted(v, key=lambda k: -v[k])[:4])
    return [k for k in v if k in agir or vek.idf(k, dil) > sinir]


def olaylara_ayir(haberler: list[dict], eski: list[dict], simdi: datetime) -> list[dict]:
    """Yeni haberleri eldeki olaylara ekler, uymayanlardan yeni olay açar."""
    vek = Vektorler([(h["dil"], h["baslik"]) for h in haberler]
                    + [(o["dil"], x["b"]) for o in eski for x in o["kaynaklar"]])
    olaylar: list[Olay] = []
    dizin: dict[str, dict[str, set[int]]] = {"tr": defaultdict(set), "en": defaultdict(set), "yr": defaultdict(set)}

    def dizine_yaz(i: int, v: dict, dil: str):
        for k in v:
            dizin[dil][k].add(i)

    bilinen = set()
    for o in eski:
        ol = Olay(o)
        for x in o["kaynaklar"]:
            bilinen.add((o["dil"], x["u"].split("?")[0]))
            v = vek.vektor(x["b"], "", o["dil"])
            ol.vektor_ekle(v, x.get("y", ""))
            dizine_yaz(len(olaylar), v, o["dil"])
        olaylar.append(ol)

    for h in sorted(haberler, key=lambda h: h["t"]):
        if (h["dil"], h["url"].split("?")[0]) in bilinen:
            continue
        v, dil = vek.vektor(h["baslik"], h["ozet"], h["dil"]), h["dil"]
        adaylar = Counter()
        for k in _ayirt_ediciler(v, vek, dil, 1.6):
            adaylar.update(dizin[dil].get(k, ()))
        en_iyi, puan, engelli = None, 0.0, False
        for i, _ in adaylar.most_common(60):
            ol = olaylar[i]
            if h["t"] - _oku(ol.kayit["son"]) > timedelta(hours=OLAY_PENCERE_SAAT):
                continue
            # kalabalık olay (ör. günlerce süren soruşturma) ilgisiz haberleri de çekmesin
            esik = ESIK_KATIL + min(0.10, 0.005 * max(0, len(ol.vek) - 6))
            uyar = lambda ort, tek, top, df, n: (ort >= esik or tek >= ESIK_TEK) and (tek >= 0.62 or _ortak(v, top, vek, dil, df, n) >= 2)
            ort, tek, *kalan = ol.benzerlik(v)
            if not uyar(ort, tek, *kalan) or max(ort, tek * 0.8) <= puan:
                continue
            en_iyi, puan = i, max(ort, tek * 0.8)
            # aynı yayının kendi başlıkları çıkarılınca da uymalı: dizi başlıkları ("Ruşen Çakır yorumladı: …")
            # kendi aralarında olay kurmasın, kalıptaki adı taşıyan ilgisiz haberi (Uğurcan Çakır) çekmesin
            engelli = h["yayin"] in ol.yayin and not uyar(*ol.benzerlik(v, h["yayin"]))
        if en_iyi is not None and engelli:       # en uygun olay engellendiyse ikinci uyguna kayma, yeni olay aç
            en_iyi = None
        if en_iyi is None:
            en_iyi = len(olaylar)
            olaylar.append(Olay({"id": _kimlik(h["url"]), "dil": dil, "ilk": _yaz(h["t"]), "son": _yaz(h["t"]),
                                 "gorulme": _yaz(simdi), "oy": {}, "kaynaklar": []}))
        _haber_ekle(olaylar[en_iyi], h, v)
        olaylar[en_iyi].kayit["eklendi"] = _yaz(simdi)      # en son hangi çalışmada yeni haber geldi
        dizine_yaz(en_iyi, v, dil)

    # İki ayrı olay olarak büyümüş aynı haberi birleştir
    sirali = sorted(range(len(olaylar)), key=lambda i: -len(olaylar[i].kayit["kaynaklar"]))
    yutulan: set[int] = set()
    for i in sirali:
        if i in yutulan or len(olaylar[i].kayit["kaynaklar"]) < 2:
            continue
        a = olaylar[i]
        dil, m = a.kayit["dil"], a.merkez()
        adaylar = Counter()
        for k in _ayirt_ediciler(m, vek, dil, 2.2):
            adaylar.update(dizin[dil].get(k, ()))
        for j, _ in adaylar.most_common(40):
            if j == i or j in yutulan or olaylar[j].kayit["dil"] != dil:
                continue
            b = olaylar[j]
            yakin = carpim(m, b.merkez())
            uyar = yakin >= ESIK_BIRLESTIR and (yakin >= 0.62 or _ortak(b.top, a.top, vek, dil) >= 2)
            # tek yayının başlıklarından oluşan olay, o yayının öteki başlıkları üzerinden bağlanmasın
            tek_yayin = set(b.yayin)
            if uyar and len(tek_yayin) == 1 and tek_yayin <= set(a.yayin):
                atop = a.baskalari(next(iter(tek_yayin)))[0]
                boy = math.sqrt(sum(x * x for x in atop.values())) or 1.0
                yakin2 = carpim(b.merkez(), atop) / boy if atop else 0.0
                uyar = yakin2 >= ESIK_BIRLESTIR and (yakin2 >= 0.62 or _ortak(b.top, atop, vek, dil) >= 2)
            if uyar \
                    and abs(_oku(a.kayit["son"]) - _oku(b.kayit["son"])) < timedelta(hours=OLAY_PENCERE_SAAT):
                _birlestir(a, b)
                yutulan.add(j)
    return [o.kayit for i, o in enumerate(olaylar) if i not in yutulan]


def _haber_ekle(ol: Olay, h: dict, v: dict):
    o, t = ol.kayit, _yaz(h["t"])
    o["ilk"], o["son"] = min(o["ilk"], t), max(o["son"], t)
    for k, x in h["oy"].items():
        o["oy"][k] = round(o["oy"].get(k, 0) + x, 2)
    ol.vektor_ekle(v, h["yayin"])
    kayit = {"y": h["yayin"], "g": h["grup"], "b": h["baslik"], "u": h["url"], "t": t}
    if h.get("yz"):
        kayit["yz"] = 1
    o["kaynaklar"].append(kayit)


def _birlestir(a: Olay, b: Olay):
    x, y = a.kayit, b.kayit
    if y["gorulme"] < x["gorulme"]:
        x["id"], x["gorulme"] = y["id"], y["gorulme"]
    for alan in ("ozette", "eklendi"):
        if y.get(alan) and (not x.get(alan) or y[alan] > x[alan]):
            x[alan] = y[alan]
    x["ilk"], x["son"] = min(x["ilk"], y["ilk"]), max(x["son"], y["son"])
    for k, v in y["oy"].items():
        x["oy"][k] = round(x["oy"].get(k, 0) + v, 2)
    x["kaynaklar"] += y["kaynaklar"]
    for v, y in zip(b.vek, b.yayin):
        a.vektor_ekle(v, y)


def _kimlik(url: str) -> str:
    import hashlib
    return hashlib.sha1(url.encode()).hexdigest()[:10]


def _yaz(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _oku(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


# ───────────────────────── önem ─────────────────────────

def yayin_sayisi(o: dict) -> int:
    return len({x["y"] for x in o["kaynaklar"]})


def bolumu(o: dict, takimlar: re.Pattern | None = None) -> str | None:
    """Uygulamada hangi başlık altında görünecek? None: gösterilmez. İngilizce haberler yalnızca yapay zekâ konusunda
    görünür; kültür, bilim-teknoloji, kaza ve asayiş haberleri ile takımlar dışındaki spor haberleri hiç görünmez."""
    k = konusu(o)
    if k not in KONULAR or o["dil"] == "en" and k != "yapayzeka" or k in ("gundem", "tekirdag") and asayis_mi(o) \
            or k == "spor" and takimlar and not takim_mi(o, takimlar):
        return None
    return k


def takim_deseni(ayar: dict) -> re.Pattern | None:
    """gundem.yaml'daki spor_yalniz listesi: yalnızca bu adlar geçen spor haberleri alınır. Liste boşsa hepsi."""
    l = [sade(str(x)).strip() for x in ayar.get("spor_yalniz") or [] if str(x).strip()]
    return re.compile(r"\b(?:" + "|".join(map(re.escape, l)) + ")") if l else None


def takim_mi(o: dict, desen: re.Pattern) -> bool:
    """Haberi veren yayınların yarısı (ya da en az üçü) veya haberin başlığı bu takımlardan birini anıyor mu?
    Üç yayın yeter: "Salah'ın adı Trabzon'da caddeye verildi" başlıklarının çoğunda takım değil şehir adı geçer."""
    yayin = {x["y"] for x in o["kaynaklar"]}
    anan = {x["y"] for x in o["kaynaklar"] if desen.search(sade(x["b"]))}
    return len(anan) * 2 >= len(yayin) or len(anan) >= 3 or bool(desen.search(sade(temsil_basligi(o)["b"])))


_ASAYIS = re.compile(
    r"\b(?:cinayet\w*|oldurul\w*|oldurdu\w*|olduren|katil(?:i|in|inin|ler\w*|zanlisi)?|bicak\w*|kavga\w*|uyusturucu\w*|kacakci\w*|hirsiz\w*|gasp\w*|yagma\w*|dolandir\w*|yasa ?disi|"
    r"huzur (?:denetim|uygulama)\w*|asayis\w*|kirmizi bulten\w*|firari\w*|suc orgut\w*|cete\w*|cese[dt]\w*|cansiz beden\w*|olu bulun\w*|"
    r"kaza(?:si|da|sinda|sindan|dan|lar|larda|ya|yi)?|carpist\w*|carpti|carpan|devril\w*|takla atti|ucuruma|dereye dus\w*|suya dus\w*|bogul\w*|"
    r"alev alev|alev aldi|yangin\w*|zehirlen\w*|tecavuz\w*|istismar\w*|taciz\w*|darp\w*|supheli\w*|yakalandi\w*|ele gecirildi|kacak (?:icki|sigara|alkol|akaryakit)\w*|"
    r"silahli saldiri\w*|duzensiz gocmen\w*|kacak gocmen\w*|yarali\w*|yaralandi\w*|gocuk\w*|tabancayla)\b")
# Bunlar geçiyorsa olay sıradan bir kaza ya da adli vaka değildir
_KAMUSAL = re.compile(
    r"\b(?:erdogan\w*|cumhurbaskan\w*|belediye\w*|milletvekil\w*|chp\w*|akp\w*|ak parti\w*|mhp\w*|dem parti\w*|iyi parti\w*|yeni parti\w*|tbmm\w*|meclis\w*|"
    r"gazeteci\w*|hakim\w*|savci(?!lig|lik)\w*|anayasa\w*|aym|dink|katliam\w*|teror\w*|pkk\w*|feto\w*|isid|deas\w*|sehit\w*|protesto\w*|sendika\w*|"
    r"deprem\w*|sel|orman yangin\w*)\b")
_SAYI_AD = {"bes": 5, "alti": 6, "yedi": 7, "sekiz": 8, "dokuz": 9, "on": 10}
_OLUM = re.compile(r"\b(\d{1,4}|bes|alti|yedi|sekiz|dokuz|on)(?: (?:kisi\w*|isci\w*|cocu\w*|ogrenci\w*|yolcu\w*|can))? "
                   r"(?:olu\b|oldu\b|hayatini kaybet\w*|yasamini yitir\w*|can ver\w*|can kaybi\w*)")


# Yerel haberde bu sözcükler hemen her zaman adli olaydır; ülke haberinde siyasi soruşturma da olabilir
_YEREL_ASAYIS = re.compile(r"\b(?:tutuklan\w*|tutuklama\w*|zanli\w*|gozalti\w*|operasyon\w*|narkotik\w*|jandarma\w*|alkollu|ehliyetsiz|muebbet\w*|suclu\w*|mahkemesi)\b")


def asayis_mi(o: dict) -> bool:
    """Kaza, yangın, cinayet, operasyon gibi adli olay mı? Siyasi ve kamusal davalar, doğal afetler ve
    en az 5 kişinin öldüğü olaylar bu sayılmaz."""
    yayin, adli, kamusal, olum = {x["y"] for x in o["kaynaklar"]}, set(), set(), 0
    for x in o["kaynaklar"]:
        b = sade(x["b"])
        if _ASAYIS.search(b) or o["dil"] == "yr" and _YEREL_ASAYIS.search(b):
            adli.add(x["y"])
        if _KAMUSAL.search(b):
            kamusal.add(x["y"])
        olum += any((_SAYI_AD.get(m) or int(m)) >= 5 for m in _OLUM.findall(b) if m in _SAYI_AD or m.isdigit())
    return len(adli) * 2 >= len(yayin) and len(kamusal) * 3 < len(yayin) and olum * 4 < len(o["kaynaklar"])


def agirlikli_sayi(o: dict, simdi: datetime | None = None, yari_omur: float = YARI_OMUR_SAAT) -> float:
    """Ayrı yayın sayısı. Aynı sahibin ikinci yayını 0,4 sayılır. simdi verilirse eski haberin ağırlığı azalır."""
    yayin: dict[str, tuple[str, float]] = {}
    for x in o["kaynaklar"]:
        a = 1.0 if simdi is None else 0.5 ** (max(0.0, (simdi - _oku(x["t"])).total_seconds() / 3600) / yari_omur)
        if x["y"] not in yayin or yayin[x["y"]][1] < a:
            yayin[x["y"]] = (x["g"], a)
    gruplar = defaultdict(list)
    for g, a in yayin.values():
        gruplar[g].append(a)
    return sum(l[0] + 0.4 * sum(l[1:]) for l in (sorted(v, reverse=True) for v in gruplar.values()))


def konusu(o: dict) -> str:
    if o["dil"] == "yr":
        return "tekirdag"
    if sum(1 for x in o["kaynaklar"] if x.get("yz")) * 2 > len(o["kaynaklar"]):
        return "yapayzeka"                   # başlıkların yarısından çoğu yapay zekâdan söz ediyor
    if o["dil"] == "en":
        return "dunya"
    # film ya da dizi haberi ekonomi sayfasında çıksa da kültür haberidir (ör. gişe rekoru)
    if sum(1 for x in o["kaynaklar"] if _KULTUR.search(sade(x["b"]))) * 2 > len(o["kaynaklar"]):
        return "kultur"
    return max(o["oy"].items(), key=lambda kv: (kv[1], kv[0] != "gundem"))[0] if o["oy"] else "gundem"


_BAGIRAN = re.compile(r"[!]|\b(?:şok|bomba|flaş|olay|kritik|müjde|dikkat|son dakika|resmen|işte|gündem oldu|ortalık karıştı)\b", re.I)


def temsil_basligi(o: dict) -> dict:
    """Olayı en iyi anlatan başlık: ötekilere en çok benzeyen, abartısız ve soru olmayan."""
    ks = o["kaynaklar"][-40:]
    if len(ks) == 1:
        return ks[0]
    vek = Vektorler([(o["dil"], x["b"]) for x in ks])
    vs = [vek.vektor(x["b"], "", o["dil"]) for x in ks]
    # olayın içinde SIK geçen sözcükler önemlidir; bu yüzden burada idf yerine yaygınlık kullanılır.
    # Yaygınlık kaç ayrı yayında geçtiğiyle ölçülür: bir yayının kalıplaşmış dizi başlıkları öne çıkmasın.
    sik = Counter()
    for y in {x["y"] for x in ks}:
        sik.update({k for x, v in zip(ks, vs) if x["y"] == y for k in v})

    def puan(i: int) -> float:
        b, v = ks[i]["b"], vs[i]
        p = sum(sik[k] for k in v) / (len(v) + 2) / len(ks)
        if _BAGIRAN.search(b):
            p *= 0.6
        if b.rstrip().endswith("?") or "..." in b or "…" in b:
            p *= 0.6
        if len(b) > 120 or len(b) < 30:
            p *= 0.75
        if b.isupper():
            p *= 0.5
        if "news.google.com" in ks[i]["u"]:
            p *= 0.7                        # yayının kendi adresini veren başlık yeğlenir
        return p
    return ks[max(range(len(ks)), key=puan)]


# ───────────────────────── aynı haber iki kez çıkmasın ─────────────────────────

def _bosluksuz(b: str) -> str:
    return re.sub(r"\bu\.?s\.?(?=\W|$)", "us", re.sub(r"\bu\.?k\.?(?=\W|$)", "uk", b, flags=re.I), flags=re.I)


def _turkceye(baslik: str, sozluk: dict[str, list[str]]) -> tuple[dict[str, float], set[str]]:
    """İngilizce başlığı Türkçe köklere çevirir: sözlükte olan sözcük → karşılığı, özel ad ve sayı → kendisi.
    İkinci değer, olayı ayırt eden ad ve sayılardır."""
    v, adlar = {}, set()
    for i, ham in enumerate(_bosluksuz(baslik).split()):
        w = sade(ham).strip(".,:;!?\"'()[]“”«»…$").split("'")[0]
        if not w:
            continue
        if w in sozluk:
            for k in sozluk[w]:
                v[k] = max(v.get(k, 0), 1.0)
        elif w[0].isdigit():
            k = re.sub(r"[^0-9.]", "", w.replace(",", "."))
            if len(k) > 1:
                v[k] = 1.35
                adlar.add(k)
        elif ham[:1].isupper() and i and len(w) > 3 and w not in DURAK_EN:
            for parca in w.split("-"):
                if len(parca) > 3:
                    v[parca[:5]] = 1.35
                    adlar.add(parca[:5])
    return v, adlar


def dilleri_esle(olaylar: list[dict]) -> dict[str, str]:
    """İngilizce olay kimliği → aynı olayı anlatan Türkçe olayın kimliği. Olaylar birleştirilmez, yalnızca bağlanır;
    yanlış bir eşleşme böylece kalıcı olmaz."""
    sozluk = _sozluk_yukle()
    tr = [o for o in olaylar if o["dil"] == "tr"]
    en = [o for o in olaylar if o["dil"] == "en"]
    if not tr or not en:
        return {}
    vek = Vektorler([("tr", x["b"]) for o in tr for x in o["kaynaklar"]])
    merkez, dizin = [], defaultdict(set)
    for i, o in enumerate(tr):
        ol = Olay(o)
        for x in o["kaynaklar"]:
            ol.vektor_ekle(vek.vektor(x["b"], "", "tr"))
        merkez.append(ol.merkez())
        for k in merkez[-1]:
            dizin[k].add(i)
    sonuc = {}
    for o in en:
        top, ad_say = defaultdict(float), Counter()
        for x in o["kaynaklar"]:
            v, adlar = _turkceye(x["b"], sozluk)
            ad_say.update(adlar)
            for k, a in v.items():
                top[k] += a * vek.idf(k, "tr")
        boy = math.sqrt(sum(x * x for x in top.values())) or 1.0
        m = {k: x / boy for k, x in top.items()}
        en_iyi, puan = None, 0.0
        for i, _ in Counter(i for k in m for i in dizin.get(k, ())).most_common(40):
            if abs(_oku(tr[i]["son"]) - _oku(o["son"])) > timedelta(hours=OLAY_PENCERE_SAAT):
                continue
            ortak = [k for k in m if merkez[i].get(k, 0) > 0.08 and vek.idf(k, "tr") > 2.2 and not genel_mi(k)]
            p = carpim(m, merkez[i])
            # ortak özel ad ya da sayı varsa iki, yoksa üç ayırt edici sözcük aranır
            if p > puan and p >= ESIK_DIL and (len(ortak) >= 2 and any(k in ad_say for k in ortak) or len(ortak) >= 3):
                en_iyi, puan = tr[i]["id"], p
        if en_iyi:
            sonuc[o["id"]] = en_iyi
    return sonuc


def dilleri_bagla(olaylar: list[dict]) -> list[dict]:
    """Eşleşen İngilizce olayların yayınlarını Türkçe olaya ekler (kopya üzerinde; kayıt değişmez)."""
    es = dilleri_esle(olaylar)
    ek = defaultdict(list)
    for o in olaylar:
        if o["id"] in es:
            ek[es[o["id"]]].append(o)
    sonuc = []
    for o in olaylar:
        if o["id"] in es:
            continue
        if o["id"] in ek:
            o = dict(o, kaynaklar=o["kaynaklar"] + [dict(x, dil="en") for e in ek[o["id"]] for x in e["kaynaklar"]],
                     parcalar=[o["id"]] + [e["id"] for e in ek[o["id"]]],
                     eklendi=max([o.get("eklendi", "")] + [e.get("eklendi", "") for e in ek[o["id"]]]),
                     ozette=max([o.get("ozette") or ""] + [e.get("ozette") or "" for e in ek[o["id"]]]) or None)
        sonuc.append(o)
    return sonuc


def _genel(o: dict) -> dict:
    return dict(o, dil="tr") if o["dil"] == "yr" else o


class Hafiza:
    """Son bir haftada özete girmiş haberler. Olay kaydı silinse ya da haber ikiye bölünse bile tanınır."""

    def __init__(self, kayitlar: list[dict], olaylar: list[dict], simdi: datetime):
        self.simdi = simdi
        self.kayit = [m for m in kayitlar if _oku(m["t"]) > simdi - timedelta(days=HAFIZA_GUN)]
        self.vek = Vektorler([("tr" if o["dil"] == "yr" else o["dil"], x["b"]) for o in olaylar for x in o["kaynaklar"] if not x.get("dil")]
                             + [(m["dil"], b) for m in self.kayit for b in m["b"]])
        self.merkez = [self._merkez(m["b"], m["dil"]) for m in self.kayit]

    def _merkez(self, basliklar: list[str], dil: str) -> dict[str, float]:
        top: dict[str, float] = defaultdict(float)
        for b in basliklar:
            for k, x in self.vek.vektor(b, "", dil).items():
                top[k] += x
        boy = math.sqrt(sum(x * x for x in top.values())) or 1.0
        return {k: x / boy for k, x in top.items()}

    def bul(self, o: dict) -> dict | None:
        """Olay daha önce gösterilmiş bir haberse o kaydı döndürür."""
        o = _genel(o)
        kimlikler = set(o.get("parcalar") or [o["id"]])
        ayni = [m for m in self.kayit if kimlikler & set(m["id"])]
        if ayni:
            return max(ayni, key=lambda m: m["t"])
        basliklar = [x["b"] for x in o["kaynaklar"] if not x.get("dil")]
        m_ = self._merkez(basliklar, o["dil"])
        tekler = [self.vek.vektor(b, "", o["dil"]) for b in basliklar[-8:]]
        en_iyi, puan = None, 0.0
        for m, v in zip(self.kayit, self.merkez):
            if m["dil"] != o["dil"]:
                continue
            # olay bütün olarak ya da başlıklarının yarısı tek tek benziyorsa
            yakin = sorted((carpim(t, v) for t in tekler), reverse=True)
            p = max(carpim(m_, v), yakin[len(yakin) // 2] if yakin else 0.0)
            # zam, deprem, hava gibi yinelenen konular günler sonra yeniden haber olabilir: eskidikçe daha çok benzerlik aranır
            gun = max(0.0, (self.simdi - _oku(m["t"])).total_seconds() / 86400 - 1)
            if p > puan and p >= ESIK_AYNI + min(0.30, 0.08 * gun) and (p >= 0.62 or _ortak(m_, v, self.vek, o["dil"]) >= 2):
                en_iyi, puan = m, p
        return en_iyi

    def ekle(self, o: dict, gosterilen: str, m: dict | None = None):
        """Olayı hafızaya yazar; m verilirse o kaydı günceller."""
        o = _genel(o)
        basliklar = [gosterilen] + [x["b"] for x in o["kaynaklar"] if not x.get("dil") and x["b"] != gosterilen][-11:]
        kimlikler = list(o.get("parcalar") or [o["id"]])
        if m:
            m["id"] = list(dict.fromkeys(m["id"] + kimlikler))[-8:]
            m["b"] = list(dict.fromkeys([gosterilen] + m["b"] + basliklar))[:24]
            m["t"], m["bas"] = _yaz(self.simdi), gosterilen
            self.merkez[self.kayit.index(m)] = self._merkez(m["b"], m["dil"])
        else:
            m = {"id": kimlikler, "dil": o["dil"], "bas": gosterilen, "b": basliklar, "t": _yaz(self.simdi)}
            self.kayit.append(m)
            self.merkez.append(self._merkez(basliklar, o["dil"]))

    def yeni_bilgi(self, o: dict, m: dict, en_az: int) -> dict | None:
        """Gösterilmiş bir haberde gerçekten yeni bir şey var mı? Yayın sayısının artması yetmez: son gösterimden
        sonraki başlıkların en az yarısında, eskilerde hiç geçmeyen en az iki ayırt edici sözcük ya da sayı olmalı."""
        o = _genel(o)
        yeni = [x for x in o["kaynaklar"] if x["t"] > m["t"] and not x.get("dil")]
        yayin = {x["y"] for x in yeni}
        if len(yayin) < en_az:
            return None
        eski = {k for b in m["b"] + [x["b"] for x in o["kaynaklar"] if x["t"] <= m["t"]] for k, _ in kokler(b, o["dil"])}
        gecen: dict[str, set] = defaultdict(set)
        for x in yeni:
            for k, _ in kokler(x["b"], o["dil"]):
                if k not in eski and self.vek.idf(k, o["dil"]) > 2.2:
                    gecen[k].add(x["y"])
        esik = max(3, math.ceil(0.5 * len(yayin)))          # yeni başlıkların en az yarısı aynı yeni bilgiyi vermeli
        taze = {k for k, y in gecen.items() if len(y) >= esik}
        if len(taze) < 2:
            return None
        # "X, 2 trilyonu aştı" → "X, 2 trilyonu aştı, Y'yi geçti" yeni haber değildir: başlık, gösterilenlerden uzak olmalı
        merkez = self.merkez[self.kayit.index(m)]
        uygun = [x for x in yeni if sum(1 for k, _ in kokler(x["b"], o["dil"]) if k in taze) >= 2
                 and carpim(self.vek.vektor(x["b"], "", o["dil"]), merkez) < ESIK_YENI]
        return temsil_basligi(dict(o, kaynaklar=uygun)) if len({x["y"] for x in uygun}) >= max(2, math.ceil(en_az / 2)) else None


# ───────────────────────── sabah ve akşam özeti ─────────────────────────

def ozet_siniri(simdi: datetime, saatler) -> datetime:
    """Şu andan önceki en son özet saati (ör. 20.40'ta → bugün 20.00)."""
    yerel = simdi.astimezone(TR_SAAT)
    adaylar = []
    for s in saatler:
        sa, dk = (str(s).replace(".", ":") + ":0").split(":")[:2]
        for gun in (0, 1):
            t = (yerel - timedelta(days=gun)).replace(hour=int(sa), minute=int(dk), second=0, microsecond=0)
            if t <= yerel:
                adaylar.append(t)
    return max(adaylar).astimezone(timezone.utc)


def _saatler(ayar: dict) -> list[str]:
    l = ayar.get("ozet_saatleri") or OZET_SAATLERI
    # YAML 1.1'de tırnaksız 20:00 → 1200 (altmışlık sayı) okunur; onu da anla
    return [f"{x // 60:02d}:{x % 60:02d}" if isinstance(x, int) else str(x) for x in (l if isinstance(l, (list, tuple)) else [l])]


def _hafta_sonu_mu(saat: str, saatler: list[str]) -> bool:
    """Pazar gününün son özeti mi?"""
    t = _oku(saat).astimezone(TR_SAAT)
    return t.weekday() == 6 and f"{t:%H:%M}" == max(s.replace(".", ":").zfill(5) for s in saatler)


def _yayinlar(o: dict, en_fazla: int = 12) -> list[dict]:
    """Her yayının en yeni başlığı, yeniden eskiye."""
    gorulen, l = set(), []
    for x in sorted(o["kaynaklar"], key=lambda x: x["t"], reverse=True):
        if x["y"] not in gorulen:
            gorulen.add(x["y"])
            l.append({"y": x["y"], "b": x["b"], "u": x["u"], "t": x["t"]})
    return l[:en_fazla]


def ozet_hazirla(olaylar: list[dict], simdi: datetime, ayar: dict, onceki: dict | None, g: dict) -> dict:
    """Önceki özetten bu yana önem eşiğini geçen bütün olaylar. Daha önce gösterilen haber tekrar girmez;
    içinde yeni bilgi varsa "gelişme" olarak, yeni başlığıyla girer."""
    esikler = dict(ESIK_KONU, **(ayar.get("en_az_kaynak") if isinstance(ayar.get("en_az_kaynak"), dict) else {}))
    sinir = ozet_siniri(simdi, _saatler(ayar))
    basla = _yaz(_oku(onceki["t"]) if onceki else sinir - timedelta(hours=12))
    en_fazla = int(ayar.get("ozet_en_fazla") or 0)             # 0: sınır yok
    bagli = dilleri_bagla(olaylar)
    hafiza = Hafiza(g.get("gosterilen", []), bagli, simdi)
    kayitli = {o["id"]: o for o in olaylar}

    aday, takimlar = [], takim_deseni(ayar)
    for o in bagli:
        b = bolumu(o, takimlar)
        if not b:
            continue
        en_az = int(esikler.get(b, 5))
        # bu aralıkta yeni haber gelmemişse önceki özette zaten değerlendirilmiştir
        if yayin_sayisi(o) < en_az or agirlikli_sayi(o) < en_az - 1.2 or (o.get("eklendi") or o["son"]) <= basla or o["son"] < _yaz(_oku(basla) - timedelta(hours=3)):
            continue
        if not onceki and len({x["y"] for x in o["kaynaklar"] if x["t"] > basla}) < en_az:
            continue                            # ilk özet: yalnızca son 12 saatin haberleri
        aday.append((agirlikli_sayi(o, simdi, 24), b, en_az, o))
    aday.sort(key=lambda x: (x[1] == "tekirdag", -x[0]))      # bölge haberi en son: genel özette varsa yinelenmesin

    secilen, elenen = [], 0
    for p, b, en_az, o in aday:
        if en_fazla and len(secilen) >= en_fazla:
            break
        if b == "tekirdag" and sum(x["konu"] == "tekirdag" for x in secilen) >= TEKIRDAG_EN_FAZLA:
            break
        m = hafiza.bul(o)                       # bu özette az önce eklenenler de hafızadadır
        tur, onceki_baslik = "yeni", None
        if m:
            t = None if m["t"] == _yaz(simdi) or ayar.get("gelismeler") is False else hafiza.yeni_bilgi(o, m, en_az)
            if not t:
                elenen += 1
                for i in o.get("parcalar") or [o["id"]]:
                    kayitli[i]["ozette"] = m["t"]
                    if i not in m["id"]:
                        m["id"].append(i)
                continue
            tur, onceki_baslik = "gelisme", m["bas"]
        else:
            t = temsil_basligi(dict(o, kaynaklar=[x for x in o["kaynaklar"] if not x.get("dil")]))
        kayit = {"id": o["id"], "b": t["b"], "u": t["u"], "y": t["y"], "say": yayin_sayisi(o), "p": round(p, 2), "konu": konusu(o),
                 "dil": o["dil"], "tur": tur, "son": o["son"], "kaynaklar": _yayinlar(o, 5 if b == "tekirdag" else 12)}
        if onceki_baslik:
            kayit["onceki"] = onceki_baslik
        secilen.append(kayit)
        hafiza.ekle(o, t["b"], m)
        for i in o.get("parcalar") or [o["id"]]:
            kayitli[i]["ozette"] = _yaz(simdi)

    g["gosterilen"] = hafiza.kayit
    return {"saat": _yaz(sinir), "t": _yaz(simdi), "bas": basla, "olaylar": secilen, "elenen": elenen}


def hafta_ozeti(g: dict, sinir: datetime, simdi: datetime) -> dict:
    """Son yedi günün özetlerinden en çok yayının verdiği haberler. Aynı konunun devam haberleri tek satır olur."""
    basla = _yaz(sinir - timedelta(days=7) + timedelta(hours=1))
    hafiza = Hafiza(g.get("gosterilen", []), g["olaylar"], simdi)
    kayit_no = {i: n for n, m in enumerate(hafiza.kayit) for i in m["id"]}
    en_iyi: dict = {}
    for z in g["ozetler"]:
        if z["saat"] < basla:
            continue
        for x in z["olaylar"]:
            if x["konu"] == "tekirdag":
                continue
            n, say = kayit_no.get(x["id"], x["id"]), max(x["say"], x.get("enson", 0))
            if n not in en_iyi or say > en_iyi[n]["say"]:
                en_iyi[n] = dict({k: x[k] for k in ("id", "b", "u", "y", "konu", "dil", "son")}, say=say, tur="yeni", **x.get("guncel", {}))
    secilen, vektorler, sayac = [], [], Counter()
    for n, x in sorted(en_iyi.items(), key=lambda t: -t[1]["say"]):
        v = hafiza.merkez[n] if isinstance(n, int) else hafiza._merkez([x["b"]], x["dil"])
        if sayac[x["konu"]] >= (2 if x["konu"] == "spor" else 4) or \
                any(carpim(v, u) >= 0.20 and _ortak(v, u, hafiza.vek, x["dil"]) >= 2 for u in vektorler):
            continue
        sayac[x["konu"]] += 1
        secilen.append(x)
        vektorler.append(v)
        if len(secilen) >= HAFTA_HABER:
            break
    ilk = min([z["bas"] for z in g["ozetler"] if z["saat"] >= basla] or [basla])
    return {"saat": _yaz(sinir), "bas": max(ilk, _yaz(sinir - timedelta(days=7))), "olaylar": secilen}


def _asil_adresler(ozet: dict):
    """Yedekten (Google Haberler) gelen bağlantıların asıl adresini bulur; bulunamazsa bağlantı olduğu gibi kalır."""
    # önce başlıkların bağlantıları, süre kalırsa öteki yayınlarınki
    hedef = [x for x in ozet["olaylar"] + [k for o in ozet["olaylar"] for k in o.get("kaynaklar", [])] if "news.google.com" in x["u"]]
    if not hedef:
        return
    try:
        from takip import Istemci, google_haber_adresi_coz
        ist, bellek, bitis = Istemci(bekleme=0.3, zaman_asimi=8), {}, time.monotonic() + 75
        for x in hedef[:60]:
            if time.monotonic() > bitis:         # kontrolü geciktirmesin
                break
            x["u"] = google_haber_adresi_coz(ist, x["u"], bellek) or x["u"]
    except Exception as e:
        print(f"  (Google Haberler bağlantıları çözülemedi: {type(e).__name__})")


# ───────────────────────── giriş noktası ─────────────────────────

def guncelle(durum: dict, ayar_yolu: Path, al, simdi: datetime | None = None) -> dict | None:
    """durum["gundem"] kaydını günceller; Gündem kapalıysa kaydı siler. al(url) sayfayı metin olarak getirir."""
    simdi = simdi or datetime.now(timezone.utc)
    if not ayar_yolu.exists():
        durum.pop("gundem", None)
        return None
    dosya = yaml.safe_load(ayar_yolu.read_text(encoding="utf-8")) or {}
    ayar = dosya.get("ayarlar") or {}
    if ayar.get("acik") is False:
        durum.pop("gundem", None)
        return None
    kaynaklar = [k for k in dosya.get("kaynaklar") or [] if k.get("aktif") is not False and k.get("ad") and (k.get("url") or k.get("ara"))]
    g = durum.setdefault("gundem", {})
    haberler, durumlar = hepsini_oku(kaynaklar, al, simdi)
    if haberler:
        sinir = _yaz(simdi - timedelta(hours=float(ayar.get("saklama_saat", 36))))
        eski = [o for o in g.get("olaylar", []) if o["son"] >= sinir]
        g["olaylar"] = olaylara_ayir(haberler, eski, simdi)
        g["son"] = _yaz(simdi)
        _cikarilanlari_sil(g, {("*", "yr") if k.get("tur") == "arama" else (k["ad"], k.get("dil") or "tr") for k in kaynaklar},
                           yer_deseni(kaynaklar), takim_deseni(ayar))
        if ayar.get("hafta_ozeti") is not True:   # kapalıysa hazırlanmış olanı da sil
            g.pop("hafta", None)
        ozetler = g.setdefault("ozetler", [])
        sakla = 14 if ayar.get("hafta_ozeti") is True else OZET_SAKLA
        if not ozetler or ozetler[0]["saat"] < _yaz(ozet_siniri(simdi, _saatler(ayar))):
            yeni = ozet_hazirla(g["olaylar"], simdi, ayar, ozetler[0] if ozetler else None, g)
            _asil_adresler(yeni)
            ozetler.insert(0, yeni)
            if ayar.get("hafta_ozeti") is True and _hafta_sonu_mu(yeni["saat"], _saatler(ayar)):
                g["hafta"] = hafta_ozeti(g, _oku(yeni["saat"]), simdi)
            for z in ozetler[4:]:                # eski özetlerde yalnızca başlık kalsın
                for o in z["olaylar"]:
                    o.pop("kaynaklar", None)
        del ozetler[sakla:]
        # özetten sonra da yayılan haberlerin ulaştığı en yüksek yayın sayısı (haftanın özeti buna bakar)
        canli = {o["id"]: o for o in g["olaylar"]}
        for z in ozetler[:4]:
            for x in z["olaylar"]:
                o = canli.get(x["id"])
                if o and yayin_sayisi(o) > x.get("enson", x["say"]):
                    t = temsil_basligi(o)
                    x["enson"], x["guncel"] = yayin_sayisi(o), {"b": t["b"], "u": t["u"], "y": t["y"]}
        g["saatler"], g["spor_yalniz"] = _saatler(ayar), ayar.get("spor_yalniz") or []
        # tek yayında kalan haberler kısa sürede düşer, dosya şişmesin
        kisa = _yaz(simdi - timedelta(hours=14))
        g["olaylar"] = [o for o in g["olaylar"] if len(o["kaynaklar"]) > 1 or o["son"] >= kisa]
    # art arda kaç çalışmadır okunamıyor?
    onceki = {d["url"]: d for d in g.get("kaynaklar", [])}
    for d in durumlar:
        o_ = onceki.get(d["url"], {})
        d["hata_sayisi"] = (o_.get("hata_sayisi", 0) + 1) if d["hata"] else 0
        if not d["hata"] and not d["haber"]:     # açılıyor ama son 24 saatte haber yok: ne zamandır?
            d["sessiz"] = o_.get("sessiz") or _yaz(simdi)
    g["kaynaklar"] = durumlar
    return g


def _cikarilanlari_sil(g: dict, etkin: set[tuple[str, str]], yer: re.Pattern | None, takimlar: re.Pattern | None):
    """gundem.yaml'dan çıkarılan yayınların ve yerlerin haberleri kayıttan silinir; artık gösterilmeyen
    konuların haberleri hazırlanmış özetlerden de çıkarılır."""

    def kalan(o: dict) -> list[dict]:
        if o["dil"] == "yr":
            l = [dict(x, y=yerel_yayin(x["y"])) for x in o["kaynaklar"] if yer and yer.search(sade(x["b"]))]
            return [x for x in l if x["y"]]
        return [x for x in o["kaynaklar"] if (x["y"], o["dil"]) in etkin and (o["dil"] != "en" or x.get("yz"))]

    for o in g["olaylar"]:
        o["kaynaklar"] = kalan(o)
    g["olaylar"] = [o for o in g["olaylar"] if o["kaynaklar"]]
    g.pop("konusulan", None)

    def kalsin(o: dict) -> bool:
        if o["dil"] == "yr":
            return bool(yer and yer.search(sade(o["b"]))) and not ("kaynaklar" in o and asayis_mi(o))
        if o["konu"] not in KONULAR:
            return False
        if "kaynaklar" not in o:
            return True                           # eski özette yalnızca başlık kalmış
        return not (o["konu"] == "gundem" and asayis_mi(o) or o["konu"] == "spor" and takimlar and not takim_mi(o, takimlar))

    for z in g.get("ozetler", []) + ([g["hafta"]] if g.get("hafta") else []):
        z["olaylar"] = [o for o in z["olaylar"] if kalsin(o)]
        for o in z["olaylar"]:
            o.pop("one", None)
            if o["dil"] == "yr":
                o["konu"] = "tekirdag"


def cikti(g: dict | None, simdi: datetime | None = None) -> dict | None:
    """Uygulamanın göstereceği sade kayıt: özetler + özete henüz girmemiş (sıradaki özet için biriken) olaylar."""
    if not g or not g.get("olaylar"):
        return None
    simdi = simdi or datetime.now(timezone.utc)
    bagli = dilleri_bagla(g["olaylar"])
    hafiza = Hafiza(g.get("gosterilen", []), bagli, simdi)
    son_ozet = (g.get("ozetler") or [{"t": ""}])[0]["t"]
    sirali = sorted(((agirlikli_sayi(o, simdi), o) for o in bagli
                     if yayin_sayisi(o) >= 2 and o.get("eklendi", "") > son_ozet and not o.get("ozette") and not hafiza.bul(o)),
                    key=lambda x: -x[0])
    secilen, sayac, takimlar = [], Counter(), takim_deseni(g)
    for p, o in sirali:
        k = bolumu(o, takimlar)
        if not k or sayac[k] >= 15 or len(secilen) >= CIKTI_OLAY:
            continue
        sayac[k] += 1
        t = temsil_basligi(dict(o, kaynaklar=[x for x in o["kaynaklar"] if not x.get("dil")]))
        secilen.append({"id": o["id"], "b": t["b"], "u": t["u"], "y": t["y"], "konu": konusu(o), "dil": o["dil"],
                        "p": round(p, 2), "say": yayin_sayisi(o), "son": o["son"], "kaynaklar": _yayinlar(o, 8)})
    ozetler = [dict(z, olaylar=[{k: v for k, v in o.items() if k not in ("enson", "guncel") and (i < 2 or k != "kaynaklar")} for o in z["olaylar"]])
               for i, z in enumerate(g.get("ozetler", []))]
    return {"son": g.get("son"), "saatler": g.get("saatler") or list(OZET_SAATLERI), "olaylar": secilen, "ozetler": ozetler, "hafta": g.get("hafta"),
            "kaynaklar": [{k: d.get(k) for k in ("ad", "url", "konu", "haber", "yeni", "hata", "yedek", "hata_sayisi", "sessiz") if d.get(k) is not None}
                          for d in g.get("kaynaklar", [])]}


# ───────────────────────── İngilizce–Türkçe küçük sözlük ─────────────────────────
# Gündem — İngilizce haber başlıklarını Türkçe olaylarla eşleştirmek için küçük sözlük.
#
# Çeviri yapmaz; yalnızca "bu İngilizce haber şu Türkçe olayla aynı mı?" sorusuna yardım eder.
# Kişi adları ve sayılar iki dilde aynı yazıldığı için sözlüğe gerek duymaz; burada yalnızca
# iki dilde farklı yazılan yer adları ve haberlerde sık geçen sözcükler vardır.
# Biçim:  ingilizce ingilizce … = türkçe türkçe …

# Ülke, şehir ve uluslararası kurum adları. Yalnızca yer adının ortak olması iki haberi aynı yapmaz;
# bu kökler olayı ayırt eden sözcük sayılmaz.
_YER = """
us u.s america american americans washington = abd
uk u.k britain british = ingiltere ingiliz britanya
england english = ingiltere
germany german germans berlin = almanya alman
france french paris = fransa fransız
italy italian = italya
spain spanish = ispanya
greece greek = yunanistan
romania romanian = romanya
bulgaria bulgarian = bulgaristan
serbia serbian = sırbistan
poland polish = polonya
hungary hungarian = macaristan
sweden swedish = isveç
norway norwegian = norveç
denmark danish = danimarka
netherlands dutch = hollanda
belgium belgian = belçika
switzerland swiss = isviçre
austria austrian = avusturya
russia russian russians moscow kremlin = rusya rus
ukraine ukrainian kyiv = ukrayna
belarus belarusian = belarus
moldova moldovan = moldova
georgia georgian = gürcistan
armenia armenian = ermenistan
azerbaijan azerbaijani = azerbaycan
turkey türkiye turkish ankara = türkiye
cyprus cypriot = kıbrıs
syria syrian = suriye
iraq iraqi = ırak
iran iranian tehran = iran
israel israeli israelis = israil
palestine palestinian palestinians = filistin
lebanon lebanese = lübnan
jordan jordanian = ürdün
egypt egyptian = mısır
saudi = suudi
arabia = arabistan
yemen yemeni = yemen
houthi houthis = husi husiler
qatar qatari = katar
emirates uae = bae
kuwait kuwaiti = kuveyt
afghanistan afghan = afganistan
pakistan pakistani = pakistan
india indian = hindistan
bangladesh bangladeshi = bangladeş
china chinese beijing = çin
taiwan taiwanese = tayvan
japan japanese tokyo = japonya
korea korean koreans = kore
seoul = kore güney
pyongyang = kore kuzey
north = kuzey
south = güney
east eastern = doğu
west western = batı
philippines philippine = filipinler
indonesia indonesian = endonezya
thailand thai = tayland
cambodia cambodian = kamboçya
myanmar = myanmar
australia australian = avustralya
zealand = zelanda
canada canadian = kanada
mexico mexican = meksika
cuba cuban = küba
venezuela venezuelan = venezuela
colombia colombian colombians = kolombiya
brazil brazilian = brezilya
argentina argentine = arjantin
chile chilean = şili
ecuador ecuadorian = ekvador
libya libyan = libya
tunisia tunisian = tunus
algeria algerian = cezayir
morocco moroccan = fas
sudan sudanese = sudan
somalia somali somalis = somali
ethiopia ethiopian = etiyopya
nigeria nigerian = nijerya
kenya kenyan = kenya
congo congolese = kongo
european europe = avrupa
eu = ab avrupa birliği
un u.n = bm
nato = nato
"""

_SOZ = """
greenland = grönland
hezbollah = hizbullah
taliban = taliban
hamas = hamas
unifil = unifil
island islands = ada adası
coast shore = açıkları
sea = denizi
strait = boğazı
red = kızıldeniz
crimea crimean = kırım
hormuz = hürmüz
mediterranean = akdeniz
black = karadeniz
gaza = gazze
council = konseyi
nations = milletler
pope vatican = papa vatikan
president presidential = başkanı cumhurbaşkanı
minister ministers = bakanı
prime = başbakan
pm = başbakan
parliament lawmakers = parlamento meclis
congress = kongre
senate = senato
government = hükümet
opposition = muhalefet
election elections vote votes voting polls = seçim oylama
referendum = referandum
resigns resign resignation quits quit = istifa
ambassador envoy = büyükelçi elçi
embassy = büyükelçiliği
court = mahkeme
judge = yargıç hakim
trial = dava yargılama
sentenced sentence jail jailed prison = hapis ceza
guilty convicted = suçlu
charged charges charge = suçlama
arrested arrest arrests = gözaltı tutuklandı
detained detention = gözaltı
police = polis
suspect = şüpheli
murder = cinayet
killed killing kills kill = öldürüldü öldü
killer = katili
dead deaths death die dies died = öldü ölü
toll = sayısı
injured wounded hurt = yaralı
missing = kayıp
shooting shot gunman = silahlı saldırı
attack attacks attacked strikes strike hits hit struck = saldırı vurdu
drone drones = iha
missile missiles rocket rockets = füze
bomb bombing bombs = bomba
explosion explosions blast blasts = patlama
war = savaş
ceasefire truce = ateşkes
peace = barış
talks negotiations = görüşme müzakere
deal agreement accord = anlaşma
troops soldiers soldier forces = asker
army military = ordu asker
commander general = komutan
weapons arms = silah
sale sales = satış
jet jets fighter warplanes = uçak savaş
plane aircraft = uçak
flight flights = uçuş
airport = havalimanı
ship ships vessel vessels = gemi
tanker tankers = tanker
captain = kaptan
boat shipwreck = tekne
bridge = köprü
train = tren
crash crashes = kaza
fire fires blaze blazes wildfire = yangın
quake earthquake = deprem
magnitude = büyüklüğünde
flood floods flooding = sel
storm = fırtına
mine miners = maden
coal = kömür
factory plant = fabrika
refinery = rafineri
oil = petrol
gas = gaz
energy = enerji
nuclear = nükleer
border = sınır
migrants migrant = göçmen
refugees = mülteci
immigrants immigration deported deportation deport = göçmen sınır dışı
visa visas = vize
sanctions = yaptırım
blacklist = kara liste
tariffs tariff = gümrük vergi
trade = ticaret
deficit = açığı
budget = bütçe
economy = ekonomi
inflation = enflasyon
interest = faiz
fed = fed
bank = banka bankası
stocks shares = hisse
companies company = şirket
valuation = değeri
billion bn = milyar
million m = milyon
trillion = trilyon
threatens threat threaten threats = tehdit
warns warning = uyarı
ban bans banned = yasak
approves approve approved backs = onay kabul
rejects = ret
demands = talep
accuses blames = suçladı
protest protests protesters = protesto
rally = miting
hostage hostages = rehine
settlers settler settlement settlements = yerleşim
homes = konut
hospital = hastane
virus outbreak = virüs salgın
cases = vaka
vaccine = aşı
school schools = okul
students = öğrenci
university = üniversite
children child = çocuk
woman women = kadın
journalist journalists = gazeteci
media = medya basın
film movie premiere = film
star = yıldız
football soccer = futbol
champions = şampiyonlar
league = ligi
final = final
cup = kupası
world = dünya
year years = yıl
scientists researchers researcher = araştırmacı bilim
engineer = mühendis
space = uzay
satellite = uydu
launch launches = fırlatma
climate = iklim
heat = sıcaklık
record = rekor
artificial = yapay
intelligence ai a.i = yapay zeka
model models = model
chip chips = çip
safety = güvenlik
security = güvenlik
strategy = strateji
defence defense = savunma
spending = harcama
leader = lider
chief = başkan
king = kral
prince = prens
files = dosyaları
fraud = dolandırıcılık
healthcare = sağlık
ceo = ceo
"""


def _sozluk_yukle() -> dict[str, list[str]]:
    """İngilizce sözcük → Türkçe kökler."""
    sozluk: dict[str, list[str]] = {}
    for satir in (_YER.strip() + "\n" + _SOZ.strip()).splitlines():
        sol, sag = satir.split("=", 1)
        turkce = [k for k, _ in kokler(sag, "tr")]
        for w in sol.split():
            sozluk[w.replace("ü", "u")] = turkce
    return sozluk


def _yer_kokleri() -> set[str]:
    """Türkçe yer/kurum adlarının kökleri (ör. suudi, arabi, rusya, abd)."""
    return {k for satir in _YER.strip().splitlines() for k, _ in kokler(satir.split("=", 1)[1], "tr")}


if __name__ == "__main__":
    from takip import Istemci
    d: dict = {}
    g_ = guncelle(d, Path(__file__).with_name("gundem.yaml"), lambda u: Istemci(bekleme=0, zaman_asimi=15).al(u, deneme=0))
    for k_ in g_["kaynaklar"]:
        print("✗" if k_["hata"] else "↻" if k_.get("yedek") else "!" if not k_["haber"] else "✓", k_["ad"], k_["haber"], k_["hata"] or k_.get("yedek") or "")
    for o_ in g_["ozetler"][0]["olaylar"]:
        print(f"{o_['say']:>2} yayın · {o_['konu']:<9} · {o_['b']}")

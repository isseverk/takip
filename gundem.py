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
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlparse

import feedparser
import yaml
from bs4 import BeautifulSoup

TR_SAAT = timezone(timedelta(hours=3))
KONULAR = ("gundem", "dunya", "ekonomi", "yapayzeka", "kultur", "bilimtek", "spor")
EN_KENDI = ("yapayzeka", "kultur")     # İngilizce haberleri "Dünya basını" yerine kendi konusunda görünen konular

# Birleştirme eşikleri (gerçek başlıklarla ayarlandı)
ESIK_KATIL = 0.27          # başlık, olayın ortalamasına bu kadar benziyorsa katılır (olay büyüdükçe artar)
ESIK_TEK = 0.50            # ya da olaydaki tek bir başlığa bu kadar benziyorsa
ESIK_BIRLESTIR = 0.46      # iki olay birbirine bu kadar benziyorsa tek olaya indirilir
OLAY_PENCERE_SAAT = 30     # son haberi bundan eski olaya yeni haber eklenmez
YARI_OMUR_SAAT = 7         # bir haberin sıralamadaki ağırlığı bu sürede yarıya iner
YAYIN_BASINA_EN_FAZLA = 60 # bir akıştan en çok kaç haber alınsın
CIKTI_OLAY = 90            # uygulamaya gönderilecek en fazla (özete girmemiş) olay
OZET_SAKLA = 14            # kaç özet geriye dönük görünsün (günde 2 özet → 7 gün)

# Tekrar önleme
OZET_SAATLERI = ("08:00", "20:00")
HAFIZA_GUN = 7             # özete girmiş haberler kaç gün hatırlansın
ESIK_AYNI = 0.34           # özete girmiş bir habere bu kadar benzeyen olay "aynı haber" sayılır (zamanla artar)
ESIK_YENI = 0.50           # gösterilen habere bundan çok benzeyen başlık "yeni gelişme" sayılmaz
ESIK_DIL = 0.30            # İngilizce olay, Türkçe olaya bu kadar benziyorsa aynı olaydır
# Özete girmek için en az kaç AYRI yayın? Az yayının izlediği konularda sınır daha düşüktür.
ESIK_KONU = {"gundem": 6, "dunya": 5, "ekonomi": 6, "yapayzeka": 2, "kultur": 3, "bilimtek": 3, "spor": 7, "en": 4}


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
                                            "euro kişi toplantı mesaj uyarı ünlü dikkat kritik yıllık"))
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
    r"(?:altin|doviz|dolar|euro|bitcoin|akaryakit|benzin|motorin) fiyatlari \d|deprem mi oldu|son depremler|sinav sonuc\w*|konuk edecek|konuk ediyor|mac(?:i|inin)? ne zaman|puan durumu|altin yorumu|"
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


def akis_oku(k: dict, al, simdi: datetime, yedek: bool = False) -> list[dict]:
    """Yayının RSS akışını okur. yedek=True: site bulut sunucularını engelliyorsa son 1 günün
    haberleri Google Haberler'in o siteye ait listesinden alınır (başlık yine yayının kendi başlığıdır)."""
    adres = k["url"] if not yedek else \
        f"https://news.google.com/rss/search?q={quote('site:' + k['yedek'] + ' when:1d')}&hl=tr&gl=TR&ceid=TR:tr"
    a = feedparser.parse(al(adres))
    if not a.entries:
        raise ValueError("akışta haber yok")
    sonuc = []
    for e in a.entries[:100 if yedek else YAYIN_BASINA_EN_FAZLA]:
        baslik, url = e.get("title", ""), (e.get("link") or "").strip()
        if yedek:
            baslik = re.sub(r"\s+-\s+[^-]{1,40}$", "", baslik)      # Google başlığın sonuna " - Yayın adı" ekler
        baslik = basligi_temizle(baslik)
        if len(baslik) < 15 or not url.startswith("http") or dolgu_mu(baslik, url):
            continue
        t = _tarih(e, simdi)
        if t < simdi - timedelta(hours=24):
            continue
        ozet = re.sub(r"\s+", " ", BeautifulSoup(e.get("summary", "") or "", "html.parser").get_text(" ")).strip()[:220]
        etiketler = [x.get("term") or "" for x in e.get("tags") or [] if isinstance(x, dict)]
        sonuc.append({"yayin": k["ad"], "grup": k.get("grup") or k["ad"], "dil": k.get("dil", "tr"), "baslik": baslik,
                      "url": url, "t": t, "ozet": "" if yedek else ozet, "oy": konu_bul(url, baslik, etiketler, k.get("konu")),
                      "yz": k.get("konu") == "yapayzeka" or yz_mi(baslik)})
    return sonuc


def hepsini_oku(kaynaklar: list[dict], al, simdi: datetime) -> tuple[list[dict], list[dict]]:
    def bir(k):
        d = {"ad": k["ad"], "url": k["url"], "konu": "en" if k.get("dil") == "en" and k.get("konu") not in EN_KENDI else k.get("konu") or "gundem",
             "haber": 0, "hata": None}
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
        return h, d
    with ThreadPoolExecutor(max_workers=10) as h:
        cikti = list(h.map(bir, kaynaklar))
    haberler, gorulen = [], set()
    for l, _ in cikti:
        for x in l:
            anahtar = x["url"].split("?")[0].split("#")[0]
            if anahtar not in gorulen:
                gorulen.add(anahtar)
                haberler.append(x)
    return haberler, [d for _, d in cikti]


# ───────────────────────── olaylara ayırma ─────────────────────────

class Vektorler:
    """TF-IDF: her yerde geçen sözcük (Türkiye, bakan…) az, olaya özgü sözcük çok ağırlık alır."""

    def __init__(self, basliklar: list[tuple[str, str]]):
        self.df: dict[str, Counter] = {"tr": Counter(), "en": Counter()}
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
    __slots__ = ("kayit", "vek", "top")

    def __init__(self, kayit: dict):
        self.kayit, self.vek, self.top = kayit, [], defaultdict(float)

    def vektor_ekle(self, v: dict):
        self.vek.append(v)
        for k, x in v.items():
            self.top[k] += x

    def benzerlik(self, v: dict) -> tuple[float, float]:
        boy = math.sqrt(sum(x * x for x in self.top.values())) or 1.0
        return carpim(v, self.top) / boy, max((carpim(v, u) for u in self.vek[-14:]), default=0.0)

    def merkez(self) -> dict:
        boy = math.sqrt(sum(x * x for x in self.top.values())) or 1.0
        return {k: x / boy for k, x in self.top.items()}


def _ortak(v: dict, top: dict, vek: Vektorler, dil: str) -> int:
    """İki tarafta da geçen, ayırt edici (sık geçmeyen) kök sayısı. Yer adları ve yıllar sayılmaz."""
    return sum(1 for k in v if k in top and vek.idf(k, dil) > 2.2 and not (dil == "tr" and genel_mi(k)))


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
    dizin: dict[str, dict[str, set[int]]] = {"tr": defaultdict(set), "en": defaultdict(set)}

    def dizine_yaz(i: int, v: dict, dil: str):
        for k in v:
            dizin[dil][k].add(i)

    bilinen = set()
    for o in eski:
        ol = Olay(o)
        for x in o["kaynaklar"]:
            bilinen.add(x["u"].split("?")[0])
            v = vek.vektor(x["b"], "", o["dil"])
            ol.vektor_ekle(v)
            dizine_yaz(len(olaylar), v, o["dil"])
        olaylar.append(ol)

    for h in sorted(haberler, key=lambda h: h["t"]):
        if h["url"].split("?")[0] in bilinen:
            continue
        v, dil = vek.vektor(h["baslik"], h["ozet"], h["dil"]), h["dil"]
        adaylar = Counter()
        for k in _ayirt_ediciler(v, vek, dil, 1.6):
            adaylar.update(dizin[dil].get(k, ()))
        en_iyi, puan = None, 0.0
        for i, _ in adaylar.most_common(60):
            ol = olaylar[i]
            if h["t"] - _oku(ol.kayit["son"]) > timedelta(hours=OLAY_PENCERE_SAAT):
                continue
            ort, tek = ol.benzerlik(v)
            # kalabalık olay (ör. günlerce süren soruşturma) ilgisiz haberleri de çekmesin
            esik = ESIK_KATIL + min(0.10, 0.005 * max(0, len(ol.vek) - 6))
            if (ort >= esik or tek >= ESIK_TEK) and (tek >= 0.62 or _ortak(v, ol.top, vek, dil) >= 2) and max(ort, tek * 0.8) > puan:
                en_iyi, puan = i, max(ort, tek * 0.8)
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
            if yakin >= ESIK_BIRLESTIR and (yakin >= 0.62 or _ortak(b.top, a.top, vek, dil) >= 2) \
                    and abs(_oku(a.kayit["son"]) - _oku(b.kayit["son"])) < timedelta(hours=OLAY_PENCERE_SAAT):
                _birlestir(a, b)
                yutulan.add(j)
    return [o.kayit for i, o in enumerate(olaylar) if i not in yutulan]


def _haber_ekle(ol: Olay, h: dict, v: dict):
    o, t = ol.kayit, _yaz(h["t"])
    o["ilk"], o["son"] = min(o["ilk"], t), max(o["son"], t)
    for k, x in h["oy"].items():
        o["oy"][k] = round(o["oy"].get(k, 0) + x, 2)
    ol.vektor_ekle(v)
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
    for v in b.vek:
        a.vektor_ekle(v)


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


def bolumu(o: dict) -> str:
    """Uygulamada hangi başlık altında görünecek? (İngilizce basının ayrı bölümü var)"""
    k = konusu(o)
    return "en" if o["dil"] == "en" and k not in EN_KENDI else k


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
    if sum(1 for x in o["kaynaklar"] if x.get("yz")) * 2 > len(o["kaynaklar"]):
        return "yapayzeka"                   # başlıkların yarısından çoğu yapay zekâdan söz ediyor
    if o["dil"] == "en":
        return "kultur" if o["oy"].get("kultur", 0) > sum(o["oy"].values()) / 2 else "dunya"
    return max(o["oy"].items(), key=lambda kv: (kv[1], kv[0] != "gundem"))[0] if o["oy"] else "gundem"


_BAGIRAN = re.compile(r"[!]|\b(?:şok|bomba|flaş|olay|kritik|müjde|dikkat|son dakika|resmen|işte|gündem oldu|ortalık karıştı)\b", re.I)


def temsil_basligi(o: dict) -> dict:
    """Olayı en iyi anlatan başlık: ötekilere en çok benzeyen, abartısız ve soru olmayan."""
    ks = o["kaynaklar"][-40:]
    if len(ks) == 1:
        return ks[0]
    vek = Vektorler([(o["dil"], x["b"]) for x in ks])
    vs = [vek.vektor(x["b"], "", o["dil"]) for x in ks]
    # olayın içinde SIK geçen sözcükler önemlidir; bu yüzden burada idf yerine yaygınlık kullanılır
    sik = Counter(k for v in vs for k in v)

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


class Hafiza:
    """Son bir haftada özete girmiş haberler. Olay kaydı silinse ya da haber ikiye bölünse bile tanınır."""

    def __init__(self, kayitlar: list[dict], olaylar: list[dict], simdi: datetime):
        self.simdi = simdi
        self.kayit = [m for m in kayitlar if _oku(m["t"]) > simdi - timedelta(days=HAFIZA_GUN)]
        self.vek = Vektorler([(o["dil"], x["b"]) for o in olaylar for x in o["kaynaklar"] if not x.get("dil")]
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

    aday = []
    for o in bagli:
        b = bolumu(o)
        en_az = int(esikler.get(b, 5))
        # bu aralıkta yeni haber gelmemişse önceki özette zaten değerlendirilmiştir
        if yayin_sayisi(o) < en_az or agirlikli_sayi(o) < en_az - 1.2 or (o.get("eklendi") or o["son"]) <= basla or o["son"] < _yaz(_oku(basla) - timedelta(hours=3)):
            continue
        if not onceki and len({x["y"] for x in o["kaynaklar"] if x["t"] > basla}) < en_az:
            continue                            # ilk özet: yalnızca son 12 saatin haberleri
        aday.append((agirlikli_sayi(o, simdi, 24), b, en_az, o))
    aday.sort(key=lambda x: -x[0])

    secilen, elenen = [], 0
    for p, b, en_az, o in aday:
        if en_fazla and len(secilen) >= en_fazla:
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
                 "dil": o["dil"], "tur": tur, "son": o["son"], "kaynaklar": _yayinlar(o)}
        if onceki_baslik:
            kayit["onceki"] = onceki_baslik
        secilen.append(kayit)
        hafiza.ekle(o, t["b"], m)
        for i in o.get("parcalar") or [o["id"]]:
            kayitli[i]["ozette"] = _yaz(simdi)

    # en çok yayının verdiği 5 haber en üste; tek konu doldurmasın
    sayac = Counter()
    for x in secilen:
        b = "en" if x["dil"] == "en" and x["konu"] not in EN_KENDI else x["konu"]
        if sum(sayac.values()) < 5 and sayac[b] < (1 if b in ("spor", "en", "kultur") else 2) and x["tur"] == "yeni":
            sayac[b] += 1
            x["one"] = True
    konusulan = konusulan_sec(g, hafiza, kayitli, secilen, basla, simdi, ayar)
    g["gosterilen"] = hafiza.kayit
    return {"saat": _yaz(sinir), "t": _yaz(simdi), "bas": basla, "olaylar": secilen + konusulan, "elenen": elenen}


# ───────────────────────── çok konuşulanlar ─────────────────────────
# Haber sitelerinin pek yazmadığı ama insanların konuştuğu başlıklar: Google'da o gün en çok aranan
# konular ve Ekşi Sözlük gündemi. Her kontrolde okunup biriktirilir, özette en öne çıkanları listelenir.

KONUSULAN = {
    "google": ("Google Trends", "https://trends.google.com/trending/rss?geo=TR"),
    "eksi": ("Ekşi Sözlük gündemi", "https://eksisozluk.com/basliklar/gundem"),
}
# Her gün aranan ama sohbet konusu olmayan şeyler
_ARAMA_DOLGU = re.compile(
    r"\b(?:eczane\w*|hava|namaz|ezan|iftar|para|dolar\w*|euro|altin(?! (?:portakal|kure|koza|kelebek|top))\w*|borsa\w*|bitcoin|doviz|benzin|motorin|mazot|"
    r"loto|sayisal|piyango|iddaa|bilyoner|nesine|canli|izle|mac(?:i|in|inin|lari|larin)?|puan durumu|fikstur|sonuc\w*|sorgula\w*|giris|e ?devlet|edevlet|"
    r"mhrs|uyap|e ?okul|ales|yks|kpss|lgs|yds|msu|ziraat|garanti|akbank|yapi kredi|vakifbank|halkbank|is bankasi|carrefour\w*|"
    r"a ?101|bim|sok market|migros|trendyol|hepsiburada|deprem|son depremler|kandilli|saat kac\w*|kac kac|hangi kanal\w*|"
    r"burc\w*|takvim\w*|resmi tatil\w*|bayram\w*|kac gun|ne zaman|bolum|fragman\w*)\b")
_KABA = re.compile(r"\b(?:sik(?:is|ti|mek|er|tir)\w*|amina|amcik\w*|got(?:u|un|ten|unu|veren\w*)?|orospu\w*|pic(?:ler|lik)?|yarra\w*|sex|seks|"
                   r"porno\w*|memeler\w*|mastur\w*|azgin\w*|31 cek\w*)\b")


def _sayi(s: str) -> int:
    """'50K+', '2,000+', '1,2b' (bin), '340' → sayı"""
    m = re.match(r"\s*([\d.,]+)\s*([kmb]?)", (s or "").lower())
    if not m:
        return 0
    ham, carpan = m.group(1), {"k": 1000, "b": 1000, "m": 1_000_000}.get(m.group(2), 1)
    return int(float(ham.replace(",", ".")) * carpan) if carpan > 1 else int(re.sub(r"\D", "", ham) or 0)


def _google_oku(metin: str) -> list[dict]:
    """Google Trends RSS: aranan konu, yaklaşık arama sayısı ve aramayı doğuran haber."""
    kok = ET.fromstring(metin.encode("utf-8"))
    ad = lambda e: e.tag.rsplit("}", 1)[-1]
    sonuc = []
    for oge in kok.iter("item"):
        x, haberler = {}, []
        for e in oge:
            if ad(e) == "news_item":
                h = {ad(c): (c.text or "").strip() for c in e}
                if h.get("news_item_title") and h.get("news_item_url", "").startswith("http"):
                    haberler.append({"b": basligi_temizle(h["news_item_title"]), "u": h["news_item_url"], "y": h.get("news_item_source") or ""})
            else:
                x[ad(e)] = (e.text or "").strip()
        if x.get("title"):
            sonuc.append({"b": x["title"], "n": _sayi(x.get("approx_traffic", "")), "h": haberler[0] if haberler else None})
    return sonuc


def _eksi_oku(metin: str) -> list[dict]:
    """Ekşi Sözlük gündem sayfası: başlık ve o günkü entry sayısı."""
    corba = BeautifulSoup(metin, "html.parser")
    sonuc, gorulen = [], set()
    for a in corba.select("ul.topic-list li a[href]"):
        adres = a["href"].split("?")[0]
        if not re.search(r"--\d+$", adres) or adres in gorulen:
            continue
        gorulen.add(adres)
        kucuk = a.find("small")
        n = _sayi(kucuk.get_text()) if kucuk else 0
        if kucuk:
            kucuk.extract()
        sonuc.append({"b": re.sub(r"\s+", " ", a.get_text(" ")).strip(), "n": n, "u": "https://eksisozluk.com" + adres})
    return sonuc


def konusulan_oku(g: dict, al, simdi: datetime, ayar: dict) -> list[dict]:
    """İki kaynağı okuyup biriktirir; kontrol listesi için durumlarını döndürür."""
    k_ = g.setdefault("konusulan", {"birikim": {}, "hafiza": {}})
    durumlar = []
    for tur, (ad, url) in KONUSULAN.items():
        if (ayar.get("cok_konusulanlar") or {}).get(tur) is False:
            continue
        d = {"ad": ad, "url": url, "konu": "konusulan", "haber": 0, "hata": None}
        try:
            l = (_google_oku if tur == "google" else _eksi_oku)(al(url))
            if not l:
                raise ValueError("sayfa açıldı ama başlık bulunamadı")
            d["haber"], d["yeni"] = len(l), _yaz(simdi)
            for x in l:
                anahtar = tur + ":" + sade(x["b"])
                e = k_["birikim"].setdefault(anahtar, {"tur": tur, "b": x["b"], "n": 0, "ilk": _yaz(simdi)})
                e["n"], e["son"] = max(e["n"], x["n"]), _yaz(simdi)
                for alan in ("h", "u"):
                    if x.get(alan):
                        e[alan] = x[alan]
        except Exception as e:
            d["hata"] = re.sub(r"https?://\S+\s*", "", str(e))[:120] or type(e).__name__
        durumlar.append(d)
    eski = _yaz(simdi - timedelta(hours=14))
    k_["birikim"] = {a: x for a, x in k_["birikim"].items() if x["son"] >= eski}
    k_["hafiza"] = {a: t for a, t in k_["hafiza"].items() if _oku(t) > simdi - timedelta(days=HAFIZA_GUN)}
    return durumlar


def _binli(n: int) -> str:
    if n >= 1_000_000:
        return f"{round(n / 1_000_000, 1):g} milyon".replace(".", ",")
    return f"{round(n / 1000, 1):g} bin".replace(".", ",") if n >= 1000 else str(n)


def konusulan_sec(g: dict, hafiza: Hafiza, kayitli: dict, secilen: list[dict], basla: str, simdi: datetime, ayar: dict) -> list[dict]:
    """Bu aralığın çok konuşulanları. Haberi özette zaten varsa ayrıca yazılmaz, o habere "çok aranıyor" işareti konur;
    bir hafta içinde gösterilmiş başlık tekrar çıkmaz."""
    k_ = g.get("konusulan")
    if not k_:
        return []
    ak = ayar.get("cok_konusulanlar") or {}
    en_fazla = int(ak.get("en_fazla") or 10)
    kokleri = lambda b: {k for k, _ in kokler(b, "tr")}
    bilinen = [set(a.split(":", 1)[1].split()) for a in k_["hafiza"]]
    sonuc, sayac = [], Counter()

    def ayni(kume: set) -> bool:
        return any(kume and len(kume & b) >= 0.6 * min(len(kume), len(b)) and (len(kume & b) > 1 or kume == b) for b in bilinen if b)

    for anahtar, x in sorted(k_["birikim"].items(), key=lambda t: -t[1]["n"]):
        b = sade(x["b"])
        if x["son"] <= basla or sayac[x["tur"]] >= en_fazla or len(b) < 4 or _KABA.search(b):
            continue
        karsilasma = bool(re.search(r"\s(?:-|vs)\s", b))
        if x["tur"] == "google" and (not x.get("h") or _ARAMA_DOLGU.search(b) or dolgu_mu(x["h"]["b"]) or (karsilasma and sayac["mac"] >= 2)):
            continue                    # arkasında haber olmayan aramalar (eczane, banka, market…) bir şey anlatmaz
        kume = set(re.findall(r"[a-z0-9]+", b))
        if ayni(kume):
            continue
        # bu konunun haberi özette ya da son bir haftanın özetlerinde var mı?
        ks = kokleri(x["b"])
        hedef = None
        for s in secilen:
            o = kayitli.get(s["id"])
            if o and o["dil"] == "tr" and any(not genel_mi(k) for k in ks):
                basliklar = [kokleri(y["b"]) for y in o["kaynaklar"]]
                oran = sum(1 for y in basliklar if ks <= y) / len(basliklar)
                if oran >= (0.4 if len(ks) > 1 else 0.6):
                    hedef = s
                    break
        if not hedef and x.get("h"):
            m = hafiza.bul({"id": "-", "dil": "tr", "kaynaklar": [{"b": x["h"]["b"]}]})
            if m:
                hedef = next((s for s in secilen if s["id"] in m["id"]), m)
        if hedef:
            if "kaynaklar" in hedef:
                hedef["aranan"] = True
            k_["hafiza"][anahtar] = _yaz(simdi)
            continue
        sayac[x["tur"]] += 1
        sayac["mac"] += karsilasma
        bilinen.append(kume)
        k_["hafiza"][anahtar] = _yaz(simdi)
        kayit = {"id": _kimlik(anahtar), "b": x["b"], "konu": "konusulan", "dil": "tr", "tur": x["tur"], "son": x["son"],
                 "n": f"{_binli(x['n'])}+ arama" if x["tur"] == "google" else f"{_binli(x['n'])} entry" if x["n"] else "",
                 "u": x.get("u") or x["h"]["u"]}
        if x.get("h"):
            kayit["haber"] = x["h"]
        sonuc.append(kayit)
    # iki kaynak sırayla dizilsin, ilk bakışta ikisi de görünsün
    sira = {t: [x for x in sonuc if x["tur"] == t] for t in KONUSULAN}
    return [x for i in range(en_fazla) for t in sira for x in sira[t][i:i + 1]]


def _asil_adresler(ozet: dict):
    """Yedekten (Google Haberler) gelen bağlantıların asıl adresini bulur; bulunamazsa bağlantı olduğu gibi kalır."""
    hedef = [x for o in ozet["olaylar"] for x in [o] + o.get("kaynaklar", []) if "news.google.com" in x["u"]]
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
    kaynaklar = [k for k in dosya.get("kaynaklar") or [] if k.get("aktif") is not False and k.get("ad") and k.get("url")]
    g = durum.setdefault("gundem", {})
    haberler, durumlar = hepsini_oku(kaynaklar, al, simdi)
    if haberler:
        sinir = _yaz(simdi - timedelta(hours=float(ayar.get("saklama_saat", 36))))
        eski = [o for o in g.get("olaylar", []) if o["son"] >= sinir]
        g["olaylar"] = olaylara_ayir(haberler, eski, simdi)
        g["son"] = _yaz(simdi)
        if g.get("surum") != 3:                  # yeni konular eklendi: son özet baştan hazırlanır
            g.update(surum=3, ozetler=[], gosterilen=[])
            for o in g["olaylar"]:
                o.pop("ozette", None)
                o.pop("ozette_say", None)
                o["kaynaklar"] = [dict(x, yz=1) if yz_mi(x["b"]) else x for x in o["kaynaklar"] if not dolgu_mu(x["b"])]
                if "kultur" not in o["oy"]:
                    oy = sum(konu_bul(x["u"], x["b"], [], None).get("kultur", 0) for x in o["kaynaklar"])
                    if oy:
                        o["oy"]["kultur"] = round(oy, 2)
            g["olaylar"] = [o for o in g["olaylar"] if o["kaynaklar"]]
        durumlar += konusulan_oku(g, al, simdi, ayar)
        ozetler = g.setdefault("ozetler", [])
        if not ozetler or ozetler[0]["saat"] < _yaz(ozet_siniri(simdi, _saatler(ayar))):
            yeni = ozet_hazirla(g["olaylar"], simdi, ayar, ozetler[0] if ozetler else None, g)
            _asil_adresler(yeni)
            ozetler.insert(0, yeni)
            del ozetler[OZET_SAKLA:]
            for z in ozetler[4:]:                # eski özetlerde yalnızca başlık kalsın
                for o in z["olaylar"]:
                    o.pop("kaynaklar", None)
        g["saatler"] = _saatler(ayar)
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
    secilen, sayac = [], Counter()
    for p, o in sirali:
        k = bolumu(o)
        if sayac[k] >= 15 or len(secilen) >= CIKTI_OLAY:
            continue
        sayac[k] += 1
        t = temsil_basligi(dict(o, kaynaklar=[x for x in o["kaynaklar"] if not x.get("dil")]))
        secilen.append({"id": o["id"], "b": t["b"], "u": t["u"], "y": t["y"], "konu": konusu(o), "dil": o["dil"],
                        "p": round(p, 2), "say": yayin_sayisi(o), "son": o["son"], "kaynaklar": _yayinlar(o, 8)})
    ozetler = [z if i < 2 else dict(z, olaylar=[{k: v for k, v in o.items() if k != "kaynaklar"} for o in z["olaylar"]])
               for i, z in enumerate(g.get("ozetler", []))]
    return {"son": g.get("son"), "saatler": g.get("saatler") or list(OZET_SAATLERI), "olaylar": secilen, "ozetler": ozetler,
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

"""
Gündem — haber yayınlarının kendi RSS akışlarından en önemli olayları çıkarır.

Yapay zekâ kullanmaz. Aynı olayı anlatan başlıkları birleştirir ve olayları,
kaç AYRI yayının haber yaptığına göre sıralar. Her saat başı, o saatte öne
çıkan yeni olaylardan bir özet hazırlar.

takip.py her çalışmada guncelle() işlevini çağırır; kaynak listesi gundem.yaml'dadır.
Tek başına denemek için:  python gundem.py
"""
from __future__ import annotations

import html
import math
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import feedparser
import yaml
from bs4 import BeautifulSoup

TR_SAAT = timezone(timedelta(hours=3))
KONULAR = ("gundem", "ekonomi", "dunya", "bilimtek", "spor")

# Birleştirme eşikleri (gerçek başlıklarla ayarlandı)
ESIK_KATIL = 0.27          # başlık, olayın ortalamasına bu kadar benziyorsa katılır (olay büyüdükçe artar)
ESIK_TEK = 0.50            # ya da olaydaki tek bir başlığa bu kadar benziyorsa
ESIK_BIRLESTIR = 0.46      # iki olay birbirine bu kadar benziyorsa tek olaya indirilir
OLAY_PENCERE_SAAT = 30     # son haberi bundan eski olaya yeni haber eklenmez
YARI_OMUR_SAAT = 7         # bir haberin sıralamadaki ağırlığı bu sürede yarıya iner
YAYIN_BASINA_EN_FAZLA = 60 # bir akıştan en çok kaç haber alınsın
CIKTI_OLAY = 90            # uygulamaya gönderilecek en fazla olay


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
    for m in _SOZCUK.finditer(sade(metin)):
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
        sonuc.append((k, 1.35 if (sayi and len(s) > 1) or s in buyuk else 1.0))
    return sonuc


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
    r"hava durumu|bugun hava|(?:altin|doviz|akaryakit|benzin) fiyatlari (?:bugun|ne kadar|kac|canli|guncel)|(?:gram|ceyrek) altin (?:bugun|ne kadar|kac)|dolar (?:ne kadar|kac)|euro (?:ne kadar|kac)|"
    r"is ilanlari|personel alim\w*|gazete mansetleri|gunun mansetleri|tarihte bugun|gunun sozu|resmi ilan\w*|"
    r"horoscope|wordle|crossword|quiz|recipe\w*|pictures of the (?:day|week)|in pictures|newsletter|podcast)\b")


def dolgu_mu(baslik: str, url: str = "") -> bool:
    b = sade(baslik)
    if _DOLGU.search(b):
        return True
    yol = urlparse(url).path.lower()
    return bool(re.search(r"/(?:astroloji|burclar|magazin|yazarlar|yazar|kose-yazi\w*|ilan\w*|galeri|video|foto\w*|tv-rehberi|"
                          r"lifestyle|crosswords|opinion|commentisfree)(?:/|$|-)", yol))


# ───────────────────────── konu ─────────────────────────

_YOL_KONU = [
    ("spor", r"spor|futbol|basketbol|voleybol|sport|sports|football"),
    ("ekonomi", r"ekonomi|finans|borsa|piyasa\w*|para|sirketler|emtia|doviz|is-dunyasi|economy|business|markets"),
    ("bilimtek", r"teknoloji|bilim|bilim-teknoloji|bilim-ve-teknoloji|bilim-teknik|uzay|science|technology|tech"),
    ("dunya", r"dunya|dis-haberler|uluslararasi|avrupa|ortadogu|amerika|asya|world|international"),
    ("gundem", r"gundem|siyaset|politika|turkiye|guncel|yasam|toplum|adalet|egitim|saglik|polis-adliye|son-dakika"),
]
_SOZ_KONU = [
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


def akis_oku(k: dict, al, simdi: datetime) -> list[dict]:
    a = feedparser.parse(al(k["url"]))
    if not a.entries:
        raise ValueError("akışta haber yok")
    sonuc = []
    for e in a.entries[:YAYIN_BASINA_EN_FAZLA]:
        baslik, url = basligi_temizle(e.get("title", "")), (e.get("link") or "").strip()
        if len(baslik) < 15 or not url.startswith("http") or dolgu_mu(baslik, url):
            continue
        t = _tarih(e, simdi)
        if t < simdi - timedelta(hours=24):
            continue
        ozet = re.sub(r"\s+", " ", BeautifulSoup(e.get("summary", "") or "", "html.parser").get_text(" ")).strip()[:220]
        etiketler = [x.get("term") or "" for x in e.get("tags") or [] if isinstance(x, dict)]
        sonuc.append({"yayin": k["ad"], "grup": k.get("grup") or k["ad"], "dil": k.get("dil", "tr"), "baslik": baslik,
                      "url": url, "t": t, "ozet": ozet, "oy": konu_bul(url, baslik, etiketler, k.get("konu"))})
    return sonuc


def hepsini_oku(kaynaklar: list[dict], al, simdi: datetime) -> tuple[list[dict], list[dict]]:
    def bir(k):
        try:
            h = akis_oku(k, al, simdi)
            return h, {"ad": k["ad"], "url": k["url"], "haber": len(h), "hata": None}
        except Exception as e:
            return [], {"ad": k["ad"], "url": k["url"], "haber": 0, "hata": re.sub(r"https?://\S+\s*", "", str(e))[:120] or type(e).__name__}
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
    """İki tarafta da geçen, ayırt edici (sık geçmeyen) kök sayısı."""
    return sum(1 for k in v if k in top and vek.idf(k, dil) > 2.2)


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
    o["kaynaklar"].append(kayit)


def _birlestir(a: Olay, b: Olay):
    x, y = a.kayit, b.kayit
    if y["gorulme"] < x["gorulme"]:
        x["id"], x["gorulme"] = y["id"], y["gorulme"]
    for alan in ("ozette", "ozette_say"):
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


def agirlikli_sayi(o: dict, simdi: datetime | None = None) -> float:
    """Ayrı yayın sayısı. Aynı sahibin ikinci yayını 0,4 sayılır. simdi verilirse eski haberin ağırlığı azalır."""
    yayin: dict[str, tuple[str, float]] = {}
    for x in o["kaynaklar"]:
        a = 1.0 if simdi is None else 0.5 ** (max(0.0, (simdi - _oku(x["t"])).total_seconds() / 3600) / YARI_OMUR_SAAT)
        if x["y"] not in yayin or yayin[x["y"]][1] < a:
            yayin[x["y"]] = (x["g"], a)
    gruplar = defaultdict(list)
    for g, a in yayin.values():
        gruplar[g].append(a)
    return sum(l[0] + 0.4 * sum(l[1:]) for l in (sorted(v, reverse=True) for v in gruplar.values()))


def konusu(o: dict) -> str:
    if o["dil"] == "en":
        return "dunya"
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
        return p
    return ks[max(range(len(ks)), key=puan)]


# ───────────────────────── saat başı özet ─────────────────────────

def ozet_hazirla(olaylar: list[dict], simdi: datetime, ayar: dict, onceki: str | None) -> dict:
    """Önceki özetten bu yana öne çıkan yeni olaylar; ayrıca çok büyüyen eski olaylar (gelişiyor)."""
    en_fazla, en_az = int(ayar.get("ozet_en_fazla", 8)), int(ayar.get("en_az_kaynak", 3))
    aday = []
    for o in olaylar:
        say = yayin_sayisi(o)
        if say < en_az or agirlikli_sayi(o) < en_az - 0.7:
            continue
        if not o.get("ozette"):
            if _oku(o["son"]) >= simdi - timedelta(hours=8):
                aday.append((agirlikli_sayi(o, simdi), "yeni", o))
        elif say >= o.get("ozette_say", 0) + 4 and say >= 1.5 * o.get("ozette_say", 1):
            aday.append((0.85 * agirlikli_sayi(o, simdi), "gelisiyor", o))
    aday.sort(key=lambda x: -x[0])
    sinir = {"spor": 1, "bilimtek": 1, "ekonomi": 3, "en": 2}     # tek konu özeti doldurmasın
    sayac, secilen = Counter(), []
    for p, tur, o in aday:
        k = "en" if o["dil"] == "en" else konusu(o)
        if len(secilen) >= en_fazla or sayac[k] >= sinir.get(k, en_fazla):
            continue
        sayac[k] += 1
        t = temsil_basligi(o)
        secilen.append({"id": o["id"], "b": t["b"], "u": t["u"], "y": t["y"], "say": yayin_sayisi(o), "konu": konusu(o),
                        "dil": o["dil"], "tur": tur})
        o["ozette"], o["ozette_say"] = _yaz(simdi), yayin_sayisi(o)
    saat = simdi.astimezone(TR_SAAT).replace(minute=0, second=0, microsecond=0)
    return {"saat": _yaz(saat), "t": _yaz(simdi), "once": onceki, "olaylar": secilen}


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
        ozetler = g.setdefault("ozetler", [])
        saat = _yaz(simdi.astimezone(TR_SAAT).replace(minute=0, second=0, microsecond=0))
        if not ozetler or ozetler[0]["saat"] < saat:
            ozetler.insert(0, ozet_hazirla(g["olaylar"], simdi, ayar, ozetler[0]["saat"] if ozetler else None))
            del ozetler[48:]
        # tek yayında kalan haberler kısa sürede düşer, dosya şişmesin
        kisa = _yaz(simdi - timedelta(hours=10))
        g["olaylar"] = [o for o in g["olaylar"] if len(o["kaynaklar"]) > 1 or o["son"] >= kisa]
    # art arda kaç çalışmadır okunamıyor?
    onceki = {d["url"]: d for d in g.get("kaynaklar", [])}
    for d in durumlar:
        d["hata_sayisi"] = (onceki.get(d["url"], {}).get("hata_sayisi", 0) + 1) if d["hata"] else 0
    g["kaynaklar"] = durumlar
    return g


def cikti(g: dict | None, simdi: datetime | None = None) -> dict | None:
    """Uygulamanın göstereceği sade kayıt."""
    if not g or not g.get("olaylar"):
        return None
    simdi = simdi or datetime.now(timezone.utc)
    sirali = sorted(((agirlikli_sayi(o, simdi), o) for o in g["olaylar"] if yayin_sayisi(o) >= 2), key=lambda x: -x[0])
    secilen, sayac = [], Counter()
    for p, o in sirali:
        k = "en" if o["dil"] == "en" else konusu(o)
        if sayac[k] >= 20 or len(secilen) >= CIKTI_OLAY:
            continue
        sayac[k] += 1
        t = temsil_basligi(o)
        gorulen, kaynaklar = set(), []
        for x in sorted(o["kaynaklar"], key=lambda x: x["t"], reverse=True):
            if x["y"] not in gorulen:
                gorulen.add(x["y"])
                kaynaklar.append({"y": x["y"], "b": x["b"], "u": x["u"], "t": x["t"]})
        secilen.append({"id": o["id"], "b": t["b"], "u": t["u"], "y": t["y"], "konu": konusu(o), "dil": o["dil"],
                        "p": round(p, 2), "say": len(kaynaklar), "ilk": o["ilk"], "son": o["son"], "gorulme": o["gorulme"],
                        "kaynaklar": kaynaklar[:16]})
    return {"son": g.get("son"), "olaylar": secilen, "ozetler": g.get("ozetler", [])[:26],
            "kaynaklar": [{k: d.get(k) for k in ("ad", "url", "haber", "hata", "hata_sayisi")} for d in g.get("kaynaklar", [])]}


if __name__ == "__main__":
    from takip import Istemci
    d: dict = {}
    g_ = guncelle(d, Path(__file__).with_name("gundem.yaml"), lambda u: Istemci(bekleme=0, zaman_asimi=15).al(u, deneme=0))
    for k_ in g_["kaynaklar"]:
        print(("✓" if not k_["hata"] else "✗"), k_["ad"], k_["haber"], k_["hata"] or "")
    for o_ in (cikti(g_) or {}).get("olaylar", [])[:25]:
        print(f"{o_['say']:>2} yayın · {o_['konu']:<8} · {o_['b']}")

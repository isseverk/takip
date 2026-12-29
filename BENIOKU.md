# Takip Akışı

Takip ettiğin yazarların yeni köşe yazılarını, YouTube videolarını, podcast bölümlerini, Bluesky ve Telegram paylaşımlarını, Ekşi Sözlük entry'lerini ve Instagram paylaşımlarını tek bir yerde toplar. Telefonuna uygulama olarak kurulur.

Uygulamanın üç ekranı var:
- **Akış:** Yeni içerikler en üstte, gün gün ayrılmış halde. Bir yazarın adına dokununca o yazarın sayfası açılır. Yazar filtresi, arama ve okundu işareti var. Yazar satırında **‹ ›** oklarıyla kayabilir ya da **☰ Yazar seç**'e dokunup listeden (isimle süzerek) seçebilirsin. Okunmuş bir yazının kartındaki **↺ Okunmadı yap** onu yeniden okunmamış yapar. Aşağı çekince yenilenir (bilgisayarda **F5**), internet yokken de son akışı gösterir. Kontroller 2 saatten uzun süredir yapılmadıysa en üstte uyarı çıkar.
- **Gündem:** Dünyadaki en önemli haberler, yapay zekâ ve dört büyük takımın spor haberleri, her sabah 08.00 ve akşam 20.00 özetiyle. Ayrıntısı aşağıda **Gündem sekmesi** bölümünde.
- **Günün özeti:** Son 24 saatte, 3 günde ya da 7 günde gelenler kişiye göre toplu halde. Ana ekrandaki Takip simgesine uzun basıp **Günün özeti**'ni seçerek açılır.
- **Kaynaklar:** Yazar ya da kanal ekleyip çıkarırsın, bir kaynağın adresini değiştirirsin, bir kişinin adını düzeltirsin (⋯ → **Adını düzelt**). Telefonda YouTube'da ya da Chrome'da açtığın bir sayfayı **Paylaş → Takip** ile doğrudan ekleyebilirsin.
- **Ayarlar:** GitHub bağlantısı, cihazlar arası eşitleme ve "şimdi kontrol et" düğmesi.

---

## Kurulum — bir kere yapılır, yaklaşık 15 dakika

Kontrolleri GitHub'ın sunucuları yarım saatte bir yapar, bilgisayarının açık olması gerekmez. Adımları **bilgisayardan** yapmak daha kolay. Son iki adım telefonda.

**A. Hesap ve depo (bilgisayarda)**
1. **github.com** adresinde ücretsiz bir hesap aç (**Sign up**). E-postana gelen kodla hesabı doğrula.
2. Sağ üstteki **+** menüsünden **New repository** seç.
   - **Repository name:** `takip`
   - **Public** seç. Ücretsiz sayfa yayını için gerekiyor. Depoda yalnızca zaten herkese açık yazıların bağlantıları ve takip listen bulunur.
   - **Create repository**'ye bas.
3. Açılan sayfada **uploading an existing file** bağlantısına tıkla. Zip'ten çıkardığın `takip` klasörünün **içindeki her şeyi** seç, sürükleyip bırak, sonra **Commit changes**'e bas. `.github` klasörünün de yüklendiğinden emin ol; otomatik çalışma onun içinde.

**B. İki ayar (bilgisayarda)**
4. Deponun **Settings** sekmesinden **Actions → General** sayfasına git. En alttaki **Workflow permissions** bölümünde **Read and write permissions**'ı seç, **Save**'e bas.
5. **Settings → Pages** sayfasına git. **Source** olarak **GitHub Actions** seç.

**C. İlk çalıştırma (bilgisayarda)**
6. **Actions** sekmesine git. Bir uyarı çıkarsa yeşil düğmeye basıp iş akışlarını etkinleştir. Soldan **Takip akışını güncelle**'yi seç, sağdaki **Run workflow → Run workflow**'a bas. 2–4 dakika sürer.
7. Bitince (yeşil ✓) uygulamanın adresi şu olur: `https://KULLANICIADIN.github.io/takip/`. Adres, çalışmanın özet sayfasında da yazar.

**D. Telefona kur (Android)**
8. Bu adresi telefonda **Chrome** ile aç. Altta "Takip'i yükle" önerisi çıkar. Çıkmazsa ⋮ menüsünden **Uygulamayı yükle** seç. Ana ekrana Takip simgesi gelir.
9. Uygulamada **Ayarlar → GitHub bağlantısı** bölümüne git. "Anahtar nasıl alınır?" adımlarını izleyip anahtarı yapıştır ve **Kaydet ve dene**'ye bas. Bu adım telefondan ekleme ve çıkarma yapabilmen için gerekli.

Bundan sonra akış her yarım saatte bir kendiliğinden güncellenir. GitHub zamanlanmış işleri yoğun saatlerde saatlerce geciktirebilir ya da atlayabilir; düzenli çalışması için aşağıdaki **Kontrolleri düzenli yapmak** bölümünü uygula.

> GitHub, depoda 60 gün boyunca hiç değişiklik olmazsa zamanlanmış işleri durdurabilir. Program bunu önlemek için 50 günde bir depoya küçük bir "Canlı tut" kaydı atar. Yine de durursa GitHub e-posta atar; Actions sekmesinden tek tıkla yeniden açılır.
>
> Program, daha önce gördüğü yazıların kaydını depodaki ayrı bir **veri** dalında tutar. Bu dal ilk çalışmada kendiliğinden oluşur; silme. Böylece ana depo her yarım saatte büyümez.

## İsteğe bağlı — Kendi Windows bilgisayarında da çalıştırmak

1. **python.org** adresinden Python'u kur. Kurarken **"Add python.exe to PATH"** kutusunu işaretle.
2. Bu klasördeki **`calistir.bat`** dosyasına çift tıkla. İlk seferde gerekli parçaları kurar, kaynakları kontrol eder ve akış sayfasını açar.
3. Otomatik çalışsın istersen **`zamanlayici_kur.bat`** dosyasına çift tıkla. Bilgisayar açıkken her 30 dakikada bir arka planda, pencere açmadan çalışır. Sayfayı görmek için `docs\index.html` dosyasını aç.

Bu yol yalnızca bilgisayarda bakmak içindir; telefondaki uygulama GitHub'daki sürümü gösterir.

---

## Yazar / kaynak eklemek ve çıkarmak

**Sadece adıyla (en kolayı):** Uygulamada **Kaynaklar → + Ekle → İsimle bul**'a bas, kişinin adını yaz. Program haber sitelerindeki köşe sayfasını ve kişisel blogunu kendisi arar, birkaç dakika içinde bulduklarını ekler. Köşesi ya da blogu olan kişilerin YouTube kanalı eklenmez; yalnızca köşesi ya da blogu bulunamayanlar için YouTube kanalı aranır. Program, kişinin o sitede gerçekten kendi yazılarının çıktığını ve sayfanın son 4 ayda güncellendiğini doğrulamadan öneri yapmaz; önermediklerini gerekçesiyle yazar.

**Onay bekleyenler:** Program bulduklarını doğrudan takibe almaz. Kaynaklar'ın en üstündeki **Onay bekleyenler** bölümünde her öneri, neden önerildiği ve o kaynaktan gelen son 2-3 içeriğin başlığıyla görünür. Başlıklara dokunup kontrol edebilirsin. Doğru olanları işaretli bırakıp **Seçilenleri takip et**'e bas. Hiçbiri doğru değilse **Hiçbiri doğru değil**'e, adresi biliyorsan **Adresi elle ekle**'ye bas. Bekleyen öneri sayısı alttaki Kaynaklar simgesinde de görünür. Birden fazla kişiyi aynı anda eklemek için her ismi ayrı satıra yaz (virgülle ayırmak da olur). Bir çalışmada en çok 8 kişi aranır, fazlası sonraki yarım saate kalır.

**Adresi biliyorsan:** **+ Ekle → Adresi biliyorum**'a bas ve adresi yapıştır. Türü uygulama kendisi tanır:

| Yapıştırdığın | Tanınan tür |
|---|---|
| Gazete yazar sayfası | Köşe |
| `youtube.com/@kanal` ya da bir video bağlantısı | YouTube |
| Blog, Substack, Medium ya da RSS adresi | Blog / RSS |
| `bsky.app/profile/…` ya da `kullanici.bsky.social` | Bluesky |
| `t.me/kanaladi` | Telegram (yalnızca herkese açık kanallar) |
| `podcasts.apple.com/…` ya da `open.spotify.com/show/…` | Podcast |
| `eksisozluk.com/biri/…` ya da bir başlık | Ekşi Sözlük |
| `instagram.com/hesap` ya da `@hesap` | Instagram |

Var olan bir yazarın adını seçersen kaynak onun altına eklenir.

**Başka kanallarda program yapan ya da konuk olan kişiler** (ör. futbol yorumcuları): **İsimle bul** ekranında **YouTube'da adının geçtiği programları da takip et** kutusunu işaretle. Program son bir haftanın YouTube videolarında kişinin adını arar; başlığında adı geçen yeni videolar, hangi kanalda olursa olsun akışa gelir ve kartta kanalın adı görünür. Zaten takip ettiğin biri için Kaynaklar'da adının yanındaki **⋯ → YouTube'da adının geçtiği programları ekle** de olur. İsimle bul köşe yazısı bulamazsa bu yolu kendiliğinden de dener. Kısa videolar (Shorts) alınmaz.
- **Kısayol:** YouTube uygulamasında bir kanalı, ya da Chrome'da bir yazarın sayfasını açıp **Paylaş → Takip** de. Form adres dolu olarak açılır.
- **Çıkarmak:** Yazarın ya da kaynağın yanındaki **⋯** düğmesine bas, sonra **Takipten çıkar** / **Bu kaynağı kaldır** seç. O kaynaktan gelmiş içerikler de akıştan hemen kalkar. Çıkardığın kişi ve kaynaklar listeden tamamen kalkar ve hiç kontrol edilmez (geri istersen yeniden eklersin). Telefon dosyasında kalan izleri (sevdiklerim işareti, isimle arama geçmişi, ad düzeltmesi) sıradaki kontrolde kendiliğinden silinir. `kaynaklar.yaml`'daki bir kişiyi çıkarırsan dosyadan da silmek istersen satırlarını elle kaldır; silmezsen kapalı kalır.
- **Adresi değişen yazar:** **⋯ → Adresini değiştir** seç.

Değişiklik birkaç dakika içinde akışa yansır. Telefondan yapılanlar `kaynaklar_uygulama.json` dosyasında tutulur.

**Bilgisayardan (gelişmiş):** `kaynaklar.yaml` dosyasını da düzenleyebilirsin. GitHub'da dosyaya tıklayıp ✏️ simgesine bas ve mevcut örneklerden birini kopyala:

```yaml
  - ad: Yeni Yazar
    kaynaklar:
      - tur: sayfa
        url: https://www.gazete.com/yazarlar/yeni-yazar
        dogrula: true
```

Yeni türlerle ilgili bilmen gerekenler:
- **Bluesky:** Yalnızca kişinin kendi paylaşımları gelir, başkalarına yazdığı yanıtlar atlanır.
- **Telegram:** Kanalın herkese açık önizlemesi okunur, bu yüzden son 20 kadar mesaj görülür. Yarım saatte 20'den fazla mesaj atan kanallarda arada kalanlar kaçabilir.
- **Podcast:** Apple Podcasts bağlantısı en sağlam yoldur. Spotify bağlantısında program aynı podcasti Apple'ın listesinde arar; yalnızca Spotify'da yayınlanan podcastler bulunamayabilir.

**Instagram**, giriş yapmadan otomatik okumayı çoğu zaman engeller. Kalıcı çözüm için **rss.app** gibi bir servisten hesabın RSS adresini alıp telefondan **Blog / RSS** türüyle ekle.

## Okundu işaretleri ve cihazlar arası eşitleme

Açtığın yazılar soluk görünür. Yanlışlıkla okundu sayılanı kartındaki **↺ Okunmadı yap** ile geri alabilirsin.

Bir yazıyı akışta görmek istemiyorsan kartın sağ üstündeki kırmızı **✕**'e bas. "Akıştan kaldırmayı onaylıyor musun?" penceresinde **Kaldır** dersen yazı akıştan, yazar sayfasından ve Günün özeti'nden kalkar ve okundu sayılır. Hemen çıkan **Geri al** ile vazgeçebilirsin; sonradan **Ayarlar → Akıştan kaldırdıkların → Hepsini geri getir** ile hepsi geri gelir. Kaldırdığın yazının yerine o yazarın daha eski bir yazısı gelmez. Eşitleme açıksa kaldırma ve geri getirme diğer cihazlarına da geçer.

Çok beğendiğin bir yazıyı saklamak için kartın sağ üstündeki **🔖** (arşiv) düğmesine bas ve "Bu yazıyı arşivlemek istiyor musun?" penceresinde **Arşivle** de. Arşivlenen yazının düğmesi dolu görünür; Akış'taki filtre satırında **🔖 Arşiv** belirir ve oraya basınca bütün arşiv açılır (arama da çalışır). Arşiv, yazının başlığını, adresini, yazarını ve tarihini kendisi sakladığı için yazı 30 günü geçip akıştan düşse de arşivde kalır. Arşivden çıkarmak için arşivdeki yazının 🔖 düğmesine basıp onayla. Arşiv okundu işaretleriyle birlikte şifreli eşitlenir; eşitleme açıksa telefon değişse ya da tarayıcı verisi silinse de kaybolmaz.

Okundu işaretlerini telefonunla bilgisayarın arasında eşitleyebilirsin:
1. Her iki cihazda da Takip'i aç ve **Ayarlar → GitHub bağlantısı** bölümüne anahtarı gir (telefonda kullandığın anahtarı bilgisayarda da kullanabilirsin).
2. Birinci cihazda **Ayarlar → Cihazlar arası eşitleme** bölümünde bir parola belirle ve **Eşitlemeyi aç**'a bas.
3. Diğer cihazda aynı parolayı gir.

Bundan sonra uygulama her açılışta ve bir yazıyı okuduğunda, okunmadı yaptığında, akıştan kaldırdığında ya da arşivlediğinde birkaç saniye içinde eşitlenir. Bu bilgiler depodaki ayrı bir **okundu** dalında, senin parolanla şifrelenmiş olarak durur; depo herkese açık olsa da kimse okuyamaz. Parolayı unutursan aynı bölümden yeni parola belirleyip baştan başlayabilirsin; bu cihazdaki işaretlerin kaybolmaz.

## Sevdiğim yazarlar (★)

Kaynaklar'da kişinin kartındaki **☆**'e ya da yazar sayfasındaki **☆ Sevdiklerime ekle**'ye dokun; yıldız dolar (**★**). Sevdiğin yazarların adının yanında akışta, yazar sayfasında ve Günün özeti'nde ★ görünür. Akışın üstündeki **★ Sevdiklerim** düğmesi yalnızca onların yazılarını gösterir; **☰ Yazar seç** listesinde ve Günün özeti'nde de en başta dururlar. Seçimin `kaynaklar_uygulama.json` içinde `favoriler` altında saklanır, telefonda ve bilgisayarda aynıdır. Tekrar dokununca yıldız kalkar.

## Yazar adını düzeltmek

Kaynaklar'da kişinin ⋯ menüsünden ya da yazar sayfasından **✏️ Adını düzelt**'e bas ve doğru yazılışı gir (ör. *ismail arı* → *İsmail Arı*). Sıradaki kontrolde ad her yerde değişir; geçmiş içerikler, okundu işaretleri ve kapattığın kaynaklar korunur. `kaynaklar.yaml`'daki kişilerde dosyanın kendisi değişmez; düzeltme `kaynaklar_uygulama.json` içinde `ad_esleme` altında saklanır. Uygulamada görünen başka birinin adını vermek engellenir. Takipten çıkardığın (görünmeyen) birinin adını verirsen ikisi tek kişide birleşir: içerikler korunur, gizli kaydın ayrı kaynakları kapalı kalır.

## Yazar sayfası

Akışta, Günün özeti ekranında ya da Kaynaklar'da bir yazarın adına dokun. Açılan sayfada şunlar var:
- Son 30 günde kaç içerik geldiği ve haftada ortalama kaç yazdığı.
- Kaynaklarının durumu ve varsa adres denetimi uyarısı.
- Akışta görünen son içerikleri (en fazla 5).
- **Kaynakları düzenle** ve **Adını düzelt** düğmeleri.

## Akışa hangi yazılar girer?

- Site bir yazının başlığını sonradan düzeltip adresini değiştirse de (ör. BirGün'de `tekin-de-…-754572` → `gursel-tekin-de-…-754572`) adresin sonundaki yazı numarası aynı kaldığı için yazı akışa ikinci kez girmez; mevcut kart yeni başlık ve adresle güncellenir, okundu ve arşiv işaretleri korunur.
- Akışta her kişinin **en fazla son 5 içeriği** görünür ve **30 günden eskiler gösterilmez**. Bir kaynak ilk eklendiğinde de son 30 günün yazıları (en az en yeni 3'ü) alınır ("yeni" sayılmaz).
- Sonraki her kontrolde yalnızca yeni yazılar eklenir. Yazının sayfasında tarih yoksa adresteki gün kullanılır (ör. `…/2026-10-23/…`); saati bilinmediği için kartta saat yazmaz.
- Sitenin listesinde sonradan beliren eski bir yazı ("çok okunanlar" kutusu gibi) 3 günden eskiyse "yeni" sayılmaz, 30 günden eskiyse hiç alınmaz.
- Program 45 günlük içeriği saklar (yazının kendi tarihine bakılır). Yazar sayfasındaki "son 30 günde kaç içerik" sayısı bunlardan hesaplanır; akışta yine yalnızca son 5'i görünür. **Günün özeti** ekranı seçtiğin aralıktaki bütün içerikleri gösterir.

## Doğrulama işareti (✓ / ?)

Kartlarda kaynağın yanında küçük bir işaret durur; dokununca açıklaması çıkar.
- **✓** — içeriğin o kişiye ait olduğu belli: yazının sayfasında imzası var, kişinin kendi yazı listesinden ya da kendi sitesi/kanalı/hesabından geldi, ya da Google Haberler üzerinden gelip adresi kişinin yazar klasöründe çıktı.
- **?** — emin değiliz: YouTube'da başlığında adı geçen program (konuk ya da konu olabilir), adresi doğrulanamayan Google Haberler sonucu, imza yerinde değil de yalnızca sayfanın bir yerinde adı geçen yazı, adresinde yazar adı olmayan bir sitede (ör. Dünya: `/kose-yazisi/…`) site açılmadığı için imzasına bakılamayan köşe yazısı.

Program, başlığında kişinin adının haber öznesi olarak geçtiği sayfaları ("X gözaltına alındı", "X adli kontrolle serbest bırakıldı") artık kişinin yazısı saymaz; "Ad Soyad | Başlık" ya da "… yorumladı" gibi imza kalıpları ise sorun değildir. Eski "İsimle bul" sürümünün yazar sayfası yerine tek bir haberi kaynak diye eklediği durumlar da kendiliğinden temizlenir; kişinin başka kaynağı kalmazsa yeniden aranır ve bulunanlar Onay bekleyenler'e düşer.

## T24 yazıları (Android)

T24'ün sitesine Türkiye'den erişim engelli olduğu için T24 yazılarının kartında 📱 işareti durur. Android telefonda başlığa dokununca yazı tarayıcı yerine **T24 uygulamasında** açılır. Uygulama yüklü değilse Google Play'deki T24 sayfası açılır. Bilgisayarda bağlantı eskisi gibi siteye gider.

## Adres denetimi — yazarlar hâlâ aynı yerde mi?

Gazeteciler yer değiştirdiğinde eski sayfaları açılmaya devam eder. Bu yüzden program her çalışmada ayrıca şunlara bakar:

- **Sessizlik:** Bir yazardan 10 gündür yeni yazı gelmediyse uyarır. Haftada bir yazanlar için bu süre 16 gün; `kaynaklar.yaml` içinde yazara özel `sessizlik_gun:` ile değiştirilebilir (Timur Soykan için 30 gün: ayda birkaç kez yazıyor).
- **Erişim:** Yazarın sayfası 6 saattir açılmıyorsa, ya da açılıp hiç yazı vermiyorsa uyarır.
- **Haber taraması:** Haftada bir Google Haberler'de yazarın adını tarar. Son 30 günde hangi sitelerde "X yazdı" şeklinde imzalı yazısı göründüğünü kaydeder. Sessiz kalan yazarlar 2–3 günde bir taranır.

Uyarılar Akış'ın ve Kaynaklar'ın en üstündeki **⚠ … yazar için takip listesini kontrol et** satırındadır; Kaynaklar düğmesindeki sayı bunları gösterir. Yazar sessizken imzalı yazıları başka bir sitede görünüyorsa uyarı şöyle olur: **"⚠ Can Ataklı: 20 gündür yeni yazı gelmedi; imzalı yazıları X sitesinde görünüyor — adresini değiştirmen gerekebilir"**. Yanında örnek yazının bağlantısı da olur.

Program adresi kendiliğinden değiştirmez. Haberlerde adı geçmek her zaman o sitede yazdığı anlamına gelmediği için son karar sende. Değişiklik gerekiyorsa uyarıdaki **Düzelt** düğmesine bas, ardından **⋯ → Adresini değiştir** seç.

Tüm yazarların durumu sayfanın altındaki **"Yazar adres denetimi"** bölümünde görünür: son yazı tarihi, haberlerde göründüğü siteler ve son tarama zamanı. Taramayı hemen yaptırmak için bilgisayarında `python takip.py --denetle` komutunu çalıştırabilirsin.

## Bir kaynak çalışmıyorsa

Akış sayfasının en altındaki **"Kaynakların durumu"** bölümüne bak:

- ✗ işareti, sitenin açılamadığını ya da engellediğini gösterir.
- ! işareti, sayfanın açıldığını ama yazı bulunamadığını gösterir. Bu durumda site tasarımı ya da adresi değişmiş olabilir.

Bilgisayarında `python takip.py --kontrol` komutunu çalıştırırsan her kaynağın kaç öğe bulduğunu ve ilk birkaç başlığı listeler. Bu komut hiçbir şey kaydetmez.

## Gündem sekmesi

Program 50'den fazla haber yayınının kendi RSS akışını yarım saatte bir okur, aynı olayı anlatan başlıkları birleştirir ve olayları **kaç ayrı yayının haber yaptığına göre** sıralar. Yapay zekâ kullanmaz; başlıklar yayınların kendi başlıklarıdır.

- **Sabah ve akşam özeti:** Her gün 08.00 ve 20.00'den sonraki ilk kontrolde, önceki özetten bu yana önem eşiğini geçen bütün haberler toplanır. Sayı sınırı yoktur. Haberler üç konuya ayrılır: Dünya, Yapay zekâ, Spor. Her konunun ilk 3 haberi açıktır; gerisi **"… haber daha"** düğmesindedir.
- **Önem eşiği:** Dünya haberi için en az 5, spor için 7, yapay zekâ için 2 ayrı yayın. `gundem.yaml` içindeki `en_az_kaynak` bölümünden değiştirilir: özet uzun geliyorsa sayıyı artır, kısa geliyorsa azalt.
- **Türkiye ve ekonomi haberleri gösterilmez.** Bu yayınlar yine okunur, çünkü dünya haberlerini kaç yayının verdiğini onlar da artırır.
- **Başlıklar nasıl birleşir:** Bir yayının kendi başlıkları tek başına haber oluşturmaz ve kendi aralarında birleşmez (ör. Medyascope'un her gün çıkan "Ruşen Çakır yorumladı: …" videoları). Büyük takım adları en çok bir ortak sözcük sayılır ("Galatasaray'da ayrılık" ile "Fenerbahçe'de ayrılık" aynı haber değildir). "Damga vuran", "sosyal medya", "yürek yakan" gibi kalıp sözler de iki başlığı aynı haber yapmaya yetmez. Dört ya da daha çok başlıklı bir habere katılmak için ortak sözcüklerin o haberin en az iki başlığında geçmesi gerekir; tek bir başlıktaki bir söz ilgisiz haberi içine çekmez.
- **Spor:** Takım haberi sayılması için yayınların yarısı ya da en az üçü takımı başlığında anmalı (ör. "Salah'ın adı Trabzon'da caddeye verildi" haberinde çoğu başlık şehri anar).
- **Aynı haber ikinci kez çıkmaz:** Özete giren her haber bir hafta hatırlanır. Onu yazan yayın sayısı artsa da, haber başka başlıkla ya da İngilizce olarak yeniden gelse de özete girmez.
- **yeni gelişme:** Daha önce özete girmiş bir konu ancak yeni başlıkların en az yarısında, eskilerde hiç geçmeyen bir bilgi varsa döner. Yeni başlığıyla görünür, altında önceki başlık yazar. Hiç istemiyorsan `gundem.yaml`'da `gelismeler: false` yap.
- **Eski özetler:** Sekmenin altında yalnızca son 2 özet durur, daha eskileri silinir.
- **Sıradaki özete kadar birikenler:** İki özet arasında çıkan haberler burada kapalı durur. Beklemeden bakmak istersen dokun.
- **Yapay zekâ:** Bu konudaki haberler hangi yayında çıkarsa çıksın başlığından tanınır ve bu konuya girer. Yalnızca yapay zekâ yazan İngilizce akışlar ve Türkçe teknoloji yayınları da okunur; teknoloji yayınlarının öteki haberleri alınmaz.
- **Spor:** Yalnızca Galatasaray, Fenerbahçe, Beşiktaş ve Trabzonspor haberleri alınır. Liste `gundem.yaml` içindeki `spor_yalniz` satırındadır.
- **Gösterilmeyen konular:** Kültür-eğlence ve bilim-teknoloji haberleri de tanınır ama özete girmez.
- **Haftanın özeti kapalı.** Açmak için `gundem.yaml`'da `hafta_ozeti: true` yap: pazar 20.00 özetiyle birlikte haftanın en çok yayında çıkan 10 haberi hazırlanır.
- **Yayın sayısı:** "8 yayın"a dokununca aynı haberi kimin hangi başlıkla verdiği açılır. Aynı sahibin ikinci yayını sıralamada daha az sayılır.
- **Süzülenler:** Burç, yayın akışı, "saat kaçta", çekiliş ve sınav sonucu, "deprem mi oldu" gibi sayfalar alınmaz.
- **Saatleri değiştirmek:** `gundem.yaml` içinde `ozet_saatleri: ["08:00", "20:00"]`. Tırnakları silme. Üçüncü bir saat de ekleyebilirsin.

**Haber kaynaklarının kontrol listesi** sekmenin en altındadır:
- **✗ Okunamayanlar** en üstte, nedeni ve art arda kaç kontroldür okunamadığıyla görünür.
- **! Açılıyor ama haber vermiyor:** Sayfa açılıyor, son 24 saatte haber yok. Günlerce sürerse adres eskimiş olabilir.
- **↻ Yedekten okunanlar:** Site programı engelliyor; başlıklar Google Haberler'den alınıyor. Bunun için kaynağın satırına `yedek: site.com.tr` yazılır.
- **✓ Çalışanlar** konularına göre, son haberlerinin saatiyle durur.

Kaynak eklemek ya da çıkarmak için `gundem.yaml` dosyasını düzenle. Sekmeyi kapatmak için aynı dosyada `acik: false` yaz.

Çok yayının yazması haberin doğru olduğu anlamına gelmez; önemli bir haberde birkaç yayının başlığını karşılaştır.

## Kontrolleri düzenli yapmak (cron-job.org)

GitHub'ın kendi zamanlayıcısı güvenilir değil. Ücretsiz **cron-job.org**, kontrolü yarım saatte bir dışarıdan başlatabilir. Bir kere kurulur, programda bir şey değişmez. GitHub'ın zamanlayıcısı yedek olarak kalır.

**A. Yalnızca bu işe yarayan bir anahtar (GitHub)**
1. `https://github.com/settings/personal-access-tokens/new` adresini aç.
2. **Token name:** `takip-zamanlayici`. **Expiration:** en uzun süre.
3. **Repository access → Only select repositories** → `takip`.
4. **Permissions → Repository permissions → Actions: Read and write**. Başka izin verme. Uygulamadaki anahtarı burada kullanma; o, dosyaları da değiştirebilir.
5. **Generate token**'a bas ve anahtarı kopyala.

**B. Zamanlayıcı (cron-job.org)**
1. Hesap aç, **Create cronjob**'a bas. **Title:** `Takip`
2. **URL:** `https://api.github.com/repos/isseverk/takip/actions/workflows/takip.yml/dispatches`
3. **Schedule:** 30 dakikada bir.
4. **Advanced** sekmesinde:
   - **Request method:** `POST`
   - **Request body:** `{"ref":"main"}`
   - **Headers:** `Authorization` → `Bearer ANAHTARIN` (Bearer'dan sonra bir boşluk), `Accept` → `application/vnd.github+json`
5. Hata olursa e-posta gönderme seçeneğini aç. Anahtarın süresi dolunca böyle haberin olur.
6. **Test run**'a bas. **200** ya da **204** başarılı demektir. **401**: anahtar yanlış. **403**: Actions izni eksik. **404**: adres yanlış ya da anahtar bu depoya açık değil.

Anahtar sızarsa GitHub'da aynı sayfadan silmen yeterli. Programın kodunu ve takip listeni değiştiremez.

## Yazıları internette yayımlanmayan yazar

Sözcü'nün sitesi 18 Kasım 2026'dan beri İsmail Saymaz'ın yazılarını yayımlamıyor. Yazıları bu yüzden T24'te onları aktaran haberlerden izlenir ve akışta **T24 aktarımı** etiketiyle görünür. Bunlar yazının kendisi değil, haberdeki özetidir. T24'ün haber yapmadığı yazılar gelmez; televizyon ve sosyal medya sözleri alınmaz. Sözcü yazıları yeniden yayımlarsa onlar da kendiliğinden gelir.

Aynı yöntemi başka biri için kullanmak istersen `kaynaklar.yaml` içinde kişinin kaynaklarına `tur: aktarim` ve `site: t24.com.tr` ekle.

## "Takip Akışım requires the following app: Chrome" uyarısı (Android)

Takip, telefonda Chrome'un üzerinde çalışır. Bu uyarı, telefon Chrome'u bulamadığında ya da Chrome devre dışı olduğunda çıkar; program daha açılmadan geldiği için programdaki bir hatadan kaynaklanmaz.

1. Telefonu yeniden başlat ve Takip'i yeniden aç (Chrome o sırada güncelleniyor olabilir).
2. Uyarıdaki **INSTALL**'a bas. Play Store'da Chrome sayfası açılır: **Etkinleştir**, **Yükle** ya da **Güncelle** yazıyorsa ona bas.
3. Olmazsa **Ayarlar → Uygulamalar → Chrome → Etkinleştir**.

Chrome'un verilerini silme: GitHub anahtarı ve eşitleme parolası orada durur. Silindiyse Takip'in **Ayarlar** ekranından ikisini yeniden gir.

## Dosyalar

| Dosya | Ne işe yarar |
|---|---|
| `takip.py` | Programın kendisi |
| `kaynaklar.yaml` | Takip listesi ve ayarlar |
| `kaynaklar_uygulama.json` | Telefondan yapılan ekleme/çıkarmalar (uygulama yazar, elle düzenlemen gerekmez) |
| `uygulama/` | Telefon uygulamasının simgeleri ve çevrimdışı çalışma dosyaları |
| `sablon.html` | Uygulamanın ekranları |
| `veri/durum.json` | Daha önce görülen yazıların kaydı. Bulutta depodaki **veri** dalında tutulur; o dalı silersen her şey "ilk çalıştırma" sayılır. |
| `okundu` dalı | Eşitleme açıksa okundu işaretleri (şifreli). Silersen eşitleme baştan başlar, cihazlardaki kayıtlar kaybolmaz. |
| `docs/` | Üretilen akış sayfası ve RSS |
| `gundem.py` | Gündem sekmesinin programı |
| `gundem.yaml` | Gündem'in haber kaynakları ve ayarları |
| `.github/workflows/takip.yml` | Bulutta yarım saatlik otomatik çalışma |
| `calistir.bat`, `zamanlayici_kur.bat` | Windows'ta çalıştırma ve otomatik zamanlama |

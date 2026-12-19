# Günde iki özet: ekranda kısa, düğmede tam

Özet 08.00 ve 20.00'de hazırlansın; sabit bir haber sayısı yerine her konunun kendi önem eşiği olsun (eşik: bir haberi özete sokan en az ayrı yayın sayısı). Ekranda 5 öne çıkan haber ile her konunun ilk 3 haberi, yani **20 kadar başlık** açık dursun; gerisi "… haber daha" düğmesinde beklesin. Gösterilen haber **7 gün hatırlansın**, yalnızca yeni bilgi gelirse dönsün. "Yapay zekâ" konusu, açılıp doğrulanan TechCrunch AI ve DonanımHaber'le başlasın; öteki kaynaklar, programın onları okuyabildiği görülünce kalıcı olsun.

Bu düzen programa uygulandı ve 18–19 Aralık kayıtlarıyla denendi. Aşağıda her bilginin türü baştaki kalın sözcükle belirtiliyor.

## Günde iki özet makul, kanıtı ise dolaylı

**Araştırma:** Hindistan'da 237 telefon kullanıcısıyla yapılan deneyde bildirimleri günde üç kez toplu almak, alışılmış düzene göre dikkatsizliği ve stresi azalttı. Saat başı toplu almak yalnızca bölünme hissini hafifletti. Üç kez alanlarda bir şey kaçırma kaygısı arttı ([Fitz ve ark., 2019](https://static1.squarespace.com/static/57a40c19414fb54f51f8095f/t/614a55faa7b89e25f4e48ad1/1632261627146/2019+Fitz+Batching.pdf)). Deney haber özetlerini değil bildirimleri inceledi; günde iki kezi denemedi.

**Çıkarım:** Saat başı düzeni bırakmak makul. Kaçırma kaygısına karşı program her özetin başına hangi saatten beri biriken haberleri kapsadığını yazıyor.

## Haber sayısını sınır değil, eşik belirlemeli

**Yayıncı uygulaması:** Yahoo News Digest 2015'te sabah ve akşam çıkıyor, genellikle 7–8, bazen 11 haber veriyordu. New York Times'ın kesin bir sayı kuralı yoktu; Vox'un akşam e-postası üç önemli haberle açılıyordu ([Nieman Lab, 2015](https://www.niemanlab.org/2015/09/what-you-need-to-know-how-six-publishers-digest-the-news-for-their-readers/)).

**Kendi ölçümümüz:** 19 Aralık'ta 08.00–19.26 arasında en az 5 yayında çıkan 39, en az 8 yayında çıkan 14, en az 10 yayında çıkan 7 olay vardı. Demek ki "ideal sayı" büyük ölçüde seçilen eşiğe bağlı. Uygulanan eşikler şöyle: Türkiye 6, dünya 5, ekonomi 6, spor 7, İngilizce basın 4, bilim-teknoloji 3, yapay zekâ 2. Bu eşiklerle akşam özeti denemelerde **55–67 haber** tuttu; ilk anda **21'i** açıktı.

**Çıkarım:** Araştırmacının kendi tahmini daha kısaydı: özet başına 8–12, en çok 15 kadar başlık. Bu tahminin tek dayanağı Yahoo'nun 2015'teki uygulaması; ideal olduğunu gösteren bir kanıt değil. Siz 8 haberle sınırlanmak istemediğiniz için bu rapor "ekranda kısa, düğmede tam" düzenini yeğliyor: ilk bakış çabuk bitiyor, eşiği geçen hiçbir haber atılmıyor. Bedeli de var: bütün düğmeleri açarsanız liste uzundur.

## Haber ancak yeni bilgiyle geri dönmeli

**Kendi ölçümümüz (eski düzen):** 11 özetteki 88 satırın 11'i "gelişiyor" etiketiyle geri dönmüştü. İki dil ayrı izlendiği için Luigi Mangione haberi de 1'i İngilizce, 3'ü Türkçe olmak üzere 4 kez çıkmıştı.

**Araştırma:** Bildirim sistemlerini sınayan bir değerlendirme, aynı olayla ilgili sonraki iletiyi önemli yeni bilgi taşımıyorsa tekrar sayıyor ([TREC 2017](https://cs.uwaterloo.ca/~jimmylin/publications/Lin_etal_TREC2017.pdf)).

**Yayıncı uygulaması:** Haber okuma hizmeti Feedly, yeni yazıları son bir haftanın yazılarıyla karşılaştırıyor ([Feedly, 2024](https://feedly.com/engineering/posts/reducing-clustering-latency)).

**Kendi ölçümümüz (yeni düzen):** Zorlama testinde aynı gün için 8 özet, toplam 96 satır üretildi. **Yalnızca 2 konu geri döndü; ikisinde de yeni bilgi vardı.** Başka bir testte 113 olayın haberleri ikiye bölündü ve ikinci yarı yeni olay gibi verildi. Program yarım gün sonra 110'unu, 3 gün sonra 101'ini tanıdı; 4 olayı başka bir habere benzetti, bunların en az 2'si gerçekten aynı haberdi. Türkçe–İngilizce 19 eşleşmenin 13'ü açıkça doğru, 4'ü olası, 2'si yanlıştı.

**Çıkarım:** Tekrar azalır ama sıfırlanmaz. Bir haberi daha çok yayının vermesi, tek başına onu geri getirmemeli. Yanlış eşleşme yeni bir haberi gizleyebileceği için program iki dildeki haberleri kalıcı olarak birleştirmiyor, yalnızca aynı kartta gösteriyor.

## Üç yeni kaynak doğrulandı, kalanı sınanmalı

**Kendi ölçümümüz:** Eski listede 58 haber akışından (sitenin yeni haberlerini programa veren adres) 55'i okunuyordu. T24, Halk TV ve Artı Gerçek 46 kontroldür okunamıyordu.

| Eklenen kaynak | Konu | Durum |
|---|---|---|
| [TechCrunch AI](https://techcrunch.com/category/artificial-intelligence/feed/) | Yapay zekâ (İngilizce) | Açıldı, güncel |
| [DonanımHaber](https://www.donanimhaber.com/rss/tum/) | Teknoloji, yapay zekâ | Açıldı, güncel |
| [Sözcü Son Dakika](https://www.sozcu.com.tr/feeds-son-dakika) | Genel | Açıldı, güncel; yalnızca 5 haber |
| Sözcü Gündem | Genel | Açılmadı; [Sözcü'nün listesinde](https://www.sozcu.com.tr/rss-servisleri) var |
| The Decoder, Ars Technica AI, MIT Technology Review AI, Wired AI | Yapay zekâ (İngilizce) | Açılmadı; [Feeder rehberinde](https://feeder.co/knowledge-base/rss-content/ai-news-rss-feeds/) var |
| Guardian AI, BBC Technology, Webrazzi, Teknoblog | Yapay zekâ, teknoloji | Açılmadı |
| T24, Halk TV, Artı Gerçek (Google Haberler yedeği) | Genel | Gerçek sitelerle denenmedi |

"Açıldı", araştırma sırasında açıldı demek; programın da okuyabildiğini kanıtlamaz.

**Çıkarım:** DonanımHaber bütün haberlerini tek akışta veriyor ([DonanımHaber](https://www.donanimhaber.com/rss)); program yapay zekâ haberlerini başlıktaki sözcüklerden tanıyor. Yapay zekâ eşiğinin 2 olması, doğrulanmış kaynak azlığından ötürü uygun. OpenAI ve Google blogları eklenmedi; ileride eklenirse şirket duyurusu oldukları için bağımsız yayın sayılmamalı. The Verge, erişim izni gerektirdiği için eklenmedi. Sözcü listeye muhalif çizgide bir ses katıyor (başvurulan rapor bunu gazete için değil, [Sözcü TV için](https://reutersinstitute.politics.ox.ac.uk/digital-news-report/2026/turkey) söylüyor) ama okunamayan üç kaynağın yerini tutmuyor. Aynı yayının iki akışı programda tek yayın sayılıyor; böylece eşik yapay olarak aşılmıyor.

## Doğrulanamayanlar ve sıradaki adım

Tabloda "açılmadı" yazan dokuz akış ve Google Haberler yedeği sınanmadı. Günde iki kez çıkan haber özetlerini inceleyen bir çalışma bulunamadı. Sabit sayı ile eşiği karşılaştıran bir kanıta da rastlanmadı, ancak bunun için ayrı bir arama yapılmadı. Ölçümler **bir buçuk günlük veriye ve tek bir cumartesiye** dayanıyor; hafta içi sayılar farklı olabilir, gece kaydı da eksik.

İlk iş, yüklemeden sonra Gündem'in altındaki kaynak listesinden programın yeni adresleri okuyup okuyamadığına bakmak; okunamayan çıkarılmalı. İki hafta sonra şu iki soru eşikleri ayarlamaya yeter: Özeti bitirebiliyor musunuz, önemli bir haberi kaçırdınız mı? Bitmiyorsa eşik yükselmeli, haber kaçıyorsa düşmeli.

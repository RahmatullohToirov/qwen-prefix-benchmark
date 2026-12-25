# Prefix Lab

**Bir roʻyxat boʻyicha bir nechta savol berilsa, model roʻyxatni bir marta oʻqib qancha vaqt tejaydi?**

[Interaktiv tajriba](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/) · [English](README.md) · [Tajriba usuli](METHODS.md) · [Maʼlumotlar](data/)

Qwen2.5-0.5B-Instruct modelining Q4_K_M va Q8_0 variantlariga joʻnatmalar roʻyxati va toʻrtta savol berildi. Har bir joʻnatma A, B, C yoki D qutilaridan birida. Oʻzbekcha va inglizcha matnlarda joʻnatma raqamlari, qutilar va satrlar tartibi bir xil.

## Keshdan foydalanish boshqa qurilmalarda ham foyda beradimi?

[Uchta muhitdagi natijalarni solishtiring](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/platforms.html). Birinchi soʻrovni yaxlit qayta ishlash va keyingi uchta savolda roʻyxatni keshdan olish barcha 288 ta taqqoslashda roʻyxatni har safar qayta oʻqishdan tezroq boʻldi. Keshni yaratishda esa qaysi usul tezroq ekani muhitga qarab oʻzgardi.

| Muhit | Birinchi soʻrovni yaxlit hisoblash tezroq boʻlgan holatlar | Qayta hisoblash bilan bir xil chiqqan kesh javoblari |
| --- | ---: | ---: |
| Apple M5 | 91/96 | 288/288 |
| Linux x64 | 79/96 | 288/288 |
| Linux Arm64 | 17/96 | 288/288 |

Ikkinchi ustunda birinchi soʻrovni yaxlit va ikki qismga boʻlib hisoblash natijalari taqqoslanadi. Uchinchi ustunda ikkala usulda ham matn bir joydan ajratiladi, soʻng keshdagi natija boshidan hisoblash bilan solishtiriladi.

Bir xil format, matn va usulda Linux bilan Apple oʻrtasidagi 3 072 ta taqqoslashning 259 tasida javob tokenlari farq qildi. Shulardan 175 tasida birinchi token bir xil edi. [459-joʻnatma misoli](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/platforms.html#q4/en/28/whole/whole/x64/1/answers) · [Tajriba usuli va cheklovlar](REPLICATION.md)

## Model toʻliq kodni yozsa, natija qanday oʻzgaradi?

[Yangi tajribada](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/generation.html) 12 ta yangi roʻyxat, 336 ta joʻnatma va 192 ta soʻrov ishlatildi. Oʻzbekcha va inglizcha matnlardagi tokenlar soni tenglashtirildi. Model bu safar `D-844` kabi toʻliq kodni yozishi kerak.

Toʻrtinchi usulda birinchi soʻrov yaxlit holda qayta ishlanadi. Keyingi uchta savol uchun faqat roʻyxatga tegishli kesh saqlanadi. Barcha javob tokenlari bir xil chiqqan 91 ta taqqoslashdan 87 tasida bu usul birinchi soʻrovni ikkiga boʻlib hisoblashdan tezroq boʻldi.

Matnni ikkiga ajratish 384 ta javobdan 15 tasini oʻzgartirdi. Shulardan faqat uchtasida farq birinchi tokendayoq sezildi. [764-joʻnatma misolida](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/generation.html#q8/g05-04-en/2/split/exact24/trace) Q8 avval `D-826`, soʻng toʻgʻri `D-844` kodini yozgan.

Koʻrsatma oʻzbekcha, savol inglizcha boʻlganda Q4 javoblarining 56 tasida kerakli kod uchradi. Lekin 96 ta javobning hech birida faqat kodning oʻzi yozilmadi. [Baholash mezonini almashtiring](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/generation.html#q4/g05-04-uz/2/whole/contains_code/templates) yoki [tajriba tafsilotlarini oʻqing](GENERATION.md).

## Birinchi tokenni tekshirish uchun nega uchta usul kerak?

1. **Butun matn.** Har safar roʻyxat va savol birgalikda qayta ishlanadi.
2. **Ikki qism.** Model avval roʻyxatni, keyin savolni oʻqiydi. Har bir savolda ikkala qism ham boshidan hisoblanadi.
3. **Keshdan foydalanish.** Birinchi savolda ikkala qism hisoblanadi. Keyingi savollarda roʻyxat uchun hisoblangan kalit va qiymatlar saqlanadi, oldingi savol esa yangisiga almashtiriladi.

Matnni ikki qismga ajratishning oʻzi Q4 da 96 ta javobdan 7 tasini, Q8 da esa 3 tasini oʻzgartirdi. Ajratish joyi bir xil boʻlganda keshdan foydalangan **432 ta soʻrovning barchasida** toʻrtta harfning ballari va butun lugʻat boʻyicha eng yuqori ball olgan token identifikatori ikkinchi usul bilan aynan mos tushdi. Keshni hosil qilgan dastlabki 144 ta soʻrov alohida hisoblandi. [Tekshiruv jadvali](results/cache.tsv)

[190-joʻnatma misolini oching](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/#q4/r1-04-uz/4/4/split/1/answers). Toʻgʻri javob D. Q4 matnni birgalikda oʻqiganda A ni, ikkiga ajratganda D ni tanladi. Keshdan foydalanilganda ham D ustun keldi. Butun lugʻat boʻyicha esa uchala usulda ham eng yuqori ball A–D qatoriga kirmaydigan tokenga tegishli edi.

## Toʻrtta savolga ketgan vaqt

Jadvalda butun matnni qayta ishlash vaqti va keshdan foydalangandagi vaqt millisekundlarda berilgan. Birinchi savolda keshni yaratish vaqti ham hisobga olingan.

| Til | Satrlar | Q4, ms | Tezlashuv | Q8, ms | Tezlashuv |
| --- | ---: | ---: | ---: | ---: | ---: |
| Inglizcha | 4 | 434 → 384 | 1,14× | 438 → 250 | 1,73× |
| Inglizcha | 12 | 596 → 421 | 1,43× | 616 → 300 | 2,10× |
| Inglizcha | 28 | 1 029 → 517 | 1,99× | 1 087 → 407 | 2,64× |
| Oʻzbekcha | 4 | 540 → 494 | 1,09× | 545 → 307 | 1,76× |
| Oʻzbekcha | 12 | 763 → 568 | 1,34× | 798 → 401 | 2,04× |
| Oʻzbekcha | 28 | 1 443 → 742 | 1,95× | 1 549 → 585 | 2,63× |

Har bir roʻyxat uch marta sinovdan oʻtkazildi. Tezlashuvni hisoblash uchun avval bir xil sharoitdagi vaqtlar nisbati olindi, soʻng medianalar hisoblandi. Birinchi savolda barcha holatlarda keshni yaratish koʻproq vaqt oldi. Oʻnta holatda ikkinchi savoldan, Q4 ning ikkita eng qisqa roʻyxatida esa uchinchi savoldan vaqt tejala boshladi.

Q4 fayli Q8 dan 27,3 foiz kichik. Shunga qaramay, kesh bilan toʻrtta savol berilgan olti holatning hammasida Q8 tezroq ishladi. Modellarni teskari tartibda sinaganda ham shu natija kuzatildi. [Barcha oʻlchovlar](results/latency.tsv) · [Modellar tartibi almashtirilgan sinov](results/model-order.tsv)

[Ikkinchi sinovda](results/replication.tsv) 48 holatdan 47 tasida qaysi usul tezroq ekani oʻzgarmadi. Istisno Q4 bilan toʻrt satrli oʻzbekcha roʻyxatga uchta savol berilgan holat boʻldi. Tezlashuv 1,017× dan 0,985× ga tushdi. Bunday kichik farqdan bir usul ustun degan xulosa chiqarish qiyin.

## Tajribani takrorlash

Natijalarni tekshirish uchun Python 3.11 yoki 3.13 yetarli. Modelni yuklab olish shart emas. Repozitoriy papkasida quyidagi buyruqlarni bajaring.

```sh
python3 -m unittest discover -s tests
python3 -m prefixlab.verify
```

`prefixlab.verify` buyrugʻi avval [16 ta manba faylini](data/SHA256SUMS.txt) tekshiradi. Keyin ikkita maʼlumotlar toʻplami, 23 ta natija fayli va interaktiv sahifalar uchun beshta faylni qayta yaratadi. Windows tizimida `python3` oʻrniga `py -3.13` ishlating.

`docs/index.html` faylini brauzerda ochib savollar, model olgan matn va harflarning ballarini koʻrish mumkin. Oʻz kompyuteringizda yangi oʻlchovlar olish uchun [yoʻriqnomaga](METHODS.md#run-inference) qarang.

## Cheklovlar

Dastlabki oʻlchovlar Apple M5 kompyuterida protsessorning toʻrtta hisoblash oqimida olingan. Toʻliq javob yaratish tajribasi Linux tizimlarida ham takrorlandi. Har bir Linux sinovi alohida virtual mashinada oʻtkazilgani uchun tezlikni bitta sinov doirasida taqqoslash kerak. Birinchi sinovda toʻrtta sunʼiy roʻyxat va 16 ta asosiy joʻnatma bor. 96 ta savol bir-biridan mustaqil emas. Oʻzbekcha matnlarda tokenlar koʻproq. Birinchi tajribada vaqt birinchi token ballari tayyor boʻlguncha, yangi tajribada esa javob tugaguncha yoki tokenlar chegarasiga yetguncha oʻlchandi. Ushbu tajriba asosida modelning til bilish darajasi yoki barcha qurilmalardagi tezligi haqida umumiy xulosa chiqarib boʻlmaydi.

[Hissa qoʻshish](CONTRIBUTING.md) · [Iqtibos](CITATION.cff) · [MIT litsenziyasi](LICENSE)

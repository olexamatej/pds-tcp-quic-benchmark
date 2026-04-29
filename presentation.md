## Analýza transportních protokolů a algoritmů pro řízení zahlcení

Matej Olexa
xolexa03

Cieľ: porovnať správanie transportov
Scenáre: Wi-Fi, Satellite, bufferbloat
Algoritmy: Reno, CUBIC, BBR, QUIC

<!-- Speaker Note:
- Nejde o teoretickú prezentáciu TCP/QUIC, ale o implementovaný experiment.
- Zadanie: jednoduchá topológia, nepriaznivé sieťové podmienky, TCP CUBIC vs ďalšie TCP algoritmy, TCP vs QUIC.
- Hlavná pointa: samotný throughput nestačí.
- V niektorých scenároch rozhoduje využitie linky, inde latencia pod záťažou.
-->

---

## Topológia meracieho prostredia

**Jedno kontrolované úzke miesto**

- Klient, router, server
- Dve routované podsiete
- Router je bottleneck
- Profily sú na routeri cez tc netem

![Topológia client-router-server](docs/topology.svg)

<!-- Speaker Note:
- "Meracie prostredie" znie prirodzenejšie než testbed.
- Topológia je zámerne jednoduchá: client 10.67.1.2/24, server 10.67.2.2/24, router 10.67.1.1/24 a 10.67.2.1/24.
- Router má zapnutý IPv4 forwarding.
- Client aj server majú default route cez router.
- Všetka prevádzka ide cez jedno kontrolované miesto.
- Profily sa aplikujú obojsmerne na router-eth1 a router-eth2 cez tc netem.
-->

---

## Scenáre a metodika

**Čo je nad rámec základného zadania**

| Časť | Použité / upravené | Prečo je to dôležité |
|---|---|---|
| Zmena | jitter pridaný vo všetkých scenároch | variabilnejšia linka |
| Zmena | loss použitý aj pri Satellite | reakcia na stratu |
| Simulácia | Mininet + tc netem na routeri | kontrolovaný bottleneck |
| Runtime | Docker Compose | reprodukovateľné prostredie |
| Prenos dát | iperf3 + vlastný aioquic klient/server | dáta na linke |
| Zber dát | tcpdump/pcap, ss, ping, aioquic state | raw merania |
| Beh | payload 2048 MiB, 180 s, 1 run | rovnaká záťaž |
| Uloženie | .pcap, .json, .csv v results/raw | analyzovateľné artefakty |

<!-- Speaker Note:
- `delay 10ms 3ms` znamená základné oneskorenie 10 ms a druhé číslo je jitter, teda náhodná variácia okolo tejto hodnoty.
- Druhé číslo nie je ďalšie pevné oneskorenie, ale odchýlka/rozptyl oneskorenia.
- Na slajde zámerne nečítam zadaniové parametre ako checklist, ale hovorím, čo som do experimentu doplnil a ako som to realizoval.
- Farebne označené riadky sú zmeny/rozšírenia: jitter vo všetkých scenároch a strata aj pri Satellite.
- `limit 5000` je maximálna veľkosť netem fronty v paketoch.
- Pri bufferbloate je veľký limit zámer: pakety sa nezahodia hneď, ale čakajú vo fronte a tým rastie RTT.
- Dôležité metodické veci: payload 2048 MiB, 180 s beh, vzorkovanie CWND cez `ss` každých 0.1 s, ping/loaded RTT každých 0.5 s.
- Krátky výpadok v 60. sekunde nie je veľký ping, ale dočasné nastavenie 100 % packet loss na 0.5 s.
- QUIC výsledky patria konkrétnej aioquic implementácii, nie všeobecnému tvrdeniu o celom QUIC štandarde.
- Mininet dáva kontrolovaný router a linky v Linux namespaces.
- Docker Compose slúži ako reprodukovateľný runtime, nie ako samotný sieťový model.
- Dáta na linke generujem cez iperf3 pre TCP a cez vlastný jednoduchý klient/server postavený nad aioquic pre QUIC.
- Ukladanie dát: pcap z tcpdumpu, result/metadata v JSON, ping/CWND/QUIC sender state v CSV.
-->

---

## Throughput nestačí

**Mbps neukáže celý problém**

- BBR nie je primárne loss-based
- Modeluje bandwidth + RTT
- Reno/CUBIC po strate zmenšia okno
- Wi-Fi/Satellite strata brzdí zotavenie

![Throughput podľa scenára a algoritmu](results/plots/throughput_median.png)

<!-- Speaker Note:
- Áno, BBR vyzerá najlepšie aj podľa throughputu, hlavne vo Wi-Fi a Satellite scenári.
- BBR má lepšie výsledky preto, že nereaguje na každú stratu ako na klasický signál zahltenia.
- Reno a CUBIC sú loss-based: po strate zmenšia congestion window.
- Vo Wi-Fi a Satellite scenári je strata súčasť profilu, takže Reno/CUBIC sa nestíhajú dostatočne rýchlo zotavovať a nedržia linku plnú.
- Pointa ale nie je len "BBR vyhral"; pointa je, prečo vyhral a či throughput stačí ako verdikt.
- Wi-Fi: BBR 46.265 Mb/s, Reno 3.432 Mb/s, CUBIC 3.153 Mb/s, QUIC 2.255 Mb/s.
- Satellite: BBR 40.442 Mb/s, CUBIC 0.786 Mb/s, Reno 0.303 Mb/s, QUIC 0.176 Mb/s.
- Bufferbloat: všetci dosiahnu približne 9 Mb/s, takže throughput-only záver by povedal, že algoritmy sú skoro rovnaké.
-->

---

## Loaded RTT mení záver

**Latencia ukáže používateľský dopad**

- Ping beží súčasne s prenosom
- Meria client -> server -> client
- BBR: 104 ms loaded RTT p95
- CUBIC/Reno: 8151 ms a 8837 ms

![Loaded RTT p95 pod záťažou](results/plots/latency_under_load_p95_log.png)

<!-- Speaker Note:
- Tu je hlavná interpretácia RTT verzus throughput.
- BBR je v tomto datasete naozaj najlepší celkovo, ale metriky ukazujú iné dôvody v rôznych scenároch.
- Vo Wi-Fi a Satellite rozhoduje hlavne throughput: BBR lepšie využije linku.
- V bufferbloate throughput nerozlišuje, lebo BBR, CUBIC, Reno aj QUIC sú približne pri line rate.
- Rozdiel ukáže až loaded RTT: BBR má 104 ms, QUIC 496 ms, CUBIC 8151 ms, Reno 8837 ms.
- Pingy sú vysoké preto, že ICMP pakety čakajú v rovnakej zaťaženej ceste ako dáta.
- Bufferbloat je očividný prípad: hlboká fronta spôsobí sekundy queueing delay.
- Reno/CUBIC nafúknu frontu veľkým CWND, preto majú extrémne loaded RTT.
- BBR má nižšie pingy, lebo drží menšie množstvo dát in-flight a menej plní bottleneck frontu.
- Pri Satellite je vysoký RTT očakávaný kvôli dlhému delay profilu; rozdiel tam nie je tak dramatický ako pri bufferbloate.
- Preto netvrdím iba "BBR má najvyšší throughput"; tvrdím "BBR drží dobrý throughput bez toho, aby nafúkol frontu na sekundy".
-->

---

## Wi-Fi scenár

**Náhodná strata mätie loss-based TCP**

- Wi-Fi má 4 % náhodnú stratu
- BBR dosiahne 46.265 Mb/s
- Reno/CUBIC ostanú približne pri 3 Mb/s
- Hlavný problém je nevyužitie kapacity

![Wi-Fi timeline](results/plots/scenario_timeline_wifi_run_1.png)

<!-- Speaker Note:
- Wi-Fi profil má náhodnú stratu, nie nutne zahltenie.
- Reno a CUBIC sú loss-based, stratu interpretujú ako signál zahltenia.
- Po strate zmenšia okno a nevyužijú linku.
- BBR riadi rýchlosť podľa modelu bandwidth + RTT, nie primárne podľa loss signálu.
- Latencia tu nie je hlavný problém; rozdiel je hlavne vo využití 50 Mb/s kapacity.
-->

---

## Wi-Fi mechanizmus

**Strata je aj riadiaci signál**

- Reno/CUBIC reagujú na packet loss
- Po strate zmenšia congestion window
- Wi-Fi strata nemusí znamenať zahltenie
- Retransmisie vysvetľujú nízky throughput

![TCP retransmission ratio](results/plots/tcp_retransmission_ratio.png)

<!-- Speaker Note:
- Tento graf vysvetľuje, prečo Wi-Fi dopadne zle pre Reno/CUBIC.
- Reno a CUBIC používajú packet loss ako hlavný signál zahltenia.
- Wi-Fi má 4 % náhodnú stratu, ktorá nemusí znamenať skutočné zahltenie.
- Loss-based TCP po strate zmenší okno, preto throughput ostáva nízky.
- Wi-Fi retrans ratio: BBR 0.010, CUBIC 0.086, Reno 0.100.
- Retransmisie nie sú len chyba prenosu; sú signál, ktorý mení správanie congestion control.
-->

---

## Satellite scenár

**Dlhá trasa potrebuje veľké okno**

- RTT je približne 600 ms
- BBR dosiahne 40.442 Mb/s
- CUBIC iba 0.786 Mb/s
- Reno iba 0.303 Mb/s

![Satellite CWND](results/plots/cwnd_satellite_run_1.png)

<!-- Speaker Note:
- Keď je cesta dlhá, musí byť naraz na ceste veľa dát, inak linka čaká.
- Toto je bandwidth-delay product: pri veľkom RTT nestačí posielať malé množstvo dát a čakať na ACK.
- BBR sa dostane až na približne 12500 segmentov CWND a throughput 40.442 Mb/s.
- CUBIC ostane pri maxime 263 segmentov a throughput 0.786 Mb/s.
- Reno ostane pri maxime 82 segmentov a throughput 0.303 Mb/s.
- QUIC v tomto behu dosiahne 0.176 Mb/s, čo beriem ako výsledok konkrétnej aioquic implementácie.
-->

---

## Bufferbloat scenár

**Line rate môže byť zlý výsledok**

- Bottleneck je 10 Mb/s
- Fronta má limit 5000 paketov
- Throughput všetkých je okolo 9 Mb/s
- Loaded RTT rozhodne rozdiel

![Bufferbloat timeline](results/plots/scenario_timeline_bufferbloat_run_1.png)

<!-- Speaker Note:
- Toto je najsilnejší výsledok práce.
- Všetci sa dostanú približne k 9 Mb/s, throughput-only graf by vyzeral nudne.
- Reno a CUBIC nafúknu frontu až na sekundy latencie.
- CUBIC loaded RTT p95: 8151 ms.
- Reno loaded RTT p95: 8837 ms.
- BBR dosiahne skoro rovnaký throughput pri 104 ms.
- QUIC je medzi nimi: 496 ms.
- Používateľ v bufferbloate necíti Mbps, ale oneskorenie.
-->

---

## Bufferbloat mechanizmus

**Veľké okno plní hlbokú frontu**

- BBR max: 116 segmentov
- CUBIC max: 10836 segmentov
- Reno max: 15018 segmentov
- Väčšie CWND znamená hlbšiu frontu

![Maximum TCP CWND by scenario](results/plots/tcp_cwnd_max_log.png)

<!-- Speaker Note:
- Tento graf vysvetľuje bufferbloat mechanicky.
- Reno a CUBIC dosiahnu line rate tak, že dovolia obrovské množstvo dát in-flight.
- V bufferbloate CUBIC narastie až na 10836 segmentov.
- V bufferbloate Reno narastie až na 15018 segmentov.
- BBR v bufferbloate ostáva pri maxime 116 segmentov.
- Reno/CUBIC nevyhrávajú throughput zadarmo; platia zaň hlbokou frontou a sekundovou latenciou.
-->

---

## QUIC: čo ukázal aioquic

**Vlastný jednoduchý klient/server**

| Scenár | QUIC Mb/s | QUIC RTT p95 | Interpretácia |
|---|---:|---:|---|
| Wi-Fi | 2.255 | 24.2 ms | podobná RTT, slabší throughput |
| Satellite | 0.176 | 711 ms | linku nenaplnil |
| Bufferbloat | 9.298 | 496 ms | lepšia RTT než CUBIC/Reno |

<!-- Speaker Note:
- TCP CUBIC je kernelový algoritmus, QUIC je tu môj jednoduchý aplikačný klient/server postavený nad aioquic a UDP.
- QUIC štandard necháva implementáciám voľby: congestion control, flow control, stream scheduling, retransmisie.
- Preto výsledok čítam opatrne: toto je aioquic v mojej konfigurácii, nie univerzálny verdikt o QUIC.
- V bufferbloate je aioquic výrazne lepší než CUBIC z pohľadu loaded RTT: 496 ms oproti 8151 ms.
- Na Satellite trase má aioquic slabý throughput: 0.176 Mb/s.
- Najpravdepodobnejšia interpretácia Satellite výsledku: na dlhej stratovej trase nedržal dosť dát in-flight.
- Sender-state graf nechávam v zálohe, lebo je technickejší a menej čitateľný ako hlavný slajd.
-->

---

## Recovery po výpadku

**Krátky loss burst ako doplnkový test**

- V 60. sekunde vložím 100 % loss na 0.5 s
- Meriam návrat na 90 % throughputu
- BBR sa v Satellite a bufferbloate vráti okamžite
- Reno je pomalšie hlavne na Satellite trase

![Recovery time](results/plots/recovery_time_median.png)

<!-- Speaker Note:
- Tento slajd dáva zmysel ako hlavný, lebo výpadok je priamo súčasť metodiky.
- Nie je to veľký ping; je to dočasný 100 % packet-loss burst.
- Recovery time znamená čas návratu throughputu na 90 % predvýpadkovej úrovne.
- Satellite: BBR 0.000 s, CUBIC 1.501 s, Reno 2.501 s.
- Bufferbloat: BBR 0.000 s, CUBIC 0.001 s, Reno 1.000 s.
- Wi-Fi: BBR 2.000 s, CUBIC 0.001 s, Reno 1.501 s.
- Pri jednom behu na kombináciu je recovery doplnkový signál, nie hlavný verdikt.
-->

---

## Záver

**Čo z meraní vyšlo**

- Wi-Fi: BBR využije linku, loss-based TCP ustupuje
- Satellite: BBR naplní dlhú trasu veľkým CWND
- Bufferbloat: throughput nestačí, rozhoduje loaded RTT
- QUIC: výsledok konkrétneho aioquic stacku
- Limit: jeden beh na kombináciu

<!-- Speaker Note:
- Wi-Fi výsledok: BBR 46.265 Mb/s, Reno/CUBIC približne 3 Mb/s; rozdiel je využitie linky, nie latencia.
- Satellite výsledok: BBR 40.442 Mb/s; CUBIC 0.786 Mb/s, Reno 0.303 Mb/s; dlhá trasa potrebuje veľa dát in-flight.
- Bufferbloat výsledok: všetci majú približne 9 Mb/s, ale BBR má 104 ms a Reno/CUBIC 8-9 s loaded RTT p95.
- Mechanizmus Wi-Fi: retransmisie a loss-based reakcia znižujú throughput.
- Mechanizmus bufferbloatu: Reno/CUBIC držia obrovské CWND a zaplnia hlbokú frontu.
- QUIC výsledok: aioquic je v bufferbloate lepší než CUBIC z pohľadu RTT, ale na Satellite trase výrazne zaostáva throughputom.
- Limitácia: jeden beh na bunku, výsledky sú smerové a mechanistické, nie štatistický dôkaz.
-->

---

## Súhrnná tabuľka výsledkov

**Na koniec ako dátová kotva**

| Scenár | Algoritmus | Throughput Mb/s | Loaded RTT p95 ms |
|---|---:|---:|---:|
| bufferbloat | BBR | 9.318 | 104 |
| bufferbloat | CUBIC | 9.073 | 8151 |
| bufferbloat | QUIC | 9.298 | 496 |
| bufferbloat | Reno | 9.077 | 8837 |
| Satellite | BBR | 40.442 | 776 |
| Satellite | CUBIC | 0.786 | 705 |
| Satellite | QUIC | 0.176 | 711 |
| Satellite | Reno | 0.303 | 704 |
| Wi-Fi | BBR | 46.265 | 46.3 |
| Wi-Fi | CUBIC | 3.153 | 24.3 |
| Wi-Fi | QUIC | 2.255 | 24.2 |
| Wi-Fi | Reno | 3.432 | 24.5 |

<!-- Speaker Note:
- Tabuľka je na konci ako kontrola čísel, nie ako hlavný výkladový slajd.
- BBR vyhráva throughput na Wi-Fi aj Satellite trase.
- Bufferbloat: throughputy sú skoro rovnaké, RTT je dramaticky odlišné.
- QUIC čítam osobitne, lebo je to aioquic aplikácia, nie kernelový TCP congestion controller.
-->

---

## Záloha: scenáre v tabuľke

**Presné tc netem profily**

| Scenár | Profil tc netem | Čo má ukázať |
|---|---|---|
| Wi-Fi | `delay 10ms 3ms loss 4% rate 50mbit` | náhodná nekongestívna strata |
| Satellite | `delay 300ms 75ms loss 1% rate 100mbit` | vysoké RTT a jitter |
| Bufferbloat | `delay 20ms 5ms rate 10mbit limit 5000` | hlboká fronta pod záťažou |

<!-- Speaker Note:
- Záložný slajd, ak sa niekto opýta na presné parametre.
- Druhé číslo pri delay je jitter, nie ďalšie pevné oneskorenie.
- `limit 5000` je veľkosť fronty v paketoch.
- Bufferbloat je vyvolaný kombináciou úzkej 10 Mbit linky a hlbokej fronty.
-->

---

## Záloha: metodika v tabuľke

**Čo sa meralo a ako**

| Parameter | Hodnota |
|---|---|
| Trvanie behu | 180 s |
| Počet behov | 1 na scenár/algoritmus |
| Payload | sparse 2048 MiB súbor |
| TCP generátor | `iperf3 --file` |
| QUIC implementácia | vlastný aioquic klient/server |
| CWND sampling | `ss` každých 0.1 s |
| Loaded RTT sampling | `ping` každých 0.5 s |
| Recovery probe | 100 % loss na 0.5 s v 60. sekunde |

<!-- Speaker Note:
- Záložný slajd pre otázky na reprodukovateľnosť.
- TCP beží cez Linux kernel, preto sú Reno/CUBIC/BBR kernelové congestion-control algoritmy.
- QUIC je aplikačný aioquic stack nad UDP.
- Ping sa používa ako transport-agnostické meranie loaded RTT.
-->

---

## Záloha: TCP CUBIC verzus QUIC

**Porovnanie má hranice**

| Scenár | CUBIC Mb/s | QUIC Mb/s | CUBIC RTT p95 | QUIC RTT p95 |
|---|---:|---:|---:|---:|
| bufferbloat | 9.073 | 9.298 | 8151 | 496 |
| Satellite | 0.786 | 0.176 | 705 | 711 |
| Wi-Fi | 3.153 | 2.255 | 24.3 | 24.2 |

<!-- Speaker Note:
- TCP CUBIC je kernelový algoritmus.
- QUIC je aioquic aplikácia nad UDP.
- Bufferbloat: aioquic má výrazne nižší loaded RTT než CUBIC.
- Satellite: aioquic má výrazne nižší throughput než CUBIC.
- Toto nie je univerzálny verdikt o QUIC, ale výsledok tejto implementácie.
-->

---

## Záloha: QUIC sender state

**Interný stav aioquic sendera**

- congestion window z aioquic
- bytes in flight nad UDP
- nie je to TCP CWND zo ss
- technický detail implementácie

![QUIC sender state bufferbloat](results/plots/quic_sender_state_bufferbloat_run_1.png)

<!-- Speaker Note:
- Tento graf som presunul do zálohy, lebo na hlavnom slajde je menej čitateľný.
- Pri QUIC nemám TCP CWND z kernelového `ss`, preto používam interný sender-state z aioquic.
- `bytes in flight` ukazuje, koľko QUIC dát je odoslaných a ešte nepotvrdených.
- `congestion window` je limit v aioquic implementácii, nie kernelový TCP congestion window.
- Graf je užitočný pre otázky, ale pre hlavnú prezentáciu je zrozumiteľnejšia tabuľka výsledkov.
-->

---

## Záloha: recovery v 60. sekunde

**Krátky vložený výpadok**

| Scenár | BBR | CUBIC | Reno |
|---|---:|---:|---:|
| Wi-Fi | 2.000 s | 0.001 s | 1.501 s |
| Satellite | 0.000 s | 1.501 s | 2.501 s |
| Bufferbloat | 0.000 s | 0.001 s | 1.000 s |

![Recovery time](results/plots/recovery_time_median.png)

<!-- Speaker Note:
- Tento slajd je doplnkový, nie hlavný verdikt.
- V 60. sekunde sa vloží 100 % packet loss na 0.5 s.
- Recovery znamená návrat throughputu na 90 % predvýpadkovej úrovne.
- Pri jednom behu na kombináciu treba túto metriku čítať opatrne.
-->

---

## Záloha: TCP metriky navyše

**Retransmisie a CWND**

| Metrika | BBR | CUBIC | Reno |
|---|---:|---:|---:|
| Wi-Fi retrans ratio | 0.010 | 0.086 | 0.100 |
| Bufferbloat retrans ratio | 0.002 | 0.214 | 0.242 |
| Satellite CWND max | 12500 | 263 | 82 |
| Bufferbloat CWND max | 116 | 10836 | 15018 |

<!-- Speaker Note:
- Toto je kompaktná tabuľka pre mechanizmy za hlavnými grafmi.
- Wi-Fi: Reno/CUBIC retransmitujú viac a loss-based reakcia znižuje throughput.
- Satellite: BBR drží výrazne väčšie CWND, preto lepšie naplní dlhú trasu.
- Bufferbloat: Reno/CUBIC majú obrovské CWND, preto zaplnia hlbokú frontu.
-->

---

## Záloha: prečo tieto technológie

**Voľby boli praktické**

| Nástroj | Prečo som ho použil | Prečo nie alternatíva |
|---|---|---|
| Mininet | hosty, linky, routovanie v namespaces | VM sú ťažšie a pomalšie |
| Docker Compose | reprodukovateľný runtime | Docker sieť sama nestačí |
| Jeden Mininet runtime | centrálna kontrola routera | 3 kontajnery/VM komplikujú tc |
| tc netem | delay, jitter, loss, rate, queue | presná kontrola na routeri |
| iperf3 | TCP cez Linux stack + JSON | vlastný TCP generátor netreba |
| aioquic | upraviteľný QUIC + sender state | výsledok nie je "všetok QUIC" |

<!-- Speaker Note:
- Docker tu nie je sieťový model, iba obal so závislosťami.
- Mininet presne modeluje client-router-server cez Linux namespaces a rýchlo sa automatizuje.
- Nie tri samostatné VM: ťažšie, pomalšie, horšie reprodukovateľné, koordinácia tc/tcpdump/routingu by bola roztrúsená.
- Nie tri samostatné Docker kontajnery: Docker bridge/NAT a medzi-kontajnerové routovanie by pridali ďalšiu vrstvu šumu.
- Cieľ je jeden explicitný Linux router, kde viem obojsmerne nastaviť tc netem a zachytávať pcap.
-->

---

## Záloha: prečo aioquic

**Zhrnutie z článku**

- QUIC necháva implementáciám viac voľby
- aioquic používa New Reno
- Flow control používa rastúci allowance
- Streamy plánuje sekvenčne

<!-- Speaker Note:
- QUIC bol štandardizovaný v roku 2021, ale nie všetko je predpísané jedným spôsobom.
- Implementácie sa líšia v congestion control, flow control, plánovaní streamov, retransmisiách, packet size a 0-RTT.
- Podľa článku aioquic používa New Reno, teda loss-based congestion control.
- Flow control: rastúci allowance, aby sender menej často stál kvôli oneskorenému zväčšeniu receive window.
- Pointa: aioquic nie je univerzálne lepší alebo horší QUIC, ale konkrétna implementácia s konkrétnymi návrhovými voľbami.
-->

---

## Záloha: navrhované optimalizácie

**Podľa výsledkov zo samplepaper**

- Preferovať BBR na stratových a long-RTT trasách
- Nenechať hlboké fronty bez riadenia
- Pre long-RTT zvýšiť socket buffers a stabilné pacing
- QUIC testovať so stackom s lepšou telemetriou
- Porovnať queue disciplines a doplniť viac behov

<!-- Speaker Note:
- Toto vychádza zo sekcie Proposed Optimizations v samplepaper.tex.
- BBR je praktická voľba pre Wi-Fi a Satellite-like scenáre, pretože ako jediný TCP algoritmus ostal efektívny v oboch.
- Bufferbloat ukázal, že podobný throughput môže skrývať sekundy queueing delay, preto treba riešiť queue management.
- Long-RTT cesty potrebujú dostatočné socket buffery a stabilné pacing, inak linka ostane podvyužitá.
- Pre silnejší TCP-vs-QUIC záver by pomohol QUIC stack s viditeľným congestion-control módom a bohatšou telemetriou.
- Experiment by posilnili ďalšie queue disciplines a sensitivity checks, napríklad viac behov alebo posunutie loss burstu v čase.
-->

---

## Záloha: ako spustiť meranie

**Pipeline mimo hlavnej línie**

| Krok | Príkaz / súbor | Úloha |
|---|---|---|
| Prostredie | `make setup` | build + štart kontajnera |
| Behy | `make test` | scenáre, algoritmy, výpadok |
| Pcap analýza | `make graphs` | pcap, CSV, grafy |
| Report | `make report` | `results/report_summary.md` |
| PPTX | `make pptx` | vygeneruje deck z markdownu |

<!-- Speaker Note:
- Záložný slajd pre otázku na reprodukovateľnosť.
- make setup: pripraví Docker/Mininet prostredie.
- make test: spustí test_runner.py s 180 s behmi a výpadkom v 60. sekunde.
- make graphs: pcap analýza, agregácia, plotovanie.
- make report: sumarizačný markdown.
- Súbory: mininet/topology.py topológia, mininet/test_runner.py orchestrácia, quic/aioquic_client.py QUIC, analysis/aggregate_results.py tabuľky.
-->

<!--
INFO IBA PRE MŇA, NEVKLADAŤ AKO VIDITEĽNÝ SLAJD

1. Čo znamená p95?
p95 je 95. percentil. Ak má loaded RTT p95 = 8151 ms, znamená to, že 95 % nameraných ping RTT vzoriek bolo menších alebo rovných 8151 ms a najhorších 5 % bolo ešte vyšších. Je to užitočnejšie než priemer, lebo pri latencii nás často zaujímajú zlé špičky, nie iba typická hodnota.

2. Ako chápať throughput?
Throughput je koľko dát za sekundu reálne prešlo cez prenos. V tejto práci je v Mb/s. Vysoký throughput znamená dobré využitie kapacity, ale neznamená automaticky dobrú kvalitu. Bufferbloat ukazuje presne problém: všetci majú podobný throughput okolo 9 Mb/s, ale Reno/CUBIC majú obrovskú latenciu.

3. Ako chápať RTT?
RTT je round-trip time, teda čas tam aj späť. Loaded RTT je RTT merané počas aktívneho prenosu, nie v prázdnej sieti. Je dôležité, lebo ukazuje, čo by cítil používateľ pri videohovore, SSH alebo web requestoch, keď linku zároveň zaťažuje veľký prenos.

4. Ako chápať retransmission ratio?
Je to podiel TCP paketov/segmentov, ktoré bolo potrebné poslať znova. Vysoké retransmisie môžu znamenať stratu alebo problém s path conditions. Pri Wi-Fi sú straty náhodné, takže loss-based algoritmy môžu reagovať príliš opatrne.

5. Čo je CWND?
CWND je congestion window. Je to limit sendera, koľko dát môže mať naraz "in flight", teda odoslaných, ale ešte nepotvrdených ACKmi. Väčšie CWND je potrebné na dlhých trasách s veľkým RTT, inak linka ostane prázdna.

6. Čo znamená segment?
V TCP je segment jednotka dát na transportnej vrstve. Prakticky je to kus TCP payloadu nesený jedným TCP paketom. Keď v grafoch hovorím "CWND v segmentoch", znamená to počet takýchto TCP segmentov, nie bajty. Preto CWND 12500 segmentov pri BBR na Satellite trase znamená veľmi veľa dát naraz na ceste.

7. Čo presne bol výpadok v 60. sekunde?
Nie veľký ping. Runner dočasne prepne tc profil na 100 % packet loss na 0.5 sekundy na routeri, potom vráti pôvodný scenár. Ping monitor počas toho len meria loaded RTT a loss, ale samotný zásah je packet-loss burst.

8. Čo znamená `limit 5000` pri netem?
Je to maximálna veľkosť fronty v paketoch. Pri 5000 paketoch a približne 1500 B na paket ide rádovo o 7.5 MB dát vo fronte. Na 10 Mb/s linke to môže znamenať niekoľko sekúnd čakania, teda presne bufferbloat.
-->

# Presentation: Transport v nepriaznivých podmienkach

## Slide 1: Názov a cieľ

**Transport v nepriaznivých podmienkach**

Matej Olexa  
PDS projektová prezentácia  
VUT v Brne

- Praktické porovnanie prenosov
- Wi-Fi, Starlink-like, bufferbloat
- CUBIC, Reno, BBR, QUIC

<!-- Speaker Note: Na tejto prezentácii nechcem vysvetľovať všeobecnú TCP alebo QUIC teóriu, ale hlavne to, čo som reálne implementoval a čo z toho vyšlo. Cieľ zadania bol zobrať jednoduchú topológiu, nasimulovať tri nepriaznivé sieťové scenáre a porovnať správanie TCP Reno, CUBIC, BBR a QUIC. Budem sa preto držať troch vecí: ako je testbed postavený, ako prebieha meranie a čo ukazujú namerané grafy. Hlavný message dopredu je, že v mojom datasete je BBR jediný TCP algoritmus, ktorý dobre funguje na stratovej aj dlhodobej trase, a pri bufferbloate je rozhodujúca latencia pod záťažou, nie iba throughput. -->

---

## Slide 2: Topológia

**Jednoduchý testbed**

```text
client 10.67.1.2/24 -- router -- server 10.67.2.2/24
```

- Klient, router, server
- Dve routované podsiete
- tc netem obojsmerne
- Jeden úzky profil

<!-- Speaker Note: Topológia je zámerne veľmi jednoduchá, lebo to bolo aj v zadaní: dva koncové body a jeden medzilehlý router. V súbore mininet/topology.py vytváram tri hosty bez switcha a bez controlleru, čiže client, router a server. Client má adresu 10.67.1.2/24, server 10.67.2.2/24 a router má dve rozhrania, jedno do každej podsiete. Po štarte topológie zapnem na routeri IPv4 forwarding a na oboch koncoch nastavím default route cez router, takže všetka prevádzka musí ísť cez tento jeden bod. Práve to je dôležité, lebo tým pádom mám veľmi čistý single-bottleneck testbed a ľahko sa interpretuje, kde vzniká strata, oneskorenie alebo fronta. Sieťové zhoršenia nenasadzujem na klientoch, ale na routeri cez tc qdisc replace dev ... root netem. Aplikujem ich na obe routerové rozhrania, takže rovnaký delay, jitter, loss a rate platí v oboch smeroch. To znamená, že keď poviem napríklad 300 ms delay na rozhraní, spolu dostanem približne 600 ms RTT. Výhoda tejto topológie je, že je dosť jednoduchá na vysvetlenie, ale stále stačí na to, aby sa na nej ukázali rozdiely medzi congestion control algoritmami. -->

---

## Slide 3: Implementácia

**Čo som postavil**

- Docker plus Mininet
- TCP cez iperf3
- QUIC cez aioquic
- Analýza v Pythone

<!-- Speaker Note: Celý testbed beží v docker compose prostredí, kde sa spustí privilegovaný Mininet kontajner. To je praktické, lebo mám rovnaké prostredie pre celé meranie a nemusím manuálne riešiť namespace, tc ani závislosti na hostovi. Hlavná orchestrace je v mininet/test_runner.py. Tento skript vie postupne prechádzať scenáre aj algoritmy, pripraví payload, spustí meranie, uloží raw artefakty a potom sa tie artefakty agregujú do výsledných tabuliek a grafov. TCP časť je realizovaná cez iperf3 v režime --file, čiže neposielam syntetický stream bez konca, ale veľký sparse súbor. QUIC časť je vlastná implementácia nad aioquic, konkrétne client a server v adresári quic/. Toto je dôležité povedať explicitne: QUIC tu nereprezentuje celý svet QUIC implementácií, ale správanie konkrétneho aioquic stacku v tomto testbede. Na analytickej strane používam skripty v analysis/, hlavne aggregate_results.py a následné plotovacie skripty. Tie z raw behov urobia summary tabuľky, RTT metriky, throughputy a grafy CWND alebo QUIC sender state. Pri BBR ešte runner pred behom kontroluje, či je v jadre dostupný tcp_bbr modul a či je nastavený fq qdisc, aby bol výsledok korektný. -->

---

## Slide 4: Metodika

**Jedna meracia pipeline**

- 180 s na beh
- 2048 MiB payload
- pcap, ping, ss
- Strata v 60. sekunde

<!-- Speaker Note: Každý experiment má rovnakú pipeline, aby bolo porovnanie férové. Najprv sa na router aplikuje zvolený profil, teda Wi-Fi, Starlink-like alebo bufferbloat. Potom sa spustí prenos: pre TCP je to iperf3, pre QUIC vlastný aioquic klient. Počas toho beží viacero monitorov naraz. Na routeri sa tcpdumpom zachytáva pcap, z ktorého potom viem získať retransmisie a RTT metriky pre TCP. Na klientovi paralelne beží ping monitor, ktorý každých 0.5 sekundy meria loaded RTT, čiže koncové oneskorenie pod záťažou. Pri TCP navyše každých 0.1 sekundy čítam ss output, z ktorého dostávam congestion window v segmentoch. Každý run trvá 180 sekúnd a payload má 2048 MiB, aby sa flow neskončil príliš skoro a aby sa stihlo aj steady-state správanie aj recovery test. Recovery test robím tak, že v 60. sekunde na 0.5 sekundy nastavím na oboch rozhraniach routera 100 percent loss. Po návrate pôvodného profilu odhadujem, za ako dlho sa throughput dostane späť na 90 percent predchádzajúcej úrovne. Tento recovery údaj však beriem ako doplnkový signál. Hlavné dve metriky, ktoré chcem na prezentácii zdôrazniť, sú throughput a loaded RTT p95. -->

---

## Slide 5: Prehľad výsledkov

**Súhrn naprieč scenármi**

- Wi-Fi: BBR 46.265 Mb/s
- Starlink-like: BBR 40.442
- Bufferbloat: rozhoduje RTT
- QUIC čítam oddelene

<p>
  <img src="results/plots/throughput_median.png" width="48%" alt="Throughput podľa scenára a algoritmu">
  <img src="results/plots/latency_under_load_p95_log.png" width="48%" alt="Loaded RTT p95 pod záťažou">
</p>

<!-- Speaker Note: Toto je najdôležitejší prehľadový slajd, na ktorom viem veľmi rýchlo ukázať celé rozdelenie výsledkov. Ľavý graf je throughput, pravý graf je loaded RTT p95 v logaritmickej škále. Pointa je, že nie v každom scenári rozhoduje tá istá metrika. Vo Wi-Fi a Starlink-like scenári sa algoritmy oddeľujú hlavne throughputom, lebo ide o to, kto vie linku vôbec využiť. Pri bufferbloate sa naopak throughput skoro zlieva okolo bottlenecku 10 Mbit/s, takže ak by som sa pozeral len na Mbps, tak by som povedal, že všetci sú skoro rovnakí. To by bolo nesprávne. Reálny rozdiel ukáže až latencia pod záťažou. Preto je vpravo logaritmická škála, kde je vidieť, že BBR ostáva okolo 104 ms, QUIC je okolo 496 ms a Reno s CUBIC sa vyšplhajú až na 8 až 9 sekúnd. Z tohto slajdu chcem, aby si komisia odniesla dve veci: BBR jednoznačne vyhráva throughput na Wi-Fi aj Starlink-like trase a bufferbloat sa nedá hodnotiť bez latency metriky. -->

---

## Slide 6: Mechanizmus Wi-Fi a Starlink-like

**Prečo vyhráva BBR**

- Wi-Fi trestá loss-based
- Dlhá trasa chce okno
- BBR naplní obe linky
- CUBIC a Reno zaostanú

<p>
  <img src="results/plots/cwnd_satellite_run_1.png" width="78%" alt="TCP CWND na trase Starlink-like">
</p>

**Peak CWND:** BBR 12500, CUBIC 263, Reno 82.

<!-- Speaker Note: Tento slajd spája dva mechanizmy do jednej interpretácie. Pri Wi-Fi profile mám 4 percentá náhodnej straty, nízku latenciu a 50 Mbit/s limit. Tu sa ukáže problém loss-based algoritmov: Reno a CUBIC interpretujú náhodnú stratu ako signál zahltenia, znížia congestion window a potom sa pohybujú len okolo 3 Mbit/s, hoci BBR ide na 46.265 Mbit/s. Pri tomto scenári nie je zásadný rozdiel v RTT, tam sú všetci relatívne nízko; rozdiel je v tom, kto dokáže udržať využitie linky. Starlink-like scenár ukazuje druhý problém. Tam už nie je hlavná téma náhodná strata, ale veľmi vysoké RTT a jitter. Ak odosielateľ nedokáže držať dosť dát in-flight, linka ostane nevyužitá. Preto tu ukazujem práve CWND graf. Na ňom je vidieť, že BBR sa vie dostať až na približne 12500 segmentov, zatiaľ čo CUBIC iba na 263 a Reno na 82. To priamo vysvetľuje throughput 40.442 Mbit/s pre BBR oproti 0.786 pre CUBIC a 0.303 pre Reno. Keď to povieš ústne jednoducho: na Wi-Fi loss-based algoritmy zbytočne panikária pri strate, na Starlink-like trase zas nevedia narásť do veľkosti, ktorá by zaplnila dlhú linku. -->

---

## Slide 7: Bufferbloat detail

**Rovnaký Mbps, iný zážitok**

- Rovnaký strop throughputu
- BBR: 104 ms
- QUIC: 496 ms RTT
- Reno/CUBIC: 8837/8151 ms

<p>
  <img src="results/plots/scenario_timeline_bufferbloat_run_1.png" width="84%" alt="Bufferbloat timeline throughputu a RTT">
</p>

<!-- Speaker Note: Toto je podľa mňa najsilnejší výsledok celej práce a ak by som mal vybrať iba jeden graf, bol by to tento. V bufferbloat scenári je bottleneck nastavený na 10 Mbit/s a na routeri je hlboká fronta, teda limit 5000 paketov. Všetky algoritmy sa preto z pohľadu throughputu dostanú veľmi blízko ku kapacite linky, približne okolo 9.1 až 9.3 Mbit/s. Keby som ukázal iba tabuľku throughputu, vyzeralo by to, že BBR, Reno, CUBIC aj QUIC sú skoro rovnaké. Lenže spodný panel grafu ukazuje, čo sa deje s RTT počas behu. Reno a CUBIC plnia frontu až do bodu, kde sa delay nafúkne na sekundy. BBR sa drží okolo 104 ms, teda veľmi blízko použiteľnej interaktívnej latencie, a QUIC je medzi nimi, okolo 496 ms. Správna interpretácia teda je, že Reno a CUBIC dosiahnu line rate za cenu toho, že obetujú latenciu. BBR dosiahne skoro rovnaký throughput bez katastrofálneho queueingu. Toto je presne dôvod, prečo v prezentácii stále opakujem, že throughput sám o sebe nestačí. -->

---

## Slide 8: QUIC a poznámky

**Pozor na interpretáciu**

- aioquic, nie kernel TCP
- Starlink-like: 0.176 Mb/s
- Bufferbloat: 496 ms RTT
- Recovery je sekundárny

<!-- Speaker Note: Pri QUIC je dôležité byť poctivý v interpretácii. Neporovnávam tu čistý congestion control modul proti TCP v jadre, ale konkrétny aioquic-based transport stack proti Linux TCP stacku. To znamená, že výsledok hovorí: takto sa správal tento QUIC stack v tomto testbede, nie že všetok QUIC je automaticky pomalší alebo lepší. Vo Wi-Fi aj Starlink-like scenári má QUIC podobné RTT ako loss-based TCP, ale throughputovo zaostáva, najmä na dlhej trase, kde spadne na 0.176 Mbit/s. Naopak pri bufferbloate dopadne lepšie ako CUBIC a Reno, lebo nevyrobí 8 až 9 sekundové fronty, ale stále je horší než BBR. Keď sa ťa niekto spýta na recovery, môžeš povedať, že recovery po krátkej strate som meral a výsledok podporuje hlavné poradie, ale nie je to hlavný argument prezentácie. Hlavný argument sú stále throughput a loaded RTT. -->

---

## Slide 9: Záver

**Praktický odkaz**

- Tu preferujem BBR
- Sleduj latenciu, nielen Mbps
- Rieš queue aj buffre
- Ďalej chcem viac behov

<!-- Speaker Note: Záver by som povedal veľmi priamo. V tomto datasete je BBR jediný TCP congestion control, ktorý dobre funguje v oboch problémových scenároch, teda pri náhodnej strate aj pri dlhej RTT trase. Druhá hlavná pointa je, že pri bufferbloate sa výkon nesmie redukovať na throughput. Ak máš 9 Mbit/s a zároveň 8 sekúnd oneskorenia, tak používateľský zážitok je zlý, aj keď graf throughputu vyzerá pekne. Prakticky z toho vyplýva, že na podobných linkách dáva zmysel preferovať BBR a zároveň nenechať hlboké fronty bez kontroly. Ak by som v práci pokračoval, spravil by som viac opakovaní na každý scenár, porovnanie queue disciplín a silnejšiu QUIC implementáciu s lepšou telemetriou, aby bolo TCP verzus QUIC porovnanie ešte presvedčivejšie. -->

---

## Backup A: Typické otázky

**Q&A poznámky**

- Prečo je QUIC slabší?
- Prečo je BBR dôležitý?
- Prečo ukazujem ping RTT?
- Prečo iba jeden beh?

<!-- Speaker Note: Ak padne otázka, prečo je QUIC pomalší, odpoveď je, že v tomto testbede používam aioquic implementáciu a na Starlink-like trase zrejme nedokáže držať dosť dát in-flight. Ak sa spýtajú, prečo zdôrazňujem práve BBR, odpoveď je, že je to jediný TCP algoritmus, ktorý v mojom meraní vyhráva na stratovej aj dlhej trase a zároveň neprodukuje extrémny bufferbloat. Ak sa spýtajú, prečo ukazujem loaded ping RTT a nie iba TCP RTT zo stacku, odpoveď je, že ping RTT je transport-agnostický, takže ho viem rovnako porovnať pre TCP aj QUIC. Pri otázke na jeden beh priznaj limitáciu otvorene: je to single-run dataset bez error bars, takže tvrdenia držím v rovine smerovania a mechanizmu, nie v rovine štatistického dôkazu. -->

---

## Backup B: Stav odosielateľa QUIC

**Záloha pre Starlink-like**

- QUIC na dlhej trase
- In-flight zaostáva
- Linka ostáva prázdna
- Hodí sa na diskusiu

<p>
  <img src="results/plots/quic_sender_state_satellite_run_1.png" width="78%" alt="QUIC sender state na Starlink-like trase">
</p>

<!-- Speaker Note: Tento záložný graf ukazuje, prečo si myslím, že QUIC na Starlink-like trase prehráva. Vidno na ňom congestion window a bytes in flight. Kľúčové je, že bytes in flight sú dlhé úseky pod dostupným oknom, čiže sender reálne neplní linku tak, ako by mohol. To sa potom presne prejaví v throughpute okolo 0.176 Mbit/s. Tento graf by som neukazoval automaticky v hlavnej línii prezentácie, ale je veľmi užitočný v diskusii, ak sa niekto opýta, či mám aj mechanistické vysvetlenie správania QUIC. -->
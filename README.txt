ПЛАГІНИ ROZPACK
===============

У ядрі Rozpack — лише поширені формати стиснення:
  LZ77, LZ11, RLE, Huffman 4/8 (BIOS GBA/NDS), Nintendo LZ2 і LZ5, RNC ProPack (методи 1 і 2),
  Nemesis, Kosinski, Kosinski Moduled, Enigma.
Формати окремих ігор і студій живуть у цій теці — по файлу .py на студію:

  angel.py         Angel (SNES): Bishoujo Senshi Sailor Moon — тайли з кодами й масками байтів і Kosinski
                   (167 блоків: портрети, заставки, рівні); блоки зі списків завантаження (149) можна
                   переносити в межах банку 64 КБ, решту — лише на місці
                   Bishoujo Senshi Sailor Moon: Another Story (SNES): Kosinski — 393 блоки (фони, персонажі, портрети,
                   шрифти, заставки) зі списків завантаження й таблиць адрес; блок можна переносити в межах банку 64 КБ;
                   розмір розпакованих даних має лишитися тим самим
  capcom.py        Capcom LZ, Capcom MMX, Breath of Fire, Capcom 8, Final Fight 3, Capcom GB, Zelda Oracle, Darkwing Duck,
                   Adventure Island, Duck Tales (GB, той самий RLE з маркером; у Duck Tales ще й карти рівнів)
                   Demon's Crest (SNES: тайли фонів і спрайти, блоки по 16 байт з байтом заповнення)
                   Final Fight 2 (SNES: Capcom LZ з лічильником байтів потоку)
                   Super Ghouls'n Ghosts (GBA): власне LZ (24 блоки: заставки, екрани, тайли рівнів); блоки можна переносити
                   Magical Quest 2 Starring Mickey & Minnie (GBA): групи по 8 байтів із байтом заповнення й маскою
                   (261 блок: тайли рівнів, заставки); блоки можна переносити (адреса в таблиці гри переписується)
                   Goof Troop (SNES): той самий формат (62 блоки: заставка, рівні, спрайти); блоки можна переносити
                   The Great Circus Mystery (SNES): той самий формат (244 блоки: заставка, карта, рівні, спрайти); блоки
                   можна переносити
                   Mega Man Battle Network 2–6 (GBA; перевірено на BN4 Red Sun — 1029 блоків, BN6 Cybeast Falzar —
                   1346): LZ77 BIOS із вказівниками
                   зі старшим бітом (переносяться, біт зберігається) і за зсувами в описах карт (лише на місці)
                   Super Street Fighter II (SNES: групи по 16 байт з байтом заповнення й маскою; лише на місці)
                   Knights of the Round (SNES: LZSS з кільцем 4 КБ, окремим потоком прапорців і 4 частими байтами)
                   Mega Man: The Wily Wars (MD): LZSS тайлів рівнів (25 блоків; можна переносити нижче 2 МБ);
                   контрольні суми гри (16 сум по 128 КБ) Rozpack виправляє сам після запису такого блоку
                   Marvel Super Heroes: War of the Gems (SNES: LZ ресурсів, LZSS 2 КБ і тайли з масками),
                   Mickey to Donald: Magical Adventure 3 (SNES: ті самі формати, виклики через JML і скрипти)
                   Bonkers (SNES): ті самі тайли з масками (224 блоки: спрайти, фони, екрани); блоки з
                   вказівником можна переносити в межах 32-КБ банку
                   The King of Dragons (SNES): тайли, закодовані по площинах (186 блоків з таблиці ресурсів);
                   кількість тайлів лишається; блок можна переносити куди завгодно
                   The Little Mermaid (GB, Capcom): RLE тайлів і карти екрана; адреси в коді без банку — лише заміна на місці (раніше little_mermaid.py — старий файл видаліть)
                   TaleSpin (GB, Capcom): тайли з повтором байта «через один»; блоки лежать ланцюжками — лише заміна на місці (раніше talespin.py — старий файл видаліть)
  kemco.py         Kemco: LZSS ресурсів тайлів і карт (Batman Beyond: Return of the Joker, GBC);
                   LZSS і RLE тайлів, карт екранів і рівнів (Bugs Bunny Crazy Castle 3 і 4, GBC);
                   RLE екранів 20×18 (Bugs Bunny Crazy Castle II, GB);
                   Top Gear GT Championship (GBA): Huffman BIOS з деревом, де вузли мають спільних нащадків
                   (377 блоків: графіка трас, фонів, машин, меню) — стандартний пошук їх відкидає; блок можна
                   переносити (Rozpack перепише 32-бітні вказівники)
  virtucraft.py    Virtucraft LZ: шари карт рівнів Croc (GBC), по 4 КБ; потік можна переносити в будь-який банк.
                   Mortal Kombat Advance (GBA): анімації бійців і ефектів — LZ77 будь-якого розміру, усередині
                   RLE першого кадру (8 КБ тайлів) і різницеві кадри по ніблах; показуються всі кадри підряд
                   (8 КБ на кадр, ширина 32 тайли). Кількість кадрів лишається; блок переноситься — зсув
                   у таблиці ресурсів переписується
  rtype_dx.py      R-Type DX (GBC): тайли з масками нульових байтів; кількість тайлів задана в коді — лише заміна на місці
  dracula_gb.py    Bram Stoker's Dracula (GB): LZ тайлів, карт рівнів і екранів; блоки з адресою й банком можна переносити
  irem.py          Hammerin' Harry: Ghost Building Company (GB): бітова різниця — тайли, карти екранів, буфери рівнів
                   зі скриптів завантаження; довший блок переноситься, на старому місці лишається виклик нового
  sf2_gb.py        Street Fighter II (GB): тайли й карти з масками нулів і XOR рядків; блоки з таблиці гри переносяться
                   в будь-який банк до $1F (гра не бачить ROM понад 512 КБ)
  zen_gb.py        Zen: Intergalactic Ninja (GB, Konami): LZSS тайлів і карт (кільце 1 КБ); розмір і адреса — у коді й таблицях рівнів,
                   лише заміна на місці
  konami_gba.py    Castlevania GBA (Konami). Aria of Sorrow: LZ77 BIOS із вкладеним заголовком [00][розмір] — дані
                   показуються без нього (тайли рівно). Circle of the Moon: карти екранів у звичайному LZ77, які
                   фільтр «кратні 32» відкидає. Вказівники звичайні, блоки переносяться.
                   Yu-Gi-Oh! Ultimate Masters: WCT 2006 (GBA): арти карт, запаковані по 6 біт на піксель — 2331 арт
                   80×80 (дивитися в режимі GBA 8bpp, ширина 10 тайлів, кольори 0–63; палітра арту — 128 байтів,
                   адресу показано в описі блока); лише заміна на місці, розмір завжди той самий
                   Teenage Mutant Ninja Turtles (GBA, Konami 2003): LZ77-карти екранів із заголовком [ширина][висота]
                   (розмір не кратний 32, напр. 1204, 1284, 2052) (раніше tmnt_gba.py — старий файл видаліть)
  ffta.py          Final Fantasy Tactics Advance (GBA, Square): LZ77 в архіві карт; LZSS Square (тайли полів бою —
                   на місці; портрети з набору ресурсів і блоки з вказівником — переносяться); архіви «41 37»
                   зі словником (меню); LZ77 спрайтів із заголовком [x][y][FD 7F]
  minish_cap.py    The Legend of Zelda: The Minish Cap (GBA): LZ77 тайлсетів, карт кімнат і групової графіки,
                   заданий зсувами від баз даних гри в 12-байтових записах (переноситься: зсуви переписуються)
  fluid_studios.py Fluid Studios (GBA): Worms World Party — власне LZ гри (літерали, 2 байти з близької відстані,
                   3–10 байтів до 2 КБ назад, 4–67 байтів з будь-якого місця виводу); 322 блоки: логотипи, меню,
                   черв'яки, предмети, HUD. Блоки можна переносити; розмір даних — той самий
  gba_hufflz_inplace.py LZ77 і Huffman поверх LZ77 без вказівників (GBA), лише заміна на місці: Tactics Ogre: The
                   Knight of Lodis (тайли й карти полів бою, фони, заставки — 68 + 216), Star Wars Episode III:
                   Revenge of the Sith (тайли й карти рівнів, фони — 685 Huffman+LZ77; спрайти й картинки — 69 LZ77),
                   Splinter Cell: Pandora Tomorrow (844 Huffman+LZ77, 44 LZ77), Splinter Cell (712 LZ77 — тайли й карти
                   рівнів, спрайти)
  gba_lz77_extra.py LZ77/RLE/Хаффман BIOS із вказівниками, але з розміром, не кратним 32 (карти екранів, меню,
                   локацій, кімнат): Pokémon Ruby/Sapphire/Emerald/FireRed/LeafGreen, Final Fantasy I & II:
                   Dawn of Souls, FF IV і V Advance, Advance Wars 1–2, Super Street Fighter II Turbo Revival,
                   Kirby & The Amazing Mirror, Kirby: Nightmare in Dream Land, Riviera: The Promised Land,
                   TMNT 2: Battle Nexus, Batman Begins, Spider-Man: Mysterio's Menace, Spider-Man 3 (GBA)
                   Monster Rancher Advance: Хаффман BIOS зі спільними вузлами дерева (9 блоків — екран введення
                   імені, меню); сувора перевірка ядра їх відкидає. Вставка й перенесення — як для звичайних блоків
  gba_lz77_inplace.py LZ77 без вказівників (тайли, карти, фони, спрайти): Mario Kart: Super Circuit,
                   GT Advance 3: Pro Concept Racing, Mario vs. Donkey Kong, Mega Man Battle Network,
                   Boktai 1–2 (GBA; у Boktai 2 — 495 карт рівнів і екранів), The King of Fighters EX2 (3920 кадрів
                   спрайтів бійців), X-Men: Reign of Apocalypse (2054 блоки: фони, спрайти, інтерфейс),
                   Lara Croft Tomb Raider: The Prophecy (129 блоків: тайли рівнів, екрани), Gekido Advance (110 блоків:
                   фони рівнів, бійці, заставки); лише заміна на місці
  magic_pockets.py Magic Pockets (GBA; раніше baldurs_gate.py — старий файл видаліть).
                   Baldur's Gate: Dark Alliance: стиснення EZ00 (LZ із кодами Хаффмана) у файлах
                   файлової таблиці: екрани, зображення; блок можна переносити (зсув і розмір у таблиці переписуються)
                   Action Man: Robot Atak: EZ00 (135 блоків) і спрайти у файлі PACK — шматки по
                   64 тайли з RLE (1100 шматків; у Baldur's Gate — 2455); шматки йдуть впритул, тож лише заміна на місці
                   Harry Potter and the Goblet of Fire: EZ00 (860 блоків) і спрайти PACK (7137 шматків),
                   лише заміна на місці
  helixe.py        Helixe (GBA): The Incredibles — кожен тайл стиснений окремо (маска повторів байтів).
                   Тайлсети фонів рівнів і заставок (9; два з них — 8bpp: дивитися в режимі GBA 8bpp): блок можна
                   переносити, таблиця зсувів тайлів переписується; кількість тайлів має лишитися тією самою.
                   Банки тайлів спрайтів (23): лише заміна на місці, і кожен змінений тайл мусить уміститися
                   у своє старе місце (номери тайлів записані в кадрах)
  driver3.py       Driv3r (GBA, Reflections): стиснення «VC» (LZ з гамма-кодами): карти міст, екрани, спрайти;
                   блок можна переносити
  zelda_lttp_gba.py The Legend of Zelda: A Link to the Past & Four Swords (GBA): LZ77 за зсувом від двох баз даних
                   (записи груп графіки, таблиці зсувів); блок можна переносити — посилання переписуються
  gba_lz77_unaligned.py LZ77 із невирівняними вказівниками (і з розміром, не кратним 32): Naruto: Ninja
                   Council 2, Final Fight One (GBA); RLE за невирівняними адресами — Mortal Kombat: Tournament
                   Edition (64 блоки: меню, екран імені, шрифти); блоки можна переносити
  final_fight_one.py Final Fight One (GBA): власне LZ фонів і зображень (52 блоки); блок можна переносити
  ace_attorney_gba.py Gyakuten Saiban 1–3 (GBA): фони сцен шматками LZ77 за таблицею зсувів (1100, 1200 і 1260
                   шматків; 2–10-й можна переносити, перший — лише на місці) і LZ77 карт із розміром, не кратним 32;
                   Gyakuten Saiban 2–3: набори кадрів персонажів (RLE по 16 біт, 140 і 169 наборів, лише на місці)
  nfsu2.py         Need for Speed: Underground 2 (GBA): LZ77 із кільцем 0xFF у таблицях зображень (екрани,
                   спрайти, текстури); блок можна переносити (зсув у таблиці переписується)
  sfa3_gba.py      Street Fighter Alpha 3 (GBA, Capcom): стиснення LZNP (спрайти бійців, фони, інтерфейс)
  millionaire_jr.py Who Wants to Be a Millionaire Junior (GBA): LZ77 у банках зображень (зсуви від початку банку)
  gba_rle_over.py  F-Zero: Maximum Velocity (GBA): RLE BIOS, у якому остання серія довша за розмір у заголовку
                   (кадри машин та інші спрайти, ~640 блоків); блоки можна переносити
  guilty_gear_kof_gba.py Guilty Gear X: Advance Edition і The King of Fighters EX: NeoBlood (GBA): власне стиснення
                   графіки (4bpp/8bpp Хаффман із «перенесенням наперед» і побайтові посилання) — фони, портрети,
                   меню; блоки можна переносити
  tose_gba.py      Стиснення Tose із заголовком $70 (GBA): Harvest Moon: Friends of Mineral Town (графіка фонів,
                   карти, палітри — 353 блоки), Final Fantasy I & II: Dawn of Souls, Final Fantasy IV Advance,
                   Final Fantasy V Advance (частина графіки й даних поряд зі звичайним LZ77), Dragon Quest
                   Monsters: Caravan Heart (996 блоків: графіка, карти); LZ + Хаффман + дельта-фільтри;
                   блоки можна переносити
                   Final Fantasy VI Advance (GBA, Square): LZSS як у SNES-версії FF6 (таблиці зсувів і 3-байтових адрес,
                   як у SNES; адреси в коді) і LZ77 ресурсів GBA-версії, які фільтр «кратні 32» відкидає (раніше ff6a.py — старий файл видаліть)
  sabafs_gba.py    Mazes of Fate (GBA): файлова система SABAfs!! — файли *.blz (анімації чарів) і *.sfz (обличчя
                   в діалогах), стиснені LZ77 (624); файл можна переносити, зсув і розмір у каталозі
                   оновлюються, ім'я файлу видно в описі блоку
  mlss_gba.py      Mario & Luigi: Superstar Saga (GBA, AlphaDream): власне стиснення в архівах (лише заміна на
                   місці) і блоки з прямими вказівниками (можна переносити)
  max_payne_gba.py Max Payne (GBA): власне LZ (вікно 512 байтів) карт рівнів і даних рівнів (967 блоків);
                   блок можна переносити
  ubisoft_gba.py   Ubisoft (GBA): Prince of Persia: The Sands of Time, TMNT (2007, за фільмом), Batman: Rise
                   of Sin Tzu — Huffman поверх LZ77 і LZ77 без вказівників у ресурсах гри; лише заміна на місці
                   Rayman: Raving Rabbids — LZSS у таблиці ресурсів (296 блоків: заставки, фони, спрайти); блоки можна
                   переносити (розмір і зсув у таблиці переписуються); RNC ProPack 2 без заголовка (43 блоки: лого,
                   вибір мови, екран імені, фони заставок), блоки можна переносити (32-бітні вказівники переписуються)
                   Open Season — LZ77 у ресурсах спрайтів (35 блоків: персонажі заставок, меню, рівні); на ресурс
                   указує номер (база + 4 × номер), при перенесенні номери переписуються; розмір даних — той самий
  shining_force_gba.py Shining Force: Resurrection of the Dark Dragon (GBA): LZSS тайлів (CHAS) і карт (MAPS)
                   у ресурсах гри (669 блоків); лише заміна на місці (довжина в заголовку оновлюється)
  summon_night_ss.py Summon Night: Swordcraft Story 1 і 2 (GBA): LZ77 і Huffman 8 у вкладених файлових архівах
                   (3292 і 2709 блоків); блок можна переносити — запис архіву переписується
  wario_land4.py   Wario Land 4 (GBA): власне RLE шарів кімнат і фонів (693 блоки); блок можна переносити
  aladdin_gba.py   Disney's Aladdin (GBA): групи по 8 байтів (маска + заповнювач) — тайли й карти (395 блоків);
                   блок можна переносити
  rare_gba.py      Donkey Kong Country 1–3 (GBA): LZ77, Huffman і RLE BIOS у ресурсах архівів (можна
                   переносити — зсув в архіві переписується) і кадри спрайтів у наборах (лише на місці);
                   статичний і адаптивний Хаффман Rare (DKC3 — 23 + 614 ресурсів, DKC2 — 26 + 601;
                   стискач відтворює оригінал байт у байт). ROM з EEPROM не росте понад 16 МБ: для
                   перенесення Rozpack пропонує вільні проміжки FF усередині ROM
  brownie_brown_gba.py Ігри Brownie Brown: Mother 3 і Sword of Mana (GBA): LZ77 у таблицях зсувів (тайли й карти
                   локацій, фони, спрайти, портрети) і в архівах "sar " (фони битв, ефекти) — 5416 і 2219 блоків;
                   лише заміна на місці (колишній mother3_gba.py)
  nightfire_gba.py 007: NightFire (GBA): LZ77 у загальній таблиці ресурсів гри (повноекранні картинки, меню,
                   інтерфейс — 319 блоків); блок можна переносити (зсув у таблиці переписується)
  nfs_gba.py       Need for Speed: Carbon: Own the City і Most Wanted (GBA): LZSS з кільцем 0xFF — повноекранні
                   картинки, фони, текстури (299 і 112 зображень за таблицями записів); блок можна переносити
                   (на місці — лише якщо від нього не залежить попереднє зображення) (колишній nfs_carbon_gba.py)
  halfbrick_gba.py Halfbrick (GBA): архів «HBPakFile» Avatar: The Last Airbender — набори тайлів .set (150) і
                   карти шарів .la (217), LZ77 BIOS; файл можна переносити (зсув і розмір в архіві
                   переписуються, кількість тайлів у заголовку .set — теж)
  mto_gba.py       MTO (GBA): GT Advance 2: Rally Racing — файли архіву ресурсів з LZ77 BIOS (тайли й карти
                   трас, фони, меню — 133; можна переносити, зсув в архіві переписується) і записи
                   [довжина][0] + LZ77 (спрайти машин, значки — 40; лише заміна на місці)
  silent_hill_novel.py Play Novel: Silent Hill (GBA): зображення сцен (205, тайли 8 біт) і кадри анімацій
                   (300, бітмап 15 біт, кожен кадр — зміни щодо попереднього); блоки з посиланнями на повтори;
                   блок можна переносити (зсув в архіві переписується)
  tales_phantasia_gba.py Tales of Phantasia (GBA): блоки BIOS у контейнерах [F0][шари] (Huffman → LZ77, RLE →
                   Huffman → LZ77…; тайли й карти локацій, фони, портрети — 989), а також LZ77 і Huffman із
                   вказівниками, які відкидає стандартний фільтр (362); блок можна переносити
  warioware_gba.py WarioWare, Inc.: Mega Microgame$! / Minigame Mania і WarioWare: Twisted! (GBA): власне
                   стиснення за описами — RLE півслів і блоки на 2/4 кольори (тайли, карти, спрайти, кадри
                   заставок; Mega Microgame$ — 1066 блоків, Twisted — 2493); стискач коротший за оригінальний,
                   тож змінений блок зазвичай влазить на місце; блок можна переносити (плагін переписує опис)
  konami.py        Konami LZ (SNES, у т.ч. Dracula X, The Adventures of Batman & Robin і Batman Returns, Super Castlevania IV, TMNT: Tournament Fighters, Tiny Toon Adventures: Buster Busts Loose, Animaniacs — 435 блоків, частина з таблиць вказівників; блоки з позначкою в заголовку гра після розпаковування переставляє байти площин — Rozpack показує вже переставлені тайли, а пакує у зворотному порядку), Konami LZ Sunset Riders (SNES, з повторами за абсолютною позицією), LZ з бітами-прапорцями Axelay (SNES) і Sparkster (SNES, 249 блоків: рівні, спрайти, заставки, карти; блоки з адресою в таблиці завантажень чи коді можна переносити в межах 32-КБ банку, а ті, що гра читає ланцюжком з кінця попереднього, — лише на місці й тієї самої довжини, Rozpack підганяє її сам), Konami LZSS і LZ (Mega Drive, у т.ч. Castlevania: Bloodlines,
                   TMNT: Tournament Fighters, Tiny Toon Adventures: Acme All-Stars і Animaniacs), Metal Gear Solid GBC,
                   Castlevania Legends / TMNT III, TMNT: Back from the Sewers (GB, RLE: тайли і карти),
                   Tiny Toon Adventures: Babs' Big Break (GB, RLE і LZSS: тайли і карти),
                   Ganbare Goemon: Hoshizorashi Dynamites Arawaru!! (GBC, LZ: тайли і карти)
                   Kid Dracula (GB, LZSS і RLE: тайли, карти екранів і рівнів)
                   Yu-Gi-Oh! Dark Duel Stories (GBC, LZSS архівів: карти, портрети, екрани — лише на місці)
                   Tiny Toon Adventures 2: Montana's Movie Madness (GB, LZSS: тайли й карти — лише на місці)
                   Biker Mice from Mars (SNES, Konami LZ)
                   Azure Dreams (GBC, LZSS: записи завантажень типів 6/7 і набори тайлів поверхів — лише на місці)
  lucasarts.py     LucasArts: PH LZ (Indiana Jones' Greatest Adventures); LZSS (Super Star Wars: Return of the Jedi,
                   The Empire Strikes Back)
                   Zombies Ate My Neighbors (MD: LZHUF — тайли й карти рівнів, з описів рівнів і коду);
                   Super Star Wars (SNES): ще й графіка з командами DMA у відеопам'ять (повтори, нулі, FF)
                   Metal Warriors (SNES): LZSS з кільцем 4 КБ; адреси в скриптах, записах рівнів і коді, блоки можна переносити
                   Ghoul Patrol (SNES): той самий LZSS — 201 блок (тайли рівнів, спрайти, заставки, карти); адреси в коді й
                   таблицях 4-байтових адрес; блоки можна переносити в межах 32-КБ банку
  rare.py          Donkey Kong Country 1–3, Battletoads & Double Dragon, Killer Instinct (SNES), Battletoads GB, карти DKC GBC,
                   Battletoads in Ragnarok's World, Donkey Kong Land 1–2 (GB): тайли і карти рівнів;
                   Perfect Dark (GBC): тайли 25 рівнів (словник рядків) — ресурс рівня вставляється цілком,
                   словники будуються заново; ROM уже 4 МБ і без вільного місця, тож на практиці — заміна на місці
                   Killer Instinct (GB): 40 блоків (портрети, арени, заставки, рамка SGB); ресурси з таблиць можна
                   переносити (до 512 КБ), але ROM заповнений, тож на практиці — заміна на місці
                   The Amazing Spider-Man (GB): тайли з палітрою на пів тайла; заміна на місці, таблиця гри виправляється (раніше spiderman_gb.py — старий файл видаліть)
  nintendo.py      Super Mario Kart, LZ2 Zelda: A Link to the Past, Nintendo RLE (Wario Land, Tetris DX), тайлсети Wario Land,
                   рівні Super Mario Land 2, LZSS Donkey Kong (GB, 1994), LZSS Game & Watch Gallery (GB), Game & Watch Gallery 2 і 3 (GBC)
  square.py        Chrono Trigger; Square LZSS (Final Fantasy III US / VI, Final Fantasy V); архіви Super Mario RPG
                   Front Mission (SNES): LZ і тайловий кодек (6 режимів) з таблиці ресурсів; блоки можна переносити
                   Secret of Mana (SNES): LZ, набори графіки з таблиці і з коду (переносяться в межах банку),
                   заставка й шрифт (адреса в стисненому коді гри — лише на місці)
                   Final Fantasy Legend III (GB): «заповнювач + маска» — тайлсети міст, фони, портрети; лише на місці
                   Trials of Mana (SNES): набори графіки з таблиці (персонажі, монстри, тайлсети; можна переносити),
                   рамки вікон, фон вибору героїв, значки меню («нулі + XOR», лише на місці й рівно в старий розмір),
                   LZ як у Secret of Mana (графіка світу й дані з таблиці банку D0 — лише на місці)
                   Front Mission Series: Gun Hazard (SNES): 1076 ресурсів з таблиці C7:D400 — RLE півбайтів, маски
                   нульових байтів (із заміною кольорів), LZSS і LZ; блоки можна переносити (у межах одного банку);
                   контрольна сума гри (сума слів ROM) вирівнюється сама
  midway.py        Ultimate Mortal Kombat 3, Virtual Bart (MD: тайли й карти; пакувальник уміє всі три режими)
  treasure.py      Treasure: Treasure LZ і Treasure Tiles (MD);
                   Alien Soldier (MD): блоки зі списків завантаження, LZ шматками по 1 КБ; переносити
                   можна лише в межах перших 2 МБ (гра перевіряє контрольну суму тільки там)
                   Light Crusader (MD): ще 51 блок зі списків завантаження (графіка міст, підземель, персонажів),
                   яких перебір не знаходив
                   GBA (раніше guardian_heroes_gba.py — старий файл видаліть): LZ Treasure шматками по 2 КБ —
                   Advance Guardian Heroes (143 блоки), Astro Boy: Omega Factor (707 блоків: спрайти, фони, заставки);
                   блоки можна переносити (вказівник і довжина переписуються), фони з таблицею шматків — лише на місці
  interplay.py     Rock n' Roll Racing, Boogerman (MD); Rock n' Roll Racing, Boogerman (SNES)
                   Out of This World (SNES): LZSS — 20 блоків (тайли заставки й меню, дані рушія); можна переносити
                   в межах банку 32 КБ (Rozpack перепише адресу в коді чи таблиці ресурсів)
  westwood.py      Westwood LCW: Dune (MD), The Lion King (SNES)
  ea.py            EA LZSS (Road Rash 3) і той самий алгоритм у Shantae (GBC); Desert Strike, Jungle Strike і Urban Strike (MD):
                   LZSS 2 КБ, маска нулів (кадри спрайтів), тайли «зміни щодо попереднього», карти тайлів
                   (PackBits слів і словник з бітовими індексами)
                   Desert Strike: Return to the Gulf (SNES, EA LZSS: тайли й карти — лише заміна на місці)
                   Jungle Strike (SNES): байт-коди з повторами й серіями — 215 блоків; тайли у форматі Mega Drive
                   Rozpack показує як тайли SNES 4bpp; блоки можна переносити в межах банку 32 КБ
                   Urban Strike (SNES): ресурси з версії Mega Drive — EA LZSS 2 КБ, маска нулів і тайли «зміни щодо
                   попереднього» (1117 блоків: місцевість, техніка, вибухи, меню); тайли у форматі Mega Drive Rozpack
                   показує як SNES 4bpp; блок можна переносити в межах банку 32 КБ (адреса й довжини в записах
                   ресурсів переписуються самі)
                   Michael Jordan: Chaos in the Windy City (SNES): LZ (прапорці, відстань 12 біт; блоки з архівів рівнів —
                   лише на місці й рівно в старий розмір) і тайлсети рівнів (Гаффман з контекстом сусіднього пікселя)
                   Haunting Starring Polterguy (MD): EA Гаффман — уся графіка гри (переносити можна лише блоки,
                   на які знайдено вказівник, решту — лише на місці й не довше старого); логотип EA (LZSS) у Haunting,
                   General Chaos, Desert Strike і Jungle Strike — лише на місці. Захист гри (сума ROM) оновлюється сам
                   Road Rash (MD): EA LZSS у молодших байтах слів — портрети, екрани, графіка (можна переносити);
                   захист гри (сума ROM) оновлюється сам
                   Syndicate (MD): LZSS з довжиною потоку — 25 блоків (заставки, меню, карта світу, графіка місій);
                   блоки з коду можна переносити, з таблиць — лише на місці; захист гри (сума ROM) оновлюється сам
                   FIFA 98: Road to World Cup (MD): бібліотека стиснення EA «xxFB» — Гаффман $30FB (431 блок) і
                   RefPack $10FB (83 блоки): логотипи, заставки, меню, стадіон, гравці; блоки можна переносити
                   (зсув у списку ресурсів переписується сам); захист гри (сума ROM) оновлюється сам
  sega.py          Comix Zone (MD); Sonic the Hedgehog 2 (MD): Kosinski з таблиці 16-бітних зсувів
                   (розкладки рівнів) і з коду гри;
                   Streets of Rage (MD): Kosinski і Enigma з таблиць рівнів;
                   Phantasy Star II (MD): тайли з масками — 250 блоків (портрети, сценки, міста, підземелля); лише на місці;
                   Golden Axe II (MD): RLE клітинок розкладки рівнів;
                   Shinobi III (MD): LZ групами по 8 елементів (записи з заголовком, таблиці, код)
                   Sonic Compilation (MD): блоки Kosinski з коду шукаються в кожній грі збірки
                   Sonic Crackers (MD, прототип): LZ Shinobi III — списки тайлів рівнів і блок заставки
                   (лише на місці, рівно тієї ж довжини; пакувальник доповнює потік сам)
                   Batman Returns (MD): LZ бітовим потоком — 64 блоки графіки й карт, можна переносити
                   (на парну адресу)
                   Evander Holyfield's 'Real Deal' Boxing (MD): набори спрайтів (боксери, голови 11 суперників,
                   заставка, портрети) — тайли складаються з половинок зі словника; 21 набір (4 у ROM як є —
                   лише на місці, 17 у блоках brlz — набори голів можна переносити); словник будується заново
                   TaleSpin (MD): splay-дерево (кодування, яке підлаштовується під дані на ходу) — 111 блоків
                   (фони рівнів, панель, заставки, шрифти); можна переносити (адреса в таблиці завантажень
                   переписується сама). Спрайти Балу й ворогів лежать у ROM як є
                   Garfield: Caught in the Act (MD): два стискачі графіки з таблиці ресурсів — бітовий потік
                   (повтори, зсуви, копії вже намальованого, «перенеси наперед») — 210 блоків (фони, заставки,
                   комікси, вороги) і словник слів — 92 блоки (рівні, що вантажаться у фоні); можна переносити
                   (адреса в таблиці переписується сама). Для бітового потоку розмір розпакованих даних має
                   лишитися тим самим. Карти рівнів (окремий стискач у RAM) не підтримуються — це не графіка
                   Ghouls'n Ghosts (MD): Nemesis з таблиці 16-бітних зсувів — 7 наборів ворогів рівнів, яких
                   немає за звичайними вказівниками (переносити можна в межах 64 КБ після таблиці)
                   Home Alone 2: Lost in New York (MD): рядки тайлів (4-бітні команди: повтори, зсуви, копії
                   попередніх рядків, «перенести наперед» для нових пікселів) — 102 блоки (фони, заставки, панель),
                   і набори кадрів спрайтів (байт-команди зі словником слів) — 35 наборів (Кевін, вороги); блоки
                   можна переносити (адреса в списку ресурсів переписується сама). Рядки тайлів — того самого
                   розміру; набори кадрів після перепакування трохи більші за оригінал (гра ділить дані між
                   кадрами), тож їх зазвичай доведеться переносити — Rozpack за потреби збільшить ROM
                   Ristar (MD): Kosinski з байтами-описувачами — 219 блоків (заставки, рівні, вороги, карти); блок можна
                   переносити (Rozpack перепише 32-бітні вказівники); Nemesis цієї гри Rozpack знаходив і раніше
  digital_eclipse.py Digital Eclipse: RNC ProPack 2 із заголовком і без (Alice in Wonderland, Mortal Kombat 4, Ghosts'n Goblins, GBC)
                   Rayman Advance (GBA): картинки PCX (24 повноекранні зображення меню й заставок) — показуються як
                   тайли 8bpp; блоки можна переносити
  gta2.py          Grand Theft Auto 2 (GBC)
  harry_potter.py  Harry Potter 1/2, Heroes of Might and Magic I–II (GBC)
  gamefreak.py     Pokémon Gen 1 і Gen 2
  hal.py           HAL Laboratory (Kirby's Dream Land 1/2, Kirby's Pinball Land, Ghostbusters II, Adventures of Lolo — GB; Kirby Super Star SNES; EarthBound SNES)
                   Kirby's Dream Land 3 (SNES, SA-1): той самий формат HAL, адреси з таблиць і з коду
                   Alcahest (SNES): той самий формат HAL — 504 блоки (тайли, спрайти, заставки, карти); адреси
                   блоків і в записах рівнів, тож лише заміна на місці (пакувальник стискає не гірше за оригінал)
  camelot.py       Golden Sun 1 і 2 (GBA): файли, архіви спрайтів і стиснені шматки у файлах-контейнерах
                   (карти, заставка; лише заміна на місці); обидві частини — кадри спрайтів героїв і NPC
                   (8 біт на піксель: дивитися в режимі GBA 8bpp, ширина = ширина спрайта / 8 тайлів; кольори 0…223;
                   кадр переноситься — Rozpack перепише вказівник; на місці — лише якщо інші кадри не беруть із нього повтори);
                   Mario Tennis і Mario Golf (GBC, LZSS: тайли й карти; лише заміна на місці);
                   Mario Tennis: Power Tour (GBA) — той самий LZ, що в Golden Sun (726 блоків; можна переносити)
                   Shining Force II (MD): стиснення basic — графіка (переносити можна лише у вільне місце в межах 2 МБ:
                   вище — пам'ять збережень)
  clockwork.py     Clockwork Tortoise LZ (The Adventures of Batman & Robin, MD)
  arcsys.py        Arc System Works, тайли (Battletoads, MD)
  ancient.py       Ancient LZ, байтовий і бітовий (Beyond Oasis, MD); байтовий — Streets of Rage 2 (MD)
  alexandria.py    Alexandria LZ (Demolition Man, MD); RLE графіки рівнів Demolition Man (SNES)
  adrenalin.py     Adrenalin LZSS (Doom Troopers, MD); Doom Troopers (SNES): LZSS з байтом прапорців
                   (173 блоки; лише заміна на місці)
  taito.py         Taito LZ (The Flintstones, MD), LZ The Treasure of Sierra Madrock (SNES),
                   The Flintstones: King Rock Treasure Island (GB: тайли з XOR-різницею площин),
                   Chase H.Q. II (MD: тайли «нулі + XOR рядків»; більшість можна переносити),
                   Cadash (MD: LZSS, 115 блоків — тайли рівнів, кімнат і меню; можна переносити,
                   довжину потоку Rozpack оновлює сам)
  eurocom.py       Virgin LZ (The Jungle Book, RoboCop versus The Terminator, MD);
                   Eurocom LZ з кінця (Atlantis: The Lost Empire, GBC: тайли рівнів — лише заміна на місці);
                   Harry Potter and the Chamber of Secrets (GBA): ресурси «EDL» (DEFLATE-подібне стиснення:
                   екрани, фони, меню — 231) і ресурси LZ77 без вказівника (тайли рівнів, кадри спрайтів —
                   5251); ресурси з вказівником (356) можна переносити, решту — лише на місці
  codemasters.py   Codemasters: стиснення Imploder «IMP!» (Micro Machines 2: Turbo Tournament, MD) — 321 блок
                   графіки, шрифтів і карт; блоки можна переносити (на парну адресу)
                   Fantastic Dizzy (MD): власний контекстний кодек тайлів — 28 потоків (тайли всіх кімнат,
                   предметів, заставок); лише на місці (пакувальник стискає трохи краще за оригінальний)
  teenyweeny.py    Teeny Weeny Games: стиснення «FRZ1» (Wolverine: Adamantium Rage, MD) — 190 блоків графіки;
                   блоки з таблиць і записів скриптів можна переносити, решту (21) — лише на місці;
                   стискач слабший за оригінальний, тож змінений блок зазвичай доведеться переносити
  piko.py          Piko Interactive: LZSS Duke Nukem 3D (Mega Drive, 2015) — заставки, меню, рамка екрана,
                   картинки епізодів (17 блоків); блоки 'pkls' можна переносити, 'pkla' — лише на місці
  psygnosis.py     Psygnosis: файли XPK зі стисненням NUKE (Flink, Mega Drive): тайли рівнів, титул, шрифти
                   й інші дані (403 файли); файли з прямими вказівниками можна переносити, решту — лише на місці
  tiertex.py       Tiertex: код Хаффмана Indiana Jones and the Last Crusade (Mega Drive) — тайли рівнів, титул,
                   таблиця рекордів (12 блоків, можна переносити)
  hiddenfloor.py   Hidden Floor: архіви ресурсів Back to Stone (GBA) — власний LZ (2293 стиснені ресурси:
                   заставки, титул, портрети, тайли рівнів, спрайти); усі можна переносити (Rozpack перепише
                   зміщення в таблиці архіву; нестиснені ресурси прямо перед ресурсом їдуть разом із ним);
                   стискач трохи слабший за оригінальний, тож змінений ресурс часто доведеться переносити
  webfoot.py       Webfoot Technologies: Dragon Ball Z — The Legacy of Goku (GBA) — ланцюжки BIOS-стиснень
                   (Хаффман → LZ77 → RLE → дельта-фільтр; 184 ресурси: логотипи, титул, тайли, спрайти),
                   можна переносити (Rozpack перепише вказівники в записах ресурсів); відеозаставки — ні
  conspiracy.py    Conspiracy Entertainment: Gadget Racers (GBA) — шари BIOS-стиснень із заголовком даних
                   (Хаффман → LZ77 або RLE; 2558 ресурсів: заставки, меню, траси, машини); можна переносити
  humansoft.py     Humansoft: Lara Croft Tomb Raider: Legend (GBA) — LZ із власними префіксними кодами в кожному
                   ресурсі (600: заставки, комікс-ролики, меню, фони й тайли рівнів, спрайти); можна переносити;
                   стискач повільний (до кількох секунд на великий ресурс), зате часто коротший за оригінал
  gamearts.py      Game Arts / Media Rings: Lunar Legend (GBA) — Хаффман BIOS поверх LZ77 BIOS (185 ресурсів:
                   сцени, фони, портрети); можна переносити
  massmedia.py     Mass Media: Pac-Man Collection (GBA) — архів BOLT із байтовим LZ (122 стиснені файли:
                   титул, меню, графіка ігор); розмір розпакованих даних міняти не можна
                   (він записаний в архіві); можна переносити (Rozpack перепише зсув у записі файлу)
  probe.py         Probe, архіви спрайтів (Mortal Kombat II, MD), Probe LZ (Alien 3, SNES),
                   пакувальник «FIRE» (Alien 3, MD: тайли й карти з описів рівнів і коду; The Simpsons: Bart vs. the
                   Space Mutants, MD — 8 блоків графіки рівнів, лише на місці)
                   LZSS Окумури The Terminator (MD): 24 блоки (тайли й карти рівнів, заставки) з таблиці рівнів і коду —
                   можна переносити, Rozpack перепише адресу й довжину
                   LZ з гамма-кодами Stargate (SNES): 177 блоків; гра читає їх ланцюжком, тож заміна лише на
                   місці й рівно тієї ж довжини (Rozpack підганяє стиснення); розмір даних лишається
  sculptured.py    Sculptured Software: RLC і Eclipse (Doom, SNES / Super FX); Eclipse у Mortal Kombat II,
                   Mortal Kombat 3 і Ultimate Mortal Kombat 3 (SNES); LZ Mortal Kombat і Super Star Wars:
                   The Empire Strikes Back (SNES);
                   WWF WrestleMania: The Arcade Game (SNES): Eclipse за форматом і тайли спрайтів з масками (лише на місці)
                   The Punisher (MD): LZSS — графіка рівнів і персонажів (можна переносити; захист гри — суми ROM — оновлюється сам)
  sensible.py      Sensible Software: Cannon Fodder (SNES) — 6 стиснених наборів тайлів місцевості (бітовий LZ;
                   у ромі вони лежать пікселями по 4 біти, Rozpack показує їх як тайли SNES 4bpp). Кількість тайлів
                   лишається; блок можна переносити на парну адресу
  titus.py         Titus: стиснення DIET у Prince of Persia 2 (SNES) — 174 блоки тайлів і спрайтів; розмір лишається;
                   блоки з адресою в коді (26) можна переносити в межах 32-КБ банку, решту — лише на місці
  twon.py          2n Productions: бітовий LZ (007: The World Is Not Enough, GBC); той самий LZ і RLE карт
                   рівнів у Bionic Commando: Elite Forces (GBC); той самий LZ в Asterix: Search for Dogmatix
                   (GBC: тайли, карти екранів — лише заміна на місці); копії розпаковувача в банках заставок
                   (заставки Pooh and Tigger's Hunny Safari і два екрани Crystalis, GBC — лише на місці)
  warthog.py       Warthog: словник рядків 1–4 байти + коди в 1–4 ніббли (Tom and Jerry in Mouse Attacks!, GBC:
                   повноекранні картинки — лише заміна на місці)
  nosferatu.py     Nosferatu (SNES): LZ графіки (тайли, спрайти, фони) і RLE слів (карти)
  nova.py          NOVA: стиснення тайлів (режими нулі / як є / маска / маска + XOR рядків) Battle City (GB);
                   лише заміна на місці
  baby_felix.py    бітовий LZ «ZY» (Baby Felix: Halloween, GBC: тайли й карти — лише заміна на місці)
  taz_mania.py     зворотний RLE/LZ (Taz-Mania, GB: тайли й карти рівнів — лише заміна на місці)
  brainware.py     Recreational Brainware: коди змінної довжини для пікселів (Taz-Mania, X-Men 2, Spider-Man vs
                   The Kingpin, Chakan, MD): ресурси спрайтів, ресурси кадрів $13 і блоки тайлів;
                   ресурси спрайтів $19 (Taz in Escape from Mars — 24, X-Men 2 — 43; можна переносити)
  nextech.py       Nextech: LZSS Окумури (кільце із заповненням, як у Magical Pop'n) в архівах Crusader of Centy
                   (Mega Drive) — 492 блоки (тайли місць, персонажі, меню); блок можна переносити (Rozpack перепише
                   зсув в архіві чи адресу в коді), але лише в межах ROM до $200000 (далі SRAM збережень)
  natsume.py       Natsume LZSS (Action Man: Search for Base X, Croc 2, GBC; у Croc 2 — лише заміна на місці); повтори з 7 відстаней (Ninja Gaiden Shadow, GB)
                   LZSS із 16-бітними прапорцями (The Ninja Warriors, SNES); той самий формат у Wild Guns (SNES) —
                   167 блоків (персонажі, рівні, заставки, меню); блоки з адресою в таблицях чи коді (94) можна переносити
                   в межах банку 32 КБ, решту — лише заміна на місці; ще 77 блоків RLE слів (карти, частина графіки);
                   Gundam W Endless Duel (SNES) — 146 блоків LZSS + 23 блоки RLE слів (бійці, фони, заставки, меню),
                   переносити можна в межах банку 32 КБ і лише в перших 2 МБ рому
                   Mighty Morphin Power Rangers: The Movie (SNES): той самий LZSS, що й у Wild Guns — 167 блоків (заставки,
                   тайли рівнів, спрайти); адреси й у записах по 8 байтів (банк, адреса, куди у VRAM); блоки з адресою
                   можна переносити в межах 32-КБ банку, решту (ланцюжки без адреси) — лише на місці
  tose.py          Tose LZ (Dragon Warrior I & II, Dragon Warrior III, Dragon Warrior Monsters 1–2, GBC)
  griptonite.py    Griptonite Games (GBA) (раніше ще й harry_potter_gba.py — старий файл видаліть):
                   The Lord of the Rings: The Two Towers — стиснення Pucrunch (фони, екрани, портрети, 1091 блок;
                   блоки з вказівником (864) можна переносити, решта — лише заміна на місці) і набори
                   кадрів спрайтів (персонажі, вороги; 2066 наборів, 20 тис. кадрів, власний байтовий LZ/RLE;
                   можна переносити);
                   Harry Potter and the Prisoner of Azkaban — власні бітовий і байтовий LZ ресурсів (кадри
                   спрайтів, зображення — можна переносити) і фонів (лише на місці);
                   The Lord of the Rings: The Return of the King — те саме плюс набори кадрів персонажів
                   (3766 наборів, байтовий LZ/RLE і RLE BIOS; можна переносити);
                   The Lord of the Rings: The Third Age і LEGO Star Wars — ті самі LZ (14,5 і 16 тис. блоків);
                   The Third Age (і Prisoner of Azkaban) — ще набори тайлів з кодами Хаффмана (тайли полів
                   бою: 32 набори, 5 МБ; у Prisoner of Azkaban — 50; у LEGO Star Wars — 28 наборів тайлів
                   рівнів, 4 МБ, де кінець тайла буває спільним із початком наступного). ROM з EEPROM не росте
                   понад 16 МБ;
                   007: Everything or Nothing — ті самі LZ плюс кадри спрайтів (Бонд, вороги; 940 ланцюжків,
                   5807 кадрів, байтовий LZ/RLE): кожен кадр перепаковується у своє місце, лише заміна на місці
  torus.py         Torus Games: бітовий LZ (Duke Nukem, Spider-Man 2: The Sinister Six, The Lion King: Simba's Mighty Adventure, GBC)
                   GBA (раніше doom2_gba.py — старий файл видаліть): Doom II — ZW (LZW як у GIF — повноекранні
                   картинки, 42) і ZB (LZ з гамма-кодами — палітри, шрифти, дрібна графіка меню, 23);
                   Jackie Chan Adventures: Legend of the Dark Hand — «LZW.» (той самий LZW: фони, спрайти, екрани, 314);
                   Duke Nukem Advance — ті самі ZW і ZB (заставки, логотипи, меню, HUD, спрайти — 24 + 106);
                   лише заміна на місці
  hudson.py        Hudson Soft: LZ з кільцем 256 байт (Pokémon Trading Card Game і Pokémon Card GB2, GBC): карти тайлів,
                   прохідність карт, рамки й палітри SGB; Felix the Cat, Bomberman GB 3 і Wario Blast (GB): тайли з масками
                   рядків (Wario Blast: 63 блоки; блоки зі списків у банку $0B переносяться лише в межах цього банку);
                   Super Bomberman 5 (SNES): повтори з кільця 256 байт (графіка й карти із записів);
                   Super Bomberman 3 (SNES): той самий формат — графіка із записів (можна переносити) і карти екранів
                   (ланцюжки шматків; переносити можна лише в межах їхнього банку 64 КБ);
                   LZSS з кільцем 4 КБ Super Adventure Island II (SNES);
                   Super Bomberman (SNES): тайли групами по 8 байтів з масками повторів;
                   Bonk's Adventure (GB): RLE площин тайлів (32 набори; можна переносити — Rozpack перепише
                   банк і адресу в таблиці наборів);
                   Bonk's Revenge (GB): тайли з масками рядків зі списків завантаження (39 блоків; можна переносити)
                   DoReMi Fantasy (SNES): LZSS з кільцем 256 байт — 268 блоків тайлів; розмір лишається; блоки з
                   адресою в коді чи таблицях (228) можна переносити
                   An American Tail: Fievel Goes West (SNES): RLE тайлів по площинах (55 блоків, 4bpp і 2bpp);
                   можна переносити — Rozpack перепише адресу в таблиці рівнів і в коді гри
                   Super Adventure Island (SNES): тайли групами з масками, як у Super Bomberman — 302 блоки (блоки по 1 КБ
                   зі списків і блоки тайлсетів з описів рівнів); можна переносити в межах банку 32 КБ
                   Mega Bomberman (MD): 172 ресурси з таблиць гри — LZSS бітовим потоком із кільцем 256 байт і групи
                   по 16 байтів з масками повторів (тайли, карти тайлів); розмір — рівно як записано в таблиці; блок
                   можна переносити (адреса в таблиці переписується, старе місце заповнюється $FF). Ресурси, які гра
                   читає як є (палітри, блоки 2×2) або які ділять дані з іншими, не показуються
  prince_of_persia.py  Prince of Persia (GB і GBC): тайли й спрайти (повтор рядків), розкладки рівнів (RLE)
                   Prince of Persia (SNES): кадри спрайтів (маски рядків) і тайли рівнів (команди тайлів)
  vicarious.py     Vicarious Visions (раніше ще spiderman_gba.py і crash_gba.py — старі файли видаліть):
                   GBC — LZ/RLE з байтом-маркером (Spider-Man, SpongeBob: Legend of the Lost Spatula);
                   GBA — Spider-Man (2002) і Mysterio's Menace: LZ77 із нестисненим заголовком (карти рівнів
                   і картинки 240×160 з палітрою, блок можна переносити); Crash Bandicoot: The Huge Adventure,
                   2: N-Tranced, Purple: повноекранні зображення (палітра + LZ77) і LZ77 із розміром, не кратним 32;
                   Crash Nitro Kart і Ultimate Spider-Man: анімації FLC у LZ77 (заставки, меню, фони — 55 і 115
                   блоків; можна переносити)
  factor5.py       Factor 5: LZ з копіями від початку виводу (Contra: The Alien Wars, Animaniacs, GB);
                   Super Turrican 2 (SNES): LZ «PH» і LZ з розміром (лише на місці, рівно тієї ж довжини)
                   Super Turrican (SNES): LZ «PH» — 105 блоків (графіка рівнів, спрайти, заставки, а також код і дані),
                   теж лише на місці й рівно тієї ж довжини
                   Mega Turrican (MD): LZ «PH» — 21 блок графіки (заставки, рівні), блоки можна переносити
                   (на парну адресу)
  banpresto.py     Banpresto (SNES): The Great Battle IV — LZSS з кільцем 2 КБ (90 блоків графіки: заставки, рівні,
                   спрайти); тайловий кодек із масками й XOR-різницями (355 блоків: рівні, вороги, герої, частина —
                   карти рівнів); адреси блоків — у сценаріях гри, тож лише заміна на місці
  beam.py          Beam Software: бітовий LZ Shadowrun (SNES): тайли, шрифт, карти; кадри спрайтів по 128 байтів (лише на місці);
                   True Lies (MD): банки кадрів спрайтів (RLE, кадри по 128 байтів), банк можна переносити
                   MechWarrior 3050 (SNES): LZSS трьох різновидів — 91 блок (тайли, заставки, екрани), лише на місці
                   Radical Rex (SNES): той самий LZ, що в Shadowrun — 56 блоків з адресою в коді чи таблицях; переносити
                   можна лише в межах першого мегабайта ROM
                   WildC.A.T.S (SNES): той самий LZ — 150 блоків (заставки, тайли рівнів, спрайти, портрети) з адресою
                   в таблицях і сценаріях; блоки можна переносити (ROM майже заповнений — вільно лише ~6 КБ)
  blackpearl.py    Black Pearl Software: LZ ресурсів The Mask (SNES), з перестановками бітів для тайлів
  graymatter.py    Gray Matter: LZSS B.O.B. (SNES) — 136 блоків (тайли рівнів, спрайти, заставки, палітри, карти);
                   блок можна переносити в межах 32-КБ банку (Rozpack перепише адресу й кінець блоку в таблицях гри);
                   даних не може стати більше, ніж було
  gremlin.py       Gremlin Graphics: LZ з кільцем 2 КБ у Top Gear (SNES) — 19 блоків (шрифт, фото меню й заставок,
                   картинки Mode 7, табло); блок можна переносити в межах 32-КБ банку (Rozpack перепише адреси в
                   коді); один блок закінчується іншим (спільні тайли) — його можна лише перенести
                   Top Gear 2 (SNES): байт-коди з повторами й арифметичними серіями — 171 блок (заставки, табло,
                   фони трас, машини, меню); лише на місці
  imagineering.py  Imagineering: RLE-команди у двох площинах графіки Ren & Stimpy Show: Buckeroo$ (SNES) — 108 блоків
                   (рівні, спрайти, заставки, шрифти); 84 блоки можна переносити в межах 32-КБ банку (Rozpack
                   перепише 3-байтові вказівники); решта — лише на місці; даних не може стати більше, ніж було
  rsp.py           RSP Inc.: код Гаффмана графіки Tom and Jerry (SNES) — 136 блоків (персонажі, рівні, заставки);
                   блоки можна переносити на парну адресу (Rozpack перепише вказівники в таблицях гри); розмір
                   розпакованих даних лишається; нові дані можуть містити лише байти, що є в дереві Гаффмана гри
  winkysoft.py     Winkysoft: LZ графіки Ghost Chaser Densei (SNES) — 69 блоків (фони, персонажі, екрани); адреси
                   в сценаріях гри, тож лише заміна на місці; розмір розпакованих даних лишається
  radical.py       Radical Entertainment (SNES): Mario Is Missing! — LZSS з кільцем 4 КБ, 183 блоки графіки (рівні,
                   спрайти, заставки, шрифти); частина блоків зберігає пікселі по 4 біти підряд (вигляд «Mega Drive
                   4bpp»); адреси блоків — у різних структурах гри, тож лише заміна на місці
                   The Terminator (SNES) — простий LZ, 40 блоків (заставки, меню, екрани, тайли й карти першого рівня);
                   лише заміна на місці
  realtime.py      Realtime Associates: LZ графіки й карт AAAHH!!! Real Monsters (SNES, 207 блоків), Beavis and Butt-Head
                   (SNES, 377) і Captain America and the Avengers (SNES, 218); тайли (у ромі — пікселі по 4 біти),
                   палітри й карти показано вже готовими; блоки можна переносити в межах банку (Rozpack перепише
                   вказівники в таблицях гри); у Beavis і Captain America розмір розпакованих даних міняти не можна
                   Mega Drive: LZ графіки, карт і описів рівнів (195 блоків), вказівники в таблиці рівнів —
                   блоки можна переносити (на парну адресу)
  polestar.py      Polestar: LZSS Magical Pop'n (SNES) — 691 блок (тайли, карти); розмір лишається; блоки з адресою
                   в таблицях гри (665) можна переносити в межах 32-КБ банку
  iguana.py        Iguana Entertainment (SNES): Aero the Acro-Bat 2 — зворотний бітовий LZ (235 блоків: тайли рівнів,
                   заставки, карти); лише заміна на місці (довжина блоку зберігається)
                   Aero the Acro-Bat (SNES): той самий формат — 268 блоків (тайли рівнів, спрайти, заставки, карти);
                   теж лише заміна на місці
                   Side Pocket (SNES): той самий формат — 108 блоків (заставки, меню, стіл, шрифти, карти);
                   теж лише заміна на місці
                   Zero the Kamikaze Squirrel (SNES): формат Aero 2 — 150 блоків (рівні, спрайти, заставки,
                   шрифти, карти); теж лише заміна на місці
  quintet.py       Quintet: LZ з кільцем 256 байт (ActRaiser 2, SNES); блоки з адресою в коді можна переносити, решту — лише на місце
                   Illusion of Gaia (SNES): той самий формат — 514 блоків (тайли, карти); адреси в скриптах — лише на місце
                   Terranigma (SNES): свій LZ (кільце 8 КБ) — 1030 блоків (тайли, спрайти, шрифти, карти); лише заміна на місці
                   ActRaiser (SNES): той самий формат — 183 блоки (зокрема графіка босів, яку згадують лише скрипти
                   рівнів); відкинуто хибні «блоки» із заповнювача $FF, які псували гру при вставці
  jorudan.py       Jorudan: LZSS графіки Alien vs. Predator (SNES), ресурси з таблиць банків — лише на місце оригіналу
  almanic.py       Almanic: LZSS графіки E.V.O.: Search for Eden (SNES) з таблиці ресурсів; блок можна перенести у вільне місце
                   (у межах одного 32-КБ банку), Rozpack перепише банк і адресу в таблиці
  ballistic.py     Double Dragon (Mega Drive, Ballistic): PackBits по стовпцях — 18 блоків (фони рівнів, спрайти);
                   блоки за 32-бітними вказівниками можна переносити, розмір даних лишається тим самим
  sdd1.py          Чип S-DD1 (раніше triace.py — старий файл видаліть): Star Ocean (SNES): спрайти, тайлсети, анімації тайлів
                   і Street Fighter Alpha 2 (SNES): графіка персонажів (записи DMA) і потоки з коду
  blizzard.py      Blizzard Entertainment: LZSS ресурсів Blackthorne, The Lost Vikings, Lost Vikings II, RoboCop vs The Terminator,
                   Pitfall: The Mayan Adventure, The Death and Return of Superman (SNES, 237 блоків; можна переносити);
                   The Death and Return of Superman (Mega Drive): RLE кадрів анімації героїв (288 кадрів, показано
                   лише тайли; можна переносити)
  bluesky.py       BlueSky Software: LZSS із RLE Desert Demolition (Mega Drive): графіка й карти зі скриптів і списків
                   Ren & Stimpy: Stimpy's Invention (Mega Drive): графіка з таблиць вказівників
                   Ariel – The Little Mermaid (Mega Drive): класичний LZSS (48 блоків: графіка, карти екранів і рівнів),
                   блоки можна переносити; розмір карти екрана лишається
                   Shadowrun (Mega Drive): той самий LZSS, що в Desert Demolition — 56 блоків (меню, шрифт, рамки,
                   портрети); переносити можна лише нижче пам'яті збережень ($200000)
  arcadezone.py    Arcade Zone: LZ з окремими потоками літер і бітів (Legend, SNES);
                   Iron Commando (SNES): такий самий LZ з короткими відстанями і банки спрайтів (128 шматків
                   по 4 тайли, пословне стиснення); блоки можна переносити в межах 32-КБ банку
  appaloosa.py     Appaloosa Interactive: LZSS тайлів і карти екранів (PackBits) The Lost World: Jurassic Park (Mega Drive);
                   Ecco the Dolphin (MD): той самий LZSS з нульовим кільцем і лічильником байтів (набори тайлів рівнів)
  sunsoft.py       Sunsoft: LZ із читанням потоку від кінця (The Pirates of Dark Water, Mega Drive);
                   RLE з байтом прапорців (Batman, Trip World, GB); тайли з масками (Batman, Mega Drive:
                   графіка рівнів і персонажів, можна переносити);
                   RLE серій із прапорцями (Blaster Master: Enemy Below, GBC: тайли й карти — лише на місці)
                   The Pirates of Dark Water (SNES): LZSS — 63 блоки тайлів; розмір лишається; блоки можна
                   переносити в межах 32-КБ банку
                   Batman: Revenge of the Joker (Mega Drive): LZSS з бітовим потоком — 110 блоків графіки,
                   блоки можна переносити (на парну адресу)
                   Batman: Revenge of the Joker (SNES, прототип): простий LZ — 34 блоки (заставки, спрайти, тайли рівнів);
                   блоки можна переносити в межах 32-КБ банку; даних не може стати більше, ніж було
                   Batman (SNES, прототип): тайловий кодек — 11 ресурсів графіки (тайли 2bpp: фони рівнів, заставки),
                   решта графіки не стиснена; блок можна переносити куди завгодно (зсув і розмір у таблиці ресурсів
                   оновлюються); даних не може стати більше, ніж було
  funcom.py        Funcom: стиснення BHC3 (Pocahontas, Mega Drive): ресурси IFF з тайлами й картами
  atod.py          Atod: кадри спрайтів Bugs Bunny in Double Trouble (MD) — потік слів для розпаковувача з
                   таблиці шматків коду; кадр за таблицею зсувів, блок можна переносити
  operahouse.py    ISCO / Opera House: LZ з кільцем 2 КБ і повторами шаблонів (Captain America and the Avengers,
                   Mega Drive): тайли й карти з таблиць ресурсів; блок можна переносити
  dataeast.py      Data East: LZSS з кільцем 1 КБ (Side Pocket, Mega Drive): тайли з описів екранів і коду;
                   блок можна переносити, розмір даних не змінюється
                   Joe & Mac 2: Lost in the Tropics (SNES): LZ з відстанню до 4 КБ (93 блоки: заставки, рівні, спрайти)
                   з викликів у коді й таблиці рівнів; блок можна переносити в межах одного банку 32 КБ,
                   розмір даних не змінюється
  hitech.py        Hi Tech Expressions: LZ з гамма-кодами (Tom and Jerry: Frantic Antics, Mega Drive);
                   Blades of Vengeance (MD): ще й тайли шарів групами по 8 (256 байтів) за таблицею, блок можна переносити
  softcreations.py Software Creations: таблиця ресурсів Maximum Carnage (Mega Drive і SNES), Separation Anxiety (SNES, 125 блоків),
                   Double Dragon 3: The Rosetta Stone, Beauty and the Beast: Roar of the Beast (128 блоків)
                   і Blaster Master 2 (Mega Drive; дві таблиці — загальна й рівнів, 121 блок): три види RLE,
                   кодек блоків тайлів по 16 байтів (кодер шукає латки серед усіх попередніх блоків і дає
                   розмір як в оригіналі чи менший; транспонування — лише в іграх, що його вживають, як Double
                   Dragon 3), кодек карт; LZ тайлів кімнат The Simpsons: Night of the Living Treehouse of Horror (GBC)
  chuanpu.py       ChuanPu Technology: тайлсети з масками повторів Brave Battle Saga — Legend of the Magic Warrior
                   (Mega Drive) — 20 тайлсетів місць; блок можна переносити (Rozpack перепише вказівники), але
                   лише нижче $200000 — далі картридж відображає SRAM збережень
  core_design.py   Core Design: RNC ProPack 2 без заголовка (Tomb Raider, Tomb Raider: Curse of the Sword, GBC):
                   тайли, карти, повноекранні картинки; лише заміна на місці
  ocean.py         Ocean: LZW The Addams Family (GB): тайли, карти; лише заміна на місці
                   Hook (GB): Хаффман зі спільним деревом — заставки, карта, рівні (11 блоків); можна переносити
                   (Rozpack перепише адресу й банк у коді), розмір даних задає код гри
                   Jurassic Park (SNES): LZ бітовим потоком (16-бітні слова; графіка поза RNC); блоки з адресою в коді можна переносити
                   The Addams Family (MD): 21 тайлсет у RNC з тайлами Amiga (площини) — Rozpack показує їх уже як тайли MD
                   і при вставці перетворює назад; можна переносити (адреса — у коді й таблиці рівнів)
                   The Addams Family (SNES): той самий LZ, що й у Jurassic Park (слова старшим байтом уперед) — 229 блоків
                   (тайли рівнів, спрайти, заставки, карти); лише заміна на місці
                   The Addams Family: Pugsley's Scavenger Hunt (SNES): RNC — 186 блоків з таблиць рівнів (тайли рівнів,
                   спрайти, карти; ще 64 блоки з адресою в коді знаходить саме ядро). Блоки можна переносити (Rozpack
                   перепише банк і адресу в таблиці); блок, що йде за описом рівня, переноситься разом з описом;
                   даних не може стати більше, ніж було
                   Road Rash (GB): RLE — графіка гонки (мотоцикли, панель); блок можна переносити (Rozpack перепише
                   адресу й банк у коді); решта графіки гри нестиснута
  heartbeat.py     Heartbeat LZSS (Dragon Quest III і Dragon Quest VI, SNES): карти міст, підземель і світу,
                   розкладки вікон і екранів (тайли в цих іграх не стиснені); адреси з таблиць гри
  pocketstudios.py Pocket Studios: Alone in the Dark: The New Nightmare (GBC): бітовий LZ (заставки, вікна)
                   і словниковий формат (фони кімнат, портрети); лише заміна на місці
  climax.py        Climax LZSS: Landstalker (MD) — тайлсети, графіка інтерфейсу й стиснені кадри спрайтів;
                   блоки з 32-бітним вказівником можна переносити (лише в межах 2 МБ: вище — пам'ять збережень),
                   решту — лише на місці
                   Shining Force (MD): стиснені картинки — портрети, бойові сцени, титул, вікна, карти (522 блоки);
                   розмір картинки в тайлах лишається; з 32-бітним вказівником можна переносити (у межах 2 МБ)
  microprose.py    MicroProse: Pirates! Gold (MD) — ресурси гри: тайли (Kosinski) і стиснені карти тайлів;
                   ресурс вставляється цілком (решта його частин копіюється), можна переносити — Rozpack перепише вказівник
  illusions.py     Illusions Gaming: бітовий LZSS Scooby-Doo Mystery (MD) — фони, персонажі, заставки;
                   блоки з вказівником можна переносити, кімнати з архівів — лише на місці (не довше старого)
  argonaut.py      Argonaut Games (SNES): Scooby-Doo Mystery — LZ з 9-бітними кодами, 445 блоків (тайли рівнів, персонажі,
                   заставки, карти); адреси блоків записані в коді гри по-різному, тож лише заміна на місці;
                   розмір розпакованих даних лишається тим самим;
                   Star Fox (SNES, Super FX) — LZ, що читається з кінця потоку (розпаковує Super FX): 72 блоки
                   (заставки, портрети, шрифти, екран керування та ін.); можна переносити — адреси кінця потоку
                   в коді переписуються самі; потік не може перетинати межу банку 32 КБ;
                   Star Fox 2 (SNES) — той самий формат: 67 блоків (карта Лайлат, вибір пілотів, портрети, панелі,
                   шрифти, заставки); теж можна переносити
  lankhor.py       Lankhor: Formula One (Mega Drive) — 13 картинок (заставка з пілотом, екрани трас, подіум,
                   шрифти, аркуші спрайтів): прямокутники з серій пікселів у 18 порядках обходу; блок = уся
                   картинка тайлами 320 px завширшки; можна переносити; пікселі поза прямокутниками картинки
                   змінювати не можна (гра їх не малює)
  pipedream.py     Pipe Dream Interactive: RLE Galaga: Destination Earth (GBC) — заставки, екрани, тайли й карти
                   кольорів; блоки можна переносити (Rozpack перепише адресу й банк у коді), крім одного — лише на місці
  victor.py        Victor Interactive: LZSS Harvest Moon GB (GBC — 212 блоків, оригінал для GB — 93) і Harvest Moon 3 GBC (352) — заставки, меню,
                   шрифти, будинки, ферма, село; блоки можна переносити в банки 1 і далі (Rozpack перепише адресу й банк у коді,
                   таблицях і сценаріях і поставить номер у перший байт нового банку); блоки, чия адреса трапляється
                   ще деінде в ROM (7 у HM GB, 32 у HM3), — лише на місці; у картриджах MBC1 — у межах 512 КБ
                   Harvest Moon (SNES, Pack-In-Video): LZSS — 148 блоків (тайли полів і будинків, спрайти, заставки, карти);
                   блок можна переносити в межах 32-КБ банку (Rozpack перепише адресу в записах сценаріїв);
                   даних не може стати більше, ніж було
  imagination.py   Interactive Imagination: RLE Magi Nation (GBC) — набори тайлів 55 локацій і тайли картинок
                   (титульний екран, заставки); блоки можна переносити (Rozpack перепише трійки адреса-банк у записах),
                   13 блоків, чия адреса трапляється ще деінде в ROM, — лише на місці
  intsys.py        Intelligent Systems: LZ Pokémon Puzzle Challenge (GBC) — заставки, меню, вибір етапу, портрети,
                   поля й фони (302 блоки, тайли і карти); блоки з адресою в коді можна переносити (Rozpack перепише
                   адресу й банк), блоки з таблиць гри — лише на місці
                   Fire Emblem: The Sacred Stones і Fire Emblem (Blazing Sword) (GBA): LZ77 карт (розмір не кратний 32) і аркуші кадрів
                   бойових анімацій (лише заміна на місці) (раніше fire_emblem_gba.py — старий файл видаліть)
  twilight.py      Бітовий LZ (GB): Twilight — Alfred Chicken (заставки, меню, тайли й карти світів, 21 блок);
                   Ocean — Jurassic Park (заставки, титул, тайли рівнів, 62 блоки);
                   блоки з адресою в коді можна переносити (Rozpack перепише адресу й банк; у MBC1 — у межах 512 КБ),
                   блоки з таблиць світів і рівнів — лише на місці
  pacific.py       Pacific Softscape: Generations Lost (MD) — 70 наборів спрайтів (тайли з масками, частина
                   записана задом наперед; лише на місці: незмінні тайли лишаються на своїх місцях, змінені
                   кладуться у вільні проміжки) і 22 фонові картинки (заставки, сувій, сцени; можна переносити)
  rfx.py           RFX Interactive: Lady Sia (GBA) — 521 ресурс, стиснений RAR 2.0 (тайли фонів і меню, шрифти,
                   а також карти та інші дані гри) і 2735 кадрів спрайтів у RLE; блоки можна переносити
                   (вказівники переписуються самі)
  quest.py         Quest: Tactics Ogre — Let Us Cling Together (SFC, Японія Rev 2) — 161 блок LZ (поля боїв,
                   вікна, портрети, заставки) і 308 груп кадрів зі «словником» (спрайти юнітів та ін., ~9800
                   кадрів); усе лише на місці (кожен кадр — на своєму місці)
  takara.py        Takara: бітовий LZ Battle Arena Toshinden (GB) — заставки, рамка Super Game Boy, меню, бійці,
                   арени (95 блоків); лише заміна на місці
                   Samurai Shodown (MD): 129 наборів тайлів (заставки, логотип, табло, фони арен) — маски
                   непорожніх пікселів і площин; набори можна переносити (адреса в трьох байтових таблицях)
                   Samurai Shodown (SNES): LZ — 26 блоків (фони 13 арен, 13 картинок); ROM заповнений (4 МБ),
                   тож лише заміна на місці; бійці в грі не стиснені
  delphine.py      Delphine RLE (Flashback, SNES): набори тайлів у контейнерах (заставки, інтерфейс);
                   лише заміна на місці; Flashback (Mega Drive): ByteKiller — рівні, кімнати, спрайти
                   (лише на місці, не довше старого), шматки фону (можна переносити)
  hotgen.py        HotGen: LZ Star Wars Episode I: Obi-Wan's Adventures (GBC): рівні (карта + тайли),
                   кімнати, графіка з коду; лише заміна на місці
  icom.py          ICOM Simulations (SNES): Daffy Duck: The Marvin Missions — RLE у два проходи (спершу парні байти,
                   потім непарні; повтори байта, пари, нулі, зростання/спадання); 108 блоків із таблиці ресурсів:
                   тайли, спрайти, заставки (і mode 7). Блоки можна переносити; розмір даних — той самий
  jaleco.py        Jaleco: LZSS Brawl Brothers (SNES): графіка й дані з коду та суміжні блоки; лише заміна на місці
                   The Peace Keepers (SNES): той самий LZSS — 281 блок; адреси в списках завантаження й у коді,
                   тож блоки можна переносити в межах банку 64 КБ
  epoch.py         Epoch LZSS (The Amazing Spider-Man: Lethal Foes, SNES: тайли рівнів — лише заміна на місці)
                   Donald Duck no Mahou no Boushi (SNES): бітовий LZ — 243 блоки (тайли, карти, тексти); розмір
                   лишається; блоки з адресою в скриптах, таблицях чи коді можна переносити
  infogrames.py    Infogrames: заміна пар байтів (Asterix, SNES: тайли — лише заміна на місці);
                   RLE з кінця Asterix (GB): тайли й карти рівнів, заставки (57 блоків) — лише заміна на місці;
                   Fantasia (MD): RLE тайлів рівнів і спрайтів (107 блоків; можна переносити)
  ncs.py           NCS / Masaya: LZ і маскові тайли (Cybernator, SNES: тайли — лише заміна на місці, довжина потоку зберігається)
  hagane.py        Hagane: The City of Sorrow (SNES): LZ файлів і тайлів архівів рівнів — лише заміна на місці
  viacom.py        Viacom New Media: RLE з двома проходами (Bugs Bunny: Rabbit Rampage, SNES): графіка з коду й таблиць
                   рівнів; лише заміна на місці
                   Коди Хаффмана за класами (Beavis and Butt-Head, Mega Drive): графіка з коду й сценаріїв;
                   блок можна переносити
  human.py         Human Entertainment: LZ з гамма-кодами (Clock Tower, SNES): ресурси з таблиці гри; лише заміна
                   на місці
  sony.py          Sony Interactive: 2-бітний словник (Spawn, SNES): тайли фонів (по 32 КБ) з таблиці гри;
                   блок можна переносити
  tetris_worlds.py 3d6 Games (GBA): Tetris Worlds — ресурси з 4-байтовим типом перед даними (LZ77, Хаффман, RLE BIOS,
                   ті самі з різницевим фільтром Diff8/Diff16, і власне RLE гри з 16 командами); 71 блок графіки:
                   логотипи, заставки, фони рівнів, рамки. Блоки можна переносити (вказівники стоять на тип ресурсу)
  technos.py       Technos Japan: словник + повтори (Super Double Dragon, SNES): графіка з таблиці ресурсів;
                   лише заміна на місці
                   LZ77 Shin Nekketsu Kouha: Kunio-tachi no Banka (SNES) — 269 блоків; розмір лишається; блоки з
                   вказівником (265) можна переносити в межах 32-КБ банку, але лише в перші 2 МБ ROM
                   Nekketsu Koukou Dodgeball-bu: Soccer Hen MD (MD): набори по 256 тайлів з масками (83 набори —
                   уся графіка гри; можна переносити; набір завжди рівно 256 тайлів)
  wolfteam.py      Wolf Team: LZSS з заголовком 81h/83h (Tales of Phantasia, Star Ocean, SNES): блоки за
                   заголовком; лише заміна на місці
  disney.py        Disney Interactive: бітовий LZ (Gargoyles, Mega Drive): графіка з описів рівнів і коду;
                   блок можна переносити; LZSS бітами (Donald in Maui Mallard, Mega Drive): графіка з описів
                   рівнів, блок можна переносити
  gamerefuge.py    Game Refuge: LZSS з розміром (General Chaos, Mega Drive): графіка за адресами в коді;
                   блок можна переносити
  activision.py    Activision: байт-коди з повторами й арифметичними серіями (Pitfall: The Mayan Adventure,
                   Mega Drive): кадри анімацій з описів об'єктів; лише заміна на місці
                   Той самий кодек у Top Gear 2 (Mega Drive): графіка з коду й описів; переносити можна
                   лише в межах першого 1 МБ (гра перевіряє контрольну суму тільки там)
  westerntech.py   Western Technologies: LZ (Spider-Man: The Animated Series, X-Men, Mega Drive): тайли рівнів
                   і заставок з таблиць і коду; блок можна переносити. Банки спрайтів X-Men (112: герої, вороги,
                   меню) і Spider-Man (157: вороги, меню, панель) — тайли, де нульові байти викинуто за маскою;
                   блок = усі тайли банку, вставка лише на місці, кожен тайл у свій розмір: непрозорих байтів
                   у тайлі може бути не більше, ніж в оригіналі.
                   Spider-Man: The Animated Series (SNES): LZ — 223 блоки (рівні, заставки, титри, спрайти,
                   палітри); блок можна переносити в межах 32-КБ банку, Rozpack перепише 3-байтові адреси
                   в заголовках рівнів і в коді
  namco.py         Namco: тайли з повторами рядків (Splatterhouse 3, Mega Drive): набори по 256 тайлів
                   з таблиці; блок можна переносити
  neverland.py     Neverland: каталог ресурсів (CIMA: The Enemy, GBA) — 30 тайлсетів LZ77 BIOS (будівлі, шахта,
                   лабораторія), на які немає прямих вказівників; блок можна переносити (зсув і розмір у каталозі
                   переписуються самі)
  packice.py       Pack-Ice 2.x (блоки із заголовком «Ice!»): James Bond 007: The Duel (Mega Drive) — 34 блоки
                   (заставки, рівні, спрайти); блок можна переносити (Rozpack перепише 32-бітні вказівники)
  chunsoft.py      Chunsoft: Fuurai no Shiren GB (GB) — набори графіки (персонажі, монстри, предмети,
                   тайли підземель; 181 набір, шматки по 4 тайли). Шматки копіюють байти з попередніх
                   даних ROM, тож вставка перебудовує набір на місці й перекодовує набори, що посилаються
                   на змінені байти (їхній вигляд не змінюється). ROM заповнений ущерть: якщо нова графіка
                   стискається гірше, вільне місце швидко закінчується — Rozpack повідомить «не поміщається»;
                   Dragon Quest I & II (SNES): LZSS — 415 блоків (заставка, замки, міста, вороги, карти),
                   лише заміна на місці;
                   Dragon Quest V (SNES): RLE у два проходи — 164 ресурси (лого, замки, села, кораблі, персонажі;
                   ланцюжки ресурсів від перевірених у грі початків), лише заміна на місці
                   Pokémon Mystery Dungeon: Red Rescue Team (GBA): стиснення AT4PX (929 блоків); ROM має 32 МБ,
                   тож перенесені блоки йдуть у прогалини з FF усередині ROM (раніше pmd_gba.py — старий файл видаліть)

Тека шукається поруч із rozpack.exe (або rozpack.py). Інше місце можна задати змінною
середовища ROZPACK_PLUGINS.

Rozpack читає всі файли *.py з цієї теки (окрім тих, що починаються з «_» або «.»).
Новий або змінений файл завантажується лише після підтвердження: плагін — це програма на Python,
він може робити на комп'ютері все те саме, що й будь-яка інша програма. Беріть плагіни лише з
надійних джерел.

Меню «Плагіни»:
  • «Плагіни…» — список: стан, формати, помилки; плагін можна вимкнути (подвійний клік)
    і перезавантажити всі плагіни без перезапуску програми;
  • «Відкрити теку плагінів»;
  • «Перевірити плагіни на цьому ROM» — для кожного формату до 12 блоків розпаковує,
    стискає знову, записує в копію ROM (з оновленням таблиць гри) і розпаковує ще раз.
    Сам ROM не змінюється.

Помилка в плагіні не зупиняє програму: сканування продовжується з іншими плагінами,
а текст помилки видно у вікні «Плагіни…».


ВИРІВНЮВАННЯ БЛОКІВ НА GBA
=========================

Багато ігор GBA кладуть стиснуті блоки з адрес, кратних 4, а між кінцем потоку LZ77/RLE і наступними
даними лишають 1–3 нульові байти. Ядро Rozpack зараховує ці нулі до блоку (стовпець «стиснено»),
якщо на них не вказує жоден вказівник і з них не починається інший блок. Пакувальник теж вирівнює
результат на 4 байти, тож незмінений перепакований блок тепер поміщається на місце оригіналу
(раніше на 1–3 байти «не поміщався», і програма пропонувала перенесення). Це діє для форматів ядра
lz77 і rle, зокрема для записів 'lz77', які повертають плагіни (з meta = None). Плагіни з власними
форматами рахують вирівнювання самі.


ВКАЗІВНИКИ ВСЕРЕДИНІ ІНШИХ БЛОКІВ (GBA)
======================================

Шукаючи вказівники на блок, Rozpack пропускає збіги, що лежать усередині інших знайдених
стиснених блоків: це байти стисненого потоку, а не вказівники, і переписати їх при перенесенні
означало б зіпсувати сусідній блок. Виняток — «блоки» до 64 байт і ті, усередині яких є ще інші
вказівники на блоки: такий «блок» найімовірніше є випадковим збігом поверх таблиці вказівників.

Новий блок у кінці ROM GBA не ставиться на «круглу» адресу (кратну 64 КБ, напр. 0x08800000):
таке слово часто трапляється в даних, і пошук вказівників на блок давав би хибні збіги.


ЯК НАПИСАТИ ПЛАГІН
==================

Мінімальний плагін (файл plugins/myrle.py):

    from rozpack_api import *          # усе ядро Rozpack

    API = 1                            # версія інтерфейсу плагінів
    NAME = 'Моя гра (RLE)'
    PLATFORMS = ('gb',)                # 'gba', 'nds', 'snes', 'md', 'gb'
    FORMATS = {'myrle': 'RLE (Моя гра)'}   # код формату → назва в програмі (коди мають бути унікальні)

    SIG = bytes.fromhex('2a4f2ab9...')     # шматок коду розпаковувача в ROM

    def detect(rom, platform):
        """Необов'язково: швидко відсіяти чужі ROM (сканування плагіна тоді не запускається)."""
        return SIG in rom[:0x4000]

    def scan_tables(rom, platform):
        """Знайти блоки за таблицями і кодом гри. Повертає список записів."""
        res = []
        ...
        res.append([зсув, розмір_розпакованого, розмір_стисненого, 'myrle', None])
        return res

    def unpack(rom, e):
        """Розпакувати блок e. Повертає (дані, скільки байтів займає стиснене) або None."""
        ...

    def pack(data, kind, meta):
        """Стиснути у формат гри. Якщо не можна — raise ValueError('пояснення для користувача')."""
        ...

Запис блоку — список [зсув, розмір, стиснено, формат, meta]. meta — будь-що потрібне плагіну
(позиції записів у таблицях, розміри, номер у таблиці тощо); якщо meta — словник, його отримує pack().


Функції модуля (усі необов'язкові, окрім unpack і pack)
-------------------------------------------------------
detect(rom, platform) → bool
    Чи варто взагалі шукати формати плагіна в цьому ROM.

scan_tables(rom, platform) → [записи]
    Швидкий пошук за таблицями і кодом гри. Викликається під час відкриття ROM і після кожної вставки.
    Ці записи пріоритетніші за знайдені загальним сканом.

scan_full(rom, platform, opt) → [записи] або None
    Повний (повільний) пошук під час відкриття ROM, напр. перебір усіх зсувів. opt — фільтри
    сканування (max_size, min_size, divisor, pointers…), а також opt['progress'](частка 0…1) і
    opt['cancel']() → True, якщо користувач перезапустив сканування (тоді поверніть None).

unpack(rom, e) → (дані, довжина_стисненого) або None
pack(data, kind, meta) → bytes

probe_block(rom, off, kind, max_size, strict) → (розмір, довжина_стисненого) або None
    Перевірити блок за адресою. Використовується для повторної перевірки блоків після вставки
    (Game Boy, Mega Drive) і для пошуку перебором на Mega Drive (див. нижче).

Mega Drive, пошук перебором зсувів разом із вбудованими Nemesis/Kosinski/Enigma:
    MD_PROBES = ('fmt',)           — формати, які можна вимкнути у фільтрах сканування;
    MD_PROBES_FIRST = ('fmt',)     — перевіряються першими, вимкнути не можна;
    md_probe_on(rom, kind) → bool  — шукати формат у цьому ROM (напр. є розпаковувач у коді);
    md_extra_candidates(rom, cand) → множина додаткових адрес (лише для MD_PROBES_FIRST);
    md_accept(kind, size, clen) → bool — додатковий фільтр знайденого;
    MD_NO_DIVISOR = ('fmt',)       — не застосовувати фільтр «розмір кратний N».

ORDER = число (необов'язково, за замовчуванням 100): порядок плагінів, коли кілька знайшли блок
на тій самій адресі (пізніший перемагає) і в списку форматів.


Поведінка формату в програмі (вставка, таблиці гри, вказівники)
---------------------------------------------------------------
За замовчуванням блок поводиться як звичайний: на Game Boy — лише на місце оригіналу, на інших
платформах — можна перенести, і Rozpack перепише знайдені вказівники. Якщо гра робить інакше,
створіть клас-нащадок Fmt і вкажіть його в BEHAVIORS:

    class MyFmt(Fmt):
        WARN_BIGGER = True           # попереджати, якщо дані більші за оригінал (буфер гри)

        def update_tables(self, app, entry, blob, data_len):
            # після запису: оновити розмір у таблиці гри
            for p in entry[4]['pos']:
                struct.pack_into('<H', app.rom, p, data_len)

    BEHAVIORS = {'myrle': MyFmt}

Властивості класу:
    WARN_BIGGER    попереджати, якщо розпаковані дані більші за оригінал
    MD_LIMIT       Mega Drive: гра без маппера адресує лише 4 МБ ROM
    MD_ODD_NOTE    Mega Drive: зауваження про непарну адресу
    SNES_POINTERS  SNES: показувати кількість вказівників у описі блоку
    SLACK          запас байтів при пошуку вільного місця
    REPROBE_KEEP_OFF  SNES: перевіряти й блок на старому місці вставленого

Методи (усі мають розумну поведінку за замовчуванням; dlg — вікно вставки: dlg.app, dlg.entry,
dlg.meta, dlg.ptrs, dlg.cache, dlg.err, dlg.tail; app — головне вікно: app.rom, app.entries, app.platform):
    is_table(e)                       блок записано в таблиці гри (адреса й розмір оновлюються самі)
    meta_lines(app, e)                рядки опису блоку (app.default_meta_lines(e) — стандартні)
    pointers(app, e)                  власний пошук вказівників на блок
    dialog_pointers(dlg), dialog_init(dlg)        підготовка вікна вставки
    in_place(dlg), in_place_why(dlg), in_place_err(dlg)   лише на місце оригіналу і чому
    rep_text(dlg), initial_target(dlg), end_target(dlg), free_target(dlg), avail(dlg)
    rom_limit(dlg) → (байтів, текст)  скільки ROM адресує гра
    bank_size(dlg)                    блок має лежати в межах банку SNES такого розміру
    blob(dlg, d, comp)                власне стиснення для вставки (залежить від адреси тощо)
    info_first, extra_warnings, target_problem, place_lines, go_check   тексти й перевірки у вікні
    before_apply(dlg, moved), apply(app, …)       повністю власна вставка (напр. перебудова архіву)
    pre_write, post_write, room, update_tables, update_table_entry, repoint, after_refs
                                      етапи запису в ROM: поля таблиць, вказівники, розміри
    reprobe(app, e), reprobe_new(app, …)          SNES: повторна перевірка блоків після вставки

Готові бази в ядрі: MDGameFmt (формати ігор Mega Drive), MDGameBigFmt (те саме + WARN_BIGGER),
BigBufFmt (WARN_BIGGER). Приклади всього цього — у плагінах цієї теки.


Що доступно з ядра (from rozpack_api import *)
----------------------------------------------
Модулі: struct, _re (re), array, bisect, zlib, _heapq, _Counter, _deque, os, sys.
Плагін для rozpack.exe може імпортувати лише модулі, які вже є в exe (стандартна бібліотека,
що її використовує Rozpack); сторонні бібліотеки недоступні.

Корисні функції ядра:
    hx(число), fmt(число)                     шістнадцятковий / з пробілами для текстів
    gb_addr(зсув) → (банк, адреса)            Game Boy
    snes_copier_header(rom), snes_is_hirom(rom), off_to_lorom(…), lorom_to_off(…)   SNES
    find_pointers(rom, off, base), find_pointers_snes(rom, off), find_pointers_md(rom, off)
    free_space_start(rom, need), unique_ptr_target(rom, t)
    snes_repoint_banked(app, target, ptrs, bank_of), reprobe_olds(entry, target, end, fn)
    md_probe(rom, off, kind, …), bios_probe(rom, off)
    compress / decompress (LZ77 BIOS), lz11_*, rle_*, huff_*, lz2_*, lz5_*, rnc_*, kos_*, nem_*, eni_*

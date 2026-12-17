# Rapport générateur d'erreurs

- chiffre_change_niveau (NIVEAU) : train=185, val=31

## Statuts
- train (1617) : CORRECT 1275 (79%), INCOMPLET 145 (9%), ERREUR 197 (12%)
- val (287) : CORRECT 228 (79%), INCOMPLET 27 (9%), ERREUR 32 (11%)

## Rejets
- chiffre_change_niveau : pas de niveau de vol dans le collationnement (1109), Whisper n'a pas reconnu le niveau (134), niveau absent de la clairance (21), niveau qui ne finit pas par 0 (13), plusieurs niveaux dans le collationnement (10)

## Échantillon (20 paires)

**rb-01336_e1** (train)
- ctl: lot five two eight praha radar radar contact climb flight level one six zero | Hello, Lot 528, Praha radar radar contact, Conflict level 160.
- ref: climbing level one six zero lot five two eight -> climbing level one three zero lot five two eight
- wsp: Sliding level 160, load 2528. -> Sliding level 130, load 2528.

**rb-00391_e1** (train)
- ctl: cimber three five two three descend flight level nine zero keep your speed up contact radar one one nine decimal zero good bye | Kimber 3523, distance flight over 90, keep your speed up, contact radar, 1-1-9-0, goodbye.
- ref: keep up good speed down to flight level nine zero to contact radar on one one nine decimal zero cimber three five two three -> keep up good speed down to flight level eight zero to contact radar on one one nine decimal zero cimber three five two three
- wsp: Keep a good speed down to flight level 90 to contact radar on 119.0, camera 3523. -> Keep a good speed down to flight level 80 to contact radar on 119.0, camera 3523.

**rb-00059_e1** (train)
- ctl: csa eight zero three when ready descend flight level two nine zero | CSA 803 when ready to send flight level 290.
- ref: csa eight zero three when ready descend flight level two nine zero leaving now -> csa eight zero three when ready descend flight level two three zero leaving now
- wsp: BSA, 8031980, send file over 290, leaving now. -> BSA, 8031980, send file over 230, leaving now.

**rb-00721_e1** (train)
- ctl: hello swiss four eight seven november radar radar contact climb flight level one six zero | Hello, Swiss 487 November 8 on 8 on contact on flight level 160.
- ref: climb level one six zero swiss four eight seven no -> climb level one zero zero swiss four eight seven no
- wsp: Sound there, 160, 6-4-7. -> Sound there, 100, 6-4-7.

**rb-00337_e1** (train)
- ctl: csa three kilo foxtrot radar radar contact climb flight level eight zero | VIEČES, JESSEI, TRIKILO FOX RAIDARIA, CONTACTUVÁM FLIGHT LEVEL A0
- ref: climb flight level eight zero csa three kilo foxtrot -> climb flight level seven zero csa three kilo foxtrot
- wsp: On flight low 80, CSC, take a look. -> On flight low 70, CSC, take a look.

**rb-01089_e1** (train)
- ctl: hansa nine lima charlie hello radar contact climb to flight level one two zero | KENZER NINE LIMA CHARLIE HELLOW RADIAR CONTACT CLIME TO FLIGHT LEVEL ONE TWO ZERO
- ref: climb level one two zero lufthansa nine lima charlie -> climb level one six zero lufthansa nine lima charlie
- wsp: Climb level 120, Lufthansa 9, Alem Acharya. -> Climb level 160, Lufthansa 9, Alem Acharya.

**rb-01380_e1** (train)
- ctl: austrian seven zero seven papa descend to flight level eight zero and reduce speed two three zero | ASIN 707 Papa, descend to flight level 80 and reduce speed 230.
- ref: descend flight level eight zero and reduce speed two three zero austrian seven zero seven papa -> descend flight level six zero and reduce speed two three zero austrian seven zero seven papa
- wsp: Descent flight level 80 and reduce speed 230. 777. Bye-bye. -> Descent flight level 60 and reduce speed 230. 777. Bye-bye.

**rb-01098_e1** (train)
- ctl: beline seven zero victor praha good morning radar contact climb flight level two four zero | We are in 70, Victor, Praha, good morning, radar contact, cloud 412-240.
- ref: climbing level two four zero beline seven zero victor -> climbing level three four zero beline seven zero victor
- wsp: Climbing level 240B line 70V. -> Climbing level 340B line 70V.

**rb-01544_e1** (val)
- ctl: csa nine one seven praha radar radar k descend flight level one three zero | CECINA NUNE 7 BRAHA RYNA DOBRÝD ARINA
- ref: descending flight level one three zero csa nine one thr -> descending flight level one one zero csa nine one thr
- wsp: Is something flight level 130 or is it saying 113? -> Is something flight level 110 or is it saying 113?

**rb-01042_e1** (train)
- ctl: csa three sierra lima descend to flight level eight zero | CSA 3C Lali Madison to flight level hydro.
- ref: descending flight level eight zero csa three sierra lima -> descending flight level nine zero csa three sierra lima
- wsp: Send flight level 8-0, CSA 3-0. -> Send flight level 9-0, CSA 3-0.

**rb-00474_e1** (train)
- ctl: sky travel one one nine two praha hello radar contact climb to flight level three one zero | Skyterell 1192 Prahelo Reda Contact, Cloud 2 Flyer 310.
- ref: climb flight level three one zero sky travel one one nine two -> climb flight level one one zero sky travel one one nine two
- wsp: FLEO 310, SCADROW MANA, NETO -> FLEO 110, SCADROW MANA, NETO

**rb-00233_e1** (train)
- ctl: csa nine three zero praha radar contact climb to flight level three four zero | Sysynan 30 Praha, Dobrý večer, Radar Contact, come to sound world 340.
- ref: climb flight level three four zero csa nine three zero -> climb flight level three one zero csa nine three zero
- wsp: Client line over 340, CS8930. -> Client line over 310, CS8930.

**rb-01177_e1** (train)
- ctl: quality eight nine sierra when ready descend flight level one seven zero | Call to 890 when ready, distance flight over 170.
- ref: d flight level one seven zero quality eight -> d flight level zero seven zero quality eight
- wsp: Flight level 170, quality 8. -> Flight level 070, quality 8.

**rb-01428_e1** (train)
- ctl: russia two five eight squawk one four five zero and climb to flight level three four zero | Russia, Russia 258, squawk 1450 and climb to flight level 340.
- ref: climb flight level three four zero new squawk one four five zero russia two five eight -> climb flight level three three zero new squawk one four five zero russia two five eight
- wsp: Kwanfa T-Vol 340, Veskok 1450, Russia 258. -> Kwanfa T-Vol 330, Veskok 1450, Russia 258.

**rb-00578_e1** (train)
- ctl: air berlin four four charlie praha radr contact climb flight level two four zero | I believe in the 444 in Praha, I believe in the target of contact, I believe in the 240
- ref: climbing flight level two four zero air berlin four four -> climbing flight level two nine zero air berlin four four
- wsp: Atlantic Battle of the 240. -> Atlantic Battle of the 290.

**rb-01087_e1** (train)
- ctl: lufthansa seven two two climb flight level three four zero | LUNANZA 722 CLOWN FLIGHT LEVEL 340
- ref: lufthansa seven two two climbing flight level three four zero -> lufthansa seven two two climbing flight level three three zero
- wsp: Opt-Center 722, climbing flight level 340 -> Opt-Center 722, climbing flight level 330

**rb-01452_e1** (val)
- ctl: lufthansa seven charlie lima descending flight level three two zero you were broken | Lovanza 7, Charlie, the mark confirmed this and in fact about 320 you were broken.
- ref: lufthansa seven charlie lima affirm descending flight level three two zero now -> lufthansa seven charlie lima affirm descending flight level three three zero now
- wsp: PNL, also up descending flight level 320 now. -> PNL, also up descending flight level 330 now.

**rb-01093_e1** (train)
- ctl: lot three seven kilo descend flight level two nine zero | LOT 37 KILODESCEN SLIDE LOT 290
- ref: descending flight level two nine zero lot three seven kilo thank you -> descending flight level two eight zero lot three seven kilo thank you
- wsp: This is Black number 290, log 272, thank you. -> This is Black number 280, log 272, thank you.

**rb-01437_e1** (val)
- ctl: csa nine seven nine descend to flight level one one zero | CSA 979, distant flyer, love, on, on, on, on.
- ref: descending flight level one one zero csa nine seven nine -> descending flight level one six zero csa nine seven nine
- wsp: Please send a link to the level of 110, CSA 979. -> Please send a link to the level of 160, CSA 979.

**rb-00462_e1** (train)
- ctl: ryan air eight zero eight eight climb to flight level three four zero and contact praha one three four decimal five nine zero good bye | RANER 8088, PLANT TO FLIGHT LEVEL 340 AND CONTACT PRAHA, 134.590. Goodbye.
- ref: climb flight level three four zero praha one three four five nine zero ryan air eight zero eight eight good bye -> climb flight level three one zero praha one three four five nine zero ryan air eight zero eight eight good bye
- wsp: That's over 340, power 124590, R8088, your way. -> That's over 310, power 124590, R8088, your way.

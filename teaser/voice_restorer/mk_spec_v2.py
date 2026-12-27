import json
S="audio/sfx/";V="$C/";L="$L/"
sh=lambda i,ty,le,**k:dict(id=i,type=ty,len=le,**k)
shots=[
 sh("wave","wave",2.6,waves=[dict(src=L+"L01.wav",delay=.3,y=600,color=[190,214,255])]),
 sh("eye","clip",1.7,src="clips/F1.mp4",ss=.8),
 sh("booth","clip",2.4,src="clips/F2.mp4",ss=.6),
 sh("safe","clip",2.1,src=V+"s05.mp4",ss=1.6),
 sh("child","clip",1.9,src=V+"s04.mp4",ss=2.0),
 sh("bride","clip",2.7,src=V+"s06.mp4",ss=3.0),
 sh("parrot","clip",1.4,src=V+"s07.mp4",ss=5.6),
 sh("card1","card",1.7,src="img/S4_0.png",lines=["죽은 사람의 목소리만","되살린다"]),
 sh("ask","clip",2.3,src="clips/F3.mp4",ss=.45),
 sh("hus","clip",1.4,src="clips/F3.mp4",ss=5.25),
 sh("memo","still",1.5,src="img/memo_bake.png",zoom=[1,1.05],focus=[.5,.55]),
 sh("badge","still",1.1,src="test/badge_bake.png",zoom=[1,1.05],focus=[.55,.53]),
 sh("scar","clip",2.0,src="clips/F4b.mp4",ss=1.7),
 sh("card2","card",1.7,src="img/S4_1.png",lines=["살아 있는 남자의","목소리를 주문했다"]),
 sh("pass","clip",1.4,src="clips/F5.mp4",ss=.3),
 sh("whisper","clip",2.4,src="clips/F5.mp4",ss=5.2),
 sh("note","still",1.3,src="img/note_bake.png",zoom=[1,1.06],focus=[.5,.48]),
 sh("cert","still",.9,src="img/cert_bake.png",zoom=[1.0,1.05],focus=[.5,.45]),
 sh("sign","still",1.3,src="img/sign_bake.png",zoom=[1,1.05],focus=[.5,.5]),
 sh("two","wave",.8,waves=[dict(src="audio/L07b.wav",delay=-1.0,y=540,color=[159,195,255]),dict(src=L+"L01.wav",delay=-.2,y=740,color=[255,143,107])]),
 sh("fire","clip",1.8,src="clips/F7.mp4",ss=.7),
 sh("black","black",.7),
 sh("why","clip",4.2,src="clips/F6b.mp4",ss=1.0),
 sh("title","title",3.0,src="img/S4_1.png",title="목소리 복원사",tag=["고인이 하지 않은 말은,","만들지 않습니다."],credit="숏드라마 · 플롯가든 Plot Garden",ai="AI로 만든 영상과 목소리가 들어 있습니다"),
 sh("door","still",3.6,src="img/S6_0.png",zoom=[1,1.05],focus=[.5,.62],fade_in=.25,gain=1.15),
 sh("end","black",.4)]
ln=lambda f,a,**k:dict(file=f,at=a,**k)
lines=[ln(L+"L01.wav","wave+0.3"),ln(L+"L02.wav","booth+0.1"),ln(L+"L03.wav","child+-0.05",dur=2.1,fo=.5,lufs=-20,af="aecho=0.6:0.5:60:0.25"),
 ln(L+"L04.wav","bride+0.05",af="aecho=0.7:0.6:40:0.2"),ln(L+"L05.wav","parrot+0.05"),
 ln("audio/L06.wav","ask",ss=.45,dur=2.3),ln("audio/L06.wav","hus",ss=5.25,dur=1.4),
 ln(L+"L07.wav","pass+0.35",dur=.95,lufs=-22),ln("audio/L07b.wav","whisper+0.25",lufs=-16),ln(L+"L08.wav","cert+0.3",hp=350,lp=3300,lufs=-17),
 ln("audio/L09.wav","why",ss=1.0,dur=4.2),ln("audio/L10.wav","door+0.75",lufs=-17)]
sx=lambda n,a,**k:dict(file=S+n+".mp3",at=a,**k)
sfx=[sx("tape_start","wave",peak=-14,dur=2.6),sx("booth","wave+1",peak=-26),sx("hit","eye+0.7",peak=-9,dur=1.6,fo=.8),sx("heartbeat","eye+0.6",peak=-12,dur=1.3),
 sx("fader","booth",peak=-16),sx("booth","booth",peak=-28),sx("safe_open","safe",peak=-10),sx("night_room","child",peak=-22),sx("wedding","bride",peak=-16,dur=2.8,fo=.5),sx("parrot","parrot+0.15",peak=-15,dur=1.4),
 sx("whoosh","card1+-0.3",peak=-12),sx("hit","card1+0.02",peak=-6),
 sx("counsel","ask",peak=-24),sx("paper","memo",peak=-10),sx("whoosh","badge+-0.15",peak=-18,dur=.8),sx("heartbeat","badge+0.2",peak=-8,dur=2.9),sx("riser","scar+-1.4",peak=-13,dur=3.4,fo=.05),
 sx("hit","card2",peak=-6),sx("kettle","pass",peak=-20,dur=5,fo=.05),sx("paper","pass+0.3",peak=-15),sx("paper","note",peak=-10),
 sx("hit","cert",peak=-10,dur=.9),sx("phone_fire","cert",peak=-14,dur=5,fo=.05),sx("whoosh","sign+-0.1",peak=-14),sx("whoosh","two+-0.1",peak=-14),sx("glass","fire+0.55",peak=-4,dur=1.25,fo=.02),
 dict(file="clips/F7.mp4",ss=.7,dur=1.8,at="fire",peak=-7,fo=.02),
 sx("booth","why",peak=-22,dur=4.2),sx("hit","title",peak=-3,dur=3.4,fo=1),sx("riser","why+3.0",peak=-14,ss=2.8,dur=1.2,fo=.02),
 dict(file="audio/music/score_a.mp3",ss=.0,dur=4.2,at="title+0.25",peak=-8,fi=.05,fo=1.4),
 sx("night_room","door",peak=-26),sx("knock","door+0.1",peak=-9,dur=2.2),sx("hit","door+3.3",peak=-9,dur=.6)]
cp=lambda a,le,t,**k:dict(at=a,len=le,text=t,**k)
caps=[cp("wave+0.5",.95,"서해야…",y=820,size=52),cp("wave+1.8",.8,"서해야… 미안해.",y=820,size=52),
 cp("booth+0.1",1.0,"저는"),cp("booth+1.1",3.3,"세상을 떠난 사람의 목소리를\n되살립니다"),cp("child+0.1",1.75,"자장, 자장…",y=960),cp("bride+0.05",2.6,"너는… 내 자랑이었다"),cp("parrot+0.35",1.0,"밥 먹었어?"),
 cp("ask+0.25",2.0,"살아 있는 사람 목소리도 되나요?"),cp("hus+0.2",1.15,"남편이요"),
 cp("whisper+0.3",1.95,"아내를… 막아 주세요"),cp("cert+0.55",1.6,"불이 났어요…"),cp("two",1.0,"여기요, 빨리요!"),
 cp("why+0.3",.95,"왜"),cp("why+1.35",2.2,"살아 있는 사람의 목소리가\n필요하죠?"),cp("door+0.9",.9,"나야",y=960),cp("door+2.3",1.1,"문 열어 줘",y=960)]
music=dict(file="audio/music/score_a.mp3",at=1.6,peak=-7,duck=7,auto=[["wave",0],["card1",0],["card1+0.1",2],["fire+1.75",3],["black",-99],["why",-99],["why+0.3",-4],["title",-2],["title+0.1",3],["title+2.6",0],["door+0.2",-99]])
json.dump(dict(out="목소리복원사_티저_v2.mp4",paths=dict(C="/mnt/user-data/uploads/SolvUp_Workspace/Casto/pilot/teaser_vr/clips",L="/mnt/user-data/uploads/SolvUp_Workspace/Casto/pilot/voice/voice_restorer_teaser/voice/lines"),shots=shots,lines=lines,sfx=sfx,caps=caps,music=music,mute=[["black","why"]]),open("spec.json","w"),ensure_ascii=False,indent=1)

# Sindh video runbook (hafte mein 3 video: Tue / Thu / Sat)

Maqsad: "Naushahro Feroze Updates" page ke liye Sindh ki tareekh (Pro-Sindh, musbat) aur Sindh par jo research hui
(Jan 2026 ke baad, kisi bhi shobe mein) us par **kam az kam 2 minute (120-200 second)** ki Sindhi kahani-numa video (naram story-telling music, anchor wali news music nahi). Video khud banti hai, **Telegram par owner ko jati hai,
owner ✅ dabaye tab hi Facebook par lagti hai.** Claude kabhi seedha Facebook par post nahi karta.

## Kaam ka tareeqa (har run)
1. Repo `Sarmads050/nf-updates` (push access) clone karo. `sindh/status.json` aur `sindh/queue/*.json` parho.
   - Agar 2 ya zyada video `pending` hain (owner ne abhi tak ✅/❌ nahi dabaya) to **naya mat banao**, sirf itna likho.
   - Pichhle mauzu dobara mat lo (status.json ke `title` + queue ki files dekho).
2. Qisam chuno (`kind`): hafte mein 2 `history`, 1 `research` (pichhli 3 entries dekh kar jo kam hui wo). `culture` bhi ho sakti hai.
   - **history**: Sindh ki tareekh ka musbat/faakhr wala hissa: Indus/Moenjodaro tehzeeb, Sindhi zubaan, shair/aalim/scholar, tijarat,
     bandar (Debal, Thatta), sciences/architecture, Sindh ki dastkari, Ajrak, Sindhi ilm-o-adab, Sindh ka mausam/dariya ke saath rishta.
   - **research**: Sindh par Jan 2026 se ab tak (ya naye) research: sehat, taleem, zarat, paani, mausam, archaeology, maeeshat, iqtisadiyat, tech...
     Peer-reviewed journal / jaamia / bharosemand idara (UN, World Bank, WHO, Pak universities) ka primary source kholo.
3. **Gehri research (zaroori):** kam az kam 3 alag sources; primary source (UNESCO, journal paper, official report) kholo agar khul jaye.
   **Narm qaida (owner ka faisla 22 Dec 2026):** kuch sites (UNESCO, Dawn, Harappa) robot ko 403 deti hain. Aisa ho to primary source par ruk kar
   video band mat karo: 3 alag bharosemand pages (Wikipedia, Britannica ya university/museum/akhbar ke pages; WebSearch ke natayij bhi chalte hain)
   se milao. Sirf wohi saal/number/naam likho jo kam az kam 2 alag sources mein ek jaisa ho. Jahan sources aapas mein farq karein
   (misaal: 5 se 10 lakh qabrein) wahan "andaza/mutabiq" likho ya number chhor do. Koi ek ajeeb dawa kisi ek hi source par ho to chhor do.
   Wikipedia 429 de to kuch der baad dobara try karo ya doosre source lo. Video phir bhi Telegram par Sarmad ke ✅ ke baghair post nahi hoti.
   Har number, saal, naam verify karo. Jo pakka na ho wo na likho ya "andaza/mutabiq" ke saath likho. Research mein dizain/sample/limitation
   ho to ek jumle mein batao (jhooti taareef nahi). Pro-Sindh ka matlab Sindh ki sachi khoobiyan dikhana hai, kisi doosre sooba/qaum
   ki burai ya siyasat ya mazhabi bahas ke baghair.
4. Qaide: koi siyasi party/leader ki taareef-tanqeed nahi, mazhabi shakhsiyat ke qisse nahi, fauj ke baare mein manfi nahi, bachon ke liye saaf,
   zinda mashhoor logon ke naam sirf research authors/officials ke taur par agar zaroori ho.
5. Queue file banao: `sindh/queue/<YYYY-MM-DD>-<slug>.json` (misaal: `2026-12-06-mohenjo-daro.json` — format wahi rakho):
   - `kind`, `title` (Sindhi), `intro` (1 jumla Sindhi salam + mauzu), `source_text` (Angrezi mein sources ke naam/link, chhota),
   - `items`: **5 ya 6 hisse** (ek kahani ki tarah: shuruaat/hook -> darmiyan ke waqiat -> ikhtitam/paigham). Har hissa: `head` (<=7 lafz Sindhi),
     `line` (<=18 lafz, sab se aham fact), `say` (**45-55 lafz** Sindhi, narrator ke bolne ke liye; saal/number lafzon mein likho), `img_title` aur `img`
     (Angrezi mein tasveer ka bayan; koi insaani chehra/mazhabi shakhsiyat nahi). Kul lafz (intro + items + outro) takreeban **280-340** hon
     (~2.3 lafz/second); render 120 second se kam ya 200 se zyada ho to error deta hai.
   - Likhawat **Sindhi (Arabic script)** mein, sahi Sindhi huroof (ڪ ڳ ڃ ڻ ڙ ڏ ڊ ٻ ڀ ٿ ٽ ڦ ڄ ڇ ڌ ڍ وغيره). Urdu ke huroof (ہ ے ک ں) ya Urdu alfaz mat milao.
6. Commit + push `main`, phir render chalao:
   `gh api -X POST repos/Sarmads050/nf-updates/actions/workflows/sindh-video.yml/dispatches -f ref=main -f 'inputs[id]=<id>' -f 'inputs[mode]=render'`
   run poora hone tak dekho (~10-15 minute). Fail ho to log parho, thik karke ek baar dobara.
7. Telegram par video, "✅ Post karo / ❌ Reject" buttons ke saath, apne aap jati hai. Tumhara aakhri jawab: Roman Urdu mein 3-4 line:
   mauzu, sources (naam), "Telegram par bhej di, aap ✅ dabayen".

## Baaki system
- `voice/sindh_video.py`: render/post/reject. Post par caption mein "AI tasveer" ka note khud lagta hai. 90 second tak ho to Reel, us se lambi ho to normal Page video (Reel ki had 90s).
- `.github/workflows/sindh-video.yml`: dispatch (id, mode). Buttons `svok:`/`svno:` ko `tools/tg_listener.py` aur `bot.py` sambhalte hain.
- `sindh/status.json`: har video ka haal (pending / posted / rejected).

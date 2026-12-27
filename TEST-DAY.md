# IRAS test day

One checklist for everything that only you can try, because it needs your own devices.
Do the steps **in this order**. Each step needs the ones before it.
Tick each box. After each step write one word: **OK**, or what went wrong.
At the end, send me the short block at the bottom ("Send me this").

**You need**

- Your PC with Chrome or Edge, a webcam and a microphone, in a quiet room.
- Your phone (Android).
- Your Render page, and your GitHub page.
- Your `IRAS_API_TOKEN` (Render, your service, Environment).
- If you can: one other person for the Face ID and Voice ID steps. It proves she can tell two people apart.

**Never send me** the access token, the Gemini key, the OpenRouter key or your calendar link. They are secrets.
The report that "Copy report" makes does not contain them. Check it before you paste it.

---

## 1. Put it live on Render (10 minutes)

- [ ] Do "Put it live" in `UPDATE-NOTES.md` (unzip, `git add`, `git commit`, `git push`).
- [ ] Render: your service shows the new deploy as **Live**. (On the free plan the server sleeps. The first page can take about a minute.)
- [ ] Open your site and press **Ctrl+F5**.
- [ ] **Settings**, **Connection**: "Server address" is your Render address, "Access token" is your `IRAS_API_TOKEN`. Press **Test connection**.
- You should see: it says it is connected, and the header chip says **Synced**.
- If not: tell me what it says, and the last 20 lines of the Render log (without secrets).

## 2. Start the two builds now (2 minutes, then they build while you test)

The apps show the same screen as the website, so they already have the new screens once Render is live.
This push does not start the builds (nothing in the Android or Windows files changed), so start them by hand. They take a few minutes.

- [ ] GitHub, **Actions**, **Build Android APK**, **Run workflow** (branch `main`).
- [ ] GitHub, **Actions**, **Build Windows EXE**, **Run workflow** (branch `main`).
- You will use them in step 11.

## 3. Check everything (5 minutes)

- [ ] **Settings**, **Check everything**, press **Run checks**.
- You should see one line each for: Server, Access token, AI, Database, Her voice, Face ID, Voice ID, **Left behind**, **Forget completely**, Calendar, **Right now**, Your PC, Microphone, Camera, Listening.
- Each line says OK, "look at this", or a problem, and says what to do. "Look at this" is fine for things you have not set up yet (for example Calendar).
- The **Database** line is the important one: it must say your Supabase database is connected, not temporary storage.
- **Right now** must say it works.
- **Left behind** and **Forget completely** (update 12) only ask. They never delete anything. **Left behind** says **Nothing is left behind**, or "look at this" with numbers if people you forgot before left things behind (you clean that up in step 10). **Forget completely** says how many people it asked, and adds up what the button **Forget completely** would delete for all of them. If nobody is on her list yet, it says it was skipped. That is fine now: you teach the first faces and voices in steps 6 and 7.
- [ ] Press **Copy report**, and keep it. You will paste it at the end.
- If a line is a problem: tell me the line. That is enough.

## 4. Her voice (Gemini) (5 minutes)

- [ ] Render, Environment: `GEMINI_API_KEY` is there. (Do not send it to me.)
- [ ] **Settings**, **Voice**, "Voice identity": pick **Human · Gemini Leda (youthful)**. Press **Test her voice**.
- You should hear a natural voice, not the robot voice.
- [ ] **Check everything**: the **Her voice** line is OK.
- Optional: in Render add `IRAS_GEMINI_VOICE` with `Aoede`, `Sulafat`, `Zephyr` or `Despina`, and listen again.

## 5. Your calendar link (10 minutes)

- [ ] In Google Calendar, open the settings of your calendar and copy the **Secret address in iCal format**. It is a secret, like a password.
- [ ] **Agents**, **Calendar**, press **Add**. Paste it into "Secret iCal link". Leave "Whose calendar?" on yours (or "Everyone"). Press **Add calendar**.
- You should see: "Calendar added: N events in the next 7 days. I will remind you 10 minutes before each one."
- [ ] N matches what Google shows for the next 7 days.
- [ ] The link box is empty when you open it again.
- [ ] **Check everything**, **Calendar**: OK.
- [ ] Optional (15 minutes): make an event that starts in about 12 minutes. Keep the page open with the sound on. About 10 minutes before it starts she says it out loud and shows a message.

## 6. Face ID with the webcam (15 minutes)

- [ ] **Identity**, **Start camera**. Allow the camera. (The first picture downloads two small face models. Wait for it.)
- [ ] Write your name in "Your name". Press **Teach her my face**. Turn your head a little between the 5 pictures.
- [ ] Press **Who is this?** with your face. You should see your name and a score of **0.45 or more**.
- [ ] Cover the camera, or let another person look into it. She must **not** say your name.
- [ ] If you have a second person: teach their face too. Each one must be named correctly, one after the other.
- [ ] Go to **Home**: "Who is here" shows your name with **face**.
- If she says "not sure" when it is you: tell me the score she shows, and the light in the room.
- If the server restarts while you use Face ID: tell me. (Render's free plan has 512 MB of memory.)

## 7. Voice ID with your microphone (15 minutes)

- [ ] **Identity**, **Voice ID**. Write your name. Press **Teach her my voice**. Read the 3 lines out loud, about 8 seconds each.
- [ ] Press **Who is speaking?** and talk for 6 seconds. You should see your name and a percent of **50% or more**.
- [ ] Let another person press it and talk. She must **not** say your name.
- If she says "not sure" when it is you: tell me the percent. Your own microphone may score lower than my test did.
- If the server restarts while you use Voice ID: tell me.

## 8. The voice check while you talk (update 7) (10 minutes)

This needs step 7 (a taught voice). Use Chrome or Edge on your PC. It uses your real microphone and Chrome's real speech recognition together. I could not test that.

- [ ] **Settings**, **Voice**: "Know who is speaking by voice" is on. (On a computer it is on by itself.)
- [ ] On **Home**, press the mic (or Space). Say a full sentence, about 3 seconds.
- You should see: the "who is here" pill says your name and **voice**, and **Activity** has a line "Checked who is speaking".
- [ ] The header "Mic" chip goes off when you stop talking.
- [ ] Say a very short word ("hi"). Nothing should change (too little speech).
- [ ] If you have a second person: let them say a sentence. The pill should change to them.
- [ ] Switch to **A guest is here** and talk. She must not change guest mode and must not record.
- Not a problem: in the Android app the check is always off. Settings says so.
- If nothing happens: **Check everything**, read the **Voice ID** line, and tell me what it says.

## 9. Right now (update 8) (15 minutes)

You need step 5 (your calendar). Use **Home** on your PC.

- [ ] The **Right now** card is above **Live activity**, with four rows: Time, Who is here, Next event, Reminders due.
- [ ] **Time** matches the clock of your PC. **Next event** matches your Google Calendar ("in 25 min · 4:45 PM").
- [ ] **Agents**, **Remind me**: "What should she remind you about?" = `test`, "When?" = `in 30 minutes`, "For" = you. Press **Set reminder**.
- [ ] Back on **Home**, within a minute the reminder shows in **Reminders due**.
- [ ] Press the "who is here" pill and pick a different person (or **A guest is here**). The card must stop showing the first person's things at once. For a guest it shows only the time, and "Hidden for a guest" on the other two rows.
- [ ] Ask her: "What is my next event?" and "What time is it for me?". With the switch on she should answer like the card. (She may also use a tool to read the clock. That is fine.)
- [ ] As a guest ask: "What is on my calendar?" She must not tell you.
- [ ] **Settings**, **Right now**, switch "Tell her what is going on around her" off. The card disappears from Home. **Check everything** says the **Right now** line is switched off. Switch it on again.
- [ ] Phone (browser or app): a tall phone shows **one line** with an arrow. A short phone shows a small **clock button** in the Live activity row. Both open the same card. **Escape** or the arrow closes it.
- Please know: with the switch on, the title of your next event and the text of your due reminders go to the AI model inside your message. A guest's never do.

## 10. The update 6 screens, on the website (15 minutes)

You need two people (steps 6 and 7). If nobody else is there, teach a second name with your own face, only for this test. Face ID will then say "not sure" for you. Do this step last, and forget the second name afterwards with **Forget completely** (the last part of this step).

- [ ] **Memory**, "What should IRAS remember?": write `I like green tea`, "Whose memory?" = person one. **Save to memory**. Do it again for person two.
- [ ] The list says whose each memory is. "Show" lets you see one person's memories only.
- [ ] **Identity**, "Each person's own memories": try **Make the old memories mine** and **Share all of their memories**. It tells you how many moved.
- [ ] **Agents**, **Remind me**, "For" = person one, in 2 minutes. When it comes, with person one here you see the text. With person two or a guest here you only see "A private reminder for <name> is due", and nothing is spoken.
- [ ] **Agents**, **Calendar**: a calendar with "Whose calendar?" = person one is shown on the **Right now** card only when person one is here.

**How she talks to each person (update 9).** Same two people. This part needs the AI model, so Render must be live.

- [ ] **Identity**, "How she talks to each person": every person is listed, and the last row is **Everyone else**. A person she has not learned a style for says **Uses the shared style**. Each row has four words: Answers, Jokes, Warmth, Tone.
- [ ] On **Home**, pick person one in **Who is here**. Chat with her and write these 5 or 6 times, in any order: `keep it short` and `be serious, stop joking`. Open **Identity** again. Person one now says **Her own style**, and the words moved (for example Answers: Very short, or Jokes: Rare).
- [ ] Person two must **not** have changed. Still **Uses the shared style**, and the words are the same as before.
- [ ] Pick **A guest is here** and write `keep it short` a few times. Nothing changes, not even in **Everyone else**.
- [ ] Press **Start over** for person one. It asks first and names the person. Say Yes. Only person one goes back to the starting words (Short, A little, Very warm, Casual).
- [ ] Optional: forget person two with the bin button (see the note above). Then teach them again. Their row starts new, with **Uses the shared style**.
- Please know: she learns this from what you write, the way she did before. Now it is kept for each person. For one person who never picks anyone, nothing changes.

**Forget a person completely (update 10).** Use the second name you taught only for this test. This part needs only your server, not the AI model. Do it at the very end of this step, because it cannot be undone.

- [ ] First ask without deleting: **Settings**, **Check everything**, **Run checks**. The **Forget completely** line asks, for everyone on her list, the same question the button asks. This is the first time that question runs on **Render with Supabase**. It must say OK and "Nothing was deleted". If it is a problem, do **not** press **Forget completely** below. Copy the line into your report instead. Write down the numbers it gives.
- [ ] Now give person two some things of their own: a memory (**Memory**, "Whose memory?" = person two), a reminder for person two in 20 minutes (**Agents**, **Remind me**), and a calendar for person two (**Agents**, **Calendar**, "Whose calendar?" = person two). Press **Run checks** again. The **Forget completely** line must show exactly 1 more memory, 1 more reminder (1 has not gone off yet) and 1 more calendar than before (and, if that calendar has events in the next 7 days, some more reminders that the calendar made). If a number is off, copy both lines into your report.
- [ ] **Identity**, "Each person's own memories": every person has a **Forget completely** button, next to the two others.
- [ ] Press **Forget completely** for person two. A question comes up. It names person two and lists, with numbers, what will go: their face and voice, their name, their memories and facts, their calendar, their reminders (and how many have not gone off yet), and how she talks to them. It shows none of what she knows. It says that shared things stay, and that it cannot be undone.
- [ ] Press Cancel. Nothing is deleted: the memory is still on **Memory** and the reminder is still on **Agents**.
- [ ] Press it again and say OK. A message tells you what was deleted. Person two is now gone from every list: **Identity** (faces, voices, memories, how she talks), **Memory** ("Whose memory?"), **Agents** ("For" and "Whose calendar?"). If person two was in **Who is here**, it says "Who is here?" again.
- [ ] Person one is as before: their memory, calendar, reminder and how she talks to them. The shared memories are still there.
- [ ] The bin button next to a face or a voice still forgets only that face or voice. If it is the last one of a person, its question warns you that their memories and reminders would stay, and tells you to use **Forget completely**.
- Please know: chats are not saved for one person, so what was said in a chat stays in the chat history. The audit log keeps only an id number for each chat, never a name.

**Left behind by people she forgot before (update 11).** This part needs only your server, not the AI model. Do it after the part above, with a third name that you teach only for this test. If you never used the bin buttons before update 10, nothing is left behind from the past. The card then says so (that is a good result too), but still try the steps with the third name.

- [ ] **Identity**, under "How she talks to each person", there is a card **Left behind by people she forgot before**. When nothing is left, it says **Nothing is left behind**, and **Clean up** is grey.
- [ ] Make something be left behind on purpose, the old way. Teach a third name with a face (or a voice). Give it a memory (**Memory**, "Whose memory?"), a reminder in 20 minutes (**Agents**, **Remind me**) and a calendar (**Agents**, **Calendar**, "Whose calendar?"). Then press the **bin button** next to its last face (or voice) and say OK to the warning. Do **not** use Forget completely for this one.
- [ ] First ask from Settings: **Check everything**, **Run checks**. The **Left behind** line says "look at this" and gives the same numbers as the card below, and nothing is deleted. Then go on.
- [ ] Press **Look again**. The card says "She still keeps things for 1 person who is not on her list any more:" and lists numbers: memories, facts, the calendar (its secret link goes too), the reminders (and how many have not gone off yet), and the reminders the calendar made. It shows none of what she knows, and no name.
- [ ] Press **Clean up**. A question comes up with the same numbers. It says what stays and that it cannot be undone. Press Cancel. Nothing is deleted: press **Look again** and the numbers are the same.
- [ ] Press **Clean up** again and say OK. A message tells you what was deleted, and the card says **Nothing is left behind**. The third name's memory is gone from **Memory**, and its reminder and calendar are gone from **Agents**.
- [ ] **Settings**, **Check everything**, **Run checks** once more: the **Left behind** line says **Nothing is left behind**.
- [ ] Person one and person two are as before (their memory, calendar, reminder and how she talks to them), and so are the shared memories.
- [ ] This is the first time the new database question runs on **Render with Supabase**. If **Look again** shows a sentence that starts with "Could not look for what people she forgot before left behind" instead of numbers, copy that sentence into your report.
- Please know: old reminder notices that already went off have a name and no id, so they are found by the name. If a person on your list has the same name, those notices are left alone.

**A website she watches (update 25).** This part needs only your server.

- [ ] **Agents**, **Watching**, **Add**: add `https://example.com`. Within a minute it says **website, healthy**. Press **Check now** (the play button): **Checked.**
- [ ] Add a wrong address, for example `https://example.invalid` (a name that can never exist). Within a minute it says **website, problem: cannot be reached**, and she tells you. **Check now** says **Checked. The site cannot be reached.**
- [ ] Add a page that does not exist: your GitHub address with `/no-such-repo` at the end. It says **problem: it answered with code 404**.
- [ ] Remove the three with the bin button when you are done.

## 11. The apps (30 minutes)

**Android**

- [ ] GitHub, **Actions**, the finished **Build Android APK** run, download **IRAS-Android-APK**, unzip, install `app-debug.apk`. Your phone may ask you to allow installing from your files app or browser. If it says "App not installed", delete the old IRAS app first.
- [ ] Open it. If it asks for the server address and the access token, use the same as in step 1.
- [ ] Home loads and shows the **Right now** card (a short phone shows the clock button).
- [ ] The phone asks for the microphone and the camera when you use them. Voice chat works with the phone's own speech recognizer.
- [ ] **Memory**, **Identity**, **Agents** and **Settings**, **Check everything** open without an error. **Copy report** works.
- [ ] Step 10 in short: a reminder "For" one person is private for the other.

**Windows**

- [ ] GitHub, **Actions**, the finished **Build Windows EXE** run, download **IRAS-Windows-EXE**, unzip, run `IRAS.exe`. If Windows warns that the publisher is unknown (the file is not signed), choose "More info", then "Run anyway".
- [ ] Press **Command Center**. The new screen opens in its own window and you are signed in.
- [ ] Home, Memory, Identity, Agents and **Check everything** open without an error.
- [ ] Face ID (camera) and Voice ID (microphone) work inside this window.

## If something goes wrong

1. Press **Check everything**, **Run checks**, **Copy report**.
2. Write what you pressed, and what you expected.
3. Send me the report and a screenshot. Never the token, the keys or the calendar link.
4. If a screen says **The server answered, but not in a way I can read.**, the address answered with a web page and not with data. On the free plan this is usually Render still waking up: wait a minute and press the button again. Nothing was deleted. (After a **Clean up**, the card first says what it deleted, and then that it could not look again.) If it stays, copy that line into your report.
5. If a screen says **I cannot tell if anything was deleted. Look at the list.**, the step that deletes got a web page and not data. The list on the screen was loaded again, so look at it: if the person or the numbers are still there, press the button again. If you cannot look either, the screen says **I could not look again.** Wait a minute (Render may be waking up), open the screen again, and look. Copy the line into your report.
6. If **How she talks to each person** says **I cannot tell if she started over with ...**, the **Start over** step got a web page and not data. Look at the list on that card: a person with a style of their own has **Her own style** and a **Start over** button. If it is still there, press **Start over** again. If the memory buttons say **I cannot tell if the memories were moved.**, open the **Memory** screen, pick that person in its filter, and look at whose each memory is. Press the button again if nothing moved. Copy the line into your report.
7. If **Who is this?** or **Who is speaking?** says **I cannot tell who this is.** (or **...who is speaking.**) and then **The server answered, but not in a way I can read. Try again.**, the check got a web page and not data. A check changes nothing. On the free plan this is often Render waking up: wait a minute and press it again. If **Teach her my face** or **Teach her my voice** says **I cannot tell if she kept your face.** (or **voice**), the server got a web page when it was asked to keep it, and she may have kept some of it. Look at the list on that card (for example **Sara 3 pictures**, **Sara 2 recordings**). If there are fewer than 3 pictures (or 2 recordings), teach her again. If the sentence says **I could not look again.**, wait a minute, open the screen again, and look. Copy the line into your report.
8. If the **PC** screen says **I cannot tell if a session started.**, **Start session** got a web page and not data. This window did not get a session, so it cannot use one and cannot end one. If the server did start one, it ends by itself after the time you chose (the sentence says how long). A session you already had is still shown, and you can still end it. On the free plan this is often Render waking up: wait a minute and press it again. If **End session** says **I cannot tell if the server ended it.**, the session is gone from this window, but the server did not say that it ended it: it ends by itself when its time is up. If the screen picture or **Run** says **I cannot tell what happened on the PC.**, look at the PC itself before you run an action again, because it may have run. If **Look for my PC again** says **I cannot tell which PC is online.**, wait a minute and press it again. Copy the line into your report.
9. If **Check everything** says **I cannot tell if your calendar works.** on the **Calendar** line, or **I cannot tell which PC is online.** on the **Your PC** line, the server answered a web page and not data. The line is a **Problem**, but it does not say that your calendar or your PC is broken: it says that it cannot tell. On the free plan this is often Render waking up: wait a minute and press **Run checks** again. **No paired PC is online.** is a different line: the list was read, and it was empty. Copy the line into your report.
10. If **Check everything** says **I cannot tell if the server is running.** on the **Server** line, **I cannot tell if the server accepted your token.** on the **Access token** line, **I cannot tell if she can speak.** on the **Her voice** line, **I cannot tell if anybody is on her list.** on the **Forget completely** line, or **I cannot tell if Right now works.** on the **Right now** line, the server answered a web page and not data. Each line is a **Problem**, but it does not say that the thing is broken: it says that it cannot tell. Look at the address in **Connection** first, because a wrong address answers a web page. On the free plan this is often Render waking up: wait a minute and press **Run checks** again. **Skipped: nobody is on her list yet** and **The server could not read this device's time zone** are different lines: the answer was read, and it was an empty list, or an answer without a clock. Copy the line into your report.
11. If **Check everything** says **I cannot tell if an AI is ready.** on the **AI** line, **I cannot tell if the database is connected.** on the **Database** line, **I cannot tell if Face ID works.** on the **Face ID** line, or **I cannot tell if Voice ID works.** on the **Voice ID** line, it is the same as item 10: the server answered a web page (or a list) and not data, so the line cannot tell. If **every** line of the server says **I cannot tell** and the summary says **Start with: Server.**, the address in **Connection** is most likely wrong, or Render is still waking up. Fix that first, then press **Run checks** again. Nothing here says that the AI, the database, Face ID or Voice ID is broken. Copy the lines into your report.
12. If **Activity** has a line **Could not check who is speaking** that says **I cannot tell whose voice it was. The server answered, but not in a way I can read.**, or the **Who is here?** window says **I cannot tell who she knows. The server answered, but not in a way I can read. Try again.**, it is the same as items 10 and 11: the server answered a web page (or a list) and not data, so she cannot tell. Before update 21 these two places wrote **Too little speech to tell.** and **She does not know anyone yet.**, and that was not true. After the voice check says this, she waits 2 minutes before she listens again (**Settings** says why, and turning **Know who is speaking by voice** off and on ends the waiting). Fix the address in **Connection**, or wait for Render to wake up, and try again. Nothing here says that your voice or the list of people is broken. Copy the lines into your report.
13. If the **Agents** screen says **I cannot tell what she is working on.** where the runs are, **I cannot tell which routines she has.**, **I cannot tell which goals she has.**, **I cannot tell what she is watching.** or **I cannot tell what is in your calendar.**, and the two numbers **Routines on** and **Watching** show **?**, it is the same as items 10 to 12: the server answered a web page (or a list) and not data, so she cannot tell. Each list says it on its own, so one can say it while the others show what they have. The lists ask again every 5 seconds by themselves, so on the free plan, while Render wakes up, the sentences should go away on their own within a minute. If they stay, look at the address in **Connection**: a wrong address answers a web page. Before update 22 the runs said **Cannot reach your server** with a computer message, and the other lists kept showing what they had with no word, or said **Nothing yet**, and that was not true. **No runs yet** and **Nothing yet.** are different lines: the list was read, and it was empty. Nothing here says that your routines, goals, sites or calendar are gone. Copy the lines into your report.
14. If the **Identity** screen says **The server answered, but not in a way I can read.** and then the other screens still show the names of the people she knows, that is correct. A web page (or a list, or an answer with no people in it) is not a new list of people, so she keeps the names she had. Before update 23 the names were gone after such an answer, and with `{}` this screen said **She does not know anyone yet.**, which was not true. If she could not read the list even once since you opened the page, there are no names to keep: wait a minute (Render may be waking up) and press **Ctrl+F5**. Then the screens say that they cannot tell (item 16).
15. On the **Agents** screen, if a button or box says **I cannot tell if the task was started.** (or **the routine was added**, **the goal was added**, **she is watching it now**, **the routine is on** or **paused**, **she checked it**, **whose calendar it is now**, **the reminder was set**) or **I cannot tell if the calendar was added.**, and then **The server answered, but not in a way I can read. Look at the list. Try again.**, the server answered a web page (or a list) and not data. It may or may not have been done, so **look at the list first**, or you may add it twice. The reminder and calendar boxes stay open, and your calendar link stays in its box. Before update 24 most of these said it was done. Copy the line into your report.
16. A watched website that says **problem: cannot be reached** gave no answer at all: a wrong address, no connection, a bad security certificate, or too slow (10 seconds). **problem: it answered with code ...** means the site answered, but with an error. A site that keeps failing is checked less often (up to every 30 minutes), so press **Check now** to know at once. If **Right now** says **I cannot tell who she knows**, or **Settings** says **I cannot tell if she has learned a voice**, she could not read the list of people even once: wait a minute (Render may be waking up) and press **Ctrl+F5**. Nothing is deleted. Copy the line into your report.

---

## Send me this

```
Test day results
1  Render deploy:
2  Builds started:
3  Check everything (paste the report):
4  Gemini voice:
5  Calendar:
6  Face ID (score when it is me / when it is not):
7  Voice ID (percent when it is me / when it is not):
8  Voice check while I talk:
9  Right now (card, switch, guest, phone):
10 Update 6 screens, how she talks to each person, Forget completely, Left behind, the two new Check everything lines, and watched websites (website):
11 Android app:
11 Windows app:
```

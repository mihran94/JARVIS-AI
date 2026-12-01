# Windows CMD acceptance handoff — 1 December 2026

Author: M. Mihran (owner) · For the owner's own machine, with the
approved Windows CMD environment.

**Nothing in this document has been run.** Every line is **NOT RUN** until
the owner runs it and writes the result down. Each line asks for one
observable fact, so the answer can be PASS, FAIL, PARTIAL, NOT RUN or
BLOCKED — never a guess.

The commands are the repository's own CMD launchers. They run the source;
no EXE, installer or APK is built, and nothing is installed.

**The source half of this sheet can be run for you.** From the repository
root, `VERIFY_JARVIS.cmd --acceptance` runs every check that the source
decides, prints one line per row with PASS, FAIL, PARTIAL, NOT RUN or
BLOCKED, and writes the table to `docs/WINDOWS_ACCEPTANCE_RESULTS.md`.
It records the commit, the Windows version, the browsers and the audio
devices it found, and it never gives a row a verdict that was not
observed. The rows that need a person, a microphone or an hour of
runtime stay **NOT RUN** and it says so. The results of that run are in
`docs/WINDOWS_ACCEPTANCE_RESULTS_2026_12_01.md`.

---

## 0. Before anything else

- [ ] Record the commit SHA that is being tested: `________________`
- [ ] Record the Windows version, the build number and the machine: `________________`
- [ ] Record the browser and its version: `________________`
- [ ] Record the microphone and the speaker in use: `________________`
- [ ] Run `VERIFY_JARVIS.cmd` and record the result: `________________`
- [ ] Run `START_JARVIS_M.cmd --dev-data --smoke-test` and record the result: `________________`
- [ ] Run `DIAGNOSE_JARVIS.cmd` and keep the output next to this sheet.

**Note on the profile.** Gemini and ChatGPT use **separate** browser
profiles. Each one has to be signed in **by hand**, once, in the visible
window. JARVIS never signs in, never fills a password and never copies a
session between providers.

---

## 1. The browser agent — one real provider request

The full workflow is described in `docs/BROWSER_AGENT_PROVIDER_WORKFLOW.md`.
This is the acceptance of it.

### 1.1 The request is understood

- [ ] **Tamil.** Say `ஜெமினி ல் தமிழ் வரலாறு பற்றி சொல்லு`. The review must show `https://gemini.google.com/app` and the exact prompt. Result: `____`
- [ ] **Tanglish.** Say `gemini la oru report download pannu`. The review must name the website, the prompt and the exact `.txt` path. Result: `____`
- [ ] **English.** Say `Gemini, what is the capital of France`. Result: `____`
- [ ] **A request that names no provider** (`what is the capital of France`) must be refused, and nothing may open in the browser. Result: `____`

### 1.2 The approval is spoken

- [ ] Nothing reaches the browser before the approval. How was that observed? `____`
- [ ] The review shows a six-digit code and the exact prompt, the exact provider and the exact destination. Result: `____`
- [ ] Say `approve action` with the code, in English. The prompt is sent **once**. Result: `____`
- [ ] Repeat the same request; the same code must **not** approve it again. Result: `____`
- [ ] Say the code in Tamil. Result: `____`
- [ ] Say the code as words (`approve action one two three four five six`). Result: `____`
- [ ] Say a **wrong** code. Nothing may be sent. Result: `____`
- [ ] Say a bare `yes`. Nothing may be sent. Result: `____`
- [ ] Mute the microphone, then say the correct code. Nothing may be sent. Result: `____`
- [ ] Wait more than 90 seconds, then say the correct code. Nothing may be sent. Result: `____`
- [ ] Start a **new conversation**, then say the code of the old review. Nothing may be sent. Result: `____`

### 1.3 The answer is the new one

- [ ] The answer shown is the provider's real answer, and it is the answer to **this** question. Result: `____`
- [ ] Ask a second question in the same session. The answer shown must be the **second** answer, not the first. Result: `____`
- [ ] The answer is only shown once the provider has finished writing. How was that observed? `____`

### 1.4 The artifact

- [ ] Ask for a file. The proposed exact path is shown **before** the download. Result: `____`
- [ ] The file is downloaded, verified by its content, and the exact final path is reported. Result: `____`
- [ ] Run the same request again with the same file name. The existing file must **not** be replaced; a fresh name must be proposed. Result: `____`
- [ ] Open the saved file and confirm it holds the answer. Result: `____`

### 1.5 The boundaries

- [ ] A provider asking to sign in stops the request with a readable reason, and nothing is typed into a password field. Result: `____`
- [ ] A human check stops the request the same way. Result: `____`
- [ ] Say `emergency stop` during the answer. The request stops and no partial answer is shown as a result. Result: `____`
- [ ] After the stop, say `resume`, then make a **new** request. The new request needs its own approval, and the old approval must not be replayed. Result: `____`
- [ ] Close the window while a request is running. JARVIS must close cleanly, with no crash and no hang. Result: `____`

---

## 2. The voice agent

- [ ] `Hey Jarvis` wakes it. Result: `____`
- [ ] `Hi Jarvis` wakes it. Result: `____`
- [ ] The microphone in the list is the microphone that is used. Result: `____`
- [ ] A Tamil question is answered in Tamil. Result: `____`
- [ ] A Tanglish question is answered in the language that was asked in. Result: `____`
- [ ] An English question is answered in English. Result: `____`
- [ ] Continuous listening keeps working. Result: `____`
- [ ] Background listening (the window hidden) keeps working. Result: `____`
- [ ] **Interrupt** stops the playback and does **not** cancel a task. Result: `____`
- [ ] **Emergency Stop** stops everything at once. Result: `____`
- [ ] Unplug the microphone during a request. The request must stop with a reason, not continue silently. Result: `____`
- [ ] Plug it back in. The session recovers. Result: `____`
- [ ] Turn the network off and on. The session recovers. Result: `____`
- [ ] A crash and restart must not replay an old approval. Result: `____`
- [ ] The whole flow works with the keyboard and the mouse untouched. Result: `____`
- [ ] The microphone consent is still asked for, and refusing it is honoured. Result: `____`

---

## 3. The Windows PC agent — 17 × 23

- [ ] Say the request to calculate 17 × 23 and save the result in a new Tamil text file.
- [ ] The exact calculation and the exact destination are shown before anything runs. Result: `____`
- [ ] Approve it by voice. Result: `____`
- [ ] **Calculator shows 391.** What was actually seen on the screen? `____`
- [ ] **Notepad contains விடை 391.** What was actually seen? `____`
- [ ] The new file is UTF-8 and reads back exactly. Result: `____`
- [ ] The file is read back in the same window. Result: `____`
- [ ] The permission check refuses when PC control is off. Result: `____`
- [ ] Cancelling before the action runs leaves nothing behind. Result: `____`
- [ ] Emergency Stop during the task is answered promptly. How long did it take? `____`

---

## 4. The CapCut agent

A disposable project, approved test media, fresh output names, and no
personal project touched.

- [ ] Record the commit SHA, the Windows version, the CapCut version and the display settings: `____`
- [ ] With the test project open, say `Jarvis M, capcut visual trim this test clip to five seconds, preview it, then pause.` Result: `____`
- [ ] The review shows the exact goal and the image, and no native action happens before the approval. Result: `____`
- [ ] Approve with the card's code within 90 seconds. The five-second timeline and the paused playback are visible. Result: `____`
- [ ] Ask for a fresh export: `export current capcut project as CapCut Voice Test One dot mp4 in videos`. Result: `____`
- [ ] The full canonical path and a **separate** new action code are shown. Result: `____`
- [ ] Prepare a long filename and page through the review with `review down` and `review up`; the code and the buttons stay visible and no native action happens. Result: `____`
- [ ] With JARVIS hidden, an active voice session must survive the review appearing. Result: `____`
- [ ] The exported MP4's hash, byte stability, full decode, measured duration, audio and video streams and edited content are all verified. Record the values: `____`
- [ ] An existing file at the destination is not overwritten. Result: `____`
- [ ] The Documents variant works with another fresh filename. Result: `____`
- [ ] A declined, wrong, expired, consumed or previous-action code cannot execute. Result: `____`
- [ ] A model reply, a quoted command or a negated command cannot prepare or approve the action. Result: `____`

---

## 5. The coding agent

- [ ] Project inspection shows the real project. Result: `____`
- [ ] The plan is shown before anything is changed. Result: `____`
- [ ] The change is made in an **isolated worktree**, and the main checkout is untouched. Result: `____`
- [ ] The diff is reviewable, and nothing is applied without review. Result: `____`
- [ ] A test command is approved **separately** from the change. Result: `____`
- [ ] A failing run is diagnosed, not retried blindly. Result: `____`
- [ ] A **draft** GitHub pull request is created, and it is not merged. Result: `____`
- [ ] The configured provider is the one that is used; it is never silently rerouted. Result: `____`
- [ ] No key appears in the diff, the log or the pull request. Result: `____`

---

## 6. The phone and remote control

- [ ] A real iPhone pairs, and the pairing code is read on the phone. Result: `____`
- [ ] A command from the phone is authenticated. Result: `____`
- [ ] A task from the phone still needs an approval. Result: `____`
- [ ] The remote **Stop** works. Result: `____`
- [ ] Revocation works: a revoked phone cannot send anything. Result: `____`
- [ ] The pinned certificate is trusted by the phone. Result: `____`
- [ ] The phone reconnects after the network drops. Result: `____`

---

## 7. Stability and performance

- [ ] Run for one hour: `start ____` `end ____`
- [ ] Restart the app and confirm it comes back. Result: `____`
- [ ] Record the CPU and RAM in each state, on the machine named above:

| State | CPU (percent of one core) | RAM (working set, MB) |
| --- | --- | --- |
| Idle | | |
| Continuous voice | | |
| Background listening | | |
| An active task (a browser request) | | |
| An active task (a coding mission) | | |
| Emergency Stop, from the press to the stop | | |

**The Emergency Stop time is the one that may not be traded.** If any
change makes it slower, the change is wrong.

---

## 8. What to write down

For every line: **PASS**, **FAIL**, **PARTIAL**, **NOT RUN** or
**BLOCKED**, and the fact you saw. A line with no observation is **NOT
RUN**, never a pass.

Report the sheet back, and it becomes the acceptance record for issue #138
and for pull request #142.

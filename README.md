# QuadConnect

**A verified campus social discovery platform for UIUC students.**

QuadConnect helps students form real friendships through structured,
in-person experiences. Students authenticate with university SSO, describe
their interests and social preferences, and receive **one** match per week —
either a one-to-one *Friend Connect* or a small-group *Squad Connect* — with a
scheduled time, an approved campus location, and a suggested activity.

It is deliberately not a feed, not a swiping app, and not a messaging app.
Matching exists to produce a single real-world meeting.

> **The Connectors · Team 13** · INFO 490, Fall 2026
> University of Illinois Urbana-Champaign

| Member | NetID | Feature area |
|---|---|---|
| Kritika Agrawal | kritika7 | Onboarding & student profiles |
| Manojkumar Mohankumar | mm240 | Matching engine |
| Prathamesh Mulay | pmulay2 | Availability, scheduling, check-in |
| Dhruv Thaker | dthaker3 | Social preferences & feedback |

**Live site:** <https://manojkmohan43.pythonanywhere.com/> (PythonAnywhere, user `manojkmohan43`).

---

## Quick start

Requires **Python 3.11+**. No other services — the database is SQLite.

```bash
git clone https://github.com/manojkmohan5/13_QuadConnect.git
cd 13_QuadConnect

python -m venv .venv
source .venv/Scripts/activate      # Windows Git Bash
# .venv\Scripts\activate           # Windows PowerShell
# source .venv/bin/activate        # macOS / Linux

pip install -r requirements.txt

cp .env.example .env
python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
# paste the output into DJANGO_SECRET_KEY in .env

python manage.py migrate
python manage.py seed_demo_data
python manage.py runserver
```

Open <http://127.0.0.1:8000/>. Students log in with their Illinois NetID once
`MICROSOFT_CLIENT_ID` and `MICROSOFT_CLIENT_SECRET` are in `.env` (see
[Illinois login](#illinois-login)); course staff log in as `tester` on
<http://127.0.0.1:8000/admin/login/> (see [Admin](#admin)). Run the test suite
with `python manage.py test connect` (258 tests).

Since P1-A6, `requirements.txt` also installs `torch` and `transformers` for the
local language model, and since P1-A9 `sentence-transformers` for the embedding
model (about 1 GB in all, mostly `torch`). On Linux, add
`--extra-index-url https://download.pytorch.org/whl/cpu` to get the CPU build
instead of the much larger CUDA one.

**The AI feature** is **Search → ask in plain English**
(<http://127.0.0.1:8000/search/ask/>, signed in). The two models' weights
(`Qwen/Qwen2.5-1.5B-Instruct`, about 3.1 GB, and `BAAI/bge-small-en-v1.5`, about
130 MB) download by themselves into the Hugging Face cache
(`~/.cache/huggingface`) on the first search, never into this repository. To
fetch them ahead of time, so the first search does not wait, run:

```bash
python manage.py download_ai_model
```

`AI_LOCAL_ENABLED=0` in `.env` runs the page without any model (keyword parser
only). See [`README_AI.md`](README_AI.md).

The first command after installing pauses for a while (up to a minute on
Windows) while Matplotlib builds its font cache. That happens once.

`db.sqlite3` **is committed**, because P1-A4 deploys it as-is. It holds only the
seed data (`migrate`, then `seed_demo_data`, on an empty file): no login
sessions, no admin history. So after cloning, `migrate` and `seed_demo_data`
change nothing, and the site works straight away. If a local change dirties
it, rebuild it rather than committing the change:

```bash
rm db.sqlite3 && python manage.py migrate && python manage.py seed_demo_data
```

### Admin

```bash
python manage.py createsuperuser
```

The seed data also ships two superusers, both with password `uiuc12345`:
`mohitg2` and `tester`. (P1-A1 named a different one in two places, so both
exist.) Staff log in with a password only on the admin's own page,
`/admin/login/`; it then opens every page of the site, `/analytics/` included.
Students have no password.

---

## Illinois login

Students log in only with their **University of Illinois account**: the
university's Microsoft Entra ID sign-in, through django-allauth's Microsoft
provider. There is no sign-up form, no student password and no Google
sign-in (`SOCIALACCOUNT_ONLY` in [`settings/base.py`](quadconnect/settings/base.py)).

- **The first login creates the account.** "Log in with your Illinois NetID",
  on the login page and the home page, sends the browser to the university's
  Microsoft login (`login.microsoftonline.com/<university tenant>`, with PKCE
  and the account picker). On the way back, the site reads the student's
  Microsoft Graph profile (scope `User.Read` only) and creates the account,
  named after the NetID. A new student then sets up their profile first.
- **Name and NetID are locked.** The profile form shows the name (given name
  and surname from the university's directory) and the NetID (the part of
  `NetID@illinois.edu` before the @), disabled, so they cannot be changed, and
  Django ignores any value sent for them. Each login brings the directory's
  current name to the profile, and such a profile is marked verified.
- **Illinois accounts only.** The app is registered in the university's
  directory alone (single tenant), and a login whose user name is not
  `@illinois.edu`, such as a guest from another school, is refused.
- **Existing accounts.** The university vouches for its own addresses, so a
  login as `NetID@illinois.edu` opens the account that already has that
  address, a seeded student's for example, rather than making a second one.
- **What is kept** of the Graph profile: `id`, `displayName`, `givenName`,
  `surname`, `mail` and `userPrincipalName` (`KEPT` in
  [`connect/adapters.py`](connect/adapters.py)). allauth also asks for phone
  numbers and job title; they are dropped before anything is saved. The
  privacy page says the same.
- **Staff** (`tester`, `mohitg2`) log in with a password on `/admin/login/`,
  which accepts staff accounts only. Wrong passwords count against allauth's
  rate limit (5 per account in 5 minutes, 10 per IP address a minute).
  Signed out, `/analytics/` goes there.

**Setup.** The app is registered in the University of Illinois directory
(Azure portal → App registrations): single tenant, Microsoft Graph `User.Read`
(delegated). Its redirect URIs are
`https://manojkmohan43.pythonanywhere.com/accounts/microsoft/login/callback/`
and the same path on `http://127.0.0.1` and `http://localhost`, ports 8000,
8001 and 8002. Its client ID and a client secret go in `.env` as
`MICROSOFT_CLIENT_ID` and `MICROSOFT_CLIENT_SECRET`, never in the database,
which is committed; `MICROSOFT_TENANT_ID` defaults to the university's
directory. Without a client, the login page says login is not set up, and
production settings refuse to start. The university lets students consent to
`User.Read` themselves, so the first login asks each student once, with no
admin approval. The client secret expires on 8 December 2027: add a new one
under **Certificates & secrets** before then.

Tests: [`connect/tests_a5.py`](connect/tests_a5.py) plays Microsoft's side of
the login (the token and the Graph profile are mocked), and
[`connect/tests_onboarding.py`](connect/tests_onboarding.py) checks the locked
name and NetID.

---

## P1-A10: AI analytics dashboard

**Live:** <https://manojkmohan43.pythonanywhere.com/analytics/>, staff only: log in as `mohitg2` / `uiuc12345` on the login page it opens.

`/analytics/` monitors **Ask in plain English** in three sections. Each card is titled with the
question it answers:

| Section | Questions | Widgets |
|---|---|---|
| System performance | Q1–Q3: latency over time, consistency, which requests are slower | Median, p95, coefficient-of-variation and fallback tiles; a rolling 7-day median and p95 line; a latency histogram by answer source; a box plot by filters found, with Pearson *r* |
| User behavior | Q4–Q7: how often, when, what kinds of requests, the most common ones | Searches per day with a 7-day moving average; a weekday × hour heat map; a bar chart of filter kinds; a table of top requests |
| Cost | Q8–Q10: cost over time, per request, the costliest requests | Cost per 1,000 searches, cache-savings and prompt-share tiles; a cost-per-day area chart; prompt and completion tokens by filters found; a table of requests by tokens |

- **Logging:** every search writes an `AIRequestLog` row (`log_request()` in
  [`connect/ai_search.py`](connect/ai_search.py)): latency, answer source, filters, students
  found, prompt and completion tokens, and an injection flag.
- **Statistics and charts:** [`connect/analytics.py`](connect/analytics.py), as Vega-Lite specs
  drawn by `static/js/charts.js`. The window (7, 30 or 90 days) ends at the newest log.
- **Data:** `seed_ai_logs` loads six weeks of simulated logs (563 searches) built from P1-A9's
  measured requests; real searches are logged alongside them. The live site has no `torch`, so
  its real searches are keyword-parser answers with no tokens.
- **Cost:** tokens times the price of a hosted model of the same size: $0.10 per million prompt
  tokens and $0.20 per million completion tokens.
- **Report and screenshots:** [`docs/a10/`](docs/a10/). Tests:
  [`connect/tests_a10.py`](connect/tests_a10.py).

---

## Meeting up: real matching

A student signs up for the coming weekend on **Meet** (`/meet/`), one-on-one
(Friend Connect) or in a group (Squad Connect). Matching runs at once, on
every sign-up, decline and withdrawal
([`connect/matching.py`](connect/matching.py)):

- **1-on-1:** the two waiting students who share the most interests (a
  starred one counts double) and are both free at one of the weekend's
  blocks that is at least two hours away.
- **Group:** 4 to 8 waiting students free at the same block who picked the
  same interest, the biggest group first.
- Two students who were in a match together that weekend are never put
  together again that weekend.
- The meetup is at the soonest block they share, at the approved venue with
  room for everyone. It has a check-in code, and an activity that suits what
  they share (Gaming: Board games; Gym: Sports; otherwise Coffee).

Then each student, on the Meet page or the match page
([`connect/meetups.py`](connect/meetups.py)):

1. **Accepts or declines**, until it starts. When everyone left has
   accepted, it is confirmed. A 1-on-1 with a decline, or a group down to
   two, is called off, and the others are matched again. Whoever declines is
   back in the pool, for someone else.
2. **Sees what to do on the home page**: one line says the next step (sign
   up, answer, check in, give feedback).
3. **Checks in** at the venue, from 30 minutes before the start to the end
   of the block. Two check-ins mark the meetup completed.
4. **Gives feedback** once checked in. It is private. Students who both ask
   to stay connected each see the other's Illinois email.
5. **Gets icebreakers**: trivia questions fetched live from the Open Trivia
   Database, on a topic the match's students share.

**Privacy.** A match, its icebreakers and a student's match history are
seen only by the students in it and by staff (`Match.objects.visible_to`).
Staff see every match, and the sign-ups (`MatchRequest`) in Django Admin.

**Try it** with two Illinois accounts, a teammate's for example, in two
browser windows (one of them private).
Give both profiles an interest and a weekend time in common, then sign up on
Meet in both: the second sign-up makes the match. Check-in opens only near
the meetup's time; staff can move a match's time in Django Admin to try it
sooner.

**Not yet:** email or push notices (there is no mail server), and proof
that a student is at the venue (check-in is on trust; the shared code helps
them find each other).

## The interface, rebuilt

Built on `feature/rebuild`, cut from `main` after P1-A9, and drawn again on
`feat/frontend`. No feature was added or removed: every page, route, form and
API answers as before. What changed is how the app looks and is laid out, so
that it reads as the campus meetup app it is.

- **The idea: "QuadPass".** QuadConnect is not a swiping app. A student signs
  up for the weekend and gets one match, with a time, a place and the
  interests they share. So the home page shows a match as a pass to a weekend
  meetup, with a stub where you check in. It then walks through the four steps
  (profile, sign up, pass, check in and rate), the two ways to meet, "Ask in
  plain English", and why it is safe (NetID only, public places, contact only
  if both agree).
- **The look.** A warm off-white page lit by soft orange from the top left
  and blue from the right, with Illini-blue ink and white cards. A word that
  matters in a heading sits on a tilted orange tab. Colour has four jobs, and
  each always sits next to its label:
  - orange is the brand and the main action, and a deeper orange is Squad
    Connect;
  - blue is the ink, the links and Friend Connect;
  - green is free time and "yes" (confirmed, accepted);
  - red is declined, cancelled and errors.
- **The logo.** Four people in a ring, the quad, with heads out and arms joined
  around a spark where they meet. It is flat Illini orange and white on an
  Illini-blue tile, and it is also the favicon
  ([`static/img/logo.svg`](static/img/logo.svg)).
- **The shell.** Signed in, the navigation is a column on the left of a wide
  screen and a tab bar along the bottom of a small one. Feedback, Insights,
  Reports and API sit under **More**. Signed out, the header is a bar.
- **Students are cards.** A tall block at the top shows the student's photo if
  they added one. Otherwise it is filled with the colour of the connection they
  want and shows their initials, large. The name sits over the block, with a
  check for a verified student. Below are their interests and a grid of the
  eight weekend blocks, with the free ones in green. The roster, the search and
  "Ask in plain English" share the card
  ([`_person.html`](connect/templates/connect/_person.html)).
- **A profile** keeps the student's card on the left as the page scrolls. Their
  onboarding answers are on the right as prompts: the question small, the
  answer large.
- **Matches** show their date as a tile and the initials of who is in them. A
  match's page opens with its plan (what, when, where, status and check-in
  code) in the colour of its kind.
- **Campus photos.** The home page and the sign-in pages show six photos in
  [`static/img/campus/`](static/img/campus/): the Main Quad, Altgeld Hall,
  the Alma Mater, the Illini Union in autumn and in summer, and a café
  table. All are public domain or CC0, so they need no credit, and none is
  shown. They are WebP, at most 720 px wide. Text never sits on a bare photo:
  it is on a solid enough panel or chip.
- **Type and icons.** Unbounded for headings, names and figures, and Plus
  Jakarta Sans for everything else. Both are variable fonts under the SIL Open
  Font License 1.1, self-hosted with their licences in `static/fonts/`, so a
  page makes no third-party request. The line icons are from lucide (ISC) and
  are written into the stylesheet.
- **Motion.** A page's main content comes in once, as it scrolls into view.
  On the home page the pass settles in place, and its photo stamp and two
  notes pop in with a spring. With a mouse, the pass tilts a little toward
  the pointer. It is drawn with [Motion](https://motion.dev) 14.12 (MIT), the
  plain-JavaScript build of the Framer Motion library, self-hosted in
  `static/vendor/motion/`. Framer Motion's own components need React, which
  this site does not use. Nothing keeps moving. People who ask their system for
  reduced motion get no motion, and nothing is hidden when JavaScript is off.
- **Accessibility (WCAG 2.1 AA).** Every text colour is measured and listed in
  the stylesheet. A script measured all the text on 22 pages at 1440 px and
  390 px wide: everything reaches 4.5:1 (3:1 for large text). Text on a
  gradient was checked against each colour in the gradient. Lighthouse scores
  accessibility 100 on the home page (signed out and in), the login, the
  roster, a profile, the profile form and a match. Focus is always visible,
  every icon sits next to its label, and every page fits a 320 px screen
  without scrolling sideways.

The design is in [`static/css/quadconnect.css`](static/css/quadconnect.css),
whose first comment explains it.

---

## P1-A9: the AI feature, integrated, designed and evaluated

Parts 2 and 3 were built on `feature/p1-a9-part2-3`, cut from `main` after
P1-A8. Prathamesh Mulay built the improvement and ran the evaluation. Part 1 was
built on `feature/p1-a9-part1`, cut from `feature/p1-a9-part2-3`. The write-up is
[`README_AI.md`](README_AI.md):

- **Part 1:** "Ask in plain English", checked against each rubric step:
  - the feature;
  - the reuse of A6, A7 and A8;
  - where the models run;
  - the flow in the app, with a diagram;
  - a table of 18 guardrails, each with its test.

  Part 1 adds two things to
  [`connect/ai_search.py`](connect/ai_search.py):
  - **A8's embedding model** (`BAAI/bge-small-en-v1.5`, `sentence-transformers`)
    places an interest the language model wrote in its own words on the list by
    meaning: "Painting" becomes Art and "Tech" becomes Technology. On Part 3's 20
    requests, exactly right went from 15 to 17, with no filter added that nobody
    asked for, and the same median time.
  - **A time limit that ends the wait.** A generation stopped at
    `AI_LOCAL_MAX_SECONDS` is not asked again, and the keyword parser answers.

  The measurements are in [`docs/a9_part1/`](docs/a9_part1/). The 29 Part 1 tests
  in [`connect/tests_a9.py`](connect/tests_a9.py) replace both models with
  stand-ins.
- **Part 2:** how "Ask in plain English" and the venue-suggestion check work,
  with two architecture diagrams, and why Qwen2.5-1.5B-Instruct runs the
  search, tied to A6, A7 and A8.
- **Part 3:** the same 20 requests through the live page, before and after one
  improvement. Exactly right went from 11 to 15 of 20, and filters nobody
  asked for from 6 requests to none, at the same median time (3.6 s). The raw
  results are in [`docs/a9_evaluation/`](docs/a9_evaluation/).
- **The improvement:** `check_against_request()` in
  [`connect/ai_search.py`](connect/ai_search.py) checks the model's day, time,
  connection type and college against the request's own words.
  [`connect/tests_a9.py`](connect/tests_a9.py) tests it without loading a model.

The P1-A6 write-up that `README_AI.md` replaced is kept at
[`docs/README_AI_P1-A6.md`](docs/README_AI_P1-A6.md).

## P1-A8: semantic relationships and retrieval

Built on `feature/p1-a8`, cut from `main` after P1-A7. Like P1-A7, it is not part
of the Django app: everything lives in [`rag/`](rag/), a retrieval-augmented
generation (RAG) system that answers students' questions about QuadConnect from
its student handbook.

- [`rag/rag_system.ipynb`](rag/rag_system.ipynb): Part 1, the pipeline.
  - The knowledge base: QuadConnect's student handbook, with 44 paragraphs and
    4,875 words.
  - Three chunking strategies: fixed length, overlapping paragraphs and hybrid.
  - Three BGE embedding models: 384, 768 and 1,024 dimensions.
  - A NumPy vector store with top-k retrieval.
  - Answers from gpt-oss-20b, the same generation model as in A7.
- The same notebook, Part 2, the experiments.
  - Eight test questions, each with its key facts and evidence.
  - All 9 configurations (3 models × 3 strategies): 72 runs, each with its
    retrieved chunks, context quality, answer score, latency and notes.
  - Comparisons of the embedding models and the chunking strategies.
  - A data scaling experiment on three datasets, including a staff and
    developer guide written from the app's code.
- The same notebook, Part 3, failure analysis and improvement.
  - Every key fact of the 72 runs traced to where it was lost, and four
    failures shown in detail.
  - Each failure's causes tested one at a time: the chunking, the model and
    the question's wording.
  - Two fixes measured before and after: retrieving 5 chunks instead of 3,
    which is kept, and a new prompt, which is not.
- The same notebook, Part 4, the system design.
  - What each factor costs at 10,000 users a day: chunk size and top-k set
    the bill; embedding size adds latency, not dollars.
  - RAG against pure prompting and the whole handbook in the prompt, on the
    same questions, and when to use fine-tuning: RAG is the choice.
  - The design for 10,000 users a day, with its diagram.
- [`rag/rag_analysis.md`](rag/rag_analysis.md): the analysis of all four
  parts.
- [`rag/README.md`](rag/README.md): setup and how to run the notebook.

```bash
cd rag
pip install -r requirements.txt     # sentence-transformers, torch, pandas, ...
jupyter nbconvert --to notebook --execute --inplace rag_system.ipynb
```

---

## P1-A7: multi-model AI systems

This assignment is not part of the Django app: everything lives in
[`multi-model/`](multi-model/) and only reuses QuadConnect's data (interests,
colleges, venues, feedback notes) as inputs. Each part was built on its own
branch and merged into `main`: Part 1 on `feature/p1-a7-part-1` (PR #12),
Part 2 on `feature/p1-a7-part-2` (PR #13) and Part 3 on `feature/p1-a7-part-3`
(PR #14).

- [`multi-model/multi_model_system.ipynb`](multi-model/multi_model_system.ipynb):
  - Part 1: the 15 models from P1-A6 benchmarked on 25 prompts (5 prompt
    types × 5). Each reply is scored from 1 to 10 on accuracy, instruction
    adherence, structure and clarity, with tokens per second and latency.
  - Part 2: what every model would cost at six traffic levels, from 1,000 to
    100 million daily users. It compares hosting on AWS GPU machines
    (`g6.4xlarge`, one NVIDIA L4) with Hugging Face's Inference Providers, and
    finds the break-even points. It needs no models and runs in seconds.
  - Part 3: five routing scenarios (normal operation, peak hours,
    high-complexity searches, cost optimization, outages), each with a
    strategy that sends every request to a local or a Hugging Face model. Each
    strategy is evaluated for latency, cost and quality against the same
    situation without it.
- [`multi-model/system_design.md`](multi-model/system_design.md): the design
  write-up, with model selection (Part 1), the cost analysis (Part 2) and the
  routing design (Part 3).
- `multi-model/results/`: every reply (`runs.jsonl`, so a re-run only
  generates what is missing), the full benchmark table (`benchmark_table.csv`),
  our hand-scored spot check (`manual_check.json`), and Part 2's two 90-row
  tables (`local_hosting_costs.csv`, `api_costs.csv`).

```bash
cd multi-model
pip install -r requirements.txt     # torch, transformers, bitsandbytes, pandas, ...
# GROQ_API_KEY in ../.env runs the three models over 15B
jupyter nbconvert --to notebook --execute --inplace multi_model_system.ipynb
```

---

## P1-A6 features

Built on `feature/p1-a6`, cut from `main` after P1-A5. The AI features are
written up in [`docs/README_AI_P1-A6.md`](docs/README_AI_P1-A6.md) (Part 2; `README_AI.md`
until P1-A9). The model lab is
[`llm-test/ai_prototype.ipynb`](llm-test/ai_prototype.ipynb) (Part 1), and the
production reflection is section 3 of
[`docs/notes/notes.txt`](docs/notes/notes.txt) (Part 3). Tests are in
[`connect/tests_a6.py`](connect/tests_a6.py).

- **Ask in plain English** (`/search/ask/`, linked from Search). A local
  Hugging Face model, run by `transformers` inside Django, turns a request such
  as "someone for one-on-one coffee on Sunday around noon" into search filters,
  and the ORM does the searching. The model never sees a student record, and only
  allow-listed filters reach the query. The weights download by themselves on
  the first search; `python manage.py download_ai_model` fetches them ahead of
  time.
- **Automatic check of venue suggestions** (`/locations/`, "Suggest a venue").
  An external API (Groq by default; OpenRouter, Gemini or Hugging Face
  Inference by setting) says whether a suggestion looks like a public, staffed
  place for a student meetup. Staff see the advice in the waiting list and in
  Django Admin, and still approve every venue themselves. Contact details are
  hidden before anything leaves the server.
- **The model lab.** 15 models from the Open LLM Leaderboard, 3 in each of 5
  size categories, tested on 15 fixed requests, plus zero-, one-, few- and
  many-shot prompting (Route A).

One key goes in `.env`: `GROQ_API_KEY` (free at
<https://console.groq.com/keys>), for the venue check and for the notebook's
XL models. Without it, suggestions are saved as "not checked", nothing is
sent anywhere, and the notebook skips its XL category.

## P1-A5 features

> Since December 2026, students log in only with their Illinois account (see
> [Illinois login](#illinois-login)): Google sign-in, the sign-up form and
> student passwords are gone, and staff use `/admin/login/`. The parts below
> describe P1-A5 as it was submitted.

Built on `feature/p1-a5`, cut from `main` after P1-A4. Tests are in
[`connect/tests_a5.py`](connect/tests_a5.py). The public API, its Vega-Lite
chart and its three other uses are written up in
[`docs/a5/README.md`](docs/a5/README.md), with screenshots in
[`docs/screenshots/p1-a5/`](docs/screenshots/p1-a5/).

### Part 1: logins and private pages

Accounts use [django-allauth](https://docs.allauth.org/) on top of Django's
own `auth` app.

- **Pages.** `/accounts/login/`, `/accounts/signup/` and `/accounts/logout/`
  use the site's own templates
  ([`templates/account/`](templates/account/)), not allauth's defaults.
  - Log in takes a username or an email address.
  - Sign up asks for a username, an email address and the password twice.
    A double click on **Create account** sends the form once
    ([`static/js/site.js`](static/js/site.js)). If a second copy still
    reaches the server, it gets the form back with the reason, not an error
    page ([`connect/onboarding.py`](connect/onboarding.py)).
  - Log out is a button in the header that sends a POST, so a link or an
    image on another page cannot sign anyone out.
- **Settings** ([`quadconnect/settings/base.py`](quadconnect/settings/base.py)):
  - `LOGIN_URL = "account_login"`;
  - `LOGIN_REDIRECT_URL = "connect:home"`;
  - `LOGOUT_REDIRECT_URL = "connect:home"`;
  - allauth's `AuthenticationBackend` next to Django's `ModelBackend`.

  There is no mail server, so addresses are not verified by email, and the
  login form has no "Forgot your password?" link. Staff reset passwords in
  Django Admin.
- **Private by default.** Django's `LoginRequiredMiddleware`, extended in
  [`connect/middleware.py`](connect/middleware.py), protects every view that
  is not marked `@login_not_required`. Only the landing page, the privacy
  page, the sign-in pages and `/api/summary/` are marked. A new view is
  private unless someone opens it on purpose.
  - A page sends the visitor to the login page, then back to that page
    (`?next=`).
  - An API endpoint answers `401` with JSON instead, because a program cannot
    fill in a login form.
- **Your profile first.** An account is not yet a student. After a login or
  a sign-up, by password or by Google, a student with no profile goes to
  `/profile/`, wherever they were headed (`AccountAdapter.post_login` in
  [`connect/adapters.py`](connect/adapters.py)). The form asks for their
  name, NetID, college, how they like to meet, their interests and the
  weekend times they are free. Saving opens their profile page, and the same
  form edits it later. Until it is set up, every page says so and links to
  it. Staff are not sent there.
  - A profile is marked verified only when the account has a verified email
    (from a Google sign-in) that is the NetID's `@illinois.edu` address. A
    NetID typed into the form proves nothing.
  - **A photo and a headline**, both optional, show on the student's card,
    their profile and in their matches. A photo is kept as a JPEG of at
    most 800 px, upright, under a random name, and without its metadata
    (a phone photo's can say where it was taken). Replacing or removing it
    deletes the old file. It is served at `/media/...` by a view that needs
    a login, never as a public file. Staff can clear either in Django Admin.
- **Navigation.** Signed out, the header shows only Home, Log in and Sign up,
  and the home page describes the product instead of showing student data.
  Signed in, it shows every section, "Signed in as *username*" (a link to
  your profile, or to setting it up), and Log out.

| Signed out, a request for | gets |
|---|---|
| `/`, `/privacy/`, `/accounts/login/`, `/accounts/signup/` | `200` |
| `/api/summary/` | `200`, JSON |
| any other page | `302` to `/accounts/login/?next=<that page>` |
| any other `/api/` endpoint | `401`, JSON with a link to the login page |

### Part 2: Continue with Google

allauth's Google provider puts **Continue with Google** on the login and
sign-up pages.

- The button submits a POST form with a CSRF token. The sign-in uses PKCE,
  and Google always asks which account to use, so a shared computer never
  signs the next person in as the last one.
- The first Google sign-in creates a QuadConnect account. A Google account
  is never merged into an existing account just because the email addresses
  match. Addresses here are not verified, so that would hand someone's Google
  sign-in to whoever registered their address first. allauth asks that
  person to log in first and connect Google instead.
- Settings: `SOCIALACCOUNT_PROVIDERS` in `base.py`.

The OAuth client's keys come only from the environment: `GOOGLE_CLIENT_ID`
and `GOOGLE_CLIENT_SECRET` in `.env`. They are never stored in the database or
the repository. In development, without them the button is hidden and password
login works as before. Production settings refuse to start without them.

QuadConnect's client lives in the Google Cloud project **QuadConnect**. It
was created on 2026-10-09 and is published (**In production**), so any Google
account can sign in. To set up a client from scratch, in the Google Cloud
console:

1. Create a project.
2. On **Google Auth Platform**, set up the consent screen as **External**.
3. Under **Clients**, create a client of type **Web application**. Add these
   **Authorized redirect URIs**:
   - `https://manojkmohan43.pythonanywhere.com/accounts/google/login/callback/`
   - `http://127.0.0.1:8001/accounts/google/login/callback/`
   - `http://localhost:8001/accounts/google/login/callback/`

   For a local run on another port, add the same two local addresses with
   that port.
4. On **Branding**, add the application home page,
   `https://manojkmohan43.pythonanywhere.com/`, and the privacy policy link,
   `https://manojkmohan43.pythonanywhere.com/privacy/`. Google will not
   publish an app without a privacy policy, and its sign-in screen links to
   it.
5. On **Audience**, click **Publish app**. Until it is published, only the
   test users listed there can sign in. With only the name, email and
   picture asked for, Google needs no review.
6. Put the client ID and secret in `.env`, and restart the server.

Screenshots, all taken on the live site:
[05](docs/screenshots/p1-a5/05_login_page_google.png) the login page,
[06](docs/screenshots/p1-a5/06_signup_page_google.png) the sign-up page,
[07](docs/screenshots/p1-a5/07_nav_signed_out.png) the menu signed out,
[08](docs/screenshots/p1-a5/08_google_signed_in_nav.png) signed in with Google,
[09](docs/screenshots/p1-a5/09_private_api_401.png) a private API's 401, and
[10](docs/screenshots/p1-a5/10_privacy_page.png) the privacy page.

### Part 3: the public API

`GET /api/summary/` is the one endpoint anyone can use: no login, any origin
(`Access-Control-Allow-Origin: *`), and JSON built from the database on every
request. It returns how many verified students picked each interest, and
nothing about any one student. [`docs/a5/README.md`](docs/a5/README.md)
covers the rest:

- the Vega-Lite chart built on it in the editor
  ([`docs/a5/group-13-vega-lite-API-demo.txt`](docs/a5/group-13-vega-lite-API-demo.txt));
- three other uses: a command-line report, a Jupyter notebook and a
  refreshable Excel workbook, each with its code, a screenshot and what it
  found.

### Deployed (2026-10-09)

The live site, <https://manojkmohan43.pythonanywhere.com/>, runs
`feature/p1-a5`, with its database outside the repository (`DJANGO_DB_PATH`).
What was checked there after the deploy:

- **Signed out:** the home, privacy, login, sign-up, Google sign-in and
  password pages open. Private pages redirect to the login page, and private
  APIs answer `401`. Only `/api/summary/` allows other sites to read it.
  HTTPS is forced, with HSTS.
- **Signed in as `tester`:** every page and API answers as it should.
  Pages are sent with `no-store`, and logging out works.
- **Sign-up:** a new account can sign up with a username and password, and
  open private pages. It cannot open the admin. The account was then deleted.
- **Google:** "Continue with Google" with a real Google account goes to
  Google with the production callback, PKCE and an account chooser, then
  comes back signed in ([08](docs/screenshots/p1-a5/08_google_signed_in_nav.png)).
- **Vega-Lite:** `group-13-vega-lite-API-demo.txt`, pasted into the editor
  in a browser that never logged in, draws from the live API with no errors
  or warnings.

---

## P1-A4 features

Built on `feature/p1-a4`, cut from `main` after P1-A3. Screenshots are in
[`docs/screenshots/p1-a4/`](docs/screenshots/p1-a4/) and tests in
[`connect/tests_a4.py`](connect/tests_a4.py), one class per part. No login
was added: authentication comes in P1-A5.

### Part 1: internal API and Vega-Lite charts

**API.** Two GET endpoints in [`connect/api.py`](connect/api.py) return
chart-ready JSON built from the models:

| Endpoint | Returns |
|---|---|
| `GET /api/summary/` | verified students per interest, most picked first (a name used in two categories, like Food, gets its type added): `[{"category": "Food", "count": 4, "type": "Hobby / Interest"}, ...]` |
| `GET /api/summary/matches-per-week/` | matches in each weekly cycle, oldest first: `{"records": [{"date": "2026-07-13", "count": 1, "participants": 2}, ...]}`; a week with no matches is listed with 0 |

Every JSON endpoint sent `Access-Control-Allow-Origin: *`, so the Vega-Lite
editor, or a classmate's chart on another site, could read it. Since P1-A5
only `/api/summary/` does, and every other endpoint needs a login.

**Charts.** Two Vega-Lite v6 specs live in [`connect/specs/`](connect/specs/):
a bar chart of students per interest
([`chart1_bar.vl.json`](connect/specs/chart1_bar.vl.json)) and a line chart of
matches each week ([`chart2_line.vl.json`](connect/specs/chart2_line.vl.json)).
Both load their rows with `"data": {"url": "/api/summary/..."}` and hold no
inline data. Both run in the Vega-Lite editor against the local server
(screenshots 06 and 07).

- **On the site:** `/insights/` shows them as Figures 3 and 4. vega-embed
  draws them in the browser from self-hosted copies of Vega 6.4, Vega-Lite 6.4
  and vega-embed 7.3 ([`static/vendor/vega/`](static/vendor/vega/)). Each has
  a caption, alt text and a table of the same numbers. Without JavaScript the
  server-drawn image shows instead. vega-embed's `...` menu and hover
  tooltips are switched off: the menu's downloads work only with a mouse,
  and the tooltips cannot be dismissed (WCAG 2.1.1 and 1.4.13). The PNG/JPG
  link and the table under each chart give everyone the same.
- **As images:** `/vega-lite/chart1.png` and `/vega-lite/chart2.jpg` (either
  chart works in either format) draw the same spec on the server with
  vl-convert ([`connect/vega_charts.py`](connect/vega_charts.py)). The view
  hands vl-convert the API's rows instead of letting it fetch `data.url`: a
  server that requests its own URL while answering can stall on a host with
  one worker. A render takes about a second, so each image is cached for a
  minute.
- **The spec:** `/vega-lite/chart1.vl.json` serves the spec with `data.url`
  made absolute for whichever host serves it, so it opens in the editor as it
  is, locally now and from the deployed site later.

To open a chart in the editor, paste the JSON from `/vega-lite/chart1.vl.json`
into <https://vega.github.io/editor/>. Chrome may ask before a public page
reads from `127.0.0.1` ("local network access"); allow it, or use the
deployed site.

The files in `connect/specs/` use a relative `data.url`, so one spec works on
every host. Pasted into the editor as they are, they would look for the data
on vega.github.io. To submit or share a spec, use the copy the deployed site
serves, which carries the deployed API's full address:
<https://manojkmohan43.pythonanywhere.com/vega-lite/chart1.vl.json> and
<https://manojkmohan43.pythonanywhere.com/vega-lite/chart2.vl.json>. Screenshots
[18](docs/screenshots/p1-a4/18_vega_editor_deployed_bar.png) and
[19](docs/screenshots/p1-a4/19_vega_editor_deployed_line.png) show both running in the editor
on the deployed API.

Since P1-A5 the spec URLs need a login, and so does the line chart's data.
The bar chart's data is the public API, so that spec still draws in the
editor. The chart built for the editor is now
[`docs/a5/group-13-vega-lite-API-demo.txt`](docs/a5/group-13-vega-lite-API-demo.txt).

Screenshots: [01](docs/screenshots/p1-a4/01_vega_bar_chart.png) bar chart on the site,
[02](docs/screenshots/p1-a4/02_vega_line_chart.png) line chart,
[03](docs/screenshots/p1-a4/03_chart1_png.png) `chart1.png`, [04](docs/screenshots/p1-a4/04_chart2_jpg.png) `chart2.jpg`,
[05](docs/screenshots/p1-a4/05_chart1_spec.png) the served spec,
[06](docs/screenshots/p1-a4/06_vega_editor_bar.png) and [07](docs/screenshots/p1-a4/07_vega_editor_line.png) both specs
in the Vega-Lite editor, [08](docs/screenshots/p1-a4/08_api_summary.png) and
[09](docs/screenshots/p1-a4/09_api_matches_per_week.png) the two endpoints.

### Part 2: external API (icebreakers from Open Trivia DB)

`GET /api/icebreakers/?match=<id>` returns five trivia questions picked for one
match, and `/matches/<id>/icebreakers/` shows the same result as a page,
linked from every match page. Code:
[`connect/icebreakers.py`](connect/icebreakers.py).
[Open Trivia DB](https://opentdb.com/) is free and needs no key.

1. **Our data:** which interests the match's members picked. Members who
   declined the match are left out.
2. **Analytics:** each interest maps to a trivia category, and each category
   scores the number of members it covers. The topic is the category shared
   by the most members (at least two; ties are broken at random). If nothing
   is shared, the topic is General Knowledge.
3. **External data:** `requests.get("https://opentdb.com/api.php",
   params={"amount": 5, "category": ..., "difficulty": "easy", "type": "multiple"},
   timeout=5)`, then `raise_for_status()`.
4. **Processing:** HTML entities are decoded (`Pel&eacute;` becomes `Pelé`),
   and each question's choices are sorted, so the answer is not always in the
   same place.

The response puts both sides together: the member counts per interest, the
topic they picked and why, and the questions. Nothing from Open Trivia DB is
saved: a topic's questions stay in memory for 5 seconds, Open Trivia DB's own
limit, so a quick reload reuses them instead of being turned away. Members
appear only as counts.

| Situation | Status |
|---|---|
| `match` missing or not a whole number | `400`, with how to fix it |
| no match has that id | `404` |
| Open Trivia DB takes more than 5 seconds | `504` |
| Open Trivia DB is busy: it allows one request per 5 seconds from each address (HTTP 429, or `response_code` 5) | `503` with `Retry-After: 5` |
| any other failure: no connection, an HTTP error, a reply we cannot read, no questions | `502` |

Each error comes back as JSON with an `error` message, and is logged. The
page shows the message and still lists the group's interests. The tests
replace `requests.get`, so they never use the network.
Screenshots: [10](docs/screenshots/p1-a4/10_icebreakers_page.png) the page,
[11](docs/screenshots/p1-a4/11_icebreakers_api_counts.png) and [12](docs/screenshots/p1-a4/12_icebreakers_api_questions.png)
the API (counts, then topic and questions), [13](docs/screenshots/p1-a4/13_icebreakers_api_400.png)
a bad parameter, [14](docs/screenshots/p1-a4/14_icebreakers_busy.png) the busy case on the page.

### Part 3: exports and reports

Code: [`connect/reports.py`](connect/reports.py).

- **`/export/students.csv`:** `text/csv`, saved as
  `students_YYYY-MM-DD_HH-MM.csv` in local time. A header row, then one row
  per student profile ordered by name: NetID, name, college, department,
  matching preferences, interests, number of matches, verified, and sign-up
  date. The email address is left out. The file starts with a UTF-8 byte
  order mark, so Excel shows accented names correctly. A cell that starts like a formula
  (`=`, `+`, `-`, `@`) gets a leading apostrophe, so a spreadsheet shows it as
  text instead of running it.
- **`/export/students.json`:** the same rows as
  `{"generated_at": "<ISO timestamp>", "record_count": 8, "students": [...]}`,
  from `JsonResponse(..., json_dumps_params={"indent": 2})`, saved as
  `students_YYYY-MM-DD_HH-MM.json`.
- **`/reports/`** (`reports.html`, in the nav): students per college split by
  Friend and Squad, and matches per venue split into all, completed and
  upcoming. Each table has headers, a totals row and an `{% empty %}` row.
  Above them are a totals line for the site and the **Download CSV** and
  **Download JSON** buttons. The student list links to both files too.

Screenshots: [15](docs/screenshots/p1-a4/15_reports_page.png) Reports,
[16](docs/screenshots/p1-a4/16_downloaded_files.png) the files saved by clicking the two buttons.

### Part 4: static files and deployment prerequisites

- **Static files:** `STATIC_URL = "/static/"`,
  `STATICFILES_DIRS = [BASE_DIR / "static"]` and
  `STATIC_ROOT = BASE_DIR / "staticfiles"` (gitignored). `base.html` loads the
  stylesheet with `{% load static %}` and `{% static %}`, so every page is
  styled; screenshots 10 and 15 show two. The site was run under both
  settings: development with `runserver`, and production after
  `collectstatic` ([17](docs/screenshots/p1-a4/17_production_insights.png): `DEBUG=False`, hashed
  file names).
- **`requirements.txt`:** `pip freeze` from a clean virtualenv: 23 pinned
  packages and nothing else.
- **`.gitignore`:** `.env`, virtualenvs, `__pycache__/` and `*.pyc`,
  `staticfiles/`, logs, and editor and OS files. `db.sqlite3` is committed,
  with seed data only (see [Quick start](#quick-start)); only its `-journal`
  file is ignored.
- **Size:** the installed packages take 318 MB on Linux (measured in CI;
  vl-convert, Matplotlib and NumPy are most of it), and the repository about
  25 MB with its history. CI fails if the packages ever pass 400 MB, which
  keeps the whole site under a 512 MB quota.
- **Clean-up:** ruff passes (no unused imports), there are no `print()`
  calls, every `/api/` route sits in one block of `urls.py`, every template
  extends `base.html`, and the CI smoke test requests every route.

**Deployed (Parts 4.3 and 4.4):** <https://manojkmohan43.pythonanywhere.com/>, on PythonAnywhere's free
plan, user `manojkmohan43`, with `mohitg27` set as teacher. The steps follow
the course:

- the repository cloned to `/home/manojkmohan43/13_QuadConnect`;
- the virtualenv `/home/manojkmohan43/.virtualenvs/myenv-django` (Python
  3.12), with `requirements.txt` installed;
- `collectstatic` run with production settings;
- on the Web tab: the WSGI file loading `quadconnect.settings.production`, the
  virtualenv above, the static mapping `/static/` to
  `/home/manojkmohan43/13_QuadConnect/staticfiles`, and HTTPS forced.

The committed `db.sqlite3` is used as it is, so the optional steps 6 and 7
(migrate, create the instructor account) were not needed: `tester` /
`uiuc12345` logs in to `/admin/`. Every route answers on the live site, the
icebreakers reach Open Trivia DB, and both specs run in the Vega-Lite editor
from the deployed API ([18](docs/screenshots/p1-a4/18_vega_editor_deployed_bar.png),
[19](docs/screenshots/p1-a4/19_vega_editor_deployed_line.png)).

---

## P1-A3 features

Everything below was added in P1-A3 and merged into `main` on 2026-09-28
(PR #6). Each section of the assignment maps to one area of the code, and each
has screenshots in
[`docs/screenshots/p1-a3/`](docs/screenshots/p1-a3/) and tests in
[`connect/tests.py`](connect/tests.py).

### 1. URL linking and navigation

Every page shares one navigation bar in `base.html`, built entirely with
`{% url %}`, and the current section is highlighted and marked with
`aria-current`. Students, matches and venues each have a detail page at
`/students/<pk>/`, `/matches/<pk>/` and `/locations/<pk>/`; every list row, the
home page's recent matches and the detail pages themselves link to one another
through each model's `get_absolute_url()`, so every URL pattern is written once,
in `urls.py`. The flow is models (`get_absolute_url()` calls `reverse()`) →
urls (named routes with `<int:pk>`) → views (`DetailView`) → templates
(`{{ match.get_absolute_url }}`).
Screenshots: [01](docs/screenshots/p1-a3/01_home.png), [02](docs/screenshots/p1-a3/02_nav_active_state.png), [03](docs/screenshots/p1-a3/03_detail_via_link.png).

### 2. ORM queries: search with GET and POST

`/search/` (`StudentSearchView`) has two forms. **Search the roster** is a GET
form: name or interest (`full_name__icontains`, and
`interest_links__interest__name__icontains` across two relations), college and
connection type (`__exact`), and "has met at" a venue
(`match_participations__match__location__name__exact`, three relations).
Because it is GET, a search is a URL that can be bookmarked or shared. **Look up
a NetID** is a POST form with `{% csrf_token %}` (`net_id__iexact`), so the
NetID stays out of the URL, browser history, server logs and `Referer`. Below
the results the page shows a total (`aggregate(Count, Avg)`) and grouped
summaries (`values("college").annotate(Count(...))`, interests ranked by
`annotate(Count("profile_links"))`), every loop with an `{% empty %}` branch.
Screenshots: [04](docs/screenshots/p1-a3/04_search_get_results.png), [05](docs/screenshots/p1-a3/05_search_aggregates.png), [06](docs/screenshots/p1-a3/06_search_post_lookup.png).

### 3. Static files and UI

The design lives in [`static/css/quadconnect.css`](static/css/quadconnect.css),
loaded in `base.html` with `{% load static %}` and `{% static %}`, alongside the
logo (`static/img/logo.svg`) and the self-hosted fonts (`static/fonts/`).
**UI note:** as built for P1-A3, the design was a dark header with a
four-quadrant logo, an orange accent used sparingly, white cards on a warm
grey page, and Inter throughout. The stylesheet has since been rewritten; see
[The interface, rebuilt](#the-interface-rebuilt). Every colour pair meets WCAG 2.1 AA
contrast, focus is always visible, there is a skip link, and every page fits a
375 px phone screen. WhiteNoise serves the files in development and
production; in production they are stored under content-hashed names for
cache busting (see [Running in development vs production](#running-in-development-vs-production)).
Screenshots: [07](docs/screenshots/p1-a3/07_css_applied.png), [08](docs/screenshots/p1-a3/08_cache_busting_page.png), [09](docs/screenshots/p1-a3/09_cache_busting_file.png).

### 4. Charts with Matplotlib

`/insights/` shows two charts drawn from ORM aggregations: a stacked bar chart
of students per college by connection type, and a pie chart of interest
selections by category, each with a title, labels and a legend. Each image is
its own endpoint (`/insights/students-by-college.png`,
`/insights/interest-categories.png`) that draws on a `matplotlib.figure.Figure`,
saves into a `BytesIO` buffer and returns `HttpResponse(content_type="image/png")`.
The page gives each chart a caption, alt text and a data table, all built from
the same rows. Code: [`connect/charts.py`](connect/charts.py).
Screenshots: [10](docs/screenshots/p1-a3/10_insights_page.png), [11](docs/screenshots/p1-a3/11_insights_pie_and_table.png), [12](docs/screenshots/p1-a3/12_chart_png_endpoint.png).

### 5. Forms on a class-based view

`/locations/` (`CampusLocationListView`, a base `View`) now handles both
methods. **GET** reads the `?setting=` and `?seats=` filters. **POST** submits
"Suggest a venue" (`CampusLocationSuggestionForm`, a `ModelForm` with
`{% csrf_token %}`): it saves the venue as unapproved, shows a success message
and redirects (Post/Redirect/Get). An invalid form re-renders with an error
summary and a message next to each field. `is_approved` is not a form field,
so no request can approve its own suggestion; staff approve in Django Admin.
Screenshots: [13](docs/screenshots/p1-a3/13_form_post_errors.png), [14](docs/screenshots/p1-a3/14_form_post_success.png).

### 6. JSON API

A read-only API over public data. Documentation with live examples is at
[`/api/`](http://127.0.0.1:8000/api/); code in [`connect/api.py`](connect/api.py).

| Endpoint | View | Query parameters | Returns |
|---|---|---|---|
| `GET /api/locations/` | `LocationListAPI` (class-based) | `setting=indoor\|outdoor`, `min_seats=<int>` | approved venues, `application/json` |
| `GET /api/matches/` | `match_list_api` (function-based) | `week=YYYY-MM-DD`, `type=FRIEND\|SQUAD`, `status=PROPOSED\|CONFIRMED\|COMPLETED\|CANCELLED` | the match schedule, `application/json` |
| `GET /api/locations.txt` | `location_list_text` (function-based) | same as `/api/locations/` | the same venues, `text/plain; charset=utf-8` |

Every JSON list has the shape `{"count", "filters", "results"}`, and each result
carries a `url` to its page on the site. A bad parameter is never ignored: the
response is `400` with each bad parameter and how to fix it.

```text
GET /api/locations/?setting=indoor&min_seats=10

{
  "count": 1,
  "filters": {"setting": "indoor", "min_seats": 10},
  "results": [
    {"id": 1, "name": "Illini Union", "street_address": "1401 W Green St, Urbana",
     "arrival_note": "Main entrance, ground floor lobby", "setting": "indoor",
     "capacity": 12, "matches_hosted": 1, "url": "http://127.0.0.1:8000/locations/1/"}
  ]
}
```

**HttpResponse vs JsonResponse.** `JsonResponse` serialises a dict (dates and
decimals included) and sends `Content-Type: application/json`, so a client
parses it as data. `HttpResponse` sends whatever string it is given, labelled
`text/html` unless told otherwise; `/api/locations.txt` sends the same venues as
`text/plain`. The API never returns student names, NetIDs, emails, check-in
codes, feedback or unapproved venues.
Screenshots: [15](docs/screenshots/p1-a3/15_api_locations_json.png), [16](docs/screenshots/p1-a3/16_api_matches_json.png), [17](docs/screenshots/p1-a3/17_api_bad_param_400.png), [18](docs/screenshots/p1-a3/18_api_text_plain.png), [19](docs/screenshots/p1-a3/19_api_docs_mime.png).

---

## Running in development vs production

Settings are split into a package. Pick an environment with
`DJANGO_SETTINGS_MODULE`.

| | Module | `DEBUG` | `ALLOWED_HOSTS` | Static files |
|---|---|---|---|---|
| Development | `quadconnect.settings.development` | `True` | localhost, 127.0.0.1 | served from `static/` |
| Production | `quadconnect.settings.production` | `False` | **required** from `.env` | hashed copies in `staticfiles/` |

`manage.py` defaults to development; `wsgi.py` and `asgi.py` default to
production, so a real deployment cannot accidentally boot with `DEBUG=True`.

```bash
# development (default)
python manage.py runserver

# production settings locally: collect the hashed static files first
export DJANGO_SETTINGS_MODULE=quadconnect.settings.production
python manage.py collectstatic --noinput
python manage.py runserver

# production deployment checklist
python manage.py check --deploy
```

**Cache busting.** In production, `collectstatic` writes each static file a
second time under a name that includes a hash of its contents
(`quadconnect.css` → `quadconnect.<hash>.css`, for example
`quadconnect.9d7082daf6a5.css` in screenshots 08 and 09) and records the mapping in
a manifest; `{% static %}` looks names up there. WhiteNoise serves hashed files
with `Cache-Control: max-age=315360000, public, immutable`, so browsers cache
them for good, and any edit produces a new name, so no browser can keep a stale
stylesheet after a deploy. `staticfiles/` is gitignored.

Production **fails fast**: if `DJANGO_ALLOWED_HOSTS` is unset it raises at
startup rather than silently serving any `Host` header. Set
`DJANGO_SECURE_SSL=1` behind real TLS to switch on HSTS, the SSL redirect and
secure cookies — with that flag, `check --deploy` reports zero issues.

---

## Deploying

The site runs on PythonAnywhere (see P1-A4, Part 4). These are the steps it
followed, and what any other host would need:

1. Python 3.11 or newer, and the code:
   `git clone https://github.com/manojkmohan5/13_QuadConnect.git`.
2. A virtualenv with the pinned packages. On a host with a small disk quota,
   skip pip's cache, which would otherwise keep a second copy of every
   package:

   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install --no-cache-dir -r requirements.txt
   ```

3. Environment variables, in `.env` or the host's settings:
   `DJANGO_SECRET_KEY` (a new one), `DJANGO_SETTINGS_MODULE=quadconnect.settings.production`,
   `DJANGO_ALLOWED_HOSTS=<the site's domain>`, and `DJANGO_SECURE_SSL=1` once
   the site is served over HTTPS. That flag also makes Django trust the host's
   `X-Forwarded-Proto` header. Without it, Django thinks requests arrive over
   `http`, so the chart specs would send an HTTPS page to `http://` data,
   which browsers block, and the Illinois login would send Microsoft an
   `http://` callback address that is not registered. Also set
   `MICROSOFT_CLIENT_ID` and `MICROSOFT_CLIENT_SECRET` (see
   [Illinois login](#illinois-login)).
4. `python manage.py collectstatic --noinput`, then
   `python manage.py check --deploy`.
5. The WSGI application `quadconnect.wsgi:application`, which defaults to the
   production settings. If the host serves static files itself, map `/static/`
   to `staticfiles/`; if not, WhiteNoise serves them.
6. The database: copy the committed `db.sqlite3` outside the repository,
   then point `DJANGO_DB_PATH` at the copy in `.env`. `migrate` finds
   nothing to do, and the course accounts `tester` and `mohitg2` (password
   `uiuc12345`) are in it. The live site's accounts then never touch git.
   Photos likewise: point `DJANGO_MEDIA_ROOT` at a folder beside it, such as
   `~/quadconnect-data/media`. Do not map `/media/` as a static folder: the
   app serves photos itself, to signed-in users only.

Two things to check on the host:

- **Outbound HTTPS to `opentdb.com`**, for the icebreakers, and to
  `login.microsoftonline.com` and `graph.microsoft.com`, where the Illinois
  login trades Microsoft's code for the student's profile. PythonAnywhere's
  free plan only reaches sites on its allowlist, and all three are on it. Without opentdb.com, the icebreakers page says the questions
  could not be loaded, and the rest of the site works.
- **Memory:** a worker uses about 90 MB with the site loaded, and about 170 MB
  once it has drawn chart images, because vl-convert's renderer starts with
  the first image (measured on Windows). That first image takes a few
  seconds; later ones take about one.

After deploying, `/vega-lite/chart1.vl.json` points `data.url` at the deployed
API by itself, so the spec can be pasted into the Vega-Lite editor as it is.

**The local model on a small host (P1-A6).** `torch` and `transformers` do not
fit PythonAnywhere's free plan (512 MB), and the live site does not need them:
without them, "Ask in plain English" says the model is not available and uses
its keyword parser, and the venue check needs only `requests`. So on that host,
do not reinstall `requirements.txt` for P1-A6 (no web package changed);
`git pull`, `migrate` and `collectstatic` are enough.

**Updating the PythonAnywhere site.** In a Bash console there:

```bash
cd ~/13_QuadConnect && git pull
workon myenv-django
pip install --no-cache-dir -r requirements.txt   # when requirements.txt changed
export DJANGO_SETTINGS_MODULE=quadconnect.settings.production
python manage.py migrate                         # when a migration was added
python manage.py collectstatic --noinput
```

Then press **Reload** on the Web tab. The live database is
`/home/manojkmohan43/quadconnect-data/db.sqlite3` (`DJANGO_DB_PATH` in the
server's `.env`), outside the repository. So `git pull` never touches the
accounts people create, and the repository's `db.sqlite3` stays the seed copy.
Never copy the live file back into the repository. A free web app also has to
be extended on the Web tab once a month.

---

## Continuous integration

Every push to the branch the current work is built on (now
`feat/login-fixes-ai-refinements`) runs one GitHub Actions check, **Deploy / test (push)**,
defined in [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml). Its
single job runs, in order (with `AI_LOCAL_ENABLED=0` and `AI_EMBED_ENABLED=0`,
so CI never downloads a model; the tests replace both):

1. `pip install -r requirements.txt` with the CPU build of `torch`, then a check
   that the web app's packages stay under 400 MB, so the site fits a 512 MB
   host (the local model's stack, which that host does not install, is not
   counted)
2. `ruff check .` (rules in [`ruff.toml`](ruff.toml))
3. `manage.py check`, and `makemigrations --check` (no model change without a migration)
4. checks on the committed `db.sqlite3`: fully migrated, and seed data only
   (no login sessions, no admin history, no unapproved venues, no password
   other than the two course accounts', no stored OAuth client, and the
   `tester` login works)
5. `verify_constraints`, then the test suite (`manage.py test connect`)
6. `check --deploy` and `collectstatic` with production settings
7. a smoke test that boots the production build:
   - signed out, 19 URLs: the public ones open, sign-up and password reset
     are gone (`404`), pages redirect to the login page, and APIs answer `401`;
   - it then logs in as `tester` through the staff login form
     (`/admin/login/`), as a browser would;
   - signed in, it checks the status and Content-Type of 34 URLs, at least
     one for every route;
   - it also checks the hashed stylesheet's `immutable` cache header and the
     four hashed scripts the Insights page loads.

The workflow generates a throwaway `SECRET_KEY` for each run, so no repository
secret is needed.

`main` receives code only by merging the assignment's branch through a pull
request, after the branch head has passed the check. P1-A3 reached `main` this
way in PR #6 (2026-09-28), P1-A4 in PR #9 (2026-10-05), P1-A5 in PR #10
(2026-10-12), P1-A6 in PR #11 (2026-10-19), P1-A7 in PRs #12 to #14
(2026-10-26 and 2026-11-03), P1-A8 in PR #15 (2026-11-08) and P1-A9 in PR #16
(2026-11-09), each from its assignment's branch. The workflow does not run on `main` itself, so `main`'s merge commits show no check
of their own; to run it there too, add `main` to its `on: push: branches:` line.

---

## Environment variables

Copy `.env.example` → `.env`. `.env` is gitignored and must never be committed.

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Django signing key. Required. |
| `DJANGO_SETTINGS_MODULE` | Which settings module to load. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated. Required in production. |
| `DJANGO_SECURE_SSL` | `1` behind TLS: HSTS, SSL redirect, secure cookies. |
| `MICROSOFT_CLIENT_ID` | The Illinois login's app (client) ID. Required in production. Empty in development, the login page says login is not set up. |
| `MICROSOFT_CLIENT_SECRET` | That app's client secret. Required when `MICROSOFT_CLIENT_ID` is set. |
| `MICROSOFT_TENANT_ID` | Optional: the directory to log in to. Default: the University of Illinois's. |
| `DJANGO_DB_PATH` | Optional: the SQLite file to use. Unset, the committed `db.sqlite3`; the live site keeps its own outside the repository. |
| `DJANGO_MEDIA_ROOT` | Optional: where profile photos are kept. Unset, `media/` here (git ignores it); the live site keeps them outside the repository. |
| `MAPS_API_KEY` | Placeholder for the Screen 8 campus map. Dummy value. |
| `AI_LOCAL_ENABLED` | `1` (default) runs the local model for "Ask in plain English"; `0` uses only its keyword parser. |
| `AI_LOCAL_MODEL` | Hugging Face id of that model, downloaded on first use. Default `Qwen/Qwen2.5-1.5B-Instruct`. |
| `AI_LOCAL_MAX_SECONDS` | Longest a model answer may take, in seconds. Default `60`. Past it, the keyword parser answers. |
| `AI_EMBED_ENABLED` | `1` (default) places an interest the model wrote in its own words on the list by meaning (P1-A9); `0` matches by spelling only. |
| `AI_EMBED_MODEL` | Hugging Face id of that embedding model, downloaded on first use. Default `BAAI/bge-small-en-v1.5`. |
| `AI_API_PROVIDER` | The venue check's API: `groq` (default), `openrouter`, `gemini` or `huggingface`. |
| `GROQ_API_KEY` | Key for that provider (or `OPENROUTER_API_KEY`, `GEMINI_API_KEY`, `HF_TOKEN`, or `AI_API_KEY` for any). Without one, nothing is sent. |
| `AI_API_MODEL` | Optional: another model of that provider. |
| `HF_TOKEN` | Optional Hugging Face token: faster model downloads, and the key for `AI_API_PROVIDER=huggingface`. |

---

## URL map

| Path | Name | View | Added |
|---|---|---|---|
| `/` | `connect:home` | FBV, `render()` | A2 |
| `/privacy/` | `connect:privacy` | FBV, `render()`; public | A5 |
| `/profile/` | `connect:profile` | FBV, GET + POST; set up or edit your own profile | login fixes |
| `/media/<path>` | `connect:media` | FBV; a profile photo, to signed-in users only | profile photo |
| `/meet/` | `connect:meet` | FBV, GET + POST; sign up for the weekend, see your match | matching |
| `/students/` | `connect:student-list` | Generic CBV (`ListView`) | A2 |
| `/students/<pk>/` | `connect:student-detail` | Generic CBV (`DetailView`) | A2 |
| `/search/` | `connect:student-search` | Base CBV (`View`), GET + POST | A3 |
| `/search/ask/` | `connect:student-ask` | FBV, `render()`; a local language model reads the request | A6 |
| `/matches/` | `connect:match-list` | FBV, `render()` | A2 |
| `/matches/<pk>/` | `connect:match-detail` | Generic CBV (`DetailView`) | A3 |
| `/matches/<pk>/icebreakers/` | `connect:match-icebreakers` | FBV, `render()`; calls Open Trivia DB | A4 |
| `/matches/<pk>/answer/` | `connect:match-answer` | FBV, POST only: accept, decline, check in | matching |
| `/matches/<pk>/feedback/` | `connect:match-feedback` | FBV, GET + POST; after checking in | matching |
| `/locations/` | `connect:location-list` | Base CBV (`View`), GET + POST | A2, POST in A3 |
| `/locations/<pk>/` | `connect:location-detail` | Generic CBV (`DetailView`) | A3 |
| `/feedback/summary/` | `connect:feedback-summary` | FBV, `HttpResponse` | A2 |
| `/insights/` | `connect:insights` | FBV, `render()` | A3 |
| `/insights/students-by-college.png` | `connect:chart-students-by-college` | FBV, `image/png` | A3 |
| `/insights/interest-categories.png` | `connect:chart-interest-categories` | FBV, `image/png` | A3 |
| `/reports/` | `connect:reports` | FBV, `render()` | A4 |
| `/export/students.csv` | `connect:export-students-csv` | FBV, `HttpResponse` (text/csv, attachment) | A4 |
| `/export/students.json` | `connect:export-students-json` | FBV, `JsonResponse` (attachment) | A4 |
| `/api/` | `connect:api-docs` | FBV, `render()` | A3 |
| `/api/locations/` | `connect:api-locations` | Base CBV, `JsonResponse` | A3 |
| `/api/matches/` | `connect:api-matches` | FBV, `JsonResponse` | A3 |
| `/api/locations.txt` | `connect:api-locations-text` | FBV, `HttpResponse` (text/plain) | A3 |
| `/api/summary/` | `connect:api-summary` | FBV, `JsonResponse` | A4 |
| `/api/summary/matches-per-week/` | `connect:api-summary-matches-per-week` | FBV, `JsonResponse` | A4 |
| `/api/icebreakers/` | `connect:api-icebreakers` | FBV, `JsonResponse`; calls Open Trivia DB | A4 |
| `/vega-lite/<chart>.vl.json` | `connect:vega-spec` | FBV, `JsonResponse` | A4 |
| `/vega-lite/<chart>.png`, `.jpg` | `connect:vega-image` | FBV, `image/png` or `image/jpeg` | A4 |
| `/accounts/login/` | `account_login` | django-allauth, template `account/login.html`: the Illinois login | A5 |
| `/accounts/logout/` | `account_logout` | django-allauth, POST to log out | A5 |
| `/accounts/microsoft/login/` | `microsoft_login` | django-allauth, POST: sends the browser to the university's Microsoft login | Illinois login |
| `/accounts/microsoft/login/callback/` | `microsoft_callback` | django-allauth: Microsoft sends the browser back here | Illinois login |
| `/admin/` | — | Django Admin; `/admin/login/` is the staff password login | A1 |

Every route of the app is named and namespaced under `connect`, so templates
reverse them with `{% url 'connect:match-list' %}` rather than hard-coding
paths. `/accounts/` holds a few more of allauth's pages (connected accounts,
login errors); the table lists the ones the site uses.

**Access (since P1-A5).** Every route needs a login except `/`, `/privacy/`,
`/api/summary/` and the login pages under `/accounts/`. `/admin/` has its
own login, for staff.

---

## Project layout

```
13_QuadConnect/
├── manage.py                     defaults to development settings
├── requirements.txt              pip freeze: 68 pinned packages, torch, transformers and sentence-transformers included
├── README_AI.md                  P1-A9 Parts 1-3: the integration, workflow, architecture, model choice and evaluation
├── llm-test/                     P1-A6 model lab: ai_prototype.ipynb, its extra requirements, results/
├── multi-model/                  P1-A7 (not Django): multi_model_system.ipynb, system_design.md, requirements, results/
├── rag/                          P1-A8 (not Django): rag_system.ipynb, rag_analysis.md, README, requirements, data/, results/
├── db.sqlite3                    committed: seed data only (P1-A4 deploys it)
├── templates/                    site-wide templates
│   ├── account/                  login and logout pages, the Illinois login button (allauth)
│   └── allauth/                  puts allauth's other pages in base.html
├── ruff.toml                     lint rules, shared by CI and local runs
├── .github/workflows/deploy.yml  CI: the one "Deploy / test" check
├── .env.example                  committed; copy to .env
├── static/                       site-wide static files ({% static %})
│   ├── css/quadconnect.css       the whole design, and the icons as masks
│   ├── img/                      logo.svg (header and favicon); campus/, six campus photos (public domain, CC0)
│   ├── fonts/                    Unbounded and Plus Jakarta Sans (SIL Open Font License)
│   ├── js/site.js                the "More" menu, each page's entrance, the home page's pass
│   ├── js/charts.js              draws the Vega-Lite charts (vega-embed)
│   └── vendor/                   vega/ (BSD-3-Clause), motion/ (MIT), lucide/ (ISC licence of the icons)
├── docs/
│   ├── wireframes/v1/            9 screens + flow, exported as PNG
│   ├── branching_strategy/       diagram.png + branching.md
│   ├── notes/notes.txt           weekly log, view register, P1-A3 and P1-A6 answers
│   ├── build_tasks/              per-developer build instructions (A2)
│   ├── screenshots/              A2 evidence; p1-a3/, p1-a4/ and p1-a5/
│   ├── a5/                       the public API's chart and its three other uses
│   ├── a9_part1/                 P1-A9 Part 1: measurements of the embedding step, and measure.py
│   ├── a9_evaluation/            P1-A9 Part 3: the raw before and after results
│   ├── README_AI_P1-A6.md        the P1-A6 AI write-up: setup, guardrails, measurements
│   ├── er_diagram.pdf
│   └── data_model_notes.md       why each model and on_delete exists
├── quadconnect/
│   ├── settings/
│   │   ├── base.py               shared; reads .env; static + WhiteNoise
│   │   ├── development.py        DEBUG=True
│   │   └── production.py         DEBUG=False, security headers, hashed static
│   ├── urls.py  wsgi.py  asgi.py
└── connect/                      the one domain app
    ├── models.py                 9 models; get_absolute_url() on 3
    ├── views.py                  pages, detail views, search, venue suggestions
    ├── forms.py                  search, NetID lookup, venue suggestion, login
    ├── middleware.py             login required everywhere; 401 for the API
    ├── charts.py                 Matplotlib charts and the Insights page
    ├── api.py                    JSON API, chart data, and the docs page
    ├── vega_charts.py            Vega-Lite specs and their PNG/JPG images
    ├── specs/                    the two Vega-Lite specs (.vl.json)
    ├── icebreakers.py            Open Trivia DB questions for a match
    ├── reports.py                reports page, CSV and JSON exports
    ├── ai_search.py              "Ask in plain English": the local models and their guardrails
    ├── ai_venues.py              the external API that checks venue suggestions
    ├── tests.py                  45 tests, one class per P1-A3 section
    ├── tests_a4.py               42 tests, one class per P1-A4 part
    ├── tests_a5.py               23 tests: access, navigation, the staff login, the Illinois login
    ├── tests_a6.py               61 tests: the local model's pipeline, the API check, hygiene
    ├── tests_a9.py               37 tests: the embedding step, the time limit and the page (Part 1); the request check (Part 3)
    ├── urls.py                   all routes named
    ├── admin.py                  all 9 models registered, with inlines
    ├── templates/connect/        base.html, shared entity_list.html, pages; _person.html (a student's card),
    │                             _weekend.html (the free-time grid)
    └── management/commands/
        ├── seed_demo_data.py     idempotent sample data
        ├── verify_constraints.py proves constraints and on_delete rules
        └── download_ai_model.py  fetches both local models ahead of the first search
```

---

## Data model

Nine models in `connect/models.py`, each mapping to a screen in the
wireframes. The ninth, `MatchRequest`, is a student's sign-up for one
weekend's matching (`StudentProfile` 1-N `MatchRequest`, one per weekend). Full rationale — every field, every `on_delete`, every constraint —
is in [`docs/data_model_notes.md`](docs/data_model_notes.md); the diagram is
[`docs/er_diagram.pdf`](docs/er_diagram.pdf).

```
auth.User 1─1 StudentProfile 1─N AvailabilitySlot
                   │ 1
                   N ProfileInterest N─1 Interest
                   │                      │ (SET_NULL, activities only)
                   │ (PROTECT)            │
                   N                      │
            MatchParticipant N─1 Match ───┘
                   │ 1              │ N
                   1                1
        ExperienceFeedback    CampusLocation
```

Verify the constraints and delete rules at any time:

```bash
python manage.py verify_constraints     # 11/11 checks
```

Each check runs inside a transaction that is rolled back, so it never mutates
the database.

---

## Contributing

Read [`docs/branching_strategy/branching.md`](docs/branching_strategy/branching.md)
first. In short: branch from `main`, keep each change in its own section of
`views.py`, commit in small conventional steps (`feat:`, `fix:`, `docs:`), run
`ruff check .` and `python manage.py test connect` before pushing, and merge
one branch at a time.

```bash
git switch main && git pull
git switch -c feature/<area>
# … work, commit in small meaningful steps …
git push -u origin feature/<area>
```

Per-developer build instructions from P1-A2 live in
[`docs/build_tasks/`](docs/build_tasks/).

---

## Tech

Django 5.2.17 · Python 3.11 · SQLite · django-allauth 65.19 · `python-dotenv` · WhiteNoise 6.12 ·
Matplotlib 3.11 · Vega-Lite 6.4 (vega-embed in the browser, vl-convert on the
server) · `requests`. No JavaScript framework, no CSS framework, no build step:
server-rendered Django templates, one stylesheet, and one short script that
draws the Vega-Lite charts.

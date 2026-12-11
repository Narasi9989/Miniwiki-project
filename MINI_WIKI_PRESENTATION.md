# Mini Wiki: Presentation Guide

For: a delivery manager and a senior architect.
Speakers: three team members (Member 1, Member 2, Member 3).

How to use this file:

- Read it once from top to bottom.
- Then say each part in your own words. You do not need to read it word for word.
- The split between the three members is only a suggestion. Each member should fill in their own line, "My contribution was …", with what they really built or changed.

---

## 1. Opening and project summary

**Opening (anyone can say this):**

> "Good morning. Today we will show you Mini Wiki. It is a knowledge base for a team. People write guides, runbooks and policies in one place. Other people can then find them, read them and trust that they are up to date. We will explain what it does, how it is built, and its limits. Then we will show a short demo."

**Project summary in six lines:**

- Mini Wiki is a web application where a team keeps its knowledge as articles.
- There are three roles: **Admin**, **Editor** and **Viewer**. Each role can do different things.
- Articles have a life cycle: draft, in review, published, needs update, archived. Every change is saved in the article's history.
- People can comment, mention each other, get notifications, and see live updates while a page is open.
- Search can find articles by words, by meaning, or both, with filters.
- Optional AI features (ask the wiki, summarise, help with writing) run on a local AI tool called **Ollama**, so wiki text stays on the computer.

---

## 2. How the application is built (plain language)

**The honest summary:** Mini Wiki is **one application organised into modules**. It is **not** a set of microservices. (A microservice is a separate program that runs and is deployed on its own.) Here, everything on the server runs as **one backend program**.

It has three parts:

| Part | What it is | Technology | In simple words |
|---|---|---|---|
| Frontend | What people see in the browser | React (built with Vite) | The screens, buttons and forms |
| Backend | The server program | FastAPI (Python) | Checks who you are, applies the rules, reads and writes data |
| Database | Where data is stored | SQLite (one file: `backend/mini_wiki.db`) | Users, articles, history, comments and the rest |

**How a request travels:**

1. You click something in the browser. The frontend sends a request to the backend, for example "save this article". The address starts with `/api/...`.
2. The backend checks your **login token**. (A token is a signed pass the server gave you when you logged in.)
3. The backend checks your **role**: are you allowed to do this?
4. The backend's code for that area applies the business rules and talks to the database.
5. The backend sends the answer back. The screen updates.

**How the backend code is organised (layers):**

- **Routers:** the "front desk". They receive the request and check login and role.
- **Services:** the "rules". For example, "a Viewer cannot see drafts" or "save the old version before changing an article".
- **Repositories:** the "filing clerks". They read and write the database.
- **Schemas:** the "forms". They check that the data sent in is complete and valid.

**Feature modules inside the one backend:** auth (login), users, articles, categories, tags, collections, collaboration (comments, reviews, notifications), knowledge (search, health, analytics, templates), AI, admin settings, and live updates.

**Live updates channel:** besides normal requests, each browser tab keeps one open **WebSocket** connection to the backend (`/api/live`). A WebSocket is a line that stays open, so the server can push a message the moment something changes.

---

## 3. Speaking sections (suggested split)

### Member 1: Purpose, frontend, pages and user experience

**Topics:**

- Why we built Mini Wiki, and who uses it
- Main pages and navigation
- Look and feel (Outline-style design, light and dark mode)
- Loading, empty and error states; mobile layout

**Script:**

> "Teams lose time looking for answers. The answer is often in someone's head, in an old chat, or in a file nobody can find. Mini Wiki puts that knowledge in one place.
>
> There are three kinds of users. Viewers read and search. Editors write and keep pages up to date. Admins also manage people and settings.
>
> The frontend is a React application. It runs in the browser and talks to our backend.
>
> On the left is a sidebar, like the tool Outline. At the top are Home, Search and Drafts. Under that are the Collections. A collection is a group of related articles, like 'Onboarding Hub' or 'Runbooks'. When you open a collection, its documents appear underneath it in the sidebar. Then there is 'New doc', the workspace pages, and Archive. At the bottom are Trash, Import docs, Invite people, and your account menu with the notification bell.
>
> The main pages are:
>
> - Home, with tabs for recently viewed, recently updated and created by me.
> - The article page.
> - The editor, for creating and editing.
> - The collection page, with tabs like Popular, Recently updated and A to Z.
> - Search.
> - The Dashboard.
> - Saved and recent.
> - Notifications and Activity.
> - The review queue.
> - Analytics and Knowledge health.
> - The Admin panel and user management.
> - Trash.
>
> Press Ctrl+K anywhere to open quick search.
>
> On the article page, the title and text are in a clean reading column. On the right are the table of contents, related articles and details. Actions such as publish, archive or delete are in a '…' menu. You only see the actions your role allows.
>
> We also took care of the small things. Every list shows a loading state, an empty state and an error state with 'Try again'. The layout works on a phone. There is a dark mode, and the sign-in and landing pages share the same style.
>
> Now Member 2 will explain what happens behind the screens."

**Fill in:** My contribution was [what I actually built or changed].

**Handoff:** "Member 2, over to you for the backend, roles and data."

---

### Member 2: Backend, login and roles, database, articles, reviews and history

**Topics:**

- The FastAPI backend and how it handles a request
- Login, tokens and the three roles
- The database and what it stores
- Articles, statuses, categories, tags, collections, templates
- The review flow and article history (versions)

**Script:**

> "The backend is one FastAPI application written in Python. It is split into modules, such as articles, users, collections and search. Each request goes through the same steps:
>
> 1. Check the login token.
> 2. Check the role.
> 3. Apply the business rules.
> 4. Read or write the database.
>
> **Login.** You sign in with email and password. Passwords are stored as a hash, never as plain text. A hash is a one-way scrambled form. The server gives you two tokens:
>
> - A short-lived access token, valid for 8 hours by default.
> - A refresh token, valid for 14 days by default, used to get a new access token without signing in again.
>
> There is also 'forgot password'. But this project has no email server. The reset link is written to the server log, which is fine for a demo but not for production.
>
> **Roles.** The important point is that the backend enforces the roles, not only the screen. Even if someone calls the API directly, a Viewer gets 'forbidden' when they try to create or edit. We have an automated test that tries every write action as each role.
>
> **Database.** We use SQLite, which is one database file. It stores:
>
> - Users.
> - Articles, and every previous version of each article.
> - Categories, tags and collections.
> - Comments, reviews and notifications.
> - Bookmarks and starred collections.
> - Page views and search logs.
> - The activity log.
> - Knowledge health reports.
> - Workspace settings.
> - Cached search 'embeddings' for meaning-based search.
> - A log of AI usage, which records who used which AI feature and when.
>
> **Articles.** An article is written in Markdown, a simple text format for headings, lists and links. It has a status:
>
> - Draft.
> - In review.
> - Published.
> - Needs update.
> - Archived.
>
> Viewers only see published articles. An article can have one category and many tags. Articles can also be grouped into collections. Deleted articles go to the Trash, and an Admin can restore them.
>
> **Templates.** When creating an article, an Editor can start from a built-in template: Runbook, SOP, Troubleshooting, Onboarding or Architecture. A template is a ready-made outline with [TODO] placeholders.
>
> **Reviews.** An Editor can ask for a review. The reviewer can approve or request changes. Requesting changes needs a note explaining what to fix. When all reviews are approved, the article is published automatically. An Admin can turn on 'require review to publish' in the settings.
>
> **History.** Every time an article is saved, the previous version is kept. You can open the version history, compare two versions side by side, and restore an old version. Restoring is also saved as a new version, so nothing is lost.
>
> Now Member 3 will cover collaboration, live updates, search and AI."

**Fill in:** My contribution was [what I actually built or changed].

**Handoff:** "Member 3, please take us through collaboration and the live features."

---

### Member 3: Collaboration, real time, search, AI/Ollama, analytics, health and limits

**Topics:**

- Comments, @mentions, notifications and the activity history
- Real-time updates, presence and edit conflicts
- Search modes and filters
- AI features with Ollama
- Analytics, knowledge health and admin settings
- Limits and setup needs

**Script:**

> **Comments, mentions, notifications and activity.**
>
> - Under each article there is a comments section, with one level of replies.
> - You can mention someone by typing @ and the first part of their email address. They get a notification.
> - Notifications are also sent for review requests, approvals, change requests, comments, updates to articles you bookmarked, health alerts, and 'outdated' reports from readers.
> - An Admin can switch off comments for Viewers.
> - The activity history records important actions: who created, updated, published, reviewed or restored what, and when.
>
> **Real-time updates.** Every open tab has one live connection to the server.
>
> - **Presence.** If you are reading an article and someone else opens it, you see their avatar. If they are editing, you see 'Sonal is editing'.
> - **Someone saves while you read.** A message appears: 'Sonal saved a newer version — Show latest'. We do not swap the text under your eyes; you choose when to load it.
> - **Lists update by themselves.** Lists such as Home, a collection page or the sidebar refresh without a reload when someone creates, edits, deletes or moves an article or collection.
> - **Connection status.** If the connection drops, a small banner says 'Reconnecting…' or 'You're offline'. When it comes back, the page refreshes its data once.
>
> **Can two people type in the same article at the same time? No.** This is not Google Docs-style co-editing. Instead we protect against overwriting. When you start editing, we remember which version you started from. If someone else saves first, your save is refused, and you see a 'conflict' message. Your typed text is kept in the form, so you can compare and save again. Nobody's work is silently lost.
>
> **Search.** There are three modes:
>
> - **Full-text** finds the words you type and ranks the best matches. It uses a well-known ranking method called BM25.
> - **Semantic** finds articles with a similar meaning, even if the words are different. It needs an extra Ollama model. Without it, it falls back to a simpler similarity method and says so.
> - **Hybrid** mixes both.
>
> The filters are tags, category, status, author, collection and 'updated in the last N days'. There are also suggestions while you type, and 'related articles' on each page. Viewers never get unpublished articles in results, not even in the result counts.
>
> **AI with Ollama.** Ollama is a free program that runs AI models on your own computer. The AI features are:
>
> - Ask the Wiki: questions answered from articles you are allowed to read, with links to the source articles.
> - Summarise an article.
> - Writing help: improve or draft text, or draft a whole article from a template.
> - Suggested title, tags and category.
> - Finding knowledge gaps.
>
> With Ollama, the wiki text is processed on the same computer and is not sent to the internet. The project can also use Google Gemini or Claude, but those send text to an outside service, so for company content we use Ollama.
>
> Setup: install Ollama, then download a model, for example `ollama pull qwen2.5:3b`. Then set `AI_ENABLED`, `OLLAMA_BASE_URL` and `OLLAMA_MODEL` in `backend/.env`. An Admin can press 'Check connection' to see whether Ollama is reachable and the model is installed. If AI is off, the AI buttons are hidden and the rest of the wiki works normally. There is also a limit of AI requests per user per minute, 10 by default.
>
> **Analytics.** For Editors and Admins:
>
> - Growth over time.
> - Weekly activity.
> - Top contributors.
> - Articles by category and by status.
>
> **Knowledge health.** It gives a score out of 100 and lists problems:
>
> - Stale articles, not updated for 90 days by default.
> - Articles marked 'needs update'.
> - Broken links between articles.
> - Possible duplicates.
> - Articles without tags.
> - Reviews stuck for more than 7 days.
>
> **Admin settings.** An Admin can set:
>
> - The workspace name and tagline.
> - Whether review is required to publish.
> - Whether Editors can approve, and whether people can review their own work.
> - When an article counts as stale.
> - The health alert level.
> - Whether Viewers can comment.
>
> Finally, the limits. We will be honest about them. They are in section 7 of our notes."

**Fill in:** My contribution was [what I actually built or changed].

**Handoff back:** "That is the full picture. We will now show a short demo, and then take your questions."

---

## 4. Role comparison: Admin, Editor, Viewer

| What you can do | Viewer | Editor | Admin |
|---|:---:|:---:|:---:|
| Read and search published articles | Yes | Yes | Yes |
| See drafts, in-review and archived articles | No | Yes | Yes |
| Bookmark, star collections, see recent pages | Yes | Yes | Yes |
| Comment and @mention | Yes (unless an Admin turns it off) | Yes | Yes |
| Report an article as outdated | Yes | Yes | Yes |
| Ask the Wiki / summarise (when AI is on) | Yes | Yes | Yes |
| Create and edit articles, use templates | No | Yes | Yes |
| AI writing help, suggested tags, knowledge gaps | No | Yes | Yes |
| Request reviews, approve or request changes | No | Yes (approving can be switched off) | Yes |
| Create and manage collections | No | Yes (their own) | Yes (all) |
| View history and restore versions | No | Yes | Yes |
| Analytics and knowledge health | No | Yes | Yes |
| Archive, edit archived articles | No | No | Yes |
| Delete articles; see and restore Trash | No | No | Yes |
| Manage users and roles; add people | No | No | Yes |
| Workspace settings; AI connection check | No | No | Yes |

The backend checks all of these. Hiding a button is only a convenience.

---

## 5. Example: what happens when an Editor saves an article

Story: Sonal (Editor) changes the article "VPN Access Guide". At the same time, Tharun (Viewer) has it open, and Narasimha (Admin) is on the Home page.

1. **Sonal opens the editor.** The page remembers which version she started from, for example version 4. Other people reading the page see "Sonal is editing".
2. **Sonal clicks Save.** The browser sends the new title and text to `PUT /api/articles/{id}`, together with "I started from version 4".
3. **The backend checks her pass and role.** Her token is valid, and Editors may edit. A Viewer would be refused here.
4. **The backend checks for a conflict.** Has someone else saved since version 4? If yes, it refuses with a conflict message, and Sonal's text stays in her form. If no, it continues.
5. **The backend saves safely.**
   - It stores the old text as a version in the history.
   - It updates the article.
   - It writes an activity record.
   - It creates notifications for the author and for people who bookmarked the article.
   - Then it commits everything to the database in one go.
6. **The backend announces the change over the live connection.**
   - Tharun is viewing the page, so he sees: "Sonal saved a newer version — Show latest." He clicks it, and the newest text loads from the database.
   - Narasimha's Home page and sidebar refresh their lists by themselves.
   - The live message only says that something changed. The new content is always loaded through the normal, permission-checked request.
7. **If Sonal publishes instead of saving a draft:**
   - If review is not required, the status becomes Published, and Viewers can now see it in lists and search.
   - If "require review to publish" is on, Sonal clicks Request review. When the reviewer approves, the article is published automatically, and Sonal and the author get a notification.

If Sonal's article were still a draft, Tharun (Viewer) would never see it. A brand-new draft is not announced to Viewers at all. For later changes, his browser may get a "something changed" signal with no content. His lists then reload through the permission-checked API, which leaves drafts out.

---

## 6. Suggested demo order (about 10 minutes)

1. **Sign in as Admin.** Show the sidebar, Home, and a collection page with its tabs.
2. **Open an article.** Show the reading layout, contents, details and the "…" menu.
3. **Sign in as Editor in a second browser window.** Use a private or incognito window, so both people can be signed in at once.
   - Open the same article in edit mode, and point out "… is editing" in the Admin window.
   - Save a change, and show "saved a newer version — Show latest" in the Admin window.
4. **Show the conflict.** Admin saves first, then the Editor saves. The conflict message appears, and nothing is overwritten.
5. **Show the history.** Open Version history, compare two versions, and restore one.
6. **Show the review flow.** Turn on "require review to publish" in Admin settings. Then, as Editor, request a review. As Admin, approve it. The article becomes published.
7. **Sign in as Viewer.** Show that drafts are hidden and there is no Edit button. Optionally show that the API refuses a direct edit.
8. **Search.** Use a filter (tag or category). Try full-text, and explain semantic search.
9. **Analytics and knowledge health.** Show the score and one problem it found.
10. **AI.** Only if Ollama is running and the connection check is green, use Ask the Wiki and show the source links. If Ollama is not installed, show the Admin "Check connection" message instead, and say so honestly.

Demo accounts (from the seed data):

| Role | Email | Password |
|---|---|---|
| Admin | narasimha.admin@miniwiki.com | Admin@123 |
| Editor | sonal.editor@miniwiki.com | Editor@123 |
| Viewer | tharun.viewer@miniwiki.com | Viewer@123 |

These are demo passwords only.

---

## 7. Likely questions, with simple and honest answers

**Q: Is this a microservices architecture?**
A: No. It is one React frontend and one FastAPI backend. The backend is organised into modules (articles, users, search, AI and so on), but it runs as one program with one database. That keeps it simple to run and to change. If one area later needs to scale on its own, the clear module boundaries make it easier to split out.

**Q: Can two people edit the same article at the same time, like Google Docs?**
A: No. They can both open the editor, and each sees that the other is editing. But only one save can win. The second save is refused with a conflict message, and that person keeps their text. Nothing is silently overwritten.

**Q: How do you make sure a Viewer cannot edit?**
A: The backend checks the role on every request, not only the screen. We have an automated test that calls every write action as a Viewer and as an Editor, and fails if anything that should be refused gets through.

**Q: Where does AI process our data?**
A: With Ollama, on the same computer as the backend. The text does not go to the internet. The code also supports Gemini and Claude, but those send text to outside companies, so we would not use them for company content.

**Q: Does AI work right now?**
A: Only where Ollama is installed and a model is downloaded. On a company laptop, installing Ollama and downloading a model may need IT approval. The Admin "Check connection" button tells you the exact status.

**Q: How many users can it handle? Can it run on several servers?**
A: It is built for a team. Two things limit scale today:

- SQLite is a single file, which suits small to medium use. A larger setup would move to a server database such as PostgreSQL.
- The live-update hub keeps its state in the memory of one backend process. Running several backend copies would need a shared message broker, such as Redis, so every copy hears every change. The code comments say this.

**Q: Is the data safe after a restart?**
A: Yes. Everything is saved in the database file before anyone is told about the change. The live connection only sends "something changed" signals.

**Q: How is login secured?**
A: Passwords are hashed. Access tokens expire after 8 hours by default, and refresh tokens after 14 days. The token is sent inside the live connection, not in the web address, so it does not appear in server logs.

**Q: What is not production-ready yet?** (Be honest.)
A:

- **Self-registration lets a new user pick any role, including Admin.** This is there for demos. It must be locked down before real use.
- **There is no email.** Password reset links are written to the server log, and "Invite people" creates the account directly instead of sending an invitation.
- **The JWT secret must be set to a long random value** in `backend/.env`. The example file has a placeholder.
- **SQLite and the single-process live hub limit scale**, as explained above.
- **The AI request limit is kept in memory**, per backend process.

**Q: How is it tested?**
A: The backend has an automated test suite (pytest) covering:

- Login and tokens.
- Roles.
- Articles and versions.
- Collections.
- Live updates and conflicts.
- AI provider handling.
- Search and other areas.

The frontend has no automated unit tests in the project. It is checked by building it and by testing it in the browser. (Before the meeting, run the tests yourself and quote the number you see.)

**Q: What happens if the AI or the live connection is down?**
A: The wiki still works. AI buttons show a clear error or are hidden. If the live connection drops, a banner says "Reconnecting…", and the page refreshes its data when it comes back.

**Q: How do we run it?**
A: Use two terminals:

1. Backend: `cd backend`, then `.venv\Scripts\activate`, then `python run.py`. It runs on `127.0.0.1:8000`, which means this computer only.
2. Frontend: `cd frontend`, then `npm run dev`. Then open `http://localhost:5173`.

If Windows refuses port 8000, `run.py` prints the exact reason, such as another program using the port or a blocked port, and what to do.

---

## 8. Checklist before the meeting

**The day before**

- [ ] Each member fills in "My contribution was …" with what they really built or changed.
- [ ] Each member reads their script aloud once, in their own words, and times it (about 3–4 minutes each).
- [ ] Run the backend tests (`cd backend`, then `python -m pytest -q`) and note the result you actually see.
- [ ] Run `npm run build` in `frontend` to make sure it builds.
- [ ] Decide whether to show AI. If yes, install Ollama, run `ollama pull qwen2.5:3b`, and confirm "Check connection" is green. If not, plan to explain it without a live AI demo.

**One hour before**

- [ ] Close any old backend window (otherwise port 8000 is busy).
- [ ] Start the backend with `python run.py` and the frontend with `npm run dev`.
- [ ] Open three browser windows (normal plus two private) and sign in as Admin, Editor and Viewer.
- [ ] Pick the article you will use for the live-update and conflict demo.
- [ ] Check that `backend/.env` has your own JWT secret and the right Ollama settings.

**During the meeting**

- [ ] Say early that it is one application organised into modules, not microservices.
- [ ] Say clearly that people cannot type together at the same time; conflicts are prevented instead.
- [ ] Mention the limits yourself (self-registration roles, no email, SQLite, single process) before you are asked.
- [ ] If something fails in the demo, say what it is and move on to the next step.

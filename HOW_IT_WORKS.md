# Mini Wiki: How It Works

## 1. What it is

Mini Wiki is our team's internal knowledge platform. People write articles, get them reviewed, organise them into collections, and find them through search or an AI assistant. The system also tells us which knowledge is out of date or missing.

It covers the same ground as Confluence (pages and versions), Notion (templates and collections), Guru (freshness checks) and Stack Overflow for Teams (Q&A and comments), but in one lightweight app.

---

## 2. Architecture at a glance

```
 Browser (React app)
      │  HTTPS + JSON, login token (JWT) on every request
      ▼
 FastAPI backend (Python)
   Routers  ──►  Services  ──►  Repositories  ──►  SQLite database
   (HTTP)        (rules)        (SQL queries)       (one file)
      │
      ├──► Search engine (built in, runs inside the backend)
      └──► AI provider (optional: Ollama local / Gemini / Claude)
```

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | React 19, Vite, Tailwind/CSS, React Router | Screens, charts, dark/light mode. It holds no business rules. |
| API | FastAPI, Pydantic | Checks every request's input and login token, then calls a service. |
| Services | Python classes | All business rules: who can publish, review flow, notifications, health scoring. |
| Repositories | SQLAlchemy 2 | Database queries only. |
| Database | SQLite | One file, created and filled with demo data automatically on first start. |
| AI | Ollama, Gemini or Claude | Optional and off by default. The app works fully without it. |

**Why layers?** Each layer has one job, so a change in one place does not break another. Example: swapping SQLite for PostgreSQL only touches the database connection setting, not the business rules.

---

## 3. What happens when a user does something

**Example: an editor publishes an article.**

1. The React page sends `PUT /api/articles/12` with the new status and the user's login token.
2. The router checks the token, confirms the user's role and validates the input.
3. `ArticleService` applies the rules. Is this role allowed to publish? If the setting "require review to publish" is on, is there an approved review?
4. The repository saves the article. A new **version** is stored automatically, so nothing is ever lost.
5. The activity log is updated, and people who bookmarked the article receive a **notification**.
6. The response goes back and the page updates.

Every feature follows this same path: **page → router → service → repository → database.**

---

## 4. Main modules (one line each)

| Module | What it does |
|---|---|
| Dashboard | Article counts by status, health score, weekly activity chart, your pending reviews. |
| Lifecycle and reviews | Draft → In Review → Published → Needs Update → Archived. Named reviewers approve or request changes, and the history is kept. |
| Versions | Every save creates a version. You can compare any two versions and restore an old one. |
| Collections | Engineering Playbooks, Onboarding Hub, Policies, Runbooks, plus custom ones. |
| Templates | Runbook, SOP, Troubleshooting, Onboarding and Architecture templates give articles a consistent structure. |
| Comments and mentions | Threaded discussion. `@name` notifies that person. |
| Notifications | Review requests, mentions, updates to saved articles, health alerts. |
| Search | Ranked keyword search with filters (tag, category, status, author), plus a "semantic" mode that matches by meaning. |
| AI Assistant | Answers questions from our own articles and shows its sources. It can also draft articles and suggest missing topics. |
| Knowledge Health | Finds stale articles, broken links, duplicates and missing tags, and gives a score from 0 to 100. |
| Analytics | Most viewed articles, top searches (including searches with no results), top contributors, growth. |
| Admin Panel | Workspace settings, permission overview, system status, user and role management. |

---

## 5. How each feature works (in detail)

### 5.1 Accounts and login
- **Sign-up** always creates a **Viewer**. Only an admin can promote someone to Editor or Admin (User Management page).
- **Login** returns two tokens:
  - an **access token**, valid for 8 hours, sent with every request
  - a **refresh token**, valid for 14 days, used to get a new access token silently
- **Forgot password** issues a one-time reset token that expires after 30 minutes.
- Passwords are stored as one-way hashes (`pbkdf2_sha256`), so even the database never holds a readable password.

### 5.2 The article lifecycle
Every article has exactly one status:

```
            request review            approved by all reviewers
  DRAFT ───────────────────► IN REVIEW ───────────────────────► PUBLISHED
    ▲                            │                                  │
    │      changes requested     │                                  │ editor marks it outdated
    └────────────────────────────┘                                  ▼
                                                              NEEDS UPDATE
  Any status ──(admin)──► ARCHIVED  (hidden from viewers, read-only for editors)
```

| Status | Who can see it | Meaning |
|---|---|---|
| Draft | Editors, admins | Work in progress |
| In Review | Editors, admins | Waiting for named reviewers |
| Published | Everyone | Official, trusted content |
| Needs Update | Editors, admins | An editor marked it out of date; it needs fixing before it is trusted again. (A reader's "Report outdated" only notifies the author and admins; it does not change the status.) |
| Archived | Editors, admins | Kept for history, no longer current |

Deleting is a **soft delete**: the article disappears from the app but stays in the database, so it can be recovered.

### 5.3 The review workflow
1. The author clicks **Request review** and picks one or more reviewers. The article moves to **In Review** and each reviewer is notified.
2. Each reviewer opens the **Review Queue** and either:
   - **Approves.** When the last pending reviewer approves, the article is **published automatically**.
   - **Requests changes**, with a note. The article goes back to **Draft**, the other pending reviews are closed, and the author is notified.
3. If the author cancels the last pending review, the article returns to Draft.
4. Every request and decision is kept as **approval history** on the article's Reviews tab.

Workspace settings control the rules:
- **"Require review to publish":** editors can only publish through an approved review. Admins can still publish directly.
- **"Editors can approve":** if off, only admins can approve.
- **"Allow self-review":** whether authors can review their own work. Off by default, so a second person always checks.

Reviews that stay pending for more than 7 days are reported as "stuck" in the Knowledge Health Center.

### 5.4 Versions and history
- Every save stores the **previous** title and content as a numbered version, together with who changed it, when and why.
- If the editor leaves the change summary empty and AI is on, the AI writes one from the differences.
- **History** lists all versions. Users can **compare** any two side by side and **restore** an old one. A restore is itself a new version, so nothing is ever overwritten.
- Each article also records its **last editor**, shown on the article page.

### 5.4a Live updates and edit conflicts
- While a page is open, the browser keeps a live connection to the server. If someone else saves, deletes or unpublishes it, a banner appears at once, with a **Show latest** button.
- Small avatars next to the page path show who else has the page open, and who is editing it.
- The connection status is always visible: **Live**, **Reconnecting…** or **Offline**. It reconnects by itself, and after reconnecting it checks whether the page changed in the meantime.
- If two people edit the same page, the second save is stopped with a clear message (who saved, and when). Their typing is kept, and they can review the other version or overwrite on purpose. The overwritten version stays in history.

### 5.5 Organising knowledge: categories, tags and collections
| Tool | Purpose | Rules |
|---|---|---|
| **Category** | The one home of an article (e.g. Engineering, HR) | One per article; managed by admins; a category cannot be deleted while it has articles |
| **Tags** | Free keywords for finding things (e.g. `vpn`, `onboarding`) | Up to 15 per article; editors add them while writing |
| **Collection** | A curated reading list across categories (e.g. "Onboarding Hub") | An article can be in many collections; the owner or an admin manages it |

- Four collections are created on first start: Engineering Playbooks, Onboarding Hub, Policies and Runbooks. Anyone with the Editor role can create more.
- Collections can be **starred**, appear in the sidebar tree and support **"New article here"**: the new article is added to the collection automatically.
- Viewers only ever see the published articles inside a collection, and the counts they see match.

### 5.6 Writing: editor, templates and AI help
- The editor uses **Markdown**, with a toolbar (headings, bold, lists, code, links, quotes) and Write, Split and Preview modes.
- **Templates** (Runbook, SOP, Troubleshooting, Onboarding, Architecture) pre-fill a proven structure, suggested tags and a category.
- **AI help** (optional):
  - suggest tags and a category
  - summarise, improve clarity, or draft from an outline
  - generate a full draft from a topic (AI Assistant → Draft)
  
  The AI only ever *proposes*: the author reviews every change before it is applied, and nothing is published automatically.
- **Ctrl+S** saves, an "Unsaved changes" marker is shown, and the app warns before closing the tab with unsaved edits.

### 5.7 Comments and @mentions
- Each article has threaded comments: reply, edit, delete and **resolve**. Resolving marks a question as answered.
- Typing `@` suggests teammates. The handle is the part of their email before the `@` (e.g. `@sonal.editor`).
- A mentioned person is notified **only if they can read the article**, so drafts never leak to viewers through a mention.
- The admin setting **"Viewers can comment"** decides whether viewers can join the discussion.

### 5.8 Notifications
The bell in the top bar shows unread items, refreshed every minute. The Notifications page can filter, mark items read or unread, and dismiss them.

| Event | Who is notified |
|---|---|
| Review requested | Each chosen reviewer |
| Review approved / changes requested | The article's author |
| @mention in a comment | The mentioned person (if they can read the article) |
| New comment or reply | The article's author and, for replies, the person being replied to |
| Saved article was changed | Its author and everyone who saved it (if they can still read it) |
| Article reported as outdated | Its author and all admins |
| Health score below the alert threshold | All admins |

### 5.9 Finding knowledge: navigation and search
- **Search from anywhere:** press **Ctrl+K** (or **/**) to open a search box over any page. It shows:
  - recently viewed articles
  - quick actions
  - live article results as you type
  - shortcuts to "search all results" or "ask the AI"
  
  It works fully from the keyboard.
- **Sidebar:** Home, All articles, Saved, AI Assistant, a **Starred** list, and the **collections tree**, which expands to show each collection's articles. Open and closed sections are remembered.
- **Advanced search page:**
  - **Full-text mode** ranks results with **BM25** and highlights the matching words. A title match counts 3×, a tag 2×, a category 1.5× and body text 1×.
  - **Semantic mode** matches by meaning using AI embeddings, when Ollama is installed.
  - **Hybrid mode** blends the two.
  - Results can be narrowed with **filters** for tag, category, status, author and date, and sorted.
- Every search is logged. This feeds **"most searched"** analytics and the list of **searches that found nothing**, which shows what knowledge is missing.

### 5.10 The AI Assistant (Ask the Wiki)
Step by step, when someone asks a question:
1. **Retrieve.** The app searches the wiki **as that user**, so only articles they are allowed to read are used.
2. **Ground.** Up to 5 of the best-matching articles (each capped at 12,000 characters) are given to the AI with the instruction "answer only from these".
3. **Answer.** The reply comes back with:
   - its **sources** (links to the articles used)
   - a short **explanation** of how they support the answer
   - **related reading**
4. **Refuse when unsure.** If no article matches, the assistant says the wiki doesn't cover it instead of guessing. Those questions are listed under **Missing knowledge**.

Simple factual questions such as "how many HR articles are there?" are answered **directly from the database**, not by the AI, so the numbers are exact.

### 5.11 Knowledge Health Center
A health scan checks every active article and calculates a score out of 100:

| Problem found | Maximum points lost |
|---|---|
| Stale: not updated in *N* days (admin setting, default 90) | 30 |
| Marked "Needs Update" | 20 |
| Contains links to missing, deleted or archived articles | 20 |
| Near-duplicate of another article (≥ 80% similar content) | 15 |
| No tags | 10 |
| No category | 5 |

- The points lost are **proportional**. If 10% of articles are stale, the score drops by 3 (10% of 30).
- The score is turned into a grade: **A** ≥ 90, **B** ≥ 75, **C** ≥ 60, **D** ≥ 40, below that **F**.
- Each scan is saved, so the page shows a **trend**, plus a score per category and plain-language recommendations.
- Every problem links straight to the article with a **Fix** button. If a scan scores below the admin's threshold, admins get a **health alert**.

### 5.12 Analytics
For the last 7, 30 or 90 days:
- views (and unique readers)
- searches (and how many found nothing)
- articles created, edits, comments, completed reviews, AI requests
- **most viewed** articles and **most searched** topics
- **top contributors**: score = 5 × articles created + 3 × reviews + 2 × edits + comments
- growth over 12 weeks, status breakdown, and articles per category

Every chart can also be shown as a table. Charts use a colour palette tested for colour-blind readers and work in light and dark mode.

### 5.13 Saved items and recent views
- **Save** (bookmark) any article and **star** any collection. Both appear in the sidebar's Starred list and on the Saved page.
- Opening an article records a view. This powers "Recently viewed" in search and the Saved page, as well as the view counts in analytics.

### 5.14 Admin Panel
- **Workspace settings:**
  - workspace name and tagline
  - the review rules (section 5.3)
  - "Viewers can comment"
  - stale-after days and the health alert threshold
- **Permission matrix:** a read-only table showing exactly what each role can do, with the rows controlled by settings marked.
- **System status:** user counts by role, pending reviews, AI provider, search mode, database type, last health score and schema version.
- **User Management:** create users, change their name, role or password, and delete accounts.

---

## 6. Key design points (likely questions)

**Security and access.**
- People log in with an email and password. Passwords are stored only as hashes, never in plain text.
- Login issues a signed token (JWT) that carries the user's role.
- There are three roles:
  - **Admin:** everything, including users, settings, archiving and deleting.
  - **Editor:** create, edit, publish and review.
  - **Viewer:** read published articles, search, ask the AI, and comment if allowed.
- Rules are enforced on the **backend**. Hiding a button in the UI is only a convenience; it is not the protection.

**Why three roles?**

A company wiki has three kinds of people, and each needs a different level of access:

| Role | Who they are | What they can do |
|---|---|---|
| **Viewer** | Most employees, who come to *find* answers | Read published articles, search, ask the AI, save articles, comment (if allowed) |
| **Editor** | Subject experts: engineers, HR, IT, team leads | Everything a viewer can, plus write and edit articles, see drafts, review, publish and view version history |
| **Admin** | The few people who run the wiki | Everything an editor can, plus manage users and roles, workspace settings and categories, and archive or delete articles |

*Why not one role, where everyone can do everything?*
- Anyone could accidentally edit or delete an important policy.
- Drafts would be visible to the whole company, so people might follow half-written instructions.
- There would be no control over who changes official knowledge.

*Why not two roles, Admin and User?*
- You would have to choose between giving every employee edit rights (risky) and making admins write everything (a bottleneck).
- The Editor role solves this. Experts can write, without also getting control over users and settings.

*Why not more roles?*
- Each extra role adds confusion and admin work. Three roles cover the real needs of a team-sized wiki.
- Finer control comes from **workspace settings** instead of extra roles. Examples in the Admin Panel are "Require review to publish", "Editors can approve reviews" and "Viewers can comment".

*The security idea behind it:*
- **Least privilege:** each person gets only the access their job needs. If a viewer's account is misused, it can only read; it cannot change or delete knowledge.
- **Separation of duties:** with review turned on, one editor writes and another approves before the article is published.

In one line: **Viewers consume knowledge, Editors create it, Admins govern it.**

**How does search work?**
- The search engine is built into the backend, with no external service. It ranks results with BM25, the same scoring family that Elasticsearch uses.
- A match in the title counts more than a match in the body.
- The "semantic" mode uses AI embeddings when Ollama is available. Otherwise it falls back to word-similarity ranking and tells the user.

**How does the AI avoid making things up?**
- The assistant uses RAG (retrieval-augmented generation). It first **searches our articles**, then gives only those articles to the AI and asks it to answer from them.
- Every answer lists its sources and a short explanation.
- If no article matches, it says "not covered" instead of guessing.
- The search runs as the asking user, so a viewer's answer never uses drafts they cannot see.
- AI requests are rate-limited per user. The API key stays on the server and never reaches the browser.

**How is the health score calculated?**
- A scan checks each active article for problems:
  - not updated in X days (an admin setting, default 90)
  - links to missing or deleted articles
  - near-duplicate content
  - no tags or no category
  - stuck in review
- Problems reduce the score, which is converted into a grade.
- Admins are notified if the score drops below a threshold that they choose.

**Database and upgrades.**
- The database is SQLite, a single file, which is fine for a team-sized wiki.
- On start-up the app adds new tables and columns itself, without manual migration steps. Existing data is kept.
- To scale up, we point the connection setting at PostgreSQL. The code uses SQLAlchemy, so the queries do not change.

**Does it need the internet or a paid AI?**
- No. AI is optional. With Ollama, everything runs locally and no data leaves the machine.
- With AI turned off, every other feature works and the AI buttons are hidden.

**How do we know it works?**
- There are 124 automated backend tests covering permissions, the review workflow, search, health checks, the AI contracts and more.
- The frontend production build passes.

---

## 7. Data model (main tables)

```
users ─────────────┐
  │                 │ author / editor / reviewer / actor
  ▼                 ▼
articles ──► article_versions      (one row per saved version)
  │  ├──► article_tags ◄── tags
  │  ├──► categories               (one category per article)
  │  ├──► collection_articles ◄── collections
  │  ├──► reviews                  (who reviews, status, note)
  │  ├──► comments ──► comment_mentions
  │  ├──► bookmarks / article_views
  │  └──► article_embeddings       (semantic search cache)
notifications, activity_logs, search_logs,
knowledge_health_reports, workspace_settings, schema_migrations
```

| Table | Stores |
|---|---|
| `users` | Name, email, password hash, role, profile |
| `articles` | Title, Markdown content, status, category, author, last editor, soft-delete flag |
| `article_versions` | Full snapshot of each previous version with change summary |
| `categories`, `tags`, `article_tags` | Classification |
| `collections`, `collection_articles`, `collection_favorites` | Curated groupings (ordered) and stars |
| `reviews` | Review requests and decisions |
| `comments`, `comment_mentions` | Discussion threads and who was @mentioned |
| `notifications` | Each user's inbox (read / unread) |
| `activity_logs` | The timeline of everything that happened |
| `bookmarks`, `article_views`, `search_logs` | Engagement data used by Saved, Recent and Analytics |
| `knowledge_health_reports` | Every health scan result, for trends |
| `workspace_settings` | Admin settings (key / value) |
| `article_embeddings` | Cached AI vectors for semantic search |
| `schema_migrations` | Which database upgrades have been applied |

---

## 8. A day in the life (by role)

**Priya, a Viewer (support agent)**
1. She presses Ctrl+K, types "vpn" and opens "Requesting VPN Access".
2. The steps don't match the new portal, so she clicks **Report outdated** with a note.
3. Later she asks the AI Assistant "How do I submit an expense report?". It replies that the wiki doesn't cover this yet, and the question now appears under Missing knowledge.

**Sonal, an Editor (IT team)**
1. The bell shows "Article reported as outdated". She opens the article, edits it and saves with Ctrl+S. A new version is stored.
2. She sees "expense report" under Missing knowledge. She opens the Policies collection, clicks **New article here**, picks the SOP template and writes it.
3. She clicks **Request review** and chooses Harish.

**Harish, an Editor (reviewer)**
1. The bell shows "Review requested". In the Review Queue he reads the article and clicks **Approve**.
2. The article is published automatically, and Sonal is notified.

**Narasimha, the Admin**
1. On the dashboard he sees the health score fell to B. The Health Center shows three stale runbooks, so he @mentions their owners in comments.
2. In the Admin Panel he turns on **"Require review to publish"** for the whole workspace.

---

## 9. Main API groups

All endpoints are under `/api` and documented interactively at **`/docs`** (Swagger).

| Group | Examples |
|---|---|
| Auth | `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `/auth/forgot-password`, `/auth/reset-password`, `/auth/change-password`, `GET /auth/me` |
| Articles | `GET/POST /articles`, `GET/PUT/DELETE /articles/{id}` |
| Versions | `GET /articles/{id}/versions`, compare, restore |
| Reviews | `POST /articles/{id}/reviews`, `GET /reviews`, `POST /reviews/{id}/approve` or `/request-changes` |
| Comments | `GET/POST /articles/{id}/comments`, `PATCH/DELETE /comments/{id}` |
| Collections | `GET/POST /collections`, `GET/PATCH/DELETE /collections/{id}`, add or remove articles |
| Search | `GET /search`, `/search/suggestions`, `/articles/{id}/related` |
| Health, Analytics | `GET /knowledge-health/report`, `POST /knowledge-health/scan`, `GET /analytics/overview` |
| Engagement | `/bookmarks`, `/notifications`, `/activity`, `/templates` |
| AI | `POST /ai/ask`, `/ai/assistant/ask`, `/ai/draft`, `/ai/write`, `/ai/suggest-metadata` |
| Admin | `GET/PUT /admin/settings`, `GET /admin/permissions`, `/admin/overview` |

Every error has the same shape, so the UI can always show a clear message:

```json
{ "error": "VALIDATION_ERROR", "detail": "title: String should have at least 3 characters",
  "errors": [{ "field": "title", "message": "..." }] }
```

---

## 10. Frontend structure

- **Single-page React app.** Each screen in `pages/` has its own address, such as `/articles/12`, `/collections/3` or `/health`, so links can be shared and the back button works.
- **Route guards.** Pages for editors or admins are wrapped in a role check. The backend checks again on every request, so the guard is a convenience, not the protection.
- **Shared state (React Context):**
  - logged-in user
  - theme (light or dark)
  - toast messages
  - saved items, so a star or bookmark updates everywhere at once
- **API layer.** `services/` holds all calls to the backend. One Axios client adds the token, silently refreshes it when it expires, and turns errors into readable messages.
- **Styling.** CSS variables provide light and dark themes; Tailwind is used for small layout helpers.
- **Charts.** Built in-house with SVG, with no chart library.
- **Accessibility:**
  - keyboard navigation and shortcuts
  - a "skip to content" link
  - visible focus rings and ARIA labels
  - sidebar and chart colours checked against WCAG AA contrast
  - layouts tested down to a 390px phone screen
  - reduced motion when the device asks for it

---

## 11. Running it locally

You need **Python 3.11+** and **Node.js 20.19+**.

```bash
# Terminal 1: backend on http://localhost:8000
cd backend
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Terminal 2: frontend on http://localhost:5173
cd frontend
npm install
npm run dev
```

- On first start the database file is created and filled with demo data (users, articles, reviews, comments and a health scan).
- Settings live in `backend/.env`; copy them from `.env.example`. The important ones are:
  - `AI_ENABLED` and `AI_PROVIDER` (`ollama`, `gemini` or `anthropic`)
  - `SEMANTIC_SEARCH_ENABLED`
  - `DATABASE_URL`
- Tests: `cd backend && pytest`.

---

## 12. Folder map

```
backend/app/
  routers/       HTTP endpoints (articles, reviews, search, admin, ai, ...)
  services/      business rules (article, review, health, analytics, ai, ...)
  repositories/  database queries
  models/        database tables
  schemas/       request and response formats
  search/        built-in search engine and embeddings
  ai/            AI provider adapter and prompts
frontend/src/
  pages/         one file per screen (Dashboard, Search, Health, Admin, ...)
  components/    reusable UI (charts, comments, review panel, notification bell)
  services/      calls to the backend API
```

---

## 13. Known limits and next steps

| Today | Possible next step |
|---|---|
| SQLite, a single file | Move to PostgreSQL for many simultaneous users (a configuration change, thanks to SQLAlchemy) |
| Live update notices, presence and conflict protection, but not simultaneous typing in one document | Real-time co-editing (shared cursors) |
| Live updates are held in one server process | A shared broker (e.g. Redis) when running several servers |
| Articles in a collection cannot be re-ordered from the UI | Add a reorder API and drag-and-drop |
| The unsaved-changes warning covers closing the tab and Cancel, not clicking a sidebar link | Move to React Router's data router to block in-app navigation |
| The AI rate limit is kept in memory per server process | Use a shared store (e.g. Redis) when running several servers |
| One frontend bundle (about 550 kB) | Load each page on demand to speed up the first visit |
| Email/password login only | Single sign-on (Microsoft or Google) |

---

## 14. Suggested 5-minute demo

1. **Dashboard:** log in as the admin. Point out the health score, the pending review banner and the activity chart.
2. **Article page:** open an article and show the Comments, Reviews and Activity tabs, then History (compare and restore).
3. **Review Queue:** approve the pending Kubernetes review. The author receives a notification.
4. **Search:** search "vpn", use a filter, and switch to semantic mode.
5. **Knowledge Health:** show the stale article, the broken link and the duplicate pair, then click "Fix".
6. **AI Assistant:** ask "How do I request VPN access?" and show the cited sources. Then open Missing knowledge (searches that found nothing).
7. **Admin Panel:** turn on "Require review to publish" to show that settings change real behaviour.

Demo logins: `narasimha.admin@miniwiki.com` / `Admin@123`, `sonal.editor@miniwiki.com` / `Editor@123`


Viewer login: `tharun.viewer@miniwiki.com` / `Viewer@123` (to show what a viewer cannot see or do).

---

## 15. Glossary

| Term | Meaning |
|---|---|
| **JWT** | A signed "pass" the server gives you at login; it proves who you are on every request |
| **RAG** | Retrieval-augmented generation: search our articles first, then let the AI answer only from them |
| **BM25** | A standard formula for ranking search results by how well they match the words |
| **Embeddings** | Number lists that represent meaning, used to find articles with similar meaning |
| **Soft delete** | Hiding a record instead of erasing it, so it can be recovered |
| **Stale** | Not updated for longer than the admin's limit (default 90 days) |
| **Least privilege** | Giving each person only the access their job needs |
| **Migration** | An automatic upgrade of the database structure that keeps existing data |

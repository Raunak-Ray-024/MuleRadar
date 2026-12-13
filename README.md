# MuleRadar

**Mule-account and mule-ring detection with an AI case investigator, plus a "check before you pay" tool for ordinary users.**

MuleRadar watches payment data, scores accounts that look like money mules, groups connected accounts into rings, and has an AI agent write a case report that a **human admin must approve or reject**. Approved and rejected cases become labels, and the model is retrained from them. A second part of the project helps individuals: they can check a UPI ID or mobile number and paste a suspicious SMS or WhatsApp message to see whether it looks like a scam.

> **Status:** working prototype built for learning and portfolio purposes. It is trained on a synthetic dataset and is **not** ready for real bank use. See [Limitations](#limitations).

---

## Features

**For bank investigators (sign in as analyst or admin)**
- **Account scoring:** an XGBoost model scores any account against a tuned threshold.
- **Add transactions:** new payments are saved and the sender and receiver are scored straight away.
- **Ring detection:** graph analysis groups accounts that move money together.
- **AI case reports:** a LangGraph + Groq agent applies RBI/NPCI-style rules (`rules.txt`) and writes the report.
- **Human in the loop:** only an admin can approve or reject a case. Approval labels every account in the ring.
- **Retraining:** admins retrain the model on the labels stored in the database, and a better model replaces the old one.
- **Access control and audit:** analyst and admin roles, username and password sign-in with expiring sessions (API keys still work for scripts), and an audit log of every sensitive action.

**For individuals (no sign-in needed)**
- **Check before you pay:** look up a UPI ID or mobile number for warning signs and community reports.
- **Scam message check:** paste a message and get a verdict (likely scam, suspicious, promotional, or no clear scam signs), the red flags, and what to do.
- **Report a scam:** reports go to a moderation queue and only count once an admin approves them.

**Web app:** a single-file HTML/CSS/JS interface with a sign-in page, a landing page, wave page transitions, light and deep-sea themes, and a **demo mode** that works without the server.

---

## How it works

```mermaid
flowchart LR
    T[Transactions<br/>IBM AML data + new payments] --> DB[(SQLite)]
    DB --> F[features.py] --> M[XGBoost mule model]
    M --> S[Account scores]
    DB --> G[rings.py<br/>graph analysis] --> R[Mule rings]
    R --> A[LangGraph + Groq agent<br/>rules.txt] --> C[Case report]
    C --> H{Admin decision}
    H -- approve or reject --> L[Labels in DB]
    L --> RT[retrain.py] --> M
```

**Message checker.** Each message is checked three ways and the results are combined:
1. keyword rules for common scam patterns (OTP or PIN requests, urgency, KYC, links, "approve to receive money", fake jobs, account renting),
2. a review by a Groq language model, and
3. a trained text classifier (`scam_model.joblib`) with three classes: genuine, scam, promotional.

The trained model cannot call a message a scam on its own; it needs one other signal to agree. If the AI service or the model file is missing, the check still works on the rules.

---

## Tech stack

| Area | Tools |
|---|---|
| Backend | Python, FastAPI, SQLite |
| Mule model | XGBoost, pandas, scikit-learn, joblib |
| Rings | graph analysis in `rings.py` |
| AI agent | LangGraph, Groq (`openai/gpt-oss-120b`) |
| Message model | scikit-learn: TF-IDF (word and character n-grams) + logistic regression |
| Frontend | HTML, CSS, JavaScript (single file, no build step) |

---

## Repository layout

```
.
├── backend/
│   ├── main.py            FastAPI app: scoring, transactions, rings, cases, labels, retrain, audit, roles
│   ├── auth.py            Username and password login, session tokens, password change
│   ├── set_password.py    Creates a user or sets/resets a password from the command line
│   ├── public.py          Endpoints for individuals: UPI/number check, scam reports, message check, moderation
│   ├── scam_model.py      Loads scam_model.joblib and scores one message
│   ├── scam_model.joblib  Trained message classifier (genuine / scam / promo)
│   ├── mule_model.joblib  Trained XGBoost mule-account model
│   ├── threshold.json     Decision threshold for the mule model
│   ├── features.py        Account-level features, shared with the training notebook
│   ├── rings.py           Ring detection
│   ├── rings.json         Cached rings
│   ├── agent.py           LangGraph + Groq case-report agent
│   ├── rules.txt          RBI/NPCI-style rules given to the agent
│   ├── retrain.py         Retrains the mule model from labels in the database
│   ├── seed_db.py         Loads the transactions into SQLite
│   ├── seeds_labels.py    Loads starting account labels
│   ├── create_user.py     Creates analyst and admin users with API keys (for scripts and /docs)
│   ├── settings.json      Runtime settings
│   └── requirements.txt
├── frontend/
│   └── index.html         The whole web app
├── .gitignore
└── README.md
```

The SQLite database (`muleradar.db`), the raw dataset and your `.env` file are not committed. You create them in the setup below.

---

## Getting started

### 1. Install

```bash
git clone https://github.com/Raunak-Ray-024/<repo-name>.git
cd <repo-name>/backend

python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure

Create `backend/.env`:

```
GROQ_API_KEY=your_groq_key
GROQ_MODEL=openai/gpt-oss-120b
IP_SALT=change-me          # optional: used to hash reporter IPs
```

### 3. Get the data and build the database

1. Download the **IBM Transactions for Anti Money Laundering (AML)** dataset from Kaggle (`ealtman2019/ibm-transactions-for-anti-money-laundering-aml`) and use the **HI-Small** transactions file.
2. Place the file where `seed_db.py` expects it, then run:

```bash
python seed_db.py            # creates muleradar.db with the transactions
python seeds_labels.py       # optional: loads starting labels
```

### 4. Create users

```bash
python set_password.py <username> admin     # asks for a password twice; use "analyst" for analysts
```

Create at least one **admin**. Passwords are stored only as salted hashes. To reset a forgotten password, run `python set_password.py <username>` again.

Optional: `python create_user.py` makes a user with an **API key**, shown once, for scripts and the `/docs` page. Keys are stored only as SHA-256 hashes, so a lost key cannot be recovered. Someone who has only an API key can sign in with it once and then set a password on the Dashboard.

### 5. Run

```bash
uvicorn main:app --reload
```

- Web app: <http://127.0.0.1:8000/app>
- Interactive API docs: <http://127.0.0.1:8000/docs>

On the sign-in page choose **Live server**, then sign in with your username and password, or choose **Continue as an individual** to use the public checks. **Demo data** mode needs no server and uses sample data.

> Open the app at `/app` rather than through VS Code Live Server. Saving to the database changes files in the project folder, which makes Live Server reload the page mid-request.

---

## Roles

| | Individual (no sign-in) | Analyst | Admin |
|---|:--:|:--:|:--:|
| Check a UPI ID or number, check a message, report a scam | yes | yes | yes |
| Score accounts, add transactions, view rings | | yes | yes |
| Generate case reports | | yes | yes |
| Approve or reject cases, set labels | | | yes |
| Retrain, reload model, refresh rings, view audit log | | | yes |
| Approve or reject scam reports | | | yes |

---

## API reference

Staff endpoints need the header `X-API-Key: <your key>`. Public endpoints need no key and are rate-limited.

| Method and path | Who | What it does |
|---|---|---|
| `GET /` | public | Status and transaction count |
| `GET /score/{account}` | analyst+ | Risk score for an account |
| `POST /transactions` | analyst+ | Save a payment and score both accounts |
| `GET /rings?min_size=` | analyst+ | List mule rings |
| `POST /cases/generate/{ring_id}` | analyst+ | AI agent writes a case report |
| `GET /cases?status=` | analyst+ | List cases (PENDING, APPROVED, REJECTED) |
| `POST /cases/{id}/approve` / `reject` | admin | Decide a case; labels the ring's accounts |
| `POST /label` | admin | Label one account as mule or normal |
| `POST /reload-model` | admin | Reload the mule model |
| `POST /retrain` | admin | Retrain from database labels (background job) |
| `POST /rings/refresh` | admin | Rebuild rings (background job) |
| `GET /jobs` | admin | Status of background jobs |
| `GET /audit?limit=` | admin | Audit log |
| `POST /auth/login` | public | Username and password in, 8-hour session token out |
| `POST /auth/logout` | signed in | End the session |
| `POST /auth/change-password` | signed in | Set or change your own password |
| `GET /public/check?upi=` | public | Warning-sign check for a UPI ID or number |
| `POST /public/report` | public | Report a UPI ID or number as a scam (goes to moderation) |
| `POST /public/analyze-message` | public | Scam check for a pasted message |
| `GET /moderation/reports` | analyst+ | List scam reports awaiting review |
| `POST /moderation/reports/{id}/approve` / `reject` | admin | Moderate a scam report |

---

## The models

### Mule-account model
- **Data:** IBM AML transactions (HI-Small), a synthetic money-laundering dataset.
- **Model:** XGBoost on account-level features built in `features.py` (the same code is used in the training notebook and by the API).
- **Result:** PR-AUC of about **0.36** on a random account split.
- **Retraining:** `retrain.py` retrains on the labels admins create through case decisions. A new model is loaded only when it improves on the current one.

### Message model
- **Classes:** genuine, scam, promotional. Promotional messages (offers, sales, plans) are kept separate so that normal marketing is not called a scam.
- **Model:** TF-IDF word and character n-grams with logistic regression, trained in a Jupyter notebook and saved as `scam_model.joblib`.
- **Data:** the Hinglish and English scam dataset and the Indian scam/ham dataset listed under [Datasets](#datasets-and-credits), cleaned (duplicates and broken text removed), with the spam split into scam and promotional by keyword rules, plus AI-generated Indian examples for bank alerts and OTP messages.
- **Evaluation:** the notebook scores the model on real Indian messages that are never used for training, and reports how many genuine messages are wrongly flagged.
- **Updating:** copy a new `scam_model.joblib` into `backend/`. The server loads it on the next request, with no restart. Use the same scikit-learn version for training and serving.

---

## Security and privacy

- Passwords are stored as salted PBKDF2-HMAC-SHA256 hashes (600,000 rounds), never in plain text. Login returns an 8-hour session token, and five wrong attempts lock a username for 10 minutes.
- API keys are stored as SHA-256 hashes, never in plain text.
- Role checks on every sensitive endpoint, plus an audit log of who did what.
- Labels and decisions require a human admin; the AI only drafts reports.
- Public endpoints are rate-limited per IP, and scam reports need admin approval before they count.
- Pasted messages are not stored. In Live mode the text is sent to Groq for the language-model review, so do not paste OTPs, PINs or card numbers.
- Reporter IPs are stored only as salted hashes.

---

## Limitations

- **Synthetic, not UPI, data.** The mule model learns from a synthetic AML dataset. The design targets UPI-style flows, but it has never seen real UPI traffic.
- **Modest model quality.** PR-AUC of about 0.36 comes from a random split. Accounts in the same ring can appear on both sides of that split, so a split by ring or by time would give a stricter number.
- **The UPI and number check is heuristic.** It uses format, a partial list of common handles, scam-style words and community reports. It cannot confirm that an account exists or who owns it.
- **The message checker is not independently validated.** Accuracy on a large set of real Indian messages has not been measured, and the scam/promotional split of the training data is partly rule-based.
- **Security shortcuts for a prototype.** The session token is kept in the browser tab, there is one active session per user, CORS is open, there is no HTTPS, and the login lockout and rate limiter are in memory and work for a single server process only.
- **Single-node storage.** SQLite and local files, with no automated tests yet.

---

## Roadmap

- A simulated live stream of UPI payments with a live dashboard feed
- Evaluation split by ring or time, with a simple baseline for comparison
- A real Indian test set for the message model, with precision and recall reported
- Automated tests (pytest) for auth, roles and the main endpoints
- Docker setup

---

## Datasets and credits

- **IBM Transactions for Anti Money Laundering (AML)** (Kaggle, `ealtman2019`): training data for the mule model.
- **Hinglish & English Financial Scam/Fraud Text Dataset** (`bolewara/hinglish-scam-text-dataset` on Hugging Face, CC BY 4.0): message model training. Its English rows come mostly from the UCI SMS Spam Collection.
- **scam-ham-india** (`anmolshrivastav/scam-ham-india` on Hugging Face, Apache-2.0): Indian SMS and chat messages, cleaned and relabelled for the message model.

Built by **Raunak Ray** ([@Raunak-Ray-024](https://github.com/Raunak-Ray-024)).
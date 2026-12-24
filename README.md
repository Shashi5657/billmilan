# BillMilan

[![Tests](https://github.com/Shashi5657/billmilan/actions/workflows/tests.yml/badge.svg)](https://github.com/Shashi5657/billmilan/actions/workflows/tests.yml)

Small shops in India pay GST when they buy goods. They can normally take that tax back only if the
supplier reported the bill to the government. The reported bills are in a file called GSTR-2B.

BillMilan reads photos of the shop's purchase bills, compares them with GSTR-2B, and shows which
tax credit is at risk and why.

**Live: https://billmilan.vercel.app** (the sample shop needs no account). Please use invented bills
for now: the rules have not been checked by an accountant yet. After a quiet time, the first page can
take some seconds.

## How it works

1. **Read:** an AI model copies the text of a bill photo. It never calculates.
2. **Check:** code checks the GST number's check character, the date, and that price + tax = total.
   A bill that fails a check goes to a person before it is compared.
3. **Match:** code compares the bills with GSTR-2B, strict rules first. No AI is involved, so the
   same bills always give the same result, with a reason for each one.

4. **Act:** the website shows both sides of every difference, asks about bills that are probably the
   same, and prepares a WhatsApp message for each supplier. The shop sends it, not the app.

## Try it

Needs [uv](https://docs.astral.sh/uv/), Node.js 20 or newer, and Docker for the database. Everything
in `backend/samples` is invented.

Start the database and the API:

```
docker compose up -d --wait
cd backend
uv run uvicorn billmilan.api:app --port 8010
```

Start the website in a second terminal, then open http://localhost:3010:

```
cd frontend
npm install
npm run dev
```

The sample shop works without a key or an account. To read your own photos, copy `backend/.env.example` to
`backend/.env`, add a [Groq](https://console.groq.com/keys) key and start the API again. Photos are
sent to the AI provider, so don't use real bills unless you are allowed to share them.

It also works without the website:

```
cd backend
uv run billmilan match samples/shop-bills.csv samples/gstr2b.json
uv run billmilan read --shop 37EWJXT9430K1Z8 --save my-bills.local.csv samples/photos/*.jpg
```

To see the numbers page, make your account an admin: `uv run billmilan admin you@example.com`

## Built to be safe

- **Each shop sees only its own bills.** Requests run with a PostgreSQL role that has row level
  security, so even a query without a `WHERE` can't return another shop's rows.
- **No photo gets lost.** Photos wait in a queue in PostgreSQL (`FOR UPDATE SKIP LOCKED`). If the
  server stops while reading one, its lock ends and the photo is read again. A worker that comes
  back late can't overwrite newer work.
- **The free AI limit is respected.** When it is reached, the whole queue pauses for as long as the
  provider asks. There are daily limits per shop and for all shops together.
- **Accounts:** Argon2 password hashes, sessions stored as hashes, limited password guesses, and one
  button that deletes everything.
- **Only the website can use the API.** Both know a secret, and the API refuses everybody else.
- **Photos are deleted after 60 days.** The values stay.
- **Numbers page:** speed, errors, cost, and how often a person was needed.

## Code

| | |
|---|---|
| `backend/billmilan/vision.py` | asks the AI to copy a photo, the only file that talks to an AI |
| `backend/billmilan/check.py`, `gstin.py` | check what the AI copied |
| `backend/billmilan/gstr2b.py`, `match.py` | read GSTR-2B and compare |
| `backend/billmilan/photo_queue.py` | the queue that reads photos in the background |
| `backend/billmilan/schema.sql`, `db.py` | tables, and the rules that separate the shops |
| `backend/billmilan/accounts.py`, `limits.py` | accounts and daily limits |
| `backend/billmilan/api.py` | the web API |
| `frontend/components` | the screens (Next.js) |
| `frontend/lib` | the list of bills, totals and messages, without any screen code |

## Accuracy

14 drawn bill photos, some tilted, dark, blurred or in a handwriting font, read with
`qwen/qwen3.8-27b`. 13 are invoices and one is a quotation.

| | Correct |
|---|---|
| Bill number, date, price, CGST, SGST, IGST | 13 of 13 each |
| Supplier's GST number | 11 of 13 (both mistakes were caught) |
| Wrong bills accepted | 0 |

Drawn photos are easier than real ones, and 14 is a small number, so real bills will do worse.
An earlier set used GST numbers such as `37BBBBB0000B1ZS`. The model lost count of the repeated
letters and got 6 of 13 right. All mistakes were caught. The current set uses varied characters, as
real numbers do.

## Tests

```
cd backend && uv run pytest        # needs the database, uses its own copy
cd backend && uv run python evals/read_photos.py --saved
cd frontend && npm test
```

## Put it online

Free on [Vercel](https://vercel.com) (website and API) and [Neon](https://neon.com) (database).

1. **Database:** create a project on Neon, in Singapore, and copy its connection string. The tables
   are made when the API starts.
2. **Secret:** make a long random text: `uv run python -c "import secrets; print(secrets.token_urlsafe(32))"`
3. **API:** on Vercel, import this repository with **`backend`** as the root directory. Set
   `DATABASE_URL`, `LLM_API_KEY`, `LLM_PROVIDER`, `LLM_MODEL`, `WEB_SECRET` and `PRODUCTION=1`.
4. **Website:** import the same repository again with **`frontend`** as the root directory. Set
   `API_URL` to the address of the API, and the same `WEB_SECRET`.

Vercel has no worker in the background. There, photos are read while somebody has the bills page open.

## Limits

- A misread bill number or date can pass the checks, because nothing on the bill confirms it.
- Credit notes, corrected bills and imports are counted, but not compared.
- Only the JSON file of GSTR-2B is supported, and it has not been tried with a real one yet.
- Each month is compared by itself. A bill that the supplier reports one month late is shown as
  missing in the first month and as "no bill found" in the next.
- A forgotten password can't be reset by email yet.
- It compares two lists. It is not tax advice, so ask an accountant before claiming anything.

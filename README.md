# BillMilan

Small shops in India pay GST when they buy goods. They can normally take that tax back only if the
supplier reported the bill to the government. The reported bills are in a file called GSTR-2B.

BillMilan reads photos of the shop's purchase bills, compares them with GSTR-2B, and shows which
tax credit is at risk and why.

**Work in progress.** The website runs on your own computer. Accounts and saved bills come next.

## How it works

1. **Read:** an AI model copies the text of a bill photo. It never calculates.
2. **Check:** code checks the GST number's check character, the date, and that price + tax = total.
   A bill that fails a check goes to a person and is not saved.
3. **Match:** code compares the bills with GSTR-2B, strict rules first. No AI is involved, so the
   same bills always give the same result, with a reason for each one.

4. **Act:** the website shows both sides of every difference, asks about bills that are probably the
   same, and prepares a WhatsApp message for each supplier. The shop sends it, not the app.

## Try it

Needs [uv](https://docs.astral.sh/uv/) and Node.js 20 or newer. Everything in `backend/samples` is
invented.

Start the API:

```
cd backend
uv run uvicorn billmilan.api:app --port 8010
```

Start the website in a second terminal, then open http://localhost:3010:

```
cd frontend
npm install
npm run dev
```

The sample shop works without a key. To read your own photos, copy `backend/.env.example` to
`backend/.env`, add a [Groq](https://console.groq.com/keys) key and start the API again. Photos are
sent to the AI provider, so don't use real bills unless you are allowed to share them.

It also works without the website:

```
cd backend
uv run billmilan match samples/shop-bills.csv samples/gstr2b.json
uv run billmilan read --shop 37EWJXT9430K1Z8 --save my-bills.local.csv samples/photos/*.jpg
```

## Code

| | |
|---|---|
| `backend/billmilan/vision.py` | asks the AI to copy a photo, the only file that talks to an AI |
| `backend/billmilan/check.py`, `gstin.py` | check what the AI copied |
| `backend/billmilan/gstr2b.py`, `match.py` | read GSTR-2B and compare |
| `backend/billmilan/api.py` | the web API, which keeps nothing |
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
cd backend && uv run pytest
cd backend && uv run python evals/read_photos.py --saved
cd frontend && npm test
```

## Limits

- A misread bill number or date can pass the checks, because nothing on the bill confirms it.
- Credit notes, corrected bills and imports are counted, but not compared.
- Only the JSON file of GSTR-2B is supported, and it has not been tried with a real one yet.
- Nothing is saved yet: closing the page clears the bills.
- It compares two lists. It is not tax advice, so ask an accountant before claiming anything.

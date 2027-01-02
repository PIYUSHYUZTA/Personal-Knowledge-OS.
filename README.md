# Personal Knowledge OS

> Search your own notes and documents by meaning, on your own computer.

[![Tests](https://github.com/PIYUSHYUZTA/Personal-Knowledge-OS/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/PIYUSHYUZTA/Personal-Knowledge-OS/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?style=flat-square&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white)

Personal Knowledge OS (PKOS) turns your PDF, Word, Markdown and text files into a searchable knowledge base. It splits each document into passages, works out what each passage and each sentence means with a small language model, and finds the passages closest to your question.

For example, asking "How often do I look after my bike?" finds a note that says "A bicycle chain should be cleaned and oiled every 200 kilometres", even though the two have no words in common.

**Status:** the API works from sign-up to answers. The web app is a demo with sample data, and its sign-in form isn't connected to the API yet.

## Key features

- Upload PDF, Word (`.docx`), Markdown and text files, up to 50 MB each
- Search by meaning with a model that runs locally, so no API key is needed
- Ask a question and get the matching passages back, with the name of the file they came from
- Separate accounts, so each person sees only their own documents
- Interactive API docs where you can try every request in the browser
- A web dashboard design with a 3D knowledge graph (sample data)

## Screenshots

**A real search.** On the API docs page, the question "How often do I look after my bike?" finds the note about bicycle chains.

![API docs page: the question about the bike returns a passage from cycling.md, which says that a bicycle chain should be cleaned and oiled every 200 kilometres](docs/screenshot.jpg)

**The web app demo.** It isn't connected to the API yet, so its numbers are sample data.

![Demo dashboard with a search bar, a glowing knowledge graph and three cards with sample numbers](docs/dashboard.jpg)

## How well the search works

The repository includes a small test: 84 questions about 16 sample notes. The notes answer 64 of them, mostly in other words than the question. The other 20 have no answer in the notes.

| | First version | Now |
| --- | --- | --- |
| The reply quotes the answer | 28 of 64 | **54 of 64** |
| The right passage comes first | 32 of 64 | **48 of 64** |
| There is no answer, but a passage is shown as one | 2 of 20 | 2 of 20 |

Three changes made the difference:

- **Single sentences count.** The first version compared the question with whole passages, where one fitting sentence gets lost among the others. Now it is compared with every sentence as well.
- **Weak matches come with a warning.** The first version hid everything below a similarity of 0.3. Now a passage counts as an answer from 0.35, and if there is none, the closest one from 0.2 is shown with a warning.
- **Similar isn't enough.** Below a similarity of 0.5, a passage counts as an answer only if it shares a word with the question. Without this rule, "How long do I boil an egg?" got a passage about baking bread, and 6 of the 20 questions without an answer got one.

The settings were chosen with about half of the questions. On the others, the reply quotes the answer to 23 of 30 questions instead of 10.

The weak spot is still the last row of the table: the search finds notes about the same topic, but it can't always tell whether they really answer the question. On 62 new questions that played no part in choosing the settings, the reply quotes the answer to 30 of 32, but 7 of the 30 questions without an answer get a passage. Without the rule about shared words it would be 12.

After the quick start, you can run the test yourself from the `backend` folder. It takes less than a minute:

```bash
venv/bin/python evaluation/score_search.py --misses
```

For the new questions, add `--questions evaluation/new_questions.csv`.

On Windows, start the command with `venv\Scripts\python` instead.

## Quick start

**You need:** [Python](https://www.python.org/downloads/) 3.11 to 3.13, [Git](https://git-scm.com) and about 3 GB of free disk space. You don't need Docker or a database server.

1. Get the code:

   ```bash
   git clone https://github.com/PIYUSHYUZTA/Personal-Knowledge-OS.git pkos
   cd pkos/backend
   ```

2. Install it. This downloads about 400 MB (more on Linux), so the time depends on your connection.

   Windows:

   ```powershell
   python -m venv venv
   venv\Scripts\python -m pip install -r requirements.txt
   ```

   macOS or Linux:

   ```bash
   python3 -m venv venv
   venv/bin/python -m pip install -r requirements.txt
   ```

3. Create the settings file. This command writes `backend/.env` with a local SQLite database and a random secret key. On macOS or Linux, use `python3`.

   ```bash
   python -c "import secrets; open('.env','w').write(f'DATABASE_URL=sqlite:///./data/pkos.db\nSECRET_KEY={secrets.token_hex(32)}\nAUTH_RATE_LIMIT_MAX_ATTEMPTS=1000\nCOMPRESSION_ENABLED=false\n')"
   ```

4. Start the server and leave it running. Press Ctrl+C when you want to stop it.

   Windows:

   ```powershell
   venv\Scripts\python -m uvicorn app.main:app --port 8000 --env-file .env
   ```

   macOS or Linux:

   ```bash
   venv/bin/python -m uvicorn app.main:app --port 8000 --env-file .env
   ```

5. Open <http://localhost:8000/api/docs> in your browser. The first start can take up to a minute.

## How to use it

On the docs page, open a request, click **Try it out**, fill it in and click **Execute**.

1. Open **POST /auth/register** and create an account with an email and a password. It needs at least 8 characters, with a letter and a number:

   ```json
   { "email": "you@example.com", "password": "choose-1-password" }
   ```

2. Copy the `token` value from the response. Click **Authorize** at the top of the page, paste the token and confirm.
3. Open **POST /knowledge/upload** and choose a PDF, Word, Markdown or text file. The first upload takes about a minute, because it downloads the search model (about 90 MB).
4. Open **POST /aura/query** and ask something about your file:

   ```json
   { "message": "What do my notes say about stacks?" }
   ```

The reply quotes up to three matching passages, with their file names. If nothing matches well, it shows the closest passage with a warning or says that it found nothing.

### See the web app demo

This part needs [Node.js](https://nodejs.org) 20 or newer. On Windows, use Command Prompt for it, because PowerShell blocks `npm` by default. In a second terminal, from the `pkos` folder:

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173> and click **Initialize biometric override**. It's a simulated face scan, so you can deny camera access. The dashboard then opens with sample data.

## How it works

1. **Read:** the text of a PDF is taken out page by page, and that of a Word file paragraph by paragraph. In Word files, tables, headers and footers are left out for now. Markdown and text files are used as they are.
2. **Cut:** the text becomes passages of up to 512 characters. Paragraphs stay whole where possible.
3. **Understand:** a small language model turns each passage, and each sentence in it, into 384 numbers that stand for its meaning. It runs on your computer.
4. **Compare:** your question goes through the same model, and the app compares its numbers with those of all your passages and sentences.
5. **Answer:** you get up to three passages with a similarity of at least 0.35, with the names of their files. At least one of them has to share a word with the question or reach 0.5. Otherwise the closest passage from 0.2 is shown with a warning.

| Folder | What is in it |
| --- | --- |
| `backend/app/routes/` | The API requests: accounts, uploads, questions and more |
| `backend/app/services/` | The work behind them: reading files, searching, answering |
| `backend/tests/` | The tests |
| `backend/evaluation/` | The search test, with its questions and sample notes |
| `frontend/src/` | The web app demo |

## Tech stack

- **Backend:** Python, FastAPI, SQLAlchemy, Pydantic
- **Reading files:** pypdfium2 for PDFs, python-docx for Word files
- **Search:** sentence-transformers (all-MiniLM-L6-v2), NumPy
- **Database:** SQLite for local use, PostgreSQL with pgvector as an option
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Three.js, Zustand, TanStack Query

## Tests

There are more than 230 tests. They take less than a minute and use a temporary database, so your own notes stay untouched. Run them from the `backend` folder:

```bash
venv/bin/python -m pytest tests
```

On Windows, start the command with `venv\Scripts\python` instead.

One test is marked as an expected failure (`xfailed`). It shows a small bug that nobody has fixed yet.

GitHub also runs the tests after every change, with Python 3.11 and 3.13, and builds the web app: [latest results](https://github.com/PIYUSHYUZTA/Personal-Knowledge-OS/actions/workflows/tests.yml).

## Troubleshooting

- **`SECRET_KEY` error at startup:** the `.env` file is missing. Repeat step 3 inside the `backend` folder, and use that command instead of copying `.env.example`.
- **"Too many requests" (429):** start the server with `--env-file .env`, exactly as in step 4.
- **The reply is always "I found nothing about this in your notes", and the server log says `sentence-transformers not installed`:** on Windows 11, Smart App Control may be blocking the newest release of PyTorch, regex or scikit-learn. Install earlier ones with `venv\Scripts\python -m pip install torch==2.12.0 regex==2025.11.3 scikit-learn==1.7.2`, restart the server and upload the file again.
- **Port 8000 is already in use:** add another port, such as `--port 8001`, and open the docs page on that port.

## What's next

- Connect the web app's sign-in, search and upload screens to the API
- Check whether a passage really answers the question, so that fewer wrong ones are shown
- Write full answers with an AI model. The code for Claude, OpenAI and Gemini is in place but needs current model names
- Bring the Docker setup in line with the steps above

## Contributing

Bug reports, ideas and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains how to start. If you're looking for a first task, try an issue marked [good first issue](https://github.com/PIYUSHYUZTA/Personal-Knowledge-OS/labels/good%20first%20issue).

## How I built it

I designed the architecture, the features and the user flow, and built the code with AI tools such as Claude and GitHub Copilot.

## License

[MIT](LICENSE). You can use, change and share the code, as long as you keep the license text with it.

## Author

Piyush Nawani · [GitHub](https://github.com/PIYUSHYUZTA) · [LinkedIn](https://www.linkedin.com/in/piyush-nawani-b60030249)

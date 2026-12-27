# Evaluation

Does Git Familiar give right answers, and does it admit when a repo has none? To find out, it was asked 36
questions about four real repos. The expected answers were looked up in the code first.

**Result: 31 of 36.** It answered 26 of 28 questions right and correctly refused 5 of 8 that the repo
doesn't answer. The other 5 answers were incomplete or should have been "not found", but not false.

## The repos

| Repo | Language | Chunks |
| --- | --- | --- |
| [`expressjs/cors`](https://github.com/expressjs/cors/tree/5317ebe670db2aaebc1d496eb5d33493deefb3ed) | JavaScript | 28 |
| [`gorilla/mux`](https://github.com/gorilla/mux/tree/db9d1d0073d27a0a2d9a8c1bc52aa0af4374d265) | Go | 99 |
| [`zaidbinshams/delete-your-github`](https://github.com/zaidbinshams/delete-your-github/tree/3fa14c95bdd84fbee6848a564c9624d2afed5dc6) | Python, TypeScript | 119 |
| [`pallets/flask`](https://github.com/pallets/flask/tree/49943b5a94413a530761350f04e896f76e8d620e) | Python | 367 |

Each repo has 7 questions with an answer and 2 without one.

## How answers are scored

`scripts/evaluate.py` compares each answer with the facts and files in
[`questions.json`](../backend/evaluation/questions.json):

- **Right:** it has every expected fact and cites one of the expected files.
- **Partly right:** a fact or the file is missing.
- **Wrong:** it has none of the facts, or it answers a question that it should refuse.
- **Correctly refused:** it says "not found" when the repo has no answer.

This is strict. "It doesn't cache responses" is true, but counts as wrong, because the app should say
that it found nothing.

## What changed because of it

Every row is one run over all questions, scored with the same rules.

| Version | Good answers |
| --- | --- |
| Before | 26 |
| 1. At most 3 of 10 passages from tests, and clearer instructions | 31 |
| 2. Also 3 of 10 passages chosen by keywords | 31, 31 |
| 3. Instructions ask for the exact value or error | 30, 31 |

1. **Tests crowded out the code.** They repeat the words of a question, so for `gorilla/mux` they took up
   to 8 of 10 places. Answers also named a setting without its value, such as "defined by
   `NEW_ROASTS_PER_HOUR`" instead of "10 per hour".
2. **Search by meaning overlooked exact words.** The code that proves the answer was among the 10 passages
   for 25 of 28 questions. With keywords it is there for all 28. The total stayed the same, but questions
   that failed before, such as the one about a double slash, now get answers from the right code. One got
   worse: what happens if a `flask` view returns `None` was right before, and since then the answer leaves
   out the name of the error.
3. **The last change made no measurable difference.** It stayed because it describes what a good answer
   needs, not because the numbers prove that it helps.

The same questions can give slightly different answers each time, so a difference of one or two means
nothing.

12 of the questions were written before the first change and were not used to decide on it. They went from
7 to 10 good answers, so that change also helps with questions it wasn't made for. The later changes were
made after seeing all 36.

## Do the cited lines prove the claims?

The app checks that cited lines exist and were given to Gemini. It can't check that they prove the claim.
So all 44 claims of the last run were compared with their lines:

- All 44 are true.
- For 41 of them, the cited lines show everything the claim says.
- Two say that a redirect has status 301, which is a few lines below the cited ones. One says that
  something doesn't exist, which no line can show.

## The guides

A guide has no expected answer to compare with. So one guide per repo was written, and each of its claims
was compared with the lines it cites:

| Repo | Claims | Right | Wrong detail |
| --- | --- | --- | --- |
| `expressjs/cors` | 6 | 6 | 0 |
| `gorilla/mux` | 14 | 13 | 1 |
| `zaidbinshams/delete-your-github` | 16 | 15 | 1 |
| `pallets/flask` | 19 | 19 | 0 |
| **Together** | **55** | **53** | **2** |

- **The two mistakes:** one names `http.ServeHTTP`, but the method belongs to `http.Handler`. The other says
  that "test coverage" is scored, but the code only looks for test files.
- **The cited lines** show everything the claim says for 45 of the 55. For 8, a part of it is true but
  stands elsewhere in the code.
- **What changed because of it:** the first `flask` guide didn't explain how a request is handled, because
  that code starts at line 993 of a file. Since then, a keyword search adds such code to the passages.

Every guide is written anew, so another one can have other mistakes. The website says so above each guide.

## The architecture diagrams

Diagrams were drawn for eight repos, and each arrow was compared with the line behind it:

| Repo | Language | Arrows | Real connection | The line shows it |
| --- | --- | --- | --- | --- |
| `gorilla/mux` | Go | 4 | 4 | 4 |
| `pallets/flask` | Python | 4 | 4 | 4 |
| `zaidbinshams/delete-your-github` | Python, TypeScript | 8 | 8 | 8 |
| `zaidbinshams/git-familiar` | Python, TypeScript | 4 | 4 | 3 |
| `charmbracelet/glow` | Go | 9 | 9 | 9 |
| `spring-projects/spring-petclinic` | Java | 2 | 2 | 2 |
| `expressjs/express` | JavaScript | 3 | 3 | 3 |
| `expressjs/cors` | JavaScript | no diagram | | |
| **Together** | | **34** | **34** | **33** |

`cors` has a single file with code, so it rightly gets no diagram.

- **What changed because of it:** at first, Gemini suggested arrows and code only checked them. That lost many
  real ones. In `express`, three arrows were nonsense, because `.slice()` matched a variable named `slice`.
  Now code finds the connections first, and only counts names that a file imports or calls.
- **What this doesn't show:** how complete a diagram is. The one of `git-familiar` leaves out the arrow from
  the API to the core. The words on an arrow come from AI and can say too much: "loads and saves" when that
  part only loads.
- **On the live site,** three more diagrams had 17 arrows. All showed a real connection, but the line of one
  proved nothing: `options.setdefault(...)` is a method of every dictionary. Names of built-in methods don't
  count since then, and diagrams with older rules are drawn again.
- The rules were improved with these repos, so they are not an independent test. `express` was drawn once
  more after its last fix. Every drawing is a bit different: another one can choose other boxes.

## The contribution plans

Plans were made for all 13 issues that the website listed for three of the repos on 2026-12-26.
`delete-your-github` had no open issues.

| Repo | Issues | Plan with the right code | Question, so no plan |
| --- | --- | --- | --- |
| `gorilla/mux` | 6 | 3 | 3 |
| `expressjs/cors` | 6 | 5 | 1 |
| `pallets/flask` | 1 | 1 | 0 |

"The right code" means that the plan names the function or section that the issue is about. Whether a change
there is the best solution was not checked.

In a first try with the same issues, "Is gorilla/mux still maintained?" got a plan too, and one plan named
only the test and not the code. So Gemini now has to say first whether an issue asks for a change, and it
gets 20 passages instead of 12. Because of that, these 13 issues are not an independent test.

## Every question of the last run

The full answers with their citations are in [`results.json`](../backend/evaluation/results.json).

### [`expressjs/cors`](https://github.com/expressjs/cors/tree/5317ebe670db2aaebc1d496eb5d33493deefb3ed)

| Question | Expected | Result |
| --- | --- | --- |
| Which status code does it send for a preflight request by default? | 204, from optionsSuccessStatus in the defaults. | Right |
| Which HTTP methods are allowed if I don't set any? | GET, HEAD, PUT, PATCH, POST and DELETE. | Right |
| How can I allow several origins? | Set origin to an array. Its items can be strings or regular expressions. | Right |
| Which request headers are allowed if I don't set allowedHeaders? | The ones the browser asks for: it reflects Access-Control-Request-Headers. | Right |
| How do I let my own handler finish a preflight request? | Set preflightContinue to true. Then it calls next() and doesn't end the response. | Right |
| How does it limit the number of requests per client? | Not found | **Wrong.** Said that it doesn't, instead of "not found" |
| How do I tell browsers how long they may cache a preflight answer? | Set maxAge, in seconds. It becomes the Access-Control-Max-Age header. | Right |
| What happens if I set origin to false? | CORS is turned off: it calls next() without setting any headers. | Right |
| Where does it store the origins it has blocked? | Not found | **Wrong.** Said that it doesn't, instead of "not found" |

### [`gorilla/mux`](https://github.com/gorilla/mux/tree/db9d1d0073d27a0a2d9a8c1bc52aa0af4374d265)

| Question | Expected | Result |
| --- | --- | --- |
| What does the router answer when the path matches but the HTTP method doesn't? | Status 405, unless MethodNotAllowedHandler is set. | Right |
| What does a path variable match if I don't give it a pattern? | [^/]+, so anything until the next slash. | Right |
| What happens to a request whose path contains a double slash? | A 301 redirect to the cleaned path, unless SkipClean is on. | Right |
| In which order do middlewares run? | In the order they were added. Those of the router run before those of the route. | Right |
| How does a handler get the values of the path variables? | From the map that mux.Vars(request) returns. | Right |
| How does it cache responses? | Not found | **Wrong.** Said that it doesn't, then described a cache in a test |
| What happens when StrictSlash is on and the trailing slash is missing? | A 301 redirect to the path with the slash. | Right |
| How can I build the URL of a route that has a name? | Get the route with Get(name), then call URL() with pairs of names and values. | Right |
| How does it encrypt cookies? | Not found | Correctly refused |

### [`zaidbinshams/delete-your-github`](https://github.com/zaidbinshams/delete-your-github/tree/3fa14c95bdd84fbee6848a564c9624d2afed5dc6)

| Question | Expected | Result |
| --- | --- | --- |
| How much does each category count toward the overall score? | First impression 20, README quality 25, project depth 25, consistency 15, tech signal 15. | Right |
| How long is a saved review reused? | 24 hours, unless the visitor asks for a new one. | Right |
| What happens when too much of a roast fails validation? | Gemini gets one retry with the reasons. Ready-made fixes fill what is still missing. | **Partly right.** Named the retry, but not the ready-made fixes that fill the gaps |
| What does a visitor from Germany get? | Status 451 with the code region_blocked, without contacting the backend. | Right |
| How many new roasts can one visitor ask for? | 10 per hour. | Right |
| How does it review GitLab profiles? | Not found | Correctly refused |
| How many repos are analyzed in depth when a GitHub token is set, and how many without? | 10 with a token, 5 without. | Right |
| How are IPv6 visitors counted for the rate limit? | By their /64 network, so one home or phone counts as one visitor. | Right |
| How does it send the finished review by email? | Not found | Correctly refused |

### [`pallets/flask`](https://github.com/pallets/flask/tree/49943b5a94413a530761350f04e896f76e8d620e)

| Question | Expected | Result |
| --- | --- | --- |
| Which hash function signs the session cookie by default? | SHA-1, with HMAC. | Right |
| How does the flask command find my app if I don't name it? | It looks for app or application, then for the only Flask instance, then for create_app or make_app. | Right |
| What happens if a view function returns a list? | It becomes a JSON response. | Right |
| What happens if a view function returns None? | A TypeError: the view did not return a valid response. | **Wrong.** Said "raises an error", but not that it is a `TypeError` |
| How long does a permanent session last by default? | 31 days. | Right |
| How does Flask compress responses with gzip? | Not found | Correctly refused |
| On which port does flask run listen by default? | 5000. | Right |
| What is the default limit for the memory that a form field may use? | 500,000 bytes, from MAX_FORM_MEMORY_SIZE. | Right |
| How does Flask create database migrations? | Not found | Correctly refused |

## What this doesn't show

- 36 questions are a small sample. They are about facts that can be checked, not about opinions or the
  design of a whole project.
- Well-known repos could be easier, because Gemini may have seen them in training. The claims still had to
  come with real lines from the code.

## Run it yourself

This needs a Gemini key in `backend/.env`. The first run also reads the four repos, which takes about 15
minutes and 613 of the 1,000 free requests a day. From `backend/`:

```bash
.venv/bin/python -m scripts.evaluate
```

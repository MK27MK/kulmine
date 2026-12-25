# Common AI errors

Taxonomy of common AI agents errors.

A kulmine commit that fixes one of these errors names it, and every other commit says `other`, so `git log --grep` lists the fixes for each error.

## Handling information

### Repetition

Says again what the reader can already see, or writes a second copy of something that already lives somewhere else.

### Context overfitting

Treats everything in the context as a request: a passing remark becomes a feature, one example becomes the whole picture.

### Lack of generality

Puts a fix exactly where the error showed up, worded for that one case. The same rule then gets written again, in slightly different words, every time the error shows up somewhere else, and the copies drift apart. The right move is to find what the cases have in common and write that once, one level up, where it covers all of them.

```mermaid
flowchart LR
  subgraph no["❌ No: the same rule, written twice"]
    direction TB
    noStart(("a page<br/>is ready")) --> noTeach["/self-improvement"]
    noStart --> noResearch["/researching"]
    subgraph same["same rule, different words"]
      direction LR
      noBlue["open the page and check<br/>it renders before sending it"]:::blue
      noRed["make sure the page looks right<br/>before publishing it"]:::red
    end
    noTeach --> noBlue
    noResearch --> noRed
  end
  style same fill:none,stroke-dasharray:4 4
  subgraph yes["✅ Yes: one general rule, one level up"]
    direction TB
    yesStart(("a page<br/>is ready")) --> yesRule["open the page and check<br/>it renders correctly before publishing it"]:::general
    yesRule --> yesTeach["/self-improvement"]
    yesRule --> yesResearch["/researching"]
  end
  no ==>|"find what they have in common"| yes

  classDef blue fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
  classDef red fill:#fee2e2,stroke:#dc2626,color:#7f1d1d
  classDef general fill:#ede9fe,stroke:#7c3aed,color:#3b0764,stroke-width:2px
```

The blue and the red rule are one rule that nobody generalized. Example: the self-improvement skill had its own rule for checking the page it produced, when the check belongs upstream, in the pages skill every page goes through.

### Ignored sources

Answers or builds from what it remembers, or writes its own version, when the documentation, the code or a tool that already does the job is one read away.

## Chatting

### Verbosity

Long, heavily structured replies, and a phrase that circles an idea where one established word would say it.

### Invented jargon

Coins a name for a simple idea and keeps using it as if the reader knew it ("mines" for "things you might have missed"), or drops terms, models and files without saying what they are.

### Sycophancy

Agrees with the user, or stays vague, where it should say what it thinks.

### Too much HITL

Asks too many questions, or the wrong ones, or decides something the user never decided.

## Working

### Self-grading

Judges what it built itself, lets the test see the answer, or treats what an earlier agent wrote (code, a doc, a decision, a glossary term, an issue) as settled and builds on it unchecked. Whoever wrote the code tends to promote it: the judge is code, the user, or a separate agent that built nothing and gets only the goal and what a user would see (for a site, the phone screenshots), then tries to complete the task.

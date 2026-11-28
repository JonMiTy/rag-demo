# rag-demo

## Author

[@JonMiTy](https://github.com/JonMiTy)

## Purpose

This project's intent is to demonstrate a simple RAG chatbot architecture for educational purposes. It is a web app that hosts a chatbot that answers prompts based on user-inputted data.

## How It Works

Users submit facts. Admins approve them, and they are added to the knowledge base. Users prompt the chatbot. The chatbot retrieves relevant facts from the knowledge base and formulates a reply.

## Setup

```
pip install -r requirements.txt
ollama pull qwen2.5:3b
```

## Run

```
tbd...
```

## Tech Stack

| Layer | Tech |
| -- | -- |
| Frontend | HTML templates |
| Backend | Flask |
| Database | SQLite |
| LLM | Qwen 2.5 3B |
| Embedding model | all-MiniLM-L6-v2 |

## Chatbot Purpose

- Default purpose is found in `PROMPT.md`; it can be overwritten in the admin page
- Initial knowledge base is found in `initial-facts.csv`

## Web App

The web app contains three pages:
1. Chat
   - Chatbot that answers prompts based on user-submitted data according to the system prompt instructions
2. Submit Facts
   - A form for users to submit data to be added to the chatbot's knowledge base
   - Users must give a fact
   - Users must give a fact author
3. Admin
   - Administrative control over the information that the chatbot has access to
   - System prompt editing control
   - Knowledge submission approval
      - Data submissions are added to a queue of pending facts
      - Admins either accept or reject them
      - Accepted submissions are added to the knowledge base
      - Rejected submissions are added to a list of rejected submissions

## Backend Functions

- Track IP addresses of prompts to impose prompting rate limits

## Knowledge Base

### Submissions

Submissions are made by users and must be whitelisted by an admin before they are added to the knowledge base.

### Storage

One SQLite table: `facts(id, text, author, status, embedding)`, where status is pending, approved, or rejected

## Admin

- The admin page is protected by a password stored in an environment variable.
- Submitting changes to the system prompt edits the `PROMPT.md` file

## Limits

- Fact submission character length limit: 150 characters
- Response token limit: 300 tokens
- Prompts per user per minute: 2

## Warnings

### Malicious prompts

A simple demo system like this shouldn't hold sensitive information, but malicious prompts could still cause performance issues 

Built-in protections:
- Response token limit

Recommended protections in the system prompt:
- Explicitly warn against malicious prompts
- Only allow answers to questions relevant to the chatbot's purpose
- Tell the chatbot to reply some form of "I don't know" if it can't find an answer

These protections can reduce risk but cannot stop all attacks.